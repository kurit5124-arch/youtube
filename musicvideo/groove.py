"""毎回同じにならないビート（ドラム）を作る。

- パートごとに違う「基本パターン」を、曲ごと（seed）に違う組み合わせで選ぶ
- 同じパート内でも、2小節目・4小節目・8小節目で少しずつ変える（キックの足し引き、ハイハットの刻み方、ゴーストノート）
- 4小節ごとに小さなフィル、8小節ごとに大きなフィル（フィルも何種類かから選ぶ）
- 叩く強さとタイミングをわずかに揺らす（人間らしさ）

パターンは16分音符16個ぶんの文字列。 x=強く  o=ふつう  g=小さく（ゴースト）  .=休み
"""
from __future__ import annotations

import numpy as np

VEL = {"x": 1.0, "o": 0.7, "g": 0.3, ".": 0.0}

KICK = {
    "verse": ["x.........x.....", "x......o..x.....", "x.........x...o.", "x.....o...x....."],
    "chorus": ["x...x...x...x...", "x.....o.x...x...", "x...x...x...x.o.", "x...x..ox...x..."],
    "drop": ["x...x...x...x...", "x...x...x...x.o.", "x..ox...x...x...", "x...x..ox..ox..."],
    "drop2": ["x...x...x..ox...", "x..ox...x...x.o.", "x...x.o.x...x...", "x.o.x...x..ox..."],
}
CLAP = {
    "verse": ["........x.......", "........x......g", "....g...x......."],
    "chorus": ["....x.......x...", "....x.......x..g", "....x..g....x..."],
    "drop": ["....x.......x...", "....x..g....x..g", "....x.......x.g."],
    "drop2": ["....x..g....x...", "....x.......x.gg", "..g.x.......x..g"],
}
HAT = {  # 閉じたハイハット
    "verse": ["..o...o...o...o.", "o.o.o.o.o.o.o.o.", "..o..go...o..go."],
    "chorus": ["o.o.o.o.o.o.o.o.", "oxoxoxoxoxoxoxox", "o.ooo.oo.o.ooo.o"],
    "drop": ["xgogxgogxgogxgog", "o.o.o.o.o.o.o.o.", "xgxgxgxgxgxgxgxg"],
    "drop2": ["xgogxgogxgogxgog", "xoxoxoxoxoxoxoxo", "xgogxgoxxgogxgox"],
}
OPEN = {  # 開いたハイハット（裏拍）
    "verse": ["................", "..............o."],
    "chorus": ["..o...o...o...o.", "......o.......o."],
    "drop": ["..x...x...x...x.", "..o...x...o...x."],
    "drop2": ["..x...x...x...x.", "..x...x...x.x.x."],
}
PERC = {  # シェイカー・リム
    "verse": ["gogogogogogogogo", "g.o.g.o.g.o.g.o.", "...o..o...o..o.."],
    "chorus": ["gogogogogogogogo", "...o..o...o..o.."],
    "drop": ["gogogogogogogogo", "...o..o....o..o."],
    "drop2": ["gogogogogogogogo", "..o..o..o..o.o.o"],
}


def _steps(pat):
    return [(k, VEL[c]) for k, c in enumerate(pat) if c != "."]


def _mutate(pat, rng, amount=0.12):
    """パターンを少しだけ変える（音を足したり、ずらしたり）"""
    p = list(pat)
    for k in range(16):
        if rng.random() < amount:
            if p[k] == "." and k % 2 == 1:
                p[k] = "g"
            elif p[k] == "g":
                p[k] = "."
    return "".join(p)


class Groove:
    def __init__(self, seed: int):
        self.rng = np.random.default_rng(seed + 991)
        r = self.rng
        # 曲ごとに、パートの基本パターンの組み合わせを選ぶ
        self.choice = {}
        for part in ("verse", "chorus", "drop", "drop2"):
            self.choice[part] = dict(
                kick=[KICK[part][i] for i in r.permutation(len(KICK[part]))[:2]],
                clap=[CLAP[part][i] for i in r.permutation(len(CLAP[part]))[:2]],
                hat=[HAT[part][i] for i in r.permutation(len(HAT[part]))[:2]],
                open=OPEN[part][int(r.integers(len(OPEN[part])))],
                perc=PERC[part][int(r.integers(len(PERC[part])))],
            )
        self.fills = ["snare_roll", "tom_run", "kick_stutter", "hat_roll", "clap_flam"]

    def bar(self, part, b, nb, play, kit, level=1.0):
        """1小節ぶんを鳴らす。play(音, 何拍目, 強さ, 種類) を呼ぶ。キックを鳴らした拍のリストを返す"""
        r = self.rng
        c = self.choice[part]
        alt = (b // 2) % 2  # 2小節ごとに A / B を入れかえる
        kick = c["kick"][alt]
        clap = c["clap"][1 if b % 4 == 3 else 0]
        hat = c["hat"][1 if (b // 4) % 2 else 0]  # 4小節ごとに刻み方を変える
        if b % 2 == 1:
            hat = _mutate(hat, r)
            kick = _mutate(kick, r, 0.06)
        fill = None
        if b % 8 == 7 and b != nb - 1:
            fill = r.choice(self.fills)
        elif b % 4 == 3:
            fill = r.choice(["snare_roll", "hat_roll", "clap_flam", None])
        last_beat_cut = fill in ("snare_roll", "tom_run", "kick_stutter")
        kicks = []
        for k, v in _steps(kick):
            if last_beat_cut and k >= 12:
                continue
            play(kit["kick"], k / 4, v * level, "kick")
            kicks.append(k / 4)
        for k, v in _steps(clap):
            if last_beat_cut and k >= 12:
                continue
            play(kit["clap"] if v > 0.5 else kit["snare"], k / 4, v * (0.75 if v > 0.5 else 0.5) * level, "clap")
        for k, v in _steps(hat):
            if fill == "hat_roll" and k >= 12:
                continue
            play(kit["hats"][k % len(kit["hats"])], k / 4, v * 0.5 * level, "hat")
        for k, v in _steps(c["open"]):
            play(kit["open"], k / 4, v * 0.4 * level, "open")
        for k, v in _steps(c["perc"]):
            play(kit["perc"][k % len(kit["perc"])], k / 4, v * 0.55 * level, "perc")
        # フィル（最後の1拍）
        if fill == "snare_roll":
            for k in range(6):
                play(kit["snare"], 3 + k / 6, (0.3 + 0.12 * k) * level, "fill")
        elif fill == "tom_run":
            for k, tm in enumerate(kit["toms"]):
                play(tm, 3 + k / 4, 0.75 * level, "fill")
        elif fill == "kick_stutter":
            for k in range(4):
                play(kit["kick"], 3 + k / 4, (0.5 + 0.12 * k) * level, "kick")
                kicks.append(3 + k / 4)
            play(kit["clap"], 3.75, 0.6 * level, "fill")
        elif fill == "hat_roll":
            for k in range(6):  # 3連符の16分
                play(kit["hats"][k % len(kit["hats"])], 3 + k / 6, (0.3 + 0.08 * k) * level, "hat")
        elif fill == "clap_flam":
            play(kit["clap"], 3.5, 0.5 * level, "fill")
            play(kit["clap"], 3.75, 0.65 * level, "fill")
        return kicks
