"""Wikimedia Commons の自由に使える写真を取ってくる（キャッシュつき・ゆっくり）。

写真の一覧は assets/photos.yaml（名前: {file: Commons のファイル名, author, license}）。
API は使わず、ファイル名から画像のURLを計算して upload.wikimedia.org から直接取る。
決まった幅（1280px など）しか返してくれないので注意。連続で取ると 429 になるので間を空ける。
"""
from __future__ import annotations

import hashlib
import time
import urllib.parse
from pathlib import Path

import requests
import yaml

CATALOG = Path("assets/photos.yaml")
UA = "JapanShortsBot/0.1 (https://github.com/kurit5124-arch/youtube)"
WIDTH = 1280
_last = [0.0]


def catalog() -> dict:
    return yaml.safe_load(CATALOG.read_text(encoding="utf-8")) or {}


def url(file: str, width: int = WIDTH) -> str:
    """画像のURL。width=0 なら元の大きさ（元が1280pxより小さい写真は orig: true にする）。"""
    n = file.replace(" ", "_")
    h = hashlib.md5(n.encode()).hexdigest()
    q = urllib.parse.quote(n)
    if not width:
        return f"https://upload.wikimedia.org/wikipedia/commons/{h[0]}/{h[:2]}/{q}"
    return f"https://upload.wikimedia.org/wikipedia/commons/thumb/{h[0]}/{h[:2]}/{q}/{width}px-{q}"


def fetch(name: str, cache: Path) -> Path:
    """写真 name（assets/photos.yaml の名前）をキャッシュに取ってきてパスを返す。"""
    info = catalog()[name]
    out = cache / f"{name}.jpg"
    if out.exists() and out.read_bytes()[:2] == b"\xff\xd8":  # 失敗したときのエラーページは使わない
        return out
    cache.mkdir(parents=True, exist_ok=True)
    wait = 5.0
    for _ in range(6):
        gap = time.time() - _last[0]
        if gap < 3.0:
            time.sleep(3.0 - gap)
        u = url(info["file"], 0) if info.get("orig") else url(info["file"])
        r = requests.get(u, headers={"User-Agent": UA}, timeout=60)
        _last[0] = time.time()
        if r.status_code == 200 and r.content[:2] == b"\xff\xd8":
            out.write_bytes(r.content)
            return out
        if r.status_code != 429:
            break
        time.sleep(wait)
        wait *= 2
    raise RuntimeError(f"写真 {name} を取ってこられませんでした（HTTP {r.status_code}）")


def credits(names: list[str]) -> list[str]:
    """説明欄に入れる出典（CC BY / BY-SA は作者名とライセンスの表示が必須）。"""
    cat = catalog()
    lines = []
    for n in dict.fromkeys(names):
        i = cat[n]
        lines.append(f"- \"{i['file']}\" by {i['author']} ({i['license']}), Wikimedia Commons")
    return lines
