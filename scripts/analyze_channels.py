#!/usr/bin/env python3
"""雑学・知識系の「伸びているチャンネル」と「伸びていないチャンネル」を比べる。

  YT_API_KEY=... python scripts/analyze_channels.py > report.md

- 伸びている側の候補：再生数順の検索に出てくるチャンネル
- 伸びていない側の候補：新しい順の検索に出てくるチャンネル（ふつうのチャンネル）
- 各チャンネルの最近のショート（最大20本）の再生数の中央値で分類し、
  投稿頻度・長さ・タイトル・テーマの絞り込みなどを比べる
"""
from __future__ import annotations

import collections
import datetime as dt
import re
import statistics
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from analyze_trending import JST, KEY, details, get  # noqa: E402

SPACE_QUERIES = ["宇宙 #shorts", "宇宙 雑学", "宇宙 解説", "科学 雑学", "科学 #shorts", "もしも 地球",
                 "ブラックホール", "太陽系", "惑星", "物理 雑学", "宇宙 もしも", "天文 #shorts", "NASA 解説", "月 雑学"]
QUERIES = ["雑学 #shorts", "豆知識 #shorts", "雑学", "知識 #shorts", "歴史 雑学", "動物 雑学",
           "宇宙 雑学", "地理 雑学", "今日は何の日", "雑学クイズ", "トリビア", "科学 雑学"]


def channel_ids(q: str, order: str, pages: int) -> list[str]:
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=180)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, token = [], None
    for _ in range(pages):
        p = dict(part="snippet", q=q, type="video", videoDuration="short", regionCode="JP",
                 relevanceLanguage="ja", order=order, maxResults=50, publishedAfter=after)
        if token:
            p["pageToken"] = token
        data = get("search", **p)
        out += [it["snippet"]["channelId"] for it in data.get("items", [])]
        token = data.get("nextPageToken")
        if not token:
            break
    return out


def channels(ids: list[str]) -> dict[str, dict]:
    res = {}
    for i in range(0, len(ids), 50):
        data = get("channels", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))
        for c in data.get("items", []):
            st = c.get("statistics", {})
            res[c["id"]] = {
                "name": c["snippet"]["title"],
                "created": c["snippet"]["publishedAt"][:10],
                "subs": int(st.get("subscriberCount", 0) or 0),
                "videos": int(st.get("videoCount", 0) or 0),
                "uploads": c["contentDetails"]["relatedPlaylists"]["uploads"],
            }
    return res


def recent(uploads: str, n: int = 20) -> list[dict]:
    data = get("playlistItems", part="contentDetails", playlistId=uploads, maxResults=n)
    ids = [it["contentDetails"]["videoId"] for it in data.get("items", [])]
    return details(ids) if ids else []


EMO = r"すぎ|過ぎ|ヤバ|やば|泣|衝撃|驚|ｗ|w$|[\U0001F300-\U0001FAFF]"


def profile(ch: dict, vids: list[dict]) -> dict | None:
    if len(vids) < 5:
        return None
    vids = sorted(vids, key=lambda v: v["id"])
    pub_days = sorted(v.get("age", 0) for v in vids)
    titles = [v["title"] for v in vids]
    words = collections.Counter(w for t in titles for w in set(re.findall(r"[一-龥ァ-ヶー]{2,}", re.sub(r"#\S+", "", t))))
    top_share = (words.most_common(1)[0][1] / len(titles)) if words else 0  # 同じ言葉がどれだけの動画に出るか＝テーマの絞り込み
    return {
        **ch,
        "n": len(vids),
        "median_views": statistics.median(v["views"] for v in vids),
        "sec": statistics.median(v["sec"] for v in vids),
        "per_week": len(vids) / max(1, (max(pub_days) - min(pub_days)) / 7) if pub_days else 0,
        "title_len": statistics.median(len(t) for t in titles),
        "emo": sum(bool(re.search(EMO, t)) for t in titles) / len(titles),
        "question": sum(bool(re.search(r"[？?]", t)) for t in titles) / len(titles),
        "hashtags": statistics.median(len(re.findall(r"#\S+", t)) for t in titles),
        "theme": top_share,
        "like_rate": statistics.median(v["likes"] / max(1, v["views"]) for v in vids),
        "comment_rate": statistics.median(v["comments"] / max(1, v["views"]) for v in vids),
        "hours": collections.Counter(v["hour"] for v in vids),
        "sample": titles[:3],
        "top_word": words.most_common(1)[0][0] if words else "",
    }


def main() -> None:
    if not KEY:
        sys.exit("YT_API_KEY がありません")
    pop, new = [], []
    qs = SPACE_QUERIES if len(sys.argv) > 1 and sys.argv[1] == "space" else QUERIES
    for q in qs:
        pop += channel_ids(q, "viewCount", 1)
        new += channel_ids(q, "date", 2)
    ids = list(dict.fromkeys(pop + new))
    chs = channels(ids)
    profs = []
    for cid, ch in chs.items():
        if ch["videos"] < 8:
            continue
        p = profile(ch, recent(ch["uploads"]))
        if p:
            profs.append(p)
    profs.sort(key=lambda p: -p["median_views"])
    growing = [p for p in profs if p["median_views"] >= 30_000]
    stuck = [p for p in profs if p["median_views"] < 2_000]

    def med(group, key, fmt="{:,.0f}"):
        xs = [g[key] for g in group]
        return fmt.format(statistics.median(xs)) if xs else "-"

    L = ["# 伸びている雑学チャンネルと、伸びていないチャンネルの比較",
         f"作成：{dt.datetime.now(JST):%Y-%m-%d %H:%M}／分析したチャンネル {len(profs)}（各チャンネルの最近のショート最大20本）",
         "", f"- 伸びている：最近の動画の再生数（中央値）3万回以上 … {len(growing)} チャンネル",
         f"- 伸びていない：同 2,000回未満 … {len(stuck)} チャンネル", "",
         "| | 伸びている | 伸びていない |", "|---|---|---|",
         f"| 最近の再生数（中央値） | {med(growing, 'median_views')} | {med(stuck, 'median_views')} |",
         f"| 登録者数（中央値） | {med(growing, 'subs')} | {med(stuck, 'subs')} |",
         f"| 投稿本数の合計（中央値） | {med(growing, 'videos')} | {med(stuck, 'videos')} |",
         f"| 1週間あたりの投稿数 | {med(growing, 'per_week', '{:.1f}')} | {med(stuck, 'per_week', '{:.1f}')} |",
         f"| 動画の長さ（秒） | {med(growing, 'sec')} | {med(stuck, 'sec')} |",
         f"| タイトルの文字数 | {med(growing, 'title_len')} | {med(stuck, 'title_len')} |",
         f"| タイトルに気持ちの言葉・絵文字がある割合 | {med(growing, 'emo', '{:.0%}')} | {med(stuck, 'emo', '{:.0%}')} |",
         f"| タイトルが「？」の問いかけの割合 | {med(growing, 'question', '{:.0%}')} | {med(stuck, 'question', '{:.0%}')} |",
         f"| タイトルのハッシュタグ数 | {med(growing, 'hashtags', '{:.0f}')} | {med(stuck, 'hashtags', '{:.0f}')} |",
         f"| テーマの絞り込み（同じ言葉が出る動画の割合） | {med(growing, 'theme', '{:.0%}')} | {med(stuck, 'theme', '{:.0%}')} |",
         f"| 高評価率 | {med(growing, 'like_rate', '{:.2%}')} | {med(stuck, 'like_rate', '{:.2%}')} |",
         f"| コメント率 | {med(growing, 'comment_rate', '{:.3%}')} | {med(stuck, 'comment_rate', '{:.3%}')} |", ""]
    for label, group in (("伸びている", growing), ("伸びていない", stuck)):
        hrs = sum((g["hours"] for g in group), collections.Counter())
        L += [f"## {label}チャンネルの投稿時刻（多い順）", "、".join(f"{h}時({n})" for h, n in hrs.most_common(6)), ""]
    for label, group in (("伸びている", growing[:25]), ("伸びていない", stuck[:25])):
        L += [f"## {label}チャンネルの例", "| チャンネル | 再生数中央値 | 登録者 | 週の投稿 | 秒 | 主なテーマの言葉 | 最近のタイトル |",
              "|---|---|---|---|---|---|---|"]
        for g in group:
            t = " / ".join(x.replace("|", "｜")[:30] for x in g["sample"])
            L.append(f"| {g['name'].replace('|', '｜')} | {g['median_views']:,.0f} | {g['subs']:,} | {g['per_week']:.1f} | "
                     f"{g['sec']:.0f} | {g['top_word']} | {t} |")
        L.append("")
    print("\n".join(L))


if __name__ == "__main__":
    main()
