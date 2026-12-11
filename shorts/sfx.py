"""効果音をプログラムで作る（著作権の心配がないオリジナル）。

impact … 大きな文字が出るときの「ドン」
whoosh … 場面が切り替わるときの「シュッ」
pop    … 選択肢やボタンが出るときの「ポン」
gavel  … 判決の場面と投票で鳴る木づち「カン！カン！」（チャンネルの決め音）
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100


def _impact() -> np.ndarray:
    t = np.arange(int(0.55 * SR)) / SR
    f = 110 * np.exp(-t * 7) + 38
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6)
    noise = np.random.default_rng(1).normal(0, 1, len(t)) * np.exp(-t * 40) * 0.35
    return (body + noise) * 0.9


def _whoosh() -> np.ndarray:
    n = int(0.32 * SR)
    t = np.arange(n) / SR
    noise = np.random.default_rng(2).normal(0, 1, n)
    k = 30  # ざっくりした低域通過で「シュッ」に
    smooth = np.convolve(noise, np.ones(k) / k, mode="same")
    env = np.sin(np.pi * t / t[-1]) ** 2
    return smooth * env * 1.6


def _pop() -> np.ndarray:
    t = np.arange(int(0.14 * SR)) / SR
    f = 700 + 900 * t / t[-1]
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 25) * 0.6


def _gavel() -> np.ndarray:
    """裁判官の木づち「カン！カン！」（チャンネルの決め音）。"""
    one_n = int(0.18 * SR)
    t = np.arange(one_n) / SR
    rng = np.random.default_rng(4)
    knock = (np.sin(2 * np.pi * 1250 * t) * 0.6 + np.sin(2 * np.pi * 2100 * t) * 0.3
             + rng.normal(0, 1, one_n) * 0.25) * np.exp(-t * 38)
    out = np.zeros(int(0.5 * SR))
    for start in (0.0, 0.22):
        i = int(start * SR)
        out[i:i + one_n] += knock
    return out * 0.9


MAKERS = {"impact": _impact, "whoosh": _whoosh, "pop": _pop, "gavel": _gavel}


def path(name: str, folder: Path) -> Path:
    """効果音の wav を folder に作って（作ってあればそのまま）パスを返す。"""
    p = folder / f"sfx_{name}.wav"
    if not p.exists():
        folder.mkdir(parents=True, exist_ok=True)
        x = np.clip(MAKERS[name](), -1, 1)
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((x * 32767 * 0.8).astype(np.int16).tobytes())
    return p
