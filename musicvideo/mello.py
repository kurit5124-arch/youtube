"""マシュメロのような、やさしく前向きなフューチャーベース系 EDM ＋ 女性ボーカル。
つらい気持ちを抱えている人に向けた曲（メロディ・歌詞・コード進行はオリジナル）。

ジャンルの特徴として取り入れたもの:
  - 明るめのメジャーキー、100 BPM（疲れているときにも聴きやすい速さ）
  - 「ワウッ」と入って刻まれるフューチャーベースのコード、明るいプラックのリード、ボーカルチョップ
  - 静かなピアノ → あたたかいサビ → 解放されるドロップ の流れ
有名な進行（Faded の i-VI-III-VII、王道進行、I-V-vi-IV）は使わない:
  Aメロ: Am Em F C（vi-iii-IV-I）  サビ・ドロップ: Dm F C G（ii-IV-I-V）
"""
from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path

import numpy as np

from . import piano_samples
from .dsp import SR, compress, drive, env_adsr, lp24, master, mono_low, ott, svf, unison_saw, widen
from .groove import Groove
from .rave import _conv, _plate, clap, crash, hat, impact, kick, riser, tom
from .vocals import _phrases, render_lyrics
from .walker import _duck_curve, _pingpong, _plate_ir, _third_below, _vocal_eq

Am, Em, F, C, Dm, G = (57, "m"), (52, "m"), (53, "M"), (48, "M"), (50, "m"), (55, "M")
VERSE_PROG = [Am, Em, F, C]
CHORUS_PROG = [Dm, F, C, G]
TRI = {"m": [0, 3, 7], "M": [0, 4, 7]}
N_ = {"G3": 55, "A3": 57, "B3": 59, "C4": 60, "D4": 62, "E4": 64, "F4": 65, "G4": 67, "A4": 69, "B4": 71,
      "C5": 72, "D5": 74}


def _line(words, start, rhythm, pitches):
    """words: [(単語, 音節の数)]、rhythm: [(拍, 長さ)]（音節ごと）、pitches: 音名（音節ごと）"""
    out, k = [], 0
    for w, n in words:
        out.append((w, [(start + rhythm[k + j][0], rhythm[k + j][1], N_[pitches[k + j]]) for j in range(n)]))
        k += n
    assert k == len(rhythm) == len(pitches), words
    return out


RA = [(0.5, .5), (1, .5), (1.5, .5), (2, .5), (2.5, .5), (3, .5), (3.5, .5), (4, 2.5)]
RB = [(0, .5), (0.5, .5), (1, .5), (1.5, 1), (2.5, .5), (3, .5), (3.5, .5), (4, 2.5)]

# Aメロ（歌詞はオリジナル）
V1 = (
    _line([("lights", 1), ("are", 1), ("low", 1), ("and", 1), ("the", 1), ("night", 1), ("is", 1), ("long", 1)],
          0, RA, ["E4", "E4", "D4", "C4", "D4", "E4", "D4", "B3"])
    + _line([("every", 2), ("breath", 1), ("feels", 1), ("like", 1), ("holding", 2), ("on", 1)],
            8, RB, ["C4", "C4", "F4", "A4", "G4", "F4", "D4", "E4"])
    + _line([("if", 1), ("you're", 1), ("tired", 1), ("you", 1), ("can", 1), ("rest", 1), ("a", 1), ("while", 1)],
            16, RA, ["C4", "E4", "G4", "A4", "G4", "E4", "D4", "G4"])
    + _line([("I", 1), ("will", 1), ("stay", 1), ("till", 1), ("you", 1), ("find", 1), ("your", 1), ("smile", 1)],
            24, RB, ["A4", "A4", "F4", "C5", "A4", "F4", "D4", "C4"])
)
V2_WORDS = [  # 2番：同じメロディに別の歌詞
    [("quiet", 2), ("tears", 1), ("that", 1), ("nobody", 3), ("saw", 1)],
    [("heavy", 2), ("hearts", 1), ("can", 1), ("still", 1), ("find", 1), ("the", 1), ("way", 1)],
    [("even", 2), ("the", 1), ("storms", 1), ("will", 1), ("fade", 1), ("away", 2)],
    [("so", 1), ("hold", 1), ("on", 1), ("for", 1), ("just", 1), ("one", 1), ("more", 1), ("day", 1)],
]
CH = (
    _line([("you", 1), ("don't", 1), ("have", 1), ("to", 1), ("be", 1), ("okay", 2)], 0,
          [(0, .5), (0.5, .5), (1, .5), (1.5, .5), (2, 1), (3, 1), (4, 3)],
          ["A4", "G4", "A4", "C5", "A4", "F4", "C5"])
    + _line([("I'm", 1), ("right", 1), ("here", 1), ("I", 1), ("won't", 1), ("go", 1), ("away", 2)], 8,
            [(0, .5), (0.5, .5), (1, 1), (2, .5), (2.5, .5), (3, .5), (3.5, .5), (4, 3)],
            ["G4", "A4", "G4", "E4", "D4", "E4", "F4", "D4"])
    + _line([("when", 1), ("the", 1), ("dark", 1), ("won't", 1), ("let", 1), ("you", 1), ("sleep", 1)], 16,
            [(0, .5), (0.5, .5), (1, .5), (1.5, .5), (2, 1), (3, 1), (4, 3)],
            ["A4", "G4", "A4", "C5", "D5", "A4", "C5"])
    + _line([("hold", 1), ("on", 1), ("the", 1), ("sun", 1), ("will", 1), ("rise", 1), ("again", 2)], 24,
            [(0, 1), (1, .5), (1.5, .5), (2, .5), (2.5, .5), (3, .5), (3.5, .5), (4, 3)],
            ["E4", "G4", "A4", "G4", "E4", "G4", "A4", "G4"])
)
LYRICS_TEXT = {
    "verse": ["Lights are low and the night is long", "Every breath feels like holding on",
              "If you're tired, you can rest a while", "I will stay till you find your smile"],
    "verse2": ["Quiet tears that nobody saw", "Heavy hearts can still find the way",
               "Even the storms will fade away", "So hold on for just one more day"],
    "chorus": ["You don't have to be okay", "I'm right here, I won't go away",
               "When the dark won't let you sleep", "Hold on, the sun will rise again"],
}


def _v2():
    notes = [n for _, ns in V1 for n in ns]
    out, k = [], 0
    for line in V2_WORDS:
        for w, c in line:
            out.append((w, notes[k:k + c]))
            k += c
    assert k == len(notes)
    return out


def _check():
    for lines, prog in ((V1, VERSE_PROG), (CH, CHORUS_PROG)):
        for w, ns in lines:
            for p, ln, m in ns:
                if m % 12 not in (0, 2, 4, 5, 7, 9, 11):
                    raise ValueError(f"キーの外の音: {w}")
                at = p + ln / 2 if ln >= 1 else p
                r, q = prog[int(at // 4) % 4]
                if (p % 1 == 0 or ln >= 1) and m % 12 not in {(r + i) % 12 for i in TRI[q]}:
                    raise ValueError(f"コードに合わない音: {w} {p}")


_check()

SECTIONS = [("intro", 4), ("verse", 8), ("pre", 4), ("chorus", 8), ("drop", 8),
            ("verse2", 8), ("pre2", 4), ("chorus2", 8), ("drop2", 8), ("outro", 4)]


# ---------------------------------------------------------------- 音色
def future_chord(tones, ln, rng, bend=True, bright=1.0, wobble=0.0, beat=0.6):
    """ワウッと音程が上がって入る、左右に広いコード"""
    L = int((ln + 0.12) * SR)
    t = np.arange(L) / SR
    out = np.zeros((L, 2))
    for m in tones:
        f = 440 * 2 ** ((m - 69) / 12) * (2 ** ((-1.0 * np.exp(-t / 0.05)) / 12) if bend else np.ones(L))
        out += unison_saw(f, voices=7, detune=0.22, spread=1.0, rng=rng)
    out /= np.sqrt(len(tones))
    cut = (900 + 6000 * np.exp(-t / 0.25)) * bright + 600
    out = lp24(out, cut[:, None] * np.ones((1, 2)), 1.0)
    e = env_adsr(L, 0.004, 0.25, 0.75, 0.08, hold=ln)
    if wobble:  # 音量の揺れ（8分で）
        e *= 1 - wobble * (0.5 + 0.5 * np.cos(2 * np.pi * t / (beat / 2)))
    return drive(out * e[:, None], 1.6)


def mello_pluck(m, ln):
    """明るいプラック（短く跳ねるリード）"""
    L = int((ln + 0.35) * SR)
    t = np.arange(L) / SR
    f = 440 * 2 ** ((m - 69) / 12)
    sq = np.sign(np.sin(2 * np.pi * f * t)) * 0.5
    saw = 2 * ((f * t) % 1) - 1
    bellv = np.sin(2 * np.pi * f * 2 * t) * np.exp(-t / 0.15) * 0.5
    s = lp24(sq + saw * 0.6, 500 + 7000 * np.exp(-t / 0.06), 1.2) + bellv
    s *= np.exp(-t / 0.3) * np.minimum(t / 0.002, 1)
    return s


def sub_bass(m, ln):
    L = int((ln + 0.03) * SR)
    t = np.arange(L) / SR
    return np.sin(2 * np.pi * 440 * 2 ** ((m - 69) / 12) * t) * env_adsr(L, 0.01, 0.1, 1.0, 0.02, hold=ln)


# ---------------------------------------------------------------- 曲
def compose_mello(out_path: Path, seed: int = 7, bpm: float | None = None, title: str = "STAY",
                  key: int = -2, length: str = "long", voice: str = "en-US-JennyNeural", vocals: bool = True) -> Path:
    bpm = bpm or 100
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = beat * 4
    s16 = beat / 4
    sections = SECTIONS
    total = sum(b for _, b in sections)
    N = int((total * bar + 4.0) * SR)
    names = ("kick", "drums", "bass", "chords", "keys", "lead", "fx", "send")
    bus = {k: np.zeros((N, 2)) for k in names}
    side = np.zeros(N)

    def put(name, sig, t, g=1.0, pan=0.0, send=0.0):
        i = int(max(0, t) * SR)
        if i >= N or len(sig) == 0:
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
            side[i:i + L] = np.maximum(side[i:i + L], depth * np.exp(-np.arange(L) / SR / 0.14))

    K = kick(rng) * 0.9
    CLP = clap(rng)
    kit = dict(kick=K, clap=CLP, snare=CLP * 0.6, hats=[hat(rng) for _ in range(3)], open=hat(rng, 0.25),
               perc=[hat(rng, 0.03) * 0.7, svf(rng.standard_normal(int(0.07 * SR)), 2200, 2, "bp") * 0.3],
               toms=[tom(f) for f in (190, 150, 115, 90)])
    gv = Groove(seed + 11)

    def play(smp, t0, pos, v, kind):
        if v <= 0:
            return
        at = t0 + pos * beat + (rng.normal(0, 0.003) if kind != "kick" else 0)
        if kind == "kick":
            put("kick", smp, at, v)
            duck(at, 0.7 * min(1, v))
        else:
            hg = 1.5 if kind in ("hat", "open", "perc") else 1.0
            put("drums", smp, at, v * hg * rng.uniform(0.9, 1.05),
                pan={"hat": 0.25, "open": -0.2, "perc": -0.3}.get(kind, 0), send=0.3 if kind in ("clap", "fill") else 0)

    vprog = [(r + key, q) for r, q in VERSE_PROG]
    cprog = [(r + key, q) for r, q in CHORUS_PROG]
    tr = lambda notes: [(p, l, m + key) for p, l, m in notes]  # noqa: E731
    timeline, lyric_lines, vocal_parts = [], [], []
    bar_i = 0
    for name, nb in sections:
        st = bar_i * bar
        timeline.append({"name": name, "start": round(st, 3)})
        is_ch = name in ("chorus", "chorus2", "drop", "drop2")
        prog = cprog if is_ch else vprog
        if name in ("verse", "verse2"):
            lines = V1 if name == "verse" else _v2()
            vocal_parts.append((st, lines, "verse"))
            for k, txt in enumerate(LYRICS_TEXT[name]):
                lyric_lines.append((st + (k * 8) * beat, st + (k * 8 + 7) * beat, txt))
        if name in ("chorus", "chorus2"):
            vocal_parts.append((st, CH, name))
            for k, txt in enumerate(LYRICS_TEXT["chorus"]):
                lyric_lines.append((st + (k * 8) * beat, st + (k * 8 + 7) * beat, txt))
        for b in range(nb):
            t0 = (bar_i + b) * bar
            r, q = prog[b % 4]
            tones = [r + i for i in TRI[q]]
            voicing = sorted(set([(t - 57) % 12 + 57 for t in tones] + [r + 12 + 14 - 12 * ((r + 26) > 76)]))
            p_sec = b / nb
            # ---- ピアノ（本物の録音）
            if name in ("intro", "verse", "verse2", "pre", "pre2", "outro") and piano_samples.available():
                sw = 0.5 + 0.2 * np.sin(np.pi * ((b % 4) + 0.5) / 4)
                put("keys", piano_samples.piano_real(r - 12, bar + 0.4, 0.5), t0, 0.9, send=0.4)
                arp = sorted((t - 60) % 12 + 60 for t in tones) + [r + 24 if r + 24 <= 76 else r + 12]
                for k, idx in enumerate([0, 1, 2, 3, 2, 1, 2, 3]):
                    at = t0 + k * beat / 2 + rng.normal(0, 0.006)
                    put("keys", piano_samples.piano_real(arp[idx], bar - k * beat / 2 + 0.3,
                                                         float(np.clip(sw * (1 if k % 2 == 0 else 0.8), 0.3, 0.85))),
                        at, 0.75, send=0.45)
            # ---- ドラム
            if name in ("verse", "verse2") and b >= 4:
                gv.bar("verse", b, nb, lambda smp, pos, v, kind, t0=t0: play(smp, t0, pos, v, kind), kit, 0.35)
            elif name in ("chorus", "chorus2"):
                gv.bar("chorus", b, nb, lambda smp, pos, v, kind, t0=t0: play(smp, t0, pos, v, kind), kit, 0.8)
            elif name in ("drop", "drop2"):
                gv.bar(name, b, nb, lambda smp, pos, v, kind, t0=t0: play(smp, t0, pos, v, kind), kit, 1.0)
            elif name.startswith("pre"):
                steps = [4, 8, 16, 16][b]
                for k in range(steps):
                    play(CLP, t0, k * 4 / steps, 0.15 + 0.4 * (b + k / steps) / nb, "fill")
                for k in range(4):
                    play(K, t0, k, 0.3 + 0.3 * p_sec, "kick")
                if b == nb - 2:
                    put("fx", riser(rng, bar * 2), t0, 0.45, send=0.2)
            # ---- ベース
            if is_ch or name.startswith("pre") or (name.startswith("verse") and b >= 4):
                g = 0.5 if is_ch else 0.3
                put("bass", sub_bass(r - 24, bar * 0.98), t0, g)
            # ---- フューチャーベースのコード
            if name in ("drop", "drop2"):
                chop = [(0, 3), (3, 3), (6, 2), (8, 3), (11, 3), (14, 2)]
                for k, ln in chop:
                    put("chords", future_chord(voicing, ln * s16 * 1.05, rng, bend=k in (0, 8)), t0 + k * s16, 0.42, send=0.25)
            elif name in ("chorus", "chorus2"):
                put("chords", future_chord(voicing, bar * 1.0, rng, bend=True, bright=0.7, wobble=0.35, beat=beat),
                    t0, 0.32, send=0.35)
            elif name.startswith("pre"):
                put("chords", future_chord(voicing, bar * 1.15, rng, bend=False, bright=0.25 + 0.6 * p_sec), t0, 0.3, send=0.35)
            elif name in ("intro", "outro", "verse", "verse2"):
                # やわらかく伸びるコード（歌の合間でも音が痩せないように）
                g = 0.16 if name in ("intro", "outro") else 0.24
                put("chords", future_chord(voicing, bar * 1.25, rng, bend=False, bright=0.2), t0, g, send=0.6)
            # ---- FX
            if b == 0 and name in ("drop", "drop2", "chorus", "chorus2"):
                put("fx", crash(rng), t0, 0.5, send=0.3)
                if name.startswith("drop"):
                    put("fx", impact(rng), t0, 0.5)
        # ---- ドロップのリード（サビのメロディを明るいプラックで）
        if name in ("drop", "drop2"):
            for p, ln, m in tr([n for _, ns in CH for n in ns]):
                L = ln * beat
                # 長い音は刻む（付点8分）
                pos = 0.0
                while pos < L - 0.01:
                    d = min(0.75 * beat, L - pos)
                    put("lead", mello_pluck(m + 12, d), st + p * beat + pos, 0.5, send=0.35)
                    if name == "drop2":
                        put("lead", mello_pluck(m + 24, d), st + p * beat + pos, 0.18, pan=0.3, send=0.4)
                    pos += d
        bar_i += nb

    # ---- ボーカル
    vox = np.zeros((N, 2))
    vsend = np.zeros((N, 2))
    vthrow = np.zeros((N, 2))
    chorus_takes = {}

    def vput(seg, t, g, pan=0.0, send=0.4, throw=0.0):
        i = int(max(0, t) * SR)
        if i >= N or len(seg) == 0:
            return
        s2 = np.stack([seg * np.sqrt(1 - pan), seg * np.sqrt(1 + pan)], 1) * g
        j = min(N, i + len(s2))
        vox[i:j] += s2[: j - i]
        vsend[i:j] += s2[: j - i] * send
        if throw:
            vthrow[i:j] += s2[: j - i] * throw

    if vocals:
        print("  ボーカルを合成中…")
        others = [v for v in ("en-US-AriaNeural", "en-GB-SoniaNeural", "en-US-JennyNeural") if v != voice][:2]
        for st, lines, kind in vocal_parts:
            chorus = kind != "verse"
            g = 0.8 if not chorus else 1.2
            takes = render_lyrics(lines, beat, voice=voice, transpose=key, vib_depth=0.06)
            for (t, seg), ph in zip(takes, _phrases(lines)):
                vput(seg, st + t, g, send=0.35 if not chorus else 0.45)
                k0 = int((ph[-1][1][0][0] * beat - t) * SR)  # 行の最後の語にこだま
                tail = seg[max(0, k0):]
                i = int(max(0, st + t) * SR) + max(0, k0)
                j = min(N, i + len(tail))
                vthrow[i:j] += np.stack([tail, tail], 1)[: j - i] * g * 0.8
            if chorus:
                chorus_takes[kind] = (st, takes)
                for v2, pan, sd in ((others[0], -0.6, 11), (others[1], 0.6, 23)):
                    for t, seg in render_lyrics(lines, beat, voice=v2, transpose=key, vib_depth=0.04, seed=sd):
                        vput(seg, st + t, g * 0.33, pan=pan, send=0.4)
                if kind == "chorus2":
                    harm = [(w, [(p, ln, _third_below(m)) for p, ln, m in ns]) for w, ns in lines]
                    for t, seg in render_lyrics(harm, beat, voice=others[0], transpose=key, vib_depth=0.04, seed=41):
                        vput(seg, st + t, 0.55, pan=0.3, send=0.45)
        # ドロップ：サビの歌声を刻んだボーカルチョップ
        gate_pat = [1, 1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0, 1]
        for x in timeline:
            if x["name"] in ("drop", "drop2"):
                src = chorus_takes.get("chorus" if x["name"] == "drop" else "chorus2")
                if not src:
                    continue
                for t, seg in src[1]:
                    tt = np.arange(len(seg)) / SR + t
                    gate = np.array(gate_pat)[(np.floor(tt / s16).astype(int)) % 16].astype(float)
                    gate = np.convolve(gate, np.ones(220) / 220, mode="same")
                    vput(svf(svf(seg * gate, 300, 0.7, "hp"), 7000, 0.7, "lp"), x["start"] + t, 0.9, pan=-0.15,
                         send=0.5, throw=0.25)
        # アウトロ：最後の一行をやさしく
        out_t = [x["start"] for x in timeline if x["name"] == "outro"][0]
        last = [(w, [(p - 24, ln, m) for p, ln, m in ns]) for w, ns in CH if ns[0][0] >= 24]
        for t, seg in render_lyrics(last, beat, voice=voice, transpose=key, seed=77, vib_depth=0.05):
            vput(svf(seg, 4000, 0.7, "lp"), out_t + t, 0.6, send=0.8, throw=0.5)
        lyric_lines.append((out_t, out_t + 7 * beat, LYRICS_TEXT["chorus"][3]))
        vox = _vocal_eq(vox)
        # 声の大きさをそろえる（ゆっくり）
        lvl = np.sqrt(np.convolve((vox ** 2).mean(axis=1), np.ones(882) / 882, mode="same")) + 1e-7
        thr = np.percentile(lvl[lvl > 1e-4], 70) if np.any(lvl > 1e-4) else 1.0
        gain = np.convolve(np.where(lvl > thr, (lvl / thr) ** -0.3, 1.0), np.ones(13230) / 13230, mode="same")
        vox *= gain[:, None]
        duckv = _duck_curve(np.sqrt(np.convolve((vox ** 2).mean(axis=1), np.ones(882) / 882, mode="same")), 0.6)
        vw = _conv(vsend, _plate_ir(rng, 2.4))
        vd = _pingpong(vthrow + vsend * 0.3, int(beat * SR), fb=0.45)
        vox = vox + (vw * 0.55 + vd * 0.8) * duckv[:, None]

    # ---- ミックス
    print("  ミックス中…")
    bus["bass"] = mono_low(bus["bass"]) * (1 - 0.8 * side)[:, None]
    bus["chords"] = widen(ott(bus["chords"], 0.5), 0.3) * (1 - 0.55 * side)[:, None]
    bus["lead"] = widen(ott(bus["lead"], 0.4), 0.15) * (1 - 0.2 * side)[:, None]
    bus["drums"] = compress(bus["drums"], thr_db=-16, ratio=3, att_ms=3, rel_ms=80)
    bus["keys"] = compress(bus["keys"], thr_db=-20, ratio=3, att_ms=5, rel_ms=150)
    verb = _conv(bus["send"], _plate(rng, 2.4)) * (1 - 0.4 * side)[:, None]
    mix = sum(bus[k] for k in names if k != "send") + verb * 0.35 + vox
    mix = master(mix, target_lufs=-10.0)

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
        {"bpm": bpm, "style": "mello", "sections": timeline,
         "lyrics": [{"start": round(a, 3), "end": round(b, 3), "text": t} for a, b, t in lyric_lines]},
        indent=1, ensure_ascii=False), encoding="utf-8")
    return out_path
