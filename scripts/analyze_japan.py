#!/usr/bin/env python3
"""外国人（英語圏）向けの「日本」ショートで、どのジャンルが一番見られているかを YouTube Data API で比べる。

  YT_API_KEY=... python scripts/analyze_japan.py > report.md

ジャンルごとに英語で検索（アメリカ向け・英語・ここ1年・ショート・再生数順）し、
再生数の中央値・上位25%・1日あたりの再生数、よく見られている動画を出す。
検索は1回100ユニット使うので、1ジャンル2回まで（合計 約2,600ユニット）。
"""
from __future__ import annotations

import datetime as dt
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_trending import KEY, details, get, pct  # noqa: E402

GENRES = {
    "Food / street food": ["japanese food #shorts", "japan street food"],
    "Convenience store (konbini)": ["japan convenience store", "7-eleven japan food"],
    "Culture shock / only in Japan": ["japan culture shock", "only in japan"],
    "Travel tips / mistakes": ["japan travel tips", "mistakes tourists make in japan"],
    "Trains / Shinkansen": ["japan train #shorts", "shinkansen"],
    "Learn Japanese (phrases)": ["learn japanese #shorts", "japanese phrases"],
    "Toilets / vending / gadgets": ["japanese toilet", "japan vending machine"],
    "Japan facts / history": ["japan facts", "japanese history #shorts"],
    "Prices / cost of living": ["how much things cost in japan", "japan prices"],
    "Hotels / capsule / ryokan": ["capsule hotel japan", "japanese ryokan"],
    "Products / Daiso / shopping": ["japanese products #shorts", "daiso japan"],
    "Anime / pop culture places": ["anime real life japan", "akihabara"],
    "Manners / etiquette": ["japanese manners", "japanese etiquette"],
}


def search(q: str) -> list[str]:
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = get("search", part="id", q=q, type="video", videoDuration="short", regionCode="US",
               relevanceLanguage="en", order="viewCount", maxResults=50, publishedAfter=after)
    return [it["id"]["videoId"] for it in data.get("items", [])]


def main() -> None:
    if not KEY:
        sys.exit("YT_API_KEY が設定されていません")
    rows, tops = [], []
    seen: set[str] = set()
    for genre, qs in GENRES.items():
        ids = []
        for q in qs:
            ids += [i for i in search(q) if i not in seen]
        ids = list(dict.fromkeys(ids))
        seen.update(ids)
        vids = [v for v in details(ids) if v["sec"] <= 90]
        if not vids:
            continue
        views = [v["views"] for v in vids]
        per_day = [v["per_day"] for v in vids]
        rows.append((genre, len(vids), statistics.median(views), pct(views, 0.75), statistics.median(per_day),
                     statistics.median([v["sec"] for v in vids]),
                     statistics.median([v["comments"] / max(1, v["views"]) * 1000 for v in vids])))
        tops.append((genre, sorted(vids, key=lambda x: -x["views"])[:5]))
        print(f"[{genre}] {len(vids)}本", file=sys.stderr)

    rows.sort(key=lambda r: -r[2])
    out = ["# 外国人向け「日本」ショート：ジャンル別の人気（英語・米国・ここ1年・再生数順の上位）", "",
           f"集計日: {dt.date.today()}　※各ジャンル、検索上位（最大約100本）の比較。中央値で並べています。", "",
           "| 順位 | ジャンル | 本数 | 再生数の中央値 | 上位25% | 1日あたり再生（中央値） | 長さ（秒） | コメント/千再生 |",
           "|---|---|---|---|---|---|---|---|"]
    for k, (g, n, med, p75, pdm, sec, com) in enumerate(rows, 1):
        out.append(f"| {k} | {g} | {n} | {med:,.0f} | {p75:,.0f} | {pdm:,.0f} | {sec:.0f} | {com:.2f} |")
    out += ["", "## ジャンルごとの一番見られている動画（上位5本）", ""]
    order = {r[0]: i for i, r in enumerate(rows)}
    for g, vids in sorted(tops, key=lambda x: order[x[0]]):
        out.append(f"### {g}")
        for v in vids:
            out.append(f"- {v['views']:,}回 / {v['sec']}秒 / {v['channel']} — {v['title']}")
        out.append("")
    print("\n".join(out))


if __name__ == "__main__":
    main()
