#!/usr/bin/env python3
"""法律解説・法律雑学用の BGM をプログラムで作曲して assets/bgm_law/ に保存する。

  python scripts/make_law_bgm.py

解説動画でよく聞く「ちょっと考えさせる、軽くて知的な」雰囲気を目指す。
- ピチカート（弦をはじく音）の刻み
- マリンバ／グロッケンの短いフレーズ
- 時計のようなウッドブロックの「カチ、コチ」
声のじゃまをしないよう、低音と中音をうすく、メロディはまばらにしている。
使うときは台本に bgm: assets/bgm_law/01_law_pizzicato.mp3 のように書く。
"""
from __future__ import annotations

import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_bgm import SR, env, freq  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "assets" / "bgm_law"


# ---------------------------------------------------------------- 楽器
def pizz(m, dur=0.45, vol=0.22):
    """ピチカート：倍音ごとに減衰の速さを変えた、はじく音。"""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq(m)
    s = np.zeros(n)
    for k in range(1, 8):
        s += np.sin(2 * np.pi * f * k * t + k) / k ** 1.2 * np.exp(-t * (9 + k * 5))
    att = np.minimum(1, t / 0.004)
    return s * att * vol


def marimba(m, dur=0.6, vol=0.2):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq(m)
    s = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 30)
    return s * np.exp(-t * 7) * np.minimum(1, t / 0.003) * vol


def glock(m, dur=1.2, vol=0.07):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq(m)
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 8)
    return s * np.exp(-t * 3.5) * np.minimum(1, t / 0.002) * vol


def piano(m, dur=1.2, vol=0.13):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq(m)
    s = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t * 3) \
        + 0.1 * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t * 6)
    return s * np.exp(-t * 4.5) * np.minimum(1, t / 0.004) * vol


def tick(high=True, vol=0.05):
    """時計の「カチ」（ウッドブロック）。"""
    n = int(0.06 * SR)
    t = np.arange(n) / SR
    f = 1900 if high else 1350
    return np.sin(2 * np.pi * f * t) * np.exp(-t * 90) * vol


def soft_pad(notes, dur, vol=0.035):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * freq(m) * t) for m in notes)
    return s / len(notes) * env(n, 0.4, 0.6) * vol


def add(buf, sig, pos):
    i = int(pos * SR)
    j = min(len(buf), i + len(sig))
    if 0 <= i < len(buf):
        buf[i:j] += sig[: j - i]


# ---------------------------------------------------------------- 曲
def law_pizzicato(seconds=75, bpm=108, seed=11):
    """明るめ：「へぇ〜」と聞ける、軽快なピチカート（法律雑学向け）。"""
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = beat * 4
    buf = np.zeros(int(seconds * SR))
    # C - Am - Dm - G7 / C - A7 - Dm - G（A7 でちょっとだけ「おや？」となる）
    prog = [(48, [60, 64, 67]), (45, [57, 60, 64]), (50, [62, 65, 69]), (43, [55, 59, 62, 65]),
            (48, [60, 64, 67]), (45, [57, 61, 64, 67]), (50, [62, 65, 69]), (43, [55, 59, 62, 67])]
    motifs = [[0, 2, 1, None, 2, None, 0, None], [2, None, 1, 0, None, 1, 2, None],
              [0, None, 0, 2, 1, None, None, None], [2, 1, 0, 1, None, 2, None, None]]
    pos, k = 0.0, 0
    while pos < seconds:
        root, notes = prog[k % len(prog)]
        add(buf, soft_pad(notes, bar + 0.3), pos)
        for b in range(4):  # ベースのピチカート（1・3 拍は根音、2・4 拍は 5 度）
            add(buf, pizz(root if b % 2 == 0 else root + 7, 0.5, 0.26), pos + b * beat)
        for e in range(8):  # 8 分の刻み（裏拍は弱く）
            add(buf, pizz(notes[(e * 2 + k) % len(notes)] + 12, 0.3, 0.09 if e % 2 else 0.12), pos + e * beat / 2)
        if k % 8 >= 2:  # 最初の 2 小節は伴奏だけ。そのあとマリンバのフレーズ
            mo = motifs[(k // 2) % len(motifs)]
            for e, d in enumerate(mo):
                if d is not None:
                    add(buf, marimba(notes[d % len(notes)] + 12, 0.5, 0.15), pos + e * beat / 2)
        if k % 4 == 3:  # 4 小節ごとにキラッ
            add(buf, glock(notes[-1] + 24), pos + beat * 3.5)
        for b in range(4):
            add(buf, tick(b % 2 == 0), pos + b * beat + beat / 2)
        pos += bar
        k += 1
    buf += rng.standard_normal(len(buf)) * 0.0004  # ほんの少しの空気感
    buf *= env(len(buf), 0.8, 2.5)
    return _loud(buf)


def law_thinking(seconds=75, bpm=92, seed=5):
    """少しミステリアス：「実はね…」と考えさせる、ピアノとピチカート（判例・解説向け）。"""
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = beat * 4
    buf = np.zeros(int(seconds * SR))
    # Dm - B♭ - Gm - A（短調。最後の A で次へ引っぱる）
    prog = [(38, [62, 65, 69]), (34, [58, 62, 65]), (43, [55, 58, 62]), (45, [57, 61, 64])]
    pos, k = 0.0, 0
    while pos < seconds:
        root, notes = prog[k % len(prog)]
        add(buf, soft_pad(notes, bar + 0.3, 0.03), pos)
        for b in (0, 1.5, 2, 3):  # 「ボン、ボボン」とはねるベース
            add(buf, pizz(root + (7 if b == 2 else 0), 0.5, 0.25), pos + b * beat)
        for e in range(8):
            if e % 2 == 0 or rng.random() < 0.35:
                add(buf, pizz(notes[(e + k) % len(notes)] + 12, 0.28, 0.085), pos + e * beat / 2)
        if k % 8 >= 2:  # ピアノのとぎれとぎれのフレーズ
            for e in range(8):
                if rng.random() < 0.38:
                    add(buf, piano(int(rng.choice(notes)) + 12, 1.0, 0.11), pos + e * beat / 2)
        if k % 4 == 3:
            add(buf, glock(notes[0] + 24, 1.4, 0.06), pos + beat * 3)
        for b in range(4):
            add(buf, tick(b % 2 == 0, 0.045), pos + b * beat)
        pos += bar
        k += 1
    buf *= env(len(buf), 0.8, 2.5)
    return _loud(buf)


def _loud(buf, target_db=-12.0):
    """いつもの BGM と同じくらいの音量にそろえる（ピークはやわらかく丸める）。"""
    rms = np.sqrt(np.mean(buf ** 2)) + 1e-9
    buf = buf * (10 ** (target_db / 20) / rms)
    return np.tanh(buf * 1.1) / 1.1


def save(name, sig):
    OUT.mkdir(parents=True, exist_ok=True)
    wav = OUT / f"{name}.wav"
    data = (np.clip(sig, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    mp3 = OUT / f"{name}.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-ac", "2", "-b:a", "160k", str(mp3)], check=True)
    wav.unlink()
    print(f"[bgm] {mp3}")


if __name__ == "__main__":
    save("01_law_pizzicato", law_pizzicato())
    save("02_law_thinking", law_thinking())
