#!/usr/bin/env python3
"""人気の雑学・クイズ系ショートを YouTube Data API で集めて、伸びている動画の共通点を数字で出す。

  YT_API_KEY=... python scripts/analyze_trending.py > report.md            # 雑学・クイズ
  YT_API_KEY=... python scripts/analyze_trending.py affiliate > report.md  # 便利グッズ・商品紹介（アフィリエイト）

集めるもの: タイトル・長さ・再生数・高評価・コメント数・投稿時刻・チャンネル
（動画の中身＝映像や声は API では取れないので分析しない）
"""
from __future__ import annotations

import collections
import datetime as dt
import os
import re
import statistics
import sys
import time

import requests

API = "https://www.googleapis.com/youtube/v3"
KEY = os.environ.get("YT_API_KEY", "")
JST = dt.timezone(dt.timedelta(hours=9))

QUERIES = {
    "雑学": ["雑学 #shorts", "豆知識 #shorts", "知らなかった 雑学", "雑学クイズ"],
    "クイズ": ["クイズ #shorts", "3択クイズ", "全問正解 クイズ"],
    "今日は何の日": ["今日は何の日", "今日は何の日 クイズ"],
    "知識系ぜんぶ": ["知識 #shorts", "教養 #shorts", "歴史 雑学", "日本史 #shorts", "世界史 #shorts",
                  "科学 雑学", "生き物 雑学", "動物 豆知識", "宇宙 雑学", "地理 雑学", "言葉 由来",
                  "心理学 雑学", "都市伝説 #shorts", "一般常識 クイズ", "解説 #shorts", "トリビア"],
}


def get(path: str, **params) -> dict:
    params["key"] = KEY
    last = ""
    for attempt in range(4):
        r = requests.get(f"{API}/{path}", params=params, timeout=30)
        if r.status_code in (429, 500, 503):
            last = f"{r.status_code}: {r.text[:300]}"
            time.sleep(5 * 2 ** attempt)
            continue
        if r.status_code != 200:
            sys.exit(f"API エラー {r.status_code}: {r.text[:300]}")
        return r.json()
    sys.exit(f"API が混雑しています。時間をおいて再実行してください（{last}）")


def search_ids(q: str, pages: int = 2, since_days: int = 365) -> list[str]:
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=since_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids, token = [], None
    for _ in range(pages):
        p = dict(part="id", q=q, type="video", videoDuration="short", regionCode="JP",
                 relevanceLanguage="ja", order="viewCount", maxResults=50, publishedAfter=after)
        if token:
            p["pageToken"] = token
        data = get("search", **p)
        ids += [it["id"]["videoId"] for it in data.get("items", [])]
        token = data.get("nextPageToken")
        if not token:
            break
    return ids


def iso_dur(s: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0
    h, mi, se = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + se


def details(ids: list[str]) -> list[dict]:
    out = []
    for i in range(0, len(ids), 50):
        data = get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))
        for v in data.get("items", []):
            st, sn = v.get("statistics", {}), v["snippet"]
            pub = dt.datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
            age = max(1, (dt.datetime.now(dt.timezone.utc) - pub).days)
            views = int(st.get("viewCount", 0))
            out.append({
                "id": v["id"], "title": sn["title"], "channel": sn["channelTitle"],
                "sec": iso_dur(v["contentDetails"].get("duration")), "views": views,
                "likes": int(st.get("likeCount", 0)), "comments": int(st.get("commentCount", 0)),
                "hour": pub.astimezone(JST).hour, "weekday": "月火水木金土日"[pub.astimezone(JST).weekday()],
                "per_day": views / age, "age": age, "tags": sn.get("tags", []),
            })
    return [x for x in out if 0 < x["sec"] <= 180]


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * p))] if xs else 0


PATTERNS = {
    "気持ちの言葉（すぎる・ヤバ・泣・w）": r"すぎ|過ぎ|ヤバ|やば|泣|w$|ｗ|笑", "「あなた／知ってた」": r"あなた|知って",
    "【】で始まる": r"^【", "？で終わる問いかけ": r"[？?]", "数字が入る": r"\d|[一二三四五六七八九十]",
    "「〇割」「〇%」": r"\d割|\d+%|％", "「知らない／知らなかった」": r"知ら", "「天才／全問正解」": r"天才|全問",
    "「意外」「実は」": r"意外|実は", "「答え／正解」": r"答え|正解", "絵文字": r"[\U0001F300-\U0001FAFF]",
    "「#shorts」入り": r"#shorts", "「クイズ」入り": r"クイズ", "「雑学」入り": r"雑学",
}
AFFILIATE_PATTERNS = {
    "気持ちの言葉（すぎる・ヤバ・泣・w）": r"すぎ|過ぎ|ヤバ|やば|泣|w$|ｗ|笑", "「あなた／知ってた」": r"あなた|知って",
    "【】で始まる": r"^【", "？で終わる問いかけ": r"[？?]", "数字が入る": r"\d|[一二三四五六七八九十]",
    "「〇選」": r"\d+選|[一二三四五六七八九十]選", "「買ってよかった／買ってよかった」": r"買ってよかった|買って良かった",
    "「便利」": r"便利", "「神」「最強」「優秀」": r"神|最強|優秀", "「知らないと損」「損」": r"損",
    "「100均／ダイソー／セリア／3COINS」": r"100均|ダイソー|セリア|3COINS|スリコ", "「楽天／Amazon」": r"楽天|Amazon|アマゾン",
    "値段（〇円）": r"\d+円", "「PR／広告」表記": r"PR|広告|プロモーション", "「おすすめ」": r"おすすめ|オススメ",
    "「選び方」「比較」": r"選び方|比較", "「なんで今まで」「もっと早く」": r"今まで|もっと早く", "絵文字": r"[\U0001F300-\U0001FAFF]",
}


def section(name: str, vids: list[dict], patterns: dict | None = None) -> list[str]:
    if not vids:
        return [f"## {name}", "（動画が見つかりませんでした）", ""]
    vids = sorted(vids, key=lambda x: -x["views"])
    top = vids[: max(10, len(vids) // 4)]          # 上位25%
    rest = vids[len(top):] or vids
    L = [f"## {name}（{len(vids)}本、上位{len(top)}本と比較）", ""]

    def row(label, f):
        return f"| {label} | {f(top)} | {f(rest)} |"

    med = lambda key: (lambda vs: f"{statistics.median([v[key] for v in vs]):,.0f}")
    L += ["| | 上位 | それ以外 |", "|---|---|---|",
          row("再生数（中央値）", med("views")),
          row("長さ（秒・中央値）", med("sec")),
          row("長さの範囲（秒・25〜75%）", lambda vs: f"{pct([v['sec'] for v in vs], .25)}〜{pct([v['sec'] for v in vs], .75)}"),
          row("タイトルの文字数（中央値）", lambda vs: f"{statistics.median([len(v['title']) for v in vs]):.0f}"),
          row("高評価率（中央値）", lambda vs: f"{statistics.median([v['likes'] / max(1, v['views']) for v in vs]) * 100:.2f}%"),
          row("コメント率（中央値）", lambda vs: f"{statistics.median([v['comments'] / max(1, v['views']) for v in vs]) * 1000:.2f}‰"),
          ""]
    L += ["### タイトルの特徴（その特徴を持つ動画の割合）", "| 特徴 | 上位 | それ以外 |", "|---|---|---|"]
    for lab, rx in (patterns or PATTERNS).items():
        f = lambda vs: f"{sum(bool(re.search(rx, v['title'])) for v in vs) / len(vs) * 100:.0f}%"
        L.append(row(lab, f))
    L.append("")
    L += ["### 長さごとの伸び（1日あたり再生数の中央値）", "| 長さ | 本数 | 1日あたり再生数 |", "|---|---|---|"]
    for lo, hi in ((0, 15), (15, 30), (30, 45), (45, 60), (60, 90), (90, 181)):
        b = [v["per_day"] for v in vids if lo < v["sec"] <= hi]
        if b:
            L.append(f"| {lo}〜{hi}秒 | {len(b)} | {statistics.median(b):,.0f} |")
    L.append("")
    tags = collections.Counter(t for v in top for t in re.findall(r"#(\S+)", v["title"]))
    L += ["### 上位動画のタイトルのハッシュタグ", "、".join(f"#{t}({n})" for t, n in tags.most_common(15)), ""]
    hours = collections.Counter(v["hour"] for v in top)
    L += ["### 上位動画の投稿時刻（日本時間・多い順）",
          "、".join(f"{h}時({n}本)" for h, n in hours.most_common(6)), ""]
    words = collections.Counter()
    for v in top:
        for w in re.findall(r"[一-龥ァ-ヶー]{2,}|[ぁ-ん]{3,}", re.sub(r"#\S+", "", v["title"])):
            words[w] += 1
    L += ["### 上位動画のタイトルによく出る言葉", "、".join(f"{w}({n})" for w, n in words.most_common(25)), ""]
    chans = collections.Counter(v["channel"] for v in top)
    L += ["### 上位に多いチャンネル", "、".join(f"{c}({n}本)" for c, n in chans.most_common(10)), ""]
    L += ["### 再生数トップ15", "| 再生数 | 秒 | タイトル | チャンネル |", "|---|---|---|---|"]
    for v in vids[:15]:
        t = v["title"].replace("|", "｜")
        L.append(f"| {v['views']:,} | {v['sec']} | [{t}](https://youtube.com/shorts/{v['id']}) | {v['channel']} |")
    L.append("")
    return L


def main() -> None:
    if not KEY:
        sys.exit("YT_API_KEY がありません（GitHub の Secrets に登録してください）")
    aff = len(sys.argv) > 1 and sys.argv[1] == "affiliate"
    queries, patterns = (AFFILIATE_QUERIES, AFFILIATE_PATTERNS) if aff else (QUERIES, PATTERNS)
    pages = 1 if aff else 2
    title = "人気の商品紹介（アフィリエイト）系ショートの分析" if aff else "人気の雑学・クイズ系ショートの分析"
    lines = [f"# {title}",
             f"作成：{dt.datetime.now(JST):%Y-%m-%d %H:%M}（直近1年・日本・再生数順の検索結果）", ""]
    allv: dict[str, dict] = {}
    for name, qs in queries.items():
        ids = list(dict.fromkeys(i for q in qs for i in search_ids(q, pages=pages)))
        vs = details(ids)
        allv.update({v["id"]: v for v in vs})
        lines += section(name, vs, patterns)
    if not aff:
        lines += section("全部まとめ（重複を除く）", list(allv.values()), patterns)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
