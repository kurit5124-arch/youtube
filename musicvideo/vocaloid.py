"""ボカロ曲のような J-POP（カノン進行）＋ 日本語の女性ボーカル。メロディと歌詞はオリジナル。

ボカロ曲らしさとして取り入れたもの:
  - 速いテンポ（165 BPM）、キラキラしたシンセのリード、16分で駆けるピアノ、歪んだギター風の音、8ビートのドラム
  - 構成：イントロ → Aメロ → Bメロ → サビ → 間奏 → 2番 → Cメロ → 半音上がる大サビ → アウトロ
  - 1つの音に1文字（1拍）をのせる歌わせ方、音から音へのすべりを短くした「くっきりした」歌い方
コード進行：サビ・イントロはカノン進行（C G Am Em F C F G：パッヘルベル「カノン」の進行）。
"""
from __future__ import annotations

import json
import subprocess
import wave
from pathlib import Path

import numpy as np

from . import piano_samples
from .dsp import SR, compress, drive, env_adsr, lp24, master, mono_low, ott, svf, unison_saw, widen
from .rave import _conv, _plate, clap, crash, hat, impact, kick, riser, tom
from .vocals import _phrases, render_lyrics, tts_phrase
from .walker import _duck_curve, _pingpong, _plate_ir, _third_below, _vocal_eq

C_, G_, Am_, Em_, F_ = (48, "M"), (55, "M"), (57, "m"), (52, "m"), (53, "M")
CANON = [C_, G_, Am_, Em_, F_, C_, F_, G_]
B_PROG = [F_, G_, Em_, Am_, F_, G_, G_, G_]
C_PROG = [Am_, F_, G_, C_, Am_, F_, G_, C_]
TRI = {"m": [0, 3, 7], "M": [0, 4, 7]}
NN = {"B3": 59, "C4": 60, "D4": 62, "E4": 64, "F4": 65, "G4": 67, "A4": 69, "B4": 71, "C5": 72, "D5": 74, "E5": 76}
VOICE = "ja-JP-NanamiNeural"
SMALL = set("ゃゅょぁぃぅぇぉゎ")

# (ひらがな, 表示用の歌詞, 拍位置, 音（1文字に1音）)  2小節ごとの1行。8分音符で進み、最後の音はのばす
A_MEL = [(0, "E4 E4 G4 A4 G4 E4 C4 D4 D4 B3 D4 E4 G4 G4"), (8, "A4 G4 A4 C5 A4 G4 E4 D4 E4 D4 B3"),
         (16, "A4 A4 C5 A4 F4 G4 A4 G4 G4 E4 E4 C4"), (24, "C5 A4 A4 G4 F4 G4 A4 B4 D5 C5 B4 D5")]
B_MEL = [(0, "A4 A4 C5 A4 F4 G4 A4 G4 G4"), (8, "G4 G4 E4 G4 B4 A4 G4 E4 E4 A4"),
         (16, "C5 C5 A4 G4 F4 G4 A4 B4"), (24, "D5 D5 B4 C5 D5 E5 D5 D5")]
S_MEL = [(0, "G4 G4 E4 G4 C5 B4 C5 D5 D5 C5 B4 G4"), (8, "A4 A4 C5 D5 E5 D5 C5 B4 B4 A4 G4"),
         (16, "F4 G4 A4 C5 C5 A4 A4 G4 G4 E4 E4 C4"), (24, "A4 C5 C5 D5 C5 A4 A4 G4")]
S_MEL = S_MEL + [(p + 32, m) for p, m in S_MEL]
C_MEL = [(0, "E4 E4 A4 A4 C5 B4 A4 G4 A4 G4 F4 A4"), (8, "D5 C5 B4 A4 G4 A4 B4 C5 C5")]
C_MEL = C_MEL + [(p + 16, m) for p, m in C_MEL]

LYR = {
    "A": [("よぞらにひかるほしをかぞえて", "夜空に光る星を数えて"), ("ねむれないまどのそとで", "眠れない窓の外で"),
          ("ちいさなゆめをだきしめた", "小さな夢を抱きしめた"), ("あしたはきっととどくかな", "明日はきっと届くかな")],
    "A2": [("まちのあかりがしずかにゆれて", "街の明かりが静かに揺れて"), ("とおいきおくをたどった", "遠い記憶をたどった"),
           ("なくしたことばをさがして", "なくした言葉を探して"), ("それでもまえへすすむんだ", "それでも前へ進むんだ")],
    "B": [("かぜがないていても", "風が泣いていても"), ("まえをむいてあるくよ", "前を向いて歩くよ"),
          ("なみだのかずだけ", "涙の数だけ"), ("つよくなれるから", "強くなれるから")],
    "B2": [("ひとりきりじゃないよ", "ひとりきりじゃないよ"), ("そばにいるからずっと", "そばにいるから ずっと"),
           ("こえをからしても", "声を枯らしても"), ("ここでまってるよ", "ここで待ってるよ")],
    "S": [("とどけよぞらのむこうまで", "届け 夜空の向こうまで"), ("ひかりになれぼくのうた", "光になれ 僕の歌"),
          ("なんどもつまずいたみちで", "何度もつまずいた道で"), ("きみとわらいたい", "君と笑いたい"),
          ("とどけあしたのそのさきへ", "届け 明日のその先へ"), ("ちいさなほしをつないで", "小さな星をつないで"),
          ("こわれそうなこのこころも", "壊れそうなこの心も"), ("いつまでもうたう", "いつまでも歌う")],
    "C": [("もしもせかいがおわっても", "もしも世界が終わっても"), ("このうたはきえない", "この歌は消えない"),
          ("だからもうなかないでいい", "だから もう泣かないでいい"), ("よあけがすぐそこに", "夜明けがすぐそこに")],
}


def moras(s):
    out = []
    for ch in s:
        if ch in SMALL and out:
            out[-1] += ch
        else:
            out.append(ch)
    return out


def _check_melodies():
    for mel, prog in ((A_MEL, CANON), (B_MEL, B_PROG), (S_MEL, CANON), (C_MEL, C_PROG)):
        for st, ps in mel:
            ps = ps.split()
            for k, nm in enumerate(ps):
                p = st + 0.5 * k
                ln = 0.5 if k < len(ps) - 1 else (st + 7) - p
                at = p + ln / 2 if ln >= 1 else p
                r, q = prog[int(at // 4) % len(prog)]
                m = NN[nm]
                if (p % 1 == 0 or ln >= 1) and m % 12 not in {(r + i) % 12 for i in TRI[q]}:
                    raise ValueError(f"コードに合わない音 {st} {k} {nm}")
    for key, mel in (("A", A_MEL), ("A2", A_MEL), ("B", B_MEL), ("B2", B_MEL), ("S", S_MEL), ("C", C_MEL)):
        for (kana, _), (_, ps) in zip(LYR[key], mel):
            if len(moras(kana)) != len(ps.split()):
                raise ValueError(f"歌詞の文字数とメロディの音の数が合わない: {kana} {len(moras(kana))} {len(ps.split())}")


_check_melodies()


def build_lines(key, mel, voice=VOICE):
    """歌詞を音声合成の区切り（単語）ごとに分け、1文字ずつ音を割りあてる"""
    lines = []
    for (kana, _), (st, ps) in zip(LYR[key], mel):
        ps = [NN[x] for x in ps.split()]
        _, bounds = tts_phrase([kana], voice, joiner="")
        tokens = [b[0] for b in bounds]
        if "".join(tokens) != kana:
            tokens = [kana]  # 区切りがうまく取れないときは1行を1語として扱う
        k = 0
        for tkn in tokens:
            n = len(moras(tkn))
            notes = []
            for j in range(n):
                p = st + 0.5 * (k + j)
                ln = 0.5 if k + j < len(ps) - 1 else (st + 7) - p
                notes.append((p, ln, ps[k + j]))
            lines.append((tkn, notes))
            k += n
        assert k == len(ps), kana
    return lines


# ---------------------------------------------------------------- 音色
def kira_lead(m, ln, vib=True):
    """キラキラしたリード（ノコギリ波＋矩形波、少しビブラート）"""
    L = int((ln + 0.2) * SR)
    t = np.arange(L) / SR
    f = 440 * 2 ** ((m - 69) / 12) * (1 + (0.004 * np.sin(2 * np.pi * 5.8 * t) * np.clip((t - 0.15) * 4, 0, 1) if vib else 0))
    ph = np.cumsum(f) / SR
    s = (2 * (ph % 1) - 1) * 0.6 + np.sign(np.sin(2 * np.pi * ph * 2)) * 0.25
    s = lp24(s, 2500 + 5000 * np.exp(-t / 0.15), 0.9)
    return s * env_adsr(L, 0.005, 0.15, 0.7, 0.08, hold=ln)


def guitar(tones, ln, rng, mute=False):
    """歪んだギター風（パワーコード）"""
    L = int((ln + (0.05 if mute else 0.2)) * SR)
    t = np.arange(L) / SR
    root = tones[0] - 12
    s = np.zeros((L, 2))
    for m in (root, root + 7, root + 12):
        s += unison_saw(np.full(L, 440 * 2 ** ((m - 69) / 12)), voices=3, detune=0.12, spread=0.9, rng=rng)
    s = drive(s * 2.5, 3.5)
    s = lp24(s, np.full((L, 2), 1400 if mute else 3200), 0.8)
    e = env_adsr(L, 0.002, 0.08 if mute else 0.4, 0.3 if mute else 0.7, 0.03, hold=ln)
    return s * e[:, None]


def bass(m, ln):
    L = int((ln + 0.02) * SR)
    t = np.arange(L) / SR
    f = 440 * 2 ** ((m - 69) / 12)
    s = 2 * ((f * t) % 1) - 1 + 0.6 * np.sin(2 * np.pi * f / 2 * t)
    s = lp24(s, 300 + 1500 * np.exp(-t / 0.05), 1.0)
    return drive(s * env_adsr(L, 0.002, 0.06, 0.8, 0.02, hold=ln), 1.6)


def strings(tones, ln, rng):
    L = int((ln + 0.3) * SR)
    s = np.zeros((L, 2))
    for m in tones:
        s += unison_saw(np.full(L, 440 * 2 ** ((m - 69) / 12)), voices=5, detune=0.15, spread=1.0, rng=rng)
    s = lp24(s / np.sqrt(len(tones)), np.full((L, 2), 2800.0), 0.7)
    return s * env_adsr(L, 0.12, 0.3, 0.9, 0.25, hold=ln)[:, None]


# ---------------------------------------------------------------- 曲
SECTIONS = [("intro", 8, "CANON"), ("A", 8, "CANON"), ("B", 8, "B"), ("S", 16, "CANON"), ("inter", 8, "CANON"),
            ("A2", 8, "CANON"), ("B2", 8, "B"), ("S2", 16, "CANON"), ("C", 8, "C"), ("S3", 16, "CANON"),
            ("outro", 8, "CANON")]


def compose_vocaloid(out_path: Path, seed: int = 7, bpm: float | None = None, title: str = "HOSHIZORA",
                     key: int = 2, length: str = "long", voice: str = VOICE, stems: Path | None = None) -> Path:
    bpm = bpm or 165
    rng = np.random.default_rng(seed)
    beat = 60 / bpm
    bar = beat * 4
    s16 = beat / 4
    total = sum(b for _, b, _ in SECTIONS)
    N = int((total * bar + 4.0) * SR)
    names = ("kick", "drums", "bass", "keys", "gtr", "pad", "lead", "fx", "send")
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

    K, CL = kick(rng) * 0.85, clap(rng)
    SN = CL * 0.8 + svf(rng.standard_normal(len(CL)), 200, 0.7, "lp") * np.exp(-np.arange(len(CL)) / SR / 0.05) * 0.4
    HH, OH = [hat(rng) for _ in range(3)], hat(rng, 0.22)
    TOMS = [tom(f) for f in (220, 175, 140, 110)]

    def hit(sig, t, v, kind="drums", pan=0.0, send=0.0):
        at = t + (rng.normal(0, 0.003) if kind != "kick" else 0)
        put("kick" if kind == "kick" else "drums", sig, at, v * rng.uniform(0.92, 1.04), pan=pan, send=send)
        if kind == "kick":
            i = int(at * SR)
            L = min(int(beat * SR), N - i)
            if L > 0:
                side[i:i + L] = np.maximum(side[i:i + L], 0.5 * np.exp(-np.arange(L) / SR / 0.1))

    progs = {"CANON": CANON, "B": B_PROG, "C": C_PROG}
    timeline, lyric_lines, vocal_parts = [], [], []
    bar_i = 0
    for name, nb, pk in SECTIONS:
        st = bar_i * bar
        timeline.append({"name": {"S": "drop", "S2": "drop2", "S3": "drop3"}.get(name, name), "start": round(st, 3)})
        k_shift = key + (1 if name in ("S3", "outro") else 0)  # 大サビで半音上がる
        prog = [(r + k_shift, q) for r, q in progs[pk]]
        lyr_key = {"A": "A", "A2": "A2", "B": "B", "B2": "B2", "S": "S", "S2": "S", "S3": "S", "C": "C"}.get(name)
        if lyr_key:
            mel = {"A": A_MEL, "A2": A_MEL, "B": B_MEL, "B2": B_MEL, "S": S_MEL, "C": C_MEL}[lyr_key]
            vocal_parts.append((st, lyr_key, mel, k_shift, name))
            for (kana, disp), (p0, _) in zip(LYR[lyr_key], mel):
                lyric_lines.append((st + p0 * beat, st + (p0 + 7.5) * beat, disp))
        for b in range(nb):
            t0 = (bar_i + b) * bar
            r, q = prog[b % len(prog)]
            tones = sorted((r + i - 60) % 12 + 60 for i in TRI[q])
            fill8 = b % 8 == 7 and b != nb - 1
            fill4 = b % 4 == 3 and not fill8
            # ---- ドラム
            if name in ("S", "S2", "S3", "inter") or (name == "intro" and b >= 4) or (name == "outro" and b < 4):
                for k in range(4):
                    if not (fill8 and k == 3):
                        hit(K, t0 + k * beat, 0.9, "kick")
                for k in (1, 3):
                    if not (fill8 and k == 3):
                        hit(SN, t0 + k * beat, 0.8, send=0.3)
                for k in range(4):
                    hit(OH, t0 + k * beat + beat / 2, 0.5, pan=-0.2)
                for k in range(16):
                    if not ((fill4 or fill8) and k >= 12):
                        hit(HH[k % 3], t0 + k * s16, (0.45 if k % 2 else 0.25), pan=0.25)
                if b % 8 == 0:
                    put("fx", crash(rng), t0, 0.5, send=0.3)
            elif name in ("A", "A2"):
                kp = [0, 2.5] if (b // 2) % 2 == 0 else [0, 1.5, 2.5]
                for k in kp:
                    hit(K, t0 + k * beat, 0.55, "kick")
                for k in (1, 3):
                    if not (fill8 and k == 3):
                        hit(SN, t0 + k * beat, 0.5, send=0.25)
                for k in range(8):
                    hit(HH[k % 3], t0 + k * beat / 2, 0.45 if k % 2 == 0 else 0.3, pan=0.25)
            elif name in ("B", "B2"):
                if b < nb - 2:
                    hit(K, t0, 0.75, "kick")
                    hit(K, t0 + 2.5 * beat, 0.6, "kick")
                    hit(SN, t0 + 2 * beat, 0.65, send=0.3)
                    for k in range(8):
                        hit(HH[k % 3], t0 + k * beat / 2, 0.35, pan=0.25)
                else:  # 最後の2小節はスネアの連打でサビへ
                    steps = 8 if b == nb - 2 else 16
                    for k in range(steps):
                        hit(SN, t0 + k * bar / steps, 0.3 + 0.4 * k / steps, send=0.25)
                    for k in range(4):
                        hit(K, t0 + k * beat, 0.6, "kick")
                if b == nb - 2:
                    put("fx", riser(rng, bar * 2), t0, 0.4, send=0.2)
            elif name == "C":
                if b < 4:
                    hit(K, t0, 0.5, "kick")
                    hit(SN * 0.5, t0 + 2 * beat, 0.4, send=0.5)
                else:
                    for k in range(4):
                        hit(K, t0 + k * beat, 0.6 + 0.1 * (b - 4), "kick")
                    steps = [4, 8, 16, 16][b - 4]
                    for k in range(steps):
                        hit(SN, t0 + k * bar / steps, 0.25 + 0.4 * (b - 4 + k / steps) / 4, send=0.25)
                    if b == 6:
                        put("fx", riser(rng, bar * 2), t0, 0.4, send=0.2)
            if fill8 and name not in ("B", "B2", "C"):
                for k, tm in enumerate(TOMS):
                    hit(tm, t0 + 3 * beat + k * s16, 0.8)
            elif fill4 and name not in ("B", "B2", "C"):
                for k in range(4):
                    hit(SN, t0 + 3 * beat + k * s16, 0.3 + 0.12 * k, send=0.2)
            # ---- ベース（8分のルート、サビはオクターブで跳ねる）
            if (name != "intro" or b >= 4) and not (name == "outro" and b >= 4):
                for k in range(8):
                    m = r - 24 + (12 if name in ("S", "S2", "S3") and k % 2 else 0)
                    put("bass", bass(m, beat / 2 * 0.9), t0 + k * beat / 2, 0.45)
            # ---- ピアノ（16分で駆けるアルペジオ、本物の録音）
            if piano_samples.available() and name in ("intro", "A", "A2", "B", "B2", "C", "inter", "outro"):
                arp = tones + [tones[0] + 12, tones[1] + 12]
                pat = [0, 1, 2, 3, 4, 3, 2, 1, 0, 1, 2, 3, 4, 3, 2, 1]
                for k in range(16):
                    v = 0.55 if k % 4 == 0 else 0.4
                    put("keys", piano_samples.piano_real(arp[pat[k]] + 12, s16 * 1.8, v), t0 + k * s16 + rng.normal(0, 0.003),
                        0.55, pan=(pat[k] - 2) * 0.15, send=0.3)
                put("keys", piano_samples.piano_real(r - 12, bar, 0.5), t0, 0.6, send=0.3)
            elif piano_samples.available():  # サビはコードを8分で
                for k in range(8):
                    for m in tones:
                        put("keys", piano_samples.piano_real(m + 12, beat / 2, 0.45 if k % 2 else 0.6), t0 + k * beat / 2, 0.3,
                            send=0.25)
            # ---- ギター
            if name in ("A", "A2"):
                for k in range(8):
                    put("gtr", guitar(tones, beat / 2 * 0.8, rng, mute=True), t0 + k * beat / 2, 0.09)
            elif name in ("S", "S2", "S3", "inter") or (name == "intro" and b >= 4) or name in ("B", "B2"):
                put("gtr", guitar(tones, bar * 0.98, rng), t0, 0.24 if name.startswith("S") else 0.12)
            # ---- ストリングス
            if name in ("S", "S2", "S3", "B", "B2", "C"):
                put("pad", strings([t + 12 for t in tones], bar, rng), t0, 0.16, send=0.4)
        # ---- キラキラのリード（イントロ・間奏・アウトロでサビのメロディ）
        if name in ("intro", "inter", "outro"):
            for p0, ps in S_MEL[:4] + [(p + 32 - 32, m) for p, m in S_MEL[4:8]][:0]:
                ps = ps.split()
                for k, nm in enumerate(ps):
                    p = p0 + 0.5 * k
                    ln = 0.5 if k < len(ps) - 1 else (p0 + 7) - p
                    m = NN[nm] + k_shift + 12
                    put("lead", kira_lead(m, ln * beat * 0.95), st + p * beat, 0.3, send=0.35)
        bar_i += nb

    # ---- ボーカル
    print("  ボーカルを合成中…")
    vox = np.zeros((N, 2))
    vsend = np.zeros((N, 2))
    vthrow = np.zeros((N, 2))

    def vput(seg, t, g, pan=0.0, send=0.35, throw=0.0):
        i = int(max(0, t) * SR)
        if i >= N or len(seg) == 0:
            return
        s2 = np.stack([seg * np.sqrt(1 - pan), seg * np.sqrt(1 + pan)], 1) * g
        j = min(N, i + len(s2))
        vox[i:j] += s2[: j - i]
        vsend[i:j] += s2[: j - i] * send
        if throw:
            vthrow[i:j] += s2[: j - i] * throw

    for st, lk, mel, ks, sname in vocal_parts:
        lines = build_lines(lk, mel, voice)
        chorus = lk == "S"
        g = 3.6 if chorus else 2.7
        takes = render_lyrics(lines, beat, voice=voice, transpose=ks, vib_depth=0.04, glide=7, joiner="")
        for (t, seg), ph in zip(takes, _phrases(lines)):
            vput(seg, st + t, g, send=0.45 if chorus else 0.35)
            k0 = int((ph[-1][1][0][0] * beat - t) * SR)
            tail = seg[max(0, k0):]
            i = int(max(0, st + t) * SR) + max(0, k0)
            j = min(N, i + len(tail))
            vthrow[i:j] += np.stack([tail, tail], 1)[: j - i] * g * 0.6
        if sname == "S3":  # 大サビは3度下のハモり
            harm = [(w, [(p, ln, _third_below(m)) for p, ln, m in ns]) for w, ns in lines]
            for t, seg in render_lyrics(harm, beat, voice=voice, transpose=ks, vib_depth=0.03, seed=41, glide=7, joiner=""):
                vput(seg, st + t, 1.6, pan=0.35, send=0.45)
    vox = _vocal_eq(vox)
    lvl = np.sqrt(np.convolve((vox ** 2).mean(axis=1), np.ones(882) / 882, mode="same")) + 1e-7
    thr = np.percentile(lvl[lvl > 1e-4], 70) if np.any(lvl > 1e-4) else 1.0
    vox *= np.convolve(np.where(lvl > thr, (lvl / thr) ** -0.3, 1.0), np.ones(13230) / 13230, mode="same")[:, None]
    duckv = _duck_curve(np.sqrt(np.convolve((vox ** 2).mean(axis=1), np.ones(882) / 882, mode="same")), 0.6)
    vox = vox + (_conv(vsend, _plate_ir(rng, 1.8)) * 0.5 + _pingpong(vthrow, int(beat * 2 * SR), 0.4) * 0.6) * duckv[:, None]

    # ---- ミックス
    print("  ミックス中…")
    bus["bass"] = mono_low(bus["bass"]) * (1 - 0.5 * side)[:, None]
    bus["gtr"] = widen(bus["gtr"], 0.4) * (1 - 0.2 * side)[:, None]
    bus["pad"] = bus["pad"] * (1 - 0.3 * side)[:, None]
    bus["drums"] = compress(bus["drums"], thr_db=-16, ratio=3, att_ms=3, rel_ms=80)
    bus["keys"] = compress(bus["keys"], thr_db=-20, ratio=3, att_ms=5, rel_ms=120)
    bus["lead"] = widen(bus["lead"], 0.2)
    verb = _conv(bus["send"], _plate(rng, 1.8))
    mix = sum(bus[k] for k in names if k != "send") + verb * 0.3 + vox
    if stems:
        np.savez_compressed(stems, vox=vox.astype(np.float32),
                            band=(mix - vox).astype(np.float32))
    mix = master(ott(mix, 0.15), target_lufs=-9.5)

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
        {"bpm": bpm, "style": "vocaloid", "sections": timeline,
         "lyrics": [{"start": round(a, 3), "end": round(b, 3), "text": t} for a, b, t in lyric_lines]},
        indent=1, ensure_ascii=False), encoding="utf-8")
    return out_path
