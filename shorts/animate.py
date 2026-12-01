"""スライドに動きをつけて1シーン分の動画にする。

- カードがポンッと飛び出す（最初の0.35秒）
- 背景のイラストがふわふわ浮かぶ
- カウントダウンの数字がドクンと脈打つ
- 正解発表でカードが弾んで、紙吹雪が舞う
1コマずつ Pillow で描いて ffmpeg に流し込む。
"""
from __future__ import annotations

import math
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from . import render
from .models import Scene, VideoPlan

W, H, FPS = render.W, render.H, render.FPS
CONFETTI_COLORS = [(250, 204, 21), (34, 197, 94), (59, 130, 246), (239, 68, 68), (236, 72, 153), (255, 255, 255)]


def _ease_out_back(x: float) -> float:
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _ease_out(x: float) -> float:
    return 1 - (1 - x) ** 3


def _scaled_card(card_crop: Image.Image, scale: float, alpha: float) -> Image.Image:
    w, h = card_crop.size
    im = card_crop.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
    if alpha < 1:
        a = im.getchannel("A").point(lambda v: int(v * alpha))
        im.putalpha(a)
    return im


class Confetti:
    def __init__(self, seed: int, n: int = 80):
        rng = random.Random(seed)
        self.p = []
        for _ in range(n):
            self.p.append({
                "x": rng.uniform(80, W - 80), "y": rng.uniform(450, 750),
                "vx": rng.uniform(-9, 9), "vy": rng.uniform(-26, -12),
                "a": rng.uniform(0, math.pi), "va": rng.uniform(-0.3, 0.3),
                "w": rng.uniform(10, 18), "h": rng.uniform(20, 34), "c": rng.choice(CONFETTI_COLORS),
            })

    def draw(self, img: Image.Image, t: float) -> None:
        if t > 1.3:  # 正解の文字にかぶり続けないよう早めに消す
            return
        d = ImageDraw.Draw(img)
        f = t * FPS
        for q in self.p:
            x = q["x"] + q["vx"] * f
            y = q["y"] + q["vy"] * f + 0.5 * 1.1 * f * f  # 重力
            if y > H + 50:
                continue
            a = q["a"] + q["va"] * f
            cw, ch = q["w"] / 2, q["h"] / 2 * abs(math.cos(a * 1.7)) + 2  # くるくる回って見える
            ca, sa = math.cos(a), math.sin(a)
            pts = [(x + dx * ca - dy * sa, y + dx * sa + dy * ca) for dx, dy in ((-cw, -ch), (cw, -ch), (cw, ch), (-cw, ch))]
            d.polygon(pts, fill=q["c"])


def render_segment(plan: VideoPlan, scene: Scene, idx: int, total: int, font_path: str,
                   audio: Path, dur: float, out: Path, t0: float = 0.0) -> None:
    """1シーンを動きつきで動画にする。t0 は動画全体の中での開始時刻（背景の動きをつなげるため）。"""
    L = render.draw_scene(plan, scene, idx, total, font_path, layers=True)
    bg_rgb = L["bg"].convert("RGB")
    x0, y0, x1, y1 = L["card_box"]
    card_crop = L["card"].crop((x0, y0, x1, y1))
    cw, ch = card_crop.size
    ccx, ccy = x0 + cw / 2, y0 + ch / 2

    # 動かない部分（背景＋カード）を先に合成しておく
    static = L["bg"].copy()
    static.alpha_composite(L["card"])
    static_rgb = static.convert("RGB")

    entering = not (scene.countdown or scene.reveal)  # カウントダウン・正解発表は同じカードの続きなので飛び出さない
    pop = scene.reveal
    confetti = Confetti(plan.seed * 100 + idx) if scene.reveal else None
    floats = [(em, x, y, i * 1.3) for i, (em, x, y) in enumerate(L["floats"])]

    frames = max(1, int(round(dur * FPS)))
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(audio),
           "-filter_complex", "[1:a]apad,aresample=44100,aformat=channel_layouts=stereo[a]",
           "-map", "0:v", "-map", "[a]", "-t", f"{dur:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for f in range(frames):
            t = f / FPS
            T = t0 + t
            # カードの大きさ（飛び出す・弾む）
            scale, alpha = 1.0, 1.0
            if entering and t < 0.35:
                k = t / 0.35
                scale, alpha = 0.82 + 0.18 * _ease_out_back(k), min(1.0, k * 1.6)
            elif pop and t < 0.3:
                scale = 1.0 + 0.06 * math.sin(math.pi * t / 0.3)

            if scale == 1.0 and alpha == 1.0:
                frame = static_rgb.copy()
            else:
                frame = bg_rgb.copy()
                sc = _scaled_card(card_crop, scale, alpha)
                frame.paste(sc, (int(ccx - sc.width / 2), int(ccy - sc.height / 2)), sc)

            # 背景のイラストがふわふわ浮かぶ（カードとは重ならない位置）
            for em, x, y, ph in floats:
                dy = 16 * math.sin(2 * math.pi * T / 3.2 + ph)
                dx = 6 * math.sin(2 * math.pi * T / 5.0 + ph)
                frame.paste(em, (int(x + dx), int(y + dy)), em)

            if scene.countdown:
                k = min(1.0, t / 0.3)
                render.draw_countdown(frame, scene.countdown, L["accent"], font_path,
                                      scale=1.35 - 0.35 * _ease_out(k))
            if confetti:
                confetti.draw(frame, t)
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"ffmpeg でシーン {idx} の動画化に失敗しました")
