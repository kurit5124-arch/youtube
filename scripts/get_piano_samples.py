#!/usr/bin/env python3
"""本物のピアノの録音（Salamander Grand Piano V3、CC BY 3.0）をダウンロードして assets/piano/ に置く。

  python scripts/get_piano_samples.py

約400MB。Git には入れない（.gitignore 済み）。無くても動くが、そのときはプログラムで作ったピアノの音になる。
"""
from __future__ import annotations

import subprocess
import sys
import urllib.request
from pathlib import Path

URL = ("https://freepats.zenvoid.org/Piano/SalamanderGrandPiano/"
       "SalamanderGrandPianoV3+20161209_44khz16bit.tar.xz")
DEST = Path(__file__).resolve().parent.parent / "assets" / "piano"


def main() -> int:
    if any(DEST.rglob("C4v8.wav")):
        print(f"すでにあります: {DEST}")
        return 0
    DEST.mkdir(parents=True, exist_ok=True)
    arc = DEST / "salamander.tar.xz"
    print("ダウンロード中…（約400MB）")
    urllib.request.urlretrieve(URL, arc)
    subprocess.run(["tar", "-xJf", str(arc), "-C", str(DEST)], check=True)
    arc.unlink()
    print(f"完了: {DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
