#!/usr/bin/env python3
"""著作権フリーのオリジナル BGM をプログラムで作曲して assets/bgm/ に保存する。

  python scripts/make_bgm.py        # assets/bgm/ に3曲
  python scripts/make_bgm.py quiz   # assets/bgm_quiz/ にクイズ番組風の3曲（メロディつき）

明るめのポップ / ゆったり lo-fi / 軽快 の3曲を作ります（各60秒）。
"""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parent.parent / "assets" / "bgm"

NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def freq(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def chord(root: str, kind: str, octave: int = 4) -> list[int]:
    base = 12 * (octave + 1) + NOTE[root]
    steps = {"maj": [0, 4, 7], "min": [0, 3, 7], "maj7": [0, 4, 7, 11], "min7": [0, 3, 7, 10]}[kind]
    return [base + s for s in steps]


def env(n: int, a: float, r: float) -> np.ndarray:
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    if na:
        e[:na] = np.linspace(0, 1, na)
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr)
    return e


def pad(notes, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for m in notes:
        f = freq(m)
        for det in (-0.12, 0.12):  # 少しずらして厚みを出す
            ff = f * 2 ** (det / 12)
            s += 0.6 * np.sin(2 * np.pi * ff * t) + 0.2 * np.sin(2 * np.pi * 2 * ff * t)
    return s / len(notes) * env(n, 0.25, 0.4) * 0.35


def pluck(m, dur, bright=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq(m)
    s = np.sin(2 * np.pi * f * t) + 0.35 * bright * np.sin(2 * np.pi * 2 * f * t) + 0.1 * bright * np.sin(2 * np.pi * 3 * f * t)
    return s * np.exp(-t * 6) * env(n, 0.003, 0.02) * 0.3


def bass(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq(m)
    return (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)) * env(n, 0.01, 0.08) * 0.45


def kick():
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    f = 120 * np.exp(-t * 25) + 45
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14) * 0.8


def hat(rng):
    n = int(0.05 * SR)
    t = np.arange(n) / SR
    s = rng.standard_normal(n)
    s = np.diff(s, prepend=0)  # 高い音だけ残す
    return s * np.exp(-t * 80) * 0.08


def snare(rng):
    n = int(0.18 * SR)
    t = np.arange(n) / SR
    return (rng.standard_normal(n) * 0.5 + np.sin(2 * np.pi * 190 * t)) * np.exp(-t * 22) * 0.25


def add(buf, sig, pos):
    i = int(pos * SR)
    j = min(len(buf), i + len(sig))
    if i < len(buf):
        buf[i:j] += sig[: j - i]


def song(name, bpm, prog, arp_pattern, drums, seconds=60, seed=0, swing=0.0, bright=1.0):
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = beat * 4
    buf = np.zeros(int(seconds * SR) + SR)
    nbars = int(seconds / bar)
    for b in range(nbars):
        root, kind = prog[b % len(prog)]
        notes = chord(root, kind)
        t0 = b * bar
        add(buf, pad(notes, bar), t0)
        add(buf, bass(notes[0] - 24, beat * 1.8), t0)
        add(buf, bass(notes[0] - 24, beat * 1.8), t0 + beat * 2)
        for k, idx in enumerate(arp_pattern):
            if idx is None:
                continue
            pos = t0 + k * beat / 2 + (swing * beat / 2 if k % 2 else 0)
            add(buf, pluck(notes[idx % len(notes)] + 12 * (idx // len(notes)) + 12, beat * 0.9, bright), pos)
        if drums and b >= 1:  # 1小節目はドラムなしで始める
            for q in range(4):
                if q in (0, 2):
                    add(buf, kick(), t0 + q * beat)
                if q in (1, 3) and drums == "full":
                    add(buf, snare(rng), t0 + q * beat)
            for e in range(8):
                add(buf, hat(rng), t0 + e * beat / 2 + (swing * beat / 2 if e % 2 else 0))
    buf = buf[: int(seconds * SR)]
    buf *= env(len(buf), 1.0, 2.5)
    # 簡単なリバーブ（ディレイを重ねる）
    out = buf.copy()
    for d, g in ((0.031, 0.25), (0.047, 0.2), (0.089, 0.15), (0.13, 0.1)):
        k = int(d * SR)
        out[k:] += buf[:-k] * g
    out /= np.max(np.abs(out)) + 1e-9
    out *= 0.85
    stereo = np.stack([out, np.roll(out, int(0.012 * SR))], axis=1)  # 少し左右に広げる

    OUT.mkdir(parents=True, exist_ok=True)
    wav = OUT / f"{name}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((stereo * 32767).astype(np.int16).tobytes())
    mp3 = OUT / f"{name}.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "160k", str(mp3)], check=True)
    wav.unlink()
    print(f"作成: {mp3}")



# ---------------------------------------------------------------- クイズ番組風（メロディつき）
def lead(m, dur, kind="square"):
    """メロディ用の音。square=ピコピコ、marimba=木琴っぽい音"""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq(m)
    if kind == "marimba":
        s = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * 4 * f * t) * np.exp(-t * 30)
        return s * np.exp(-t * 7) * env(n, 0.002, 0.02) * 0.45
    s = sum(np.sin(2 * np.pi * f * k * t) / k for k in (1, 3, 5, 7))  # 矩形波っぽい
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.5 * t)
    s = s * vib
    return s * env(n, 0.005, min(0.05, dur / 3)) * np.exp(-t * 2.5) * 0.22


def clap(rng):
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    s = rng.standard_normal(n)
    s = s - np.convolve(s, np.ones(8) / 8, mode="same")  # 低い音を減らす
    burst = np.exp(-t * 25) + 0.6 * np.exp(-((t - 0.012) * 400) ** 2) + 0.5 * np.exp(-((t - 0.024) * 400) ** 2)
    return s * burst * 0.32


SCALE = {"maj": [0, 2, 4, 5, 7, 9, 11], "pent": [0, 2, 4, 7, 9]}


def quiz_song(name, bpm, key, prog, melody, seconds=100, seed=0, lead_kind="square", out_dir=None):
    """melody: 小節ごとの8分音符×8 のリスト（音階の何番目か。None は休み）"""
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = beat * 4
    buf = np.zeros(int(seconds * SR) + SR)
    root = 12 * 5 + NOTE[key]  # メロディの基準（C5 あたり）
    scale = SCALE["maj"]
    nbars = int(seconds / bar)
    for b in range(nbars):
        croot, kind = prog[b % len(prog)]
        notes = chord(croot, kind)
        t0 = b * bar
        add(buf, pad(notes, bar) * 0.7, t0)
        # 弾むベース（8分の裏で跳ねる）
        for e in range(8):
            m = notes[0] - 24 + (12 if e % 2 else 0)
            add(buf, bass(m, beat * 0.45) * 0.9, t0 + e * beat / 2)
        # コードの刻み
        for e in (1, 3, 5, 7):
            for m in notes:
                add(buf, pluck(m + 12, beat * 0.4, 0.7) * 0.35, t0 + e * beat / 2)
        # メロディ（2小節目から。8小節ごとに1小節休んで飽きないように）
        if b >= 1 and b % 8 != 7:
            for e, deg in enumerate(melody[b % len(melody)]):
                if deg is None:
                    continue
                o, d = divmod(deg, len(scale))
                add(buf, lead(root + 12 * o + scale[d], beat * 0.48, lead_kind), t0 + e * beat / 2)
        # ドラム
        for q in range(4):
            add(buf, kick() * 0.9, t0 + q * beat)
            if q in (1, 3):
                add(buf, clap(rng), t0 + q * beat)
        for e in range(8):
            add(buf, hat(rng) * (1.3 if e % 2 else 0.7), t0 + e * beat / 2)
    _write(name, buf, seconds, out_dir)


def _write(name, buf, seconds, out_dir=None):
    buf = buf[: int(seconds * SR)]
    buf *= env(len(buf), 0.5, 2.5)
    out = buf.copy()
    for d, g in ((0.031, 0.2), (0.047, 0.15), (0.089, 0.1)):
        k = int(d * SR)
        out[k:] += buf[:-k] * g
    out = np.tanh(out / (np.max(np.abs(out)) + 1e-9) * 1.6) / np.tanh(1.6)  # 軽く音圧を上げる
    out *= 0.88
    stereo = np.stack([out, np.roll(out, int(0.010 * SR))], axis=1)
    d = Path(out_dir) if out_dir else OUT
    d.mkdir(parents=True, exist_ok=True)
    wav = d / f"{name}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((stereo * 32767).astype(np.int16).tobytes())
    mp3 = d / f"{name}.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "160k", str(mp3)], check=True)
    wav.unlink()
    print(f"作成: {mp3}")


def bell(m, dur):
    """宇宙っぽいキラキラしたベルの音"""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq(m)
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 6) + 0.2 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 12)
    return s * np.exp(-t * 3.2) * env(n, 0.003, 0.05) * 0.3


def space_song(name, bpm, key, prog, pattern, seconds=110, seed=0, out_dir=None):
    """宇宙の背景に合う、ふわっとした曲：広がるパッド＋キラキラのベル＋軽いリズム"""
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = beat * 4
    buf = np.zeros(int(seconds * SR) + SR)
    root = 12 * 5 + NOTE[key]
    scale = SCALE["pent"]
    for b in range(int(seconds / bar)):
        croot, kind = prog[b % len(prog)]
        notes = chord(croot, kind)
        t0 = b * bar
        add(buf, pad(notes, bar * 1.05) * 1.1, t0)
        add(buf, bass(notes[0] - 24, bar * 0.9) * 0.7, t0)
        for e, deg in enumerate(pattern[b % len(pattern)]):
            if deg is None:
                continue
            o, dd = divmod(deg, len(scale))
            add(buf, bell(root + 12 * o + scale[dd], beat * 1.5), t0 + e * beat / 2)
        if b >= 2:
            for q in (0, 2):
                add(buf, kick() * 0.55, t0 + q * beat)
            for e in range(8):
                add(buf, hat(rng) * (0.9 if e % 2 else 0.4), t0 + e * beat / 2)
    _write(name, buf, seconds, out_dir)


def make_space_tracks(out_dir):
    N = None
    space_song("space_01_hoshizora", 96, "D", [("D", "maj7"), ("B", "min7"), ("G", "maj7"), ("A", "maj")], [
        [0, N, 2, 4, N, 7, 4, N], [5, N, 4, 2, N, 0, N, N], [2, 4, 7, N, 9, 7, 4, N], [4, N, 2, N, 1, N, N, N]],
        seed=21, out_dir=out_dir)
    space_song("space_02_wakusei", 104, "A", [("A", "min7"), ("F", "maj7"), ("C", "maj7"), ("G", "maj")], [
        [5, 7, N, 9, N, 7, 5, N], [4, N, 5, 4, 2, N, N, N], [7, N, 9, 10, N, 9, 7, N], [5, N, 4, N, 2, 4, N, N]],
        seed=22, out_dir=out_dir)


def make_quiz_tracks(out_dir):
    N = None
    # 1. ワクワク系（C 128bpm）
    quiz_song("quiz_01_wakuwaku", 128, "C", [("C", "maj"), ("A", "min"), ("F", "maj"), ("G", "maj")], [
        [4, N, 4, 5, 4, 2, 0, N], [2, N, 2, 4, 2, 0, -3 % 7, N],
        [3, N, 3, 5, 7, 5, 3, N], [4, 4, 2, 4, 6, N, 4, N],
    ], seed=11, lead_kind="square", out_dir=out_dir)
    # 2. ポップでかわいい木琴（F 120bpm）
    quiz_song("quiz_02_marimba", 120, "F", [("F", "maj"), ("D", "min"), ("A#", "maj"), ("C", "maj")], [
        [0, 2, 4, 7, 4, 2, 4, N], [5, 4, 2, 0, 2, N, 0, N],
        [3, 4, 5, 7, 5, 4, 3, N], [4, N, 6, N, 7, 6, 4, N],
    ], seed=12, lead_kind="marimba", out_dir=out_dir)
    # 3. テンポよく（G 136bpm）
    quiz_song("quiz_03_speedy", 136, "G", [("G", "maj"), ("E", "min"), ("C", "maj"), ("D", "maj")], [
        [7, 6, 4, 2, 4, N, 7, N], [6, 4, 2, 1, 2, N, 4, N],
        [5, 4, 2, 0, 2, 4, 5, N], [6, N, 4, N, 1, 2, 4, N],
    ], seed=13, lead_kind="square", out_dir=out_dir)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "space":
        make_space_tracks(OUT.parent / "bgm_space")
        sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == "quiz":
        # クイズ用（python scripts/make_bgm.py quiz）
        make_quiz_tracks(OUT.parent / "bgm_quiz")
        sys.exit(0)
    # 明るいポップ（C → G → Am → F）
    song("01_bright_pop", 110, [("C", "maj"), ("G", "maj"), ("A", "min"), ("F", "maj")],
         [0, 1, 2, 1, 3, 2, 1, 2], drums="full", seed=1)
    # ゆったり lo-fi（Fmaj7 → Em7 → Dm7 → Cmaj7）
    song("02_chill_lofi", 82, [("F", "maj7"), ("E", "min7"), ("D", "min7"), ("C", "maj7")],
         [0, None, 2, 3, None, 1, 2, None], drums="full", seed=2, swing=0.25, bright=0.4)
    # 軽快（D → A → Bm → G）
    song("03_light_step", 124, [("D", "maj"), ("A", "maj"), ("B", "min"), ("G", "maj")],
         [0, 2, 1, 2, 0, 2, 3, 2], drums="kick", seed=3, bright=0.8)
