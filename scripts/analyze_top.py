#!/usr/bin/env python3
"""雑学・知識系で「一番人気のチャンネル」を調べ、それぞれの一番見られているショートを出す。

  YT_API_KEY=... python scripts/analyze_top.py > report.md

- 登録者数の多い順に上位チャンネルを並べる
- 各チャンネルの再生数トップのショート5本（タイトル・長さ・再生数・サムネイルURL）
"""
from __future__ import annotations

import datetime as dt
import statistics
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from analyze_trending import JST, KEY, details, get  # noqa: E402
from analyze_channels import channels, recent  # noqa: E402

# 検索は1日の回数制限が厳しいので少なめにする（チャンネルの動画は検索を使わずに取る）
QUERIES = ["雑学", "豆知識", "宇宙 雑学", "科学 雑学", "動物 雑学", "ゆっくり解説 雑学"]


def search_channels(q: str) -> list[str]:
    data = get("search", part="snippet", q=q, type="channel", regionCode="JP", relevanceLanguage="ja",
               order="viewCount", maxResults=50)
    return [it["snippet"]["channelId"] for it in data.get("items", [])]


def search_short_channels(q: str) -> list[str]:
    data = get("search", part="snippet", q=q, type="video", videoDuration="short", regionCode="JP",
               relevanceLanguage="ja", order="viewCount", maxResults=50)
    return [it["snippet"]["channelId"] for it in data.get("items", [])]


def top_shorts(rec: list[dict], n: int = 5) -> list[dict]:
    """最近の動画（最大50本）の中で再生数が多いもの。"""
    return sorted(rec, key=lambda v: -v["views"])[:n]


def main() -> None:
    if not KEY:
        sys.exit("YT_API_KEY がありません")
    ids = []
    for q in QUERIES:
        ids += search_channels(q)
        ids += search_short_channels(q)
    chs = channels(list(dict.fromkeys(ids)))
    ranked = sorted(chs.items(), key=lambda kv: -kv[1]["subs"])
    L = ["# 雑学・知識系で一番人気のチャンネル", f"作成：{dt.datetime.now(JST):%Y-%m-%d %H:%M}／候補 {len(chs)} チャンネル", ""]
    L += ["| # | チャンネル | 登録者 | 動画数 | 最近のショート再生（中央値） | 長さ（秒） |", "|---|---|---|---|---|---|"]
    picked = []
    for cid, ch in ranked:
        if len(picked) >= 20:
            break
        rec = recent(ch["uploads"], 50)
        if len(rec) < 3:  # ショートをほとんど出していないチャンネルは外す
            continue
        med = statistics.median(v["views"] for v in rec)
        sec = statistics.median(v["sec"] for v in rec)
        picked.append((cid, ch, rec))
        L.append(f"| {len(picked)} | {ch['name'].replace('|', '｜')} | {ch['subs']:,} | {ch['videos']:,} | {med:,.0f} | {sec:.0f} |")
    L.append("")
    for n, (cid, ch, rec) in enumerate(picked, 1):
        L += [f"## {n}. {ch['name']}（登録者 {ch['subs']:,}）", "| 再生数 | 秒 | タイトル | サムネイル |", "|---|---|---|---|"]
        for v in top_shorts(rec):
            t = v["title"].replace("|", "｜")
            L.append(f"| {v['views']:,} | {v['sec']} | {t} | https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg |")
        L.append("")
    print("\n".join(L))


if __name__ == "__main__":
    main()
