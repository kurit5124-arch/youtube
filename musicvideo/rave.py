"""今どきの EDM（フューチャーレイブ）を作る。メロディ・コード進行はオリジナル。

ジャンルの特徴として取り入れたもの（2023年ごろからの主流のEDM）:
  - 128 BPM、暗いマイナーのコード、シンコペーションの効いた短いリフ（くり返して耳に残る）
  - 巨大で歪んだリード（何本ものノコギリ波＋うねるフィルター）、フレーズの終わりで音程が急降下
  - 16分で転がるベース（1音ごとにフィルターが開いて閉じる）＋サブベース、キックに合わせたサイドチェイン
  - 裏で刻む暗いコード、太いキックとクラップ、細かいハイハット
  - ビルドはスネアの連打・ノイズの上昇・音程の上昇、ドロップで一気に解放
  - 3つの音域ごとの圧縮（密度の高い音）、まとめのコンプ・クリッパー・リミッターで市販並みの音圧
"""
from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path

import numpy as np

from . import piano_samples
from .dsp import (SR, compress, drive, env_adsr, lp24, master, mono_low, ott, pitch_curve, svf, unison_saw,
                  widen)
from .groove import Groove

# A マイナー基準（あとで key で移調）。i - iv - VI - v
Am, Dm, F, Em = (57, "m"), (50, "m"), (53, "M"), (52, "m")
PROG = [Am, Dm, F, Em]
TRI = {"m": [0, 3, 7], "M": [0, 4, 7]}
A4, B4, C5, D5, E5, F5, G5, A5, G4 = 69, 71, 72, 74, 76, 77, 79, 81, 67

# リフ（16分の位置, 長さ[16分], 音）。4小節。最後の音は急降下
RIFF = [
    [(0, 2, A4), (3, 2, A4), (6, 2, C5), (8, 4, E5), (12, 2, D5), (14, 2, C5)],
    [(0, 2, D5), (3, 2, D5), (6, 2, F5), (8, 3, A5), (11, 2, G5), (14, 2, F5)],
    [(0, 2, F5), (3, 2, E5), (6, 2, C5), (8, 4, A4), (12, 2, C5), (14, 2, E5)],
    [(0, 3, E5), (3, 2, D5), (6, 2, B4), (8, 6, G4)],
]
RIFF_ALT_LAST = [(0, 3, E5), (3, 2, D5), (6, 2, B4), (8, 2, E5), (10, 2, G5), (12, 4, B4)]

SECTIONS = [("intro", 8), ("break", 8), ("build", 8), ("drop", 16), ("break2", 8), ("build2", 8),
            ("drop2", 16), ("outro", 8)]


def _check():
    for b, bar in enumerate(RIFF + [RIFF_ALT_LAST]):
        r, q = PROG[b % 4] if b < 4 else PROG[3]
        pcs = {(r + i) % 12 for i in TRI[q]}
        for pos, ln, m in bar:
            if m % 12 not in (0, 2, 4, 5, 7, 9, 11):
                raise ValueError("キーの外の音")
            if pos in (0, 8) and m % 12 not in pcs:
                raise ValueError(f"コードに合わない音 bar{b} {pos} {m}")


_check()


# ---------------------------------------------------------------- 音色
def kick(rng):
    n = int(0.5 * SR)
    t = np.arange(n) / SR
    f = 46 + 180 * np.exp(-t / 0.035)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.2)
    click = svf(rng.standard_normal(n) * np.exp(-t / 0.004), 3000, 0.7, "hp") * 0.5
    k = drive(body * 1.3 + click, 2.2)
    return k * 0.95


def clap(rng):
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    env = np.zeros(n)
    for k, off in enumerate((0, 0.009, 0.018, 0.026)):
        i = int(off * SR)
        env[i:] += np.exp(-(t[: n - i]) / (0.008 if k < 3 else 0.09))
    noise = svf(rng.standard_normal(n), 1600, 1.2, "bp") * env
    body = np.sin(2 * np.pi * 210 * t) * np.exp(-t / 0.04) * 0.5
    return drive(noise * 1.4 + body, 1.8) * 0.8


def hat(rng, length=0.05):
    n = int(length * SR)
    t = np.arange(n) / SR
    return svf(rng.standard_normal(n), 8000, 0.8, "hp") * np.exp(-t / (length / 4)) * 0.5


def tom(f0):
    n = int(0.3 * SR)
    t = np.arange(n) / SR
    f = f0 * (1 + 0.5 * np.exp(-t / 0.03))
    return drive(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12), 1.5) * 0.7


def rave_lead(notes, sec_len, beat, rng, dive_last=True, bright=1.0, octave=0):
    """リード：1フレーズ分をつなげて合成（音程が前の音からすべる）。notes=[(秒, 長さ秒, midi)]"""
    n = int(sec_len * SR)
    midi = np.full(n, np.nan)
    gate = np.zeros(n)
    for k, (st, ln, m) in enumerate(notes):
        a, b = int(st * SR), min(n, int((st + ln) * SR))
        midi[a:b] = m + octave
        gate[a:b] = 1.0
    idx = np.where(~np.isnan(midi))[0]
    if len(idx) == 0:
        return np.zeros((n, 2))
    midi = np.interp(np.arange(n), idx, midi[idx])
    # 音と音のあいだは 25ms ですべる
    ker = np.ones(int(0.025 * SR)) / int(0.025 * SR)
    midi = np.convolve(np.pad(midi, len(ker) // 2, mode="edge"), ker, mode="valid")[:n]
    if dive_last:  # 最後の音は急降下
        st, ln, m = notes[-1]
        a = int((st + ln * 0.45) * SR)
        b = min(n, int((st + ln) * SR))
        if b > a:
            midi[a:b] -= 12 * np.linspace(0, 1, b - a) ** 2
    freq = 440.0 * 2 ** ((midi - 69) / 12)
    s = unison_saw(freq, voices=9, detune=0.32, spread=0.9, rng=rng)
    s += 0.5 * unison_saw(freq / 2, voices=3, detune=0.1, spread=0.2, rng=rng)
    # 1音ごとにフィルターが開いて閉じる（音の頭が明るい）
    fenv = np.zeros(n)
    for st, ln, m in notes:
        a = int(st * SR)
        L = min(n - a, int((ln + 0.2) * SR))
        tt = np.arange(L) / SR
        fenv[a:a + L] = np.maximum(fenv[a:a + L], np.exp(-tt / 0.12))
    cutoff = (2800 + 9000 * fenv) * bright
    s = lp24(s, cutoff[:, None] * np.ones((1, 2)), 1.1)
    amp = np.convolve(gate, np.ones(220) / 220, mode="same")  # 5ms でなめらかに
    s *= amp[:, None]
    return drive(s, 2.5)


def pluck_riff(notes, sec_len, rng):
    n = int(sec_len * SR)
    out = np.zeros((n, 2))
    for st, ln, m in notes:
        L = int((ln + 0.3) * SR)
        a = int(st * SR)
        if a >= n:
            continue
        f = np.full(L, 440.0 * 2 ** ((m - 69) / 12))
        s = unison_saw(f, voices=5, detune=0.15, spread=0.6, rng=rng)
        tt = np.arange(L) / SR
        s = lp24(s, (400 + 5000 * np.exp(-tt / 0.08))[:, None] * np.ones((1, 2)), 1.3)
        s *= (np.exp(-tt / 0.25))[:, None]
        b = min(n, a + L)
        out[a:b] += s[: b - a]
    return out


def chord_stab(tones, ln, rng, bright=1.0):
    L = int((ln + 0.15) * SR)
    tt = np.arange(L) / SR
    s = np.zeros((L, 2))
    for m in tones:
        s += unison_saw(np.full(L, 440.0 * 2 ** ((m - 69) / 12)), voices=5, detune=0.2, spread=0.8, rng=rng)
    s /= np.sqrt(len(tones))
    s = lp24(s, ((1200 + 7000 * np.exp(-tt / 0.07)) * bright)[:, None] * np.ones((1, 2)), 1.2)
    e = env_adsr(L, 0.002, 0.08, 0.35, 0.06, hold=ln)
    return drive(s * e[:, None], 1.8)


def bass_note(m, ln, rng):
    L = int((ln + 0.03) * SR)
    tt = np.arange(L) / SR
    f = np.full(L, 440.0 * 2 ** ((m - 69) / 12))
    s = unison_saw(f, voices=2, detune=0.08, spread=0.0, rng=rng).mean(axis=1)
    s += 0.6 * np.sign(np.sin(2 * np.pi * np.cumsum(f / 2) / SR))
    s = lp24(s, 180 + 2200 * np.exp(-tt / 0.045), 1.4)
    s *= env_adsr(L, 0.002, 0.05, 0.8, 0.02, hold=ln)
    return drive(s, 2.0)


def riser(rng, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    sweep = 300 * (9000 / 300) ** (t / dur)
    y = svf(x, sweep, 3.0, "bp")
    tone = np.sin(2 * np.pi * np.cumsum(200 * 2 ** (2 * t / dur)) / SR) * 0.15
    return (y + tone) * (t / dur) ** 2 * 0.6


def impact(rng):
    n = int(2.0 * SR)
    t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * np.cumsum(30 + 90 * np.exp(-t / 0.08)) / SR) * np.exp(-t / 0.6)
    noise = svf(rng.standard_normal(n), 4000 * np.exp(-t / 0.5) + 200, 0.8, "lp") * np.exp(-t / 0.7) * 0.4
    return drive(boom + noise, 1.5) * 0.8


def crash(rng):
    n = int(2.5 * SR)
    t = np.arange(n) / SR
    return svf(rng.standard_normal(n), 5000, 0.7, "hp") * np.exp(-t / 0.8) * 0.3


def _plate(rng, sec=2.2):
    n = int(sec * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-t * 6.9 / sec)
    ir = svf(svf(ir, 400, 0.7, "hp"), 7000, 0.7, "lp")
    return ir / np.sqrt(np.sum(ir ** 2))


def _conv(x, ir):
    n = x.shape[0]
    nfft = 1 << (n + len(ir)).bit_length()
    out = np.zeros_like(x)
    for ch in range(2):
        h = ir if ch == 0 else np.roll(ir, int(0.011 * SR))
        out[:, ch] = np.fft.irfft(np.fft.rfft(x[:, ch], nfft) * np.fft.rfft(h, nfft), nfft)[:n]
    return out


# ---------------------------------------------------------------- 曲
def compose_rave(out_path: Path, seed: int = 7, bpm: float | None = None, title: str = "NEON PULSE",
                 key: int = -4, length: str = "long") -> Path:
    bpm = bpm or 128
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = beat * 4
    s16 = beat / 4
    sections = SECTIONS if length == "long" else [("build", 4), ("drop", 8), ("break", 4), ("drop2", 8)]
    total = sum(b for _, b in sections)
    N = int((total * bar + 3.0) * SR)
    names = ("kick", "drums", "bass", "sub", "chords", "pad", "lead", "keys", "fx", "send")
    bus = {k: np.zeros((N, 2)) for k in names}
    side = np.zeros(N)  # キックに合わせたサイドチェイン（1 = そのまま）

    def put(name, sig, t, g=1.0, pan=0.0, send=0.0):
        i = int(max(0, t) * SR)
        if i >= N:
            return
        if sig.ndim == 1:
            sig = np.stack([sig * np.sqrt(1 - pan), sig * np.sqrt(1 + pan)], 1)
        j = min(N, i + len(sig))
        bus[name][i:j] += sig[: j - i] * g
        if send:
            bus["send"][i:j] += sig[: j - i] * g * send

    def duck(t, depth):
        i = int(t * SR)
        L = min(int(beat * SR), N - i)
        if L > 0:
            e = depth * np.exp(-np.arange(L) / SR / 0.11)
            side[i:i + L] = np.maximum(side[i:i + L], e)

    K, CL = kick(rng), clap(rng)
    kit = dict(kick=K, clap=CL, snare=CL * 0.7, hats=[hat(rng) for _ in range(3)], open=hat(rng, 0.25),
               perc=[hat(rng, 0.03) * 0.8, svf(rng.standard_normal(int(0.06 * SR)), 2500, 2, "bp") * 0.3],
               toms=[tom(f) for f in (190, 150, 115, 90)])
    gv = Groove(seed + 5)
    prog = [(r + key, q) for r, q in PROG]
    riff = [[(p, ln, m + key) for p, ln, m in br] for br in RIFF]
    riff_alt = riff[:3] + [[(p, ln, m + key) for p, ln, m in RIFF_ALT_LAST]]

    def play(smp, t0, pos, v, kind):
        if v <= 0:
            return
        at = t0 + pos * beat + (rng.normal(0, 0.002) if kind != "kick" else 0)
        if kind == "kick":
            put("kick", smp, at, v)
            duck(at, 0.85 * min(1, v))
        else:
            hg = 1.8 if kind in ("hat", "open", "perc") else 1.0  # ハイハットを前に（今どきの明るい高音）
            put("drums", smp, at, v * hg * rng.uniform(0.9, 1.05), pan={"hat": 0.25, "open": -0.2, "perc": -0.35}.get(kind, 0),
                send=0.25 if kind in ("clap", "fill") else 0)

    def riff_notes(t_sec0, bars, use_alt):
        out = []
        for b in range(bars):
            src = (riff_alt if (use_alt and (b // 4) % 2 == 1) else riff)[b % 4]
            for p, ln, m in src:
                out.append((t_sec0 + b * bar + p * s16, ln * s16 * 0.95, m))
        return out

    timeline = []
    bar_i = 0
    for name, nb in sections:
        st = bar_i * bar
        timeline.append({"name": name, "start": round(st, 3)})
        drop = name.startswith("drop")
        for b in range(nb):
            t0 = (bar_i + b) * bar
            r, q = prog[b % 4]
            tones = [r + i for i in TRI[q]]
            p_sec = b / nb
            # ---- ドラム
            if name in ("intro", "outro"):
                # イントロは前半キックなし・軽め、後半からキック（ドロップより控えめ）
                lvl = 0.5 if name == "intro" else 0.5 * (1 - p_sec * 0.5)

                def ip(smp, pos, v, kind, t0=t0, b=b):
                    if kind == "kick" and name == "intro" and b < 4:
                        return
                    play(smp, t0, pos, v, kind)
                gv.bar("chorus", b, nb, ip, kit, lvl)
            elif drop:
                gv.bar(name, b, nb, lambda smp, pos, v, kind, t0=t0: play(smp, t0, pos, v, kind), kit, 1.0)
            elif name.startswith("build"):
                # キックが 4分 → 8分 → 16分 と細かく、スネアも細かくなっていく
                per = [4, 4, 4, 4, 8, 8, 16, 16][b * 8 // nb]
                for k in range(per):
                    play(K, t0, k * 4 / per, 0.35 + 0.3 * p_sec, "kick")
                steps = [4, 4, 8, 8, 8, 16, 16, 32][b * 8 // nb]
                for k in range(steps):
                    play(CL, t0, k * 4 / steps, 0.18 + 0.4 * (b + k / steps) / nb, "fill")
            # ---- ベース
            if drop or name in ("intro", "build", "build2") or (name.startswith("break") and b >= nb - 2):
                pat = ([0, 2, 3, 5, 6, 8, 10, 11, 13, 14] if name != "drop2" or b % 2 == 0
                       else [0, 2, 3, 5, 6, 7, 8, 10, 11, 13, 14, 15])
                bl = 1.0 if drop else 0.6
                for k in pat:
                    if k % 4 == 0 and drop:  # キックと重なる拍頭は避ける（転がる感じ）
                        continue
                    put("bass", bass_note(r - 24, s16 * 0.9, rng), t0 + k * s16, 0.45 * bl)
                L = int(bar * SR)
                sub = np.sin(2 * np.pi * 440 * 2 ** ((r - 36 - 69) / 12) * np.arange(L) / SR)
                put("sub", sub * env_adsr(L, 0.01, 0.1, 1.0, 0.03), t0, 0.2 * bl)
            # ---- コード
            if drop or name.startswith("build"):
                voicing = sorted((t - 57) % 12 + 57 for t in tones) + [r + 12 - 12 * ((r + 12) > 72)]
                pat = [(2, 1), (6, 1), (10, 1), (13, 2)] if (b // 2) % 2 == 0 else [(2, 1), (5, 2), (10, 1), (14, 2)]
                for k, ln in pat:
                    put("chords", chord_stab(voicing, ln * s16, rng, 1.0 if drop else 0.6 + 0.4 * p_sec),
                        t0 + k * s16, 0.42 if drop else 0.2, send=0.25)
            if name.startswith("break") or name in ("intro", "outro"):
                L = int(bar * 1.3 * SR)  # 次の小節に少し重ねて、切れ目を作らない
                f = np.ones(L)
                pad = np.zeros((L, 2))
                for m in sorted((t - 57) % 12 + 57 for t in tones):
                    pad += unison_saw(f * 440 * 2 ** ((m - 69) / 12), voices=7, detune=0.18, spread=1.0, rng=rng)
                lfo = 1600 + 700 * np.sin(2 * np.pi * (np.arange(L) / SR) / (bar * 2) + b)
                pad = lp24(pad, lfo[:, None] * np.ones((1, 2)), 0.8) * env_adsr(L, 0.06, 0.5, 0.9, 0.25, hold=bar * 1.02)[:, None]
                put("pad", pad, t0, 0.9 if name.startswith("break") else 0.15, send=0.6)
                if name.startswith("break") and piano_samples.available():  # 本物のピアノでコード
                    for m in [r - 12] + sorted((t - 60) % 12 + 60 for t in tones):
                        put("keys", piano_samples.piano_real(m, bar * 1.1, 0.45), t0 + rng.normal(0, 0.005), 0.75, send=0.5)
            # ---- FX
            if b == 0 and drop:
                put("fx", impact(rng), t0, 0.7)
                put("fx", crash(rng), t0, 0.6, send=0.3)
            if name.startswith("build") and b == nb - 4:
                put("fx", riser(rng, bar * 4), t0, 0.5, send=0.2)
        # ---- リフ（リード / プラック）
        if drop:
            notes = riff_notes(st, nb, use_alt=True)
            # 4小節ごとのフレーズに分けて合成（フレーズの終わりで急降下）
            for ph in range(nb // 4):
                seg = [(t - st - ph * 4 * bar, ln, m) for t, ln, m in notes if ph * 4 * bar <= t - st < (ph + 1) * 4 * bar]
                lead = rave_lead(seg, 4 * bar + 0.4, beat, rng, dive_last=(ph % 2 == 0))
                put("lead", lead, st + ph * 4 * bar, 0.55, send=0.25)
                if name == "drop2":  # 2回目は1オクターブ上を重ねる
                    put("lead", rave_lead(seg, 4 * bar + 0.4, beat, rng, dive_last=(ph % 2 == 0), octave=12, bright=1.2),
                        st + ph * 4 * bar, 0.18, send=0.3)
        elif name.startswith("break"):
            put("lead", pluck_riff([(t - st, ln, m) for t, ln, m in riff_notes(st, nb, False)], nb * bar + 0.5, rng),
                st, 0.3, send=0.8)
        elif name.startswith("build"):
            # リフをだんだん明るく（フィルターが開いていく）＋最後の2小節で音程が上がる
            seg = [(t - st, ln, m) for t, ln, m in riff_notes(st, nb, False)]
            lead = rave_lead(seg, nb * bar + 0.3, beat, rng, dive_last=False)
            n = lead.shape[0]
            cut = 300 * (12000 / 300) ** (np.arange(n) / n)
            lead = svf(lead, cut[:, None] * np.ones((1, 2)), 0.8, "lp")
            put("lead", lead, st, 0.22, send=0.3)
        elif name == "intro":
            seg = [(t - st, ln, m) for t, ln, m in riff_notes(st, nb, False)]
            lead = pluck_riff(seg, nb * bar + 0.5, rng)
            n = lead.shape[0]
            lead = svf(lead, (400 * (3000 / 400) ** (np.arange(n) / n))[:, None] * np.ones((1, 2)), 0.9, "lp")
            put("lead", lead, st, 0.32, send=0.4)
        bar_i += nb

    # ---- ミックス
    print("  ミックス中…")
    sc = 1 - side
    bus["bass"] = mono_low(ott(bus["bass"], 0.5)) * (1 - 0.95 * side)[:, None]
    bus["sub"] = bus["sub"].mean(axis=1, keepdims=True) * np.ones((1, 2)) * (1 - 0.95 * side)[:, None]
    bus["chords"] = widen(ott(bus["chords"], 0.6), 0.3) * (1 - 0.6 * side)[:, None]
    bus["pad"] = bus["pad"] * (1 - 0.45 * side)[:, None]
    bus["lead"] = widen(ott(drive(bus["lead"], 1.3), 0.5), 0.2) * (1 - 0.25 * side)[:, None]
    bus["drums"] = compress(bus["drums"], thr_db=-16, ratio=3, att_ms=3, rel_ms=80)
    verb = _conv(bus["send"], _plate(rng)) * (1 - 0.5 * side)[:, None]
    d = int(beat * 0.75 * SR)
    delay = np.zeros((N, 2))
    src = svf(bus["send"], 600, 0.7, "hp")
    for k in range(1, 4):
        delay[d * k:, k % 2] += src[:-d * k, k % 2] * 0.35 ** k
    mix = sum(bus[k] for k in names if k != "send") + verb * 0.35 + delay * 0.3
    _ = sc
    mix = master(mix, target_lufs=-8.5)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wav = out_path.with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    if out_path.suffix.lower() != ".wav":
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "320k",
                        "-metadata", f"title={title}", str(out_path)], check=True)
        wav.unlink()
    out_path.with_suffix(".sections.json").write_text(json.dumps(
        {"bpm": bpm, "style": "rave", "sections": timeline}, indent=1), encoding="utf-8")
    return out_path
