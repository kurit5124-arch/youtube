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

from . import illust, render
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


# ---------------------------------------------------------------- 字幕
PUNCT = "。、！？!?"


def caption_chunks(narration: str, marks: list, speech: float, t_start: float = 0.0,
                   max_chars: int = 13) -> list[tuple[float, float, str]]:
    """声に合わせて出す字幕のかたまり [(出す時刻, 消す時刻, 文字)]。
    marks（言葉ごとのタイミング）があればそれに合わせ、無ければ文字数で割り振る。"""
    chunks: list[tuple[float, float, str]] = []
    if marks and narration:
        # 言葉のタイミングを元の文章の位置に対応させ、句読点も含めて区切る
        pos, starts = 0, []
        for a, _, w in marks:
            k = narration.find(w, pos)
            if k < 0:
                k = narration.find(w.replace(" ", ""), pos)
            if k < 0:
                continue
            starts.append((k, a))
            pos = k + len(w)
        if starts:
            starts.append((len(narration), marks[-1][1] + 0.3))
            cur_i, cur_t = 0, starts[0][1]
            for j in range(1, len(starts)):
                k, t = starts[j]
                piece = narration[cur_i:k]
                last = j == len(starts) - 1
                if last or len(piece) >= max_chars or (piece and piece[-1] in PUNCT and len(piece) >= 4):
                    chunks.append((cur_t, t, piece))
                    cur_i, cur_t = k, t
            chunks = [(a, chunks[i + 1][0] if i + 1 < len(chunks) else b, t) for i, (a, b, t) in enumerate(chunks)]
            return chunks
    # 文字数で割り振る（音声のタイミングが取れなかったとき）
    parts: list[str] = []
    cur = ""
    for ch in narration:
        cur += ch
        if (ch in PUNCT and len(cur) >= 4) or len(cur) >= max_chars:
            parts.append(cur)
            cur = ""
    if cur.strip():
        parts.append(cur)
    total = sum(len(x) for x in parts) or 1
    t = t_start
    for x in parts:
        d = speech * len(x) / total
        chunks.append((t, t + d, x))
        t += d
    return chunks


def draw_caption(img: Image.Image, text: str, font_path: str, y: int = 1475) -> None:
    """白い太字＋黒いふちどりの字幕（音を消して見る人向け）。"""
    text = text.strip().rstrip("。、")
    if not text:
        return
    size = 76
    font = render._font(font_path, size)
    while font.getlength(text) > W - 120 and size > 40:
        size -= 4
        font = render._font(font_path, size)
    d = ImageDraw.Draw(img)
    d.text((W // 2, y), text, font=font, fill=(255, 255, 255), anchor="mm",
           stroke_width=max(6, size // 9), stroke_fill=(15, 15, 20))


# ---------------------------------------------------------------- 掛け合いのキャラ（画面の下）
CAST_POS = {"hakase": 290, "joshu": 760}


def cast_images(plan: VideoPlan) -> dict:
    out = {}
    for role, info in (plan.cast or {}).items():
        em = info.get("emoji", "🙂")
        out[role] = {"on": illust.image(em, 250), "off": illust.image(em, 200, alpha=0.55)}
    return out


def draw_cast(img: Image.Image, plan: VideoPlan, scene: Scene, t: float, imgs: dict) -> None:
    """しゃべっているキャラは大きく・跳ねる。もう一人は小さく薄く。"""
    for role, cx in CAST_POS.items():
        pair = imgs.get(role)
        if not pair:
            continue
        talking = scene.talker == role
        im = pair["on" if talking else "off"]
        if im is None:
            continue
        bob = -abs(math.sin(2 * math.pi * t * 2.2)) * 22 if talking else 0
        img.paste(im, (int(cx - im.width / 2), int(1600 - im.height + bob)), im)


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
                   audio: Path, dur: float, out: Path, t0: float = 0.0,
                   captions: list[tuple[float, float, str]] | None = None) -> None:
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

    entering = not (scene.countdown or scene.reveal or scene.keep_card)  # カウントダウン・正解発表は同じカードの続きなので飛び出さない
    pop = scene.reveal
    confetti = Confetti(plan.seed * 100 + idx) if scene.reveal else None
    floats = [(em, x, y, i * 1.3) for i, (em, x, y) in enumerate(L["floats"])]

    cast_imgs = cast_images(plan) if plan.layout == "talk" else {}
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
            if plan.layout == "talk":
                draw_cast(frame, plan, scene, t, cast_imgs)
            if captions:
                cur = next((c for a, b, c in captions if a <= t < b), None)
                if cur:
                    draw_caption(frame, cur, font_path, y=1268 if plan.layout == "talk" else 1475)
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"ffmpeg でシーン {idx} の動画化に失敗しました")
