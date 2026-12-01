"""本物のピアノの録音（Salamander Grand Piano）を鳴らす。

Salamander Grand Piano V3（Yamaha C5 を録音、16段階の強さ）
作者: Alexander Holm / ライセンス: CC BY 3.0（クレジットを書けば商用利用OK）
https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html

録音は短3度（半音3つ）おきにあるので、いちばん近い音を少しだけ高さを変えて使う。
データは大きい（約400MB）ので Git には入れない。`python scripts/get_piano_samples.py` で取ってくる。
"""
from __future__ import annotations

import os
import re
import wave
from pathlib import Path

import numpy as np

SR = 44100
CREDIT = "Piano: Salamander Grand Piano V3 by Alexander Holm (CC BY 3.0)"
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
SEARCH = [
    os.environ.get("PIANO_DIR", ""),
    str(Path(__file__).resolve().parent.parent / "assets" / "piano"),
    "/home/user/data/piano",
]

_index: dict | None = None
_wavs: dict = {}
_cache: dict = {}


def _find():
    global _index
    if _index is not None:
        return _index
    _index = {}
    for root in SEARCH:
        if not root or not Path(root).exists():
            continue
        for f in Path(root).rglob("*v*.wav"):
            mt = re.match(r"^([A-G]#?)(-?\d)v(\d+)\.wav$", f.name)
            if mt:
                midi = 12 * (int(mt.group(2)) + 1) + NOTE[mt.group(1)]
                _index.setdefault(midi, {})[int(mt.group(3))] = f
        if _index:
            break
    return _index


def available() -> bool:
    return bool(_find())


def _load(path: Path) -> np.ndarray:
    if path not in _wavs:
        with wave.open(str(path)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            x = x.reshape(-1, w.getnchannels())
        if x.shape[1] == 1:
            x = np.repeat(x, 2, axis=1)
        _wavs[path] = x
    return _wavs[path]


def piano_real(m: float, dur: float, vel: float = 0.7) -> np.ndarray:
    """音 m（MIDI）を dur 秒おさえて離したときの音（ステレオ）。vel は 0〜1 の強さ"""
    key = (int(round(m)), round(dur, 2), round(vel, 2))
    if key in _cache:
        return _cache[key]
    idx = _find()
    base = min(idx, key=lambda k: abs(k - m))
    layers = idx[base]
    want = 1 + vel * 15
    layer = min(layers, key=lambda v: abs(v - want))
    src = _load(layers[layer])
    rel = 0.25
    n = int((dur + rel) * SR)
    ratio = 2 ** ((m - base) / 12)
    pos = np.arange(n) * ratio
    pos = pos[pos < len(src) - 1]
    out = np.zeros((n, 2), np.float32)
    for ch in range(2):
        out[: len(pos), ch] = np.interp(pos, np.arange(len(src)), src[:, ch])
    # 鍵盤を離すとダンパーが下りて、0.2 秒ほどで消える
    off = int(dur * SR)
    if off < n:
        out[off:] *= np.exp(-np.arange(n - off) / SR * 18)[:, None]
    out[: int(0.002 * SR)] *= np.linspace(0, 1, int(0.002 * SR))[:, None]
    out *= 1.2  # 合成ピアノと同じくらいの大きさに
    if len(_cache) < 3000:
        _cache[key] = out
    return out
