"""Mixkit（無料・商用OK・クレジット任意の動画素材）から動画を探してダウンロードする。

  python3 tools/mixkit.py search hippo            # 動画の番号とタイトルを一覧
  python3 tools/mixkit.py get 11006 11015 -o DIR  # 720p をダウンロード

Wikimedia Commons が混んでいて取れないときの予備。API キーは不要。
ライセンス: https://mixkit.co/license/#videoFree
"""
from __future__ import annotations

import argparse
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0"}


def _get(url: str, tries: int = 5) -> bytes:
    for i in range(tries):  # 混んでいる（429）ときはゆっくり待ってからやり直す
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == tries - 1:
                raise
            time.sleep(60 * (i + 1))
    raise RuntimeError("unreachable")


def search(q: str) -> list[tuple[str, str]]:
    html = _get(f"https://mixkit.co/free-stock-video/discover/{q.strip().replace(' ', '-')}/").decode("utf-8", "replace")
    out = {}
    for slug, vid in re.findall(r'href="/free-stock-video/([a-z0-9-]+)-(\d+)/"', html):
        out.setdefault(vid, slug.replace("-", " "))
    return list(out.items())


def get(vid: str, outdir: Path, res: str = "720") -> Path:
    outdir.mkdir(parents=True, exist_ok=True)
    p = outdir / f"{vid}.mp4"
    p.write_bytes(_get(f"https://assets.mixkit.co/videos/{vid}/{vid}-{res}.mp4"))
    return p


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search"); s.add_argument("query")
    g = sub.add_parser("get"); g.add_argument("ids", nargs="+"); g.add_argument("-o", "--out", default="mixkit")
    g.add_argument("--res", default="720")
    a = ap.parse_args()
    if a.cmd == "search":
        for vid, title in search(a.query):
            print(vid, title)
    else:
        for vid in a.ids:
            print(get(vid, Path(a.out), a.res))
            time.sleep(3)
