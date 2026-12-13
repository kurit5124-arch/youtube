"""テレビショッピング風のシーンを、動きのある映像として描く。

静止画ではなく 1 コマずつ描いて ffmpeg に流しこむ。
- カードがポンッと飛び出す / POINT のバッジが横から入る
- しゃべっている人の口が動き、少し弾む。スポットライトが当たる
- 商品の登場シーンは光線が回り、キラキラが光る
- ビフォー・アフターは左右に並べて矢印で見せる
- 効果音（ポン・ピンポン・ジャジャーン・キラーン）を重ねる
"""
from __future__ import annotations

import math
import random
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import character, illust
from .models import Scene, VideoPlan

W, H = 1080, 1920
FPS = 30
CARD = (60, 560, W - 60, 1080)   # 上半分のカード
CAST_Y = 1610                    # 登場人物の足もと（ショートの画面下の UI より上）

# 背景（上の色, 下の色）とアクセント色。テレビの通販番組っぽい明るい配色
BG_TOP, BG_BOTTOM = (255, 214, 102), (255, 122, 89)
BANNER = (220, 38, 38)
GOLD = (255, 214, 10)
INK = (30, 27, 40)


def _ease_out_back(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _ease_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


@lru_cache(maxsize=None)
def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


# この文字のあとなら改行しても自然（助詞・句読点など）
_BREAK_AFTER = set("をにのでがはもとへやか、。！？…」）")
# この文字の前では改行しない（小さい文字・のばす音・句読点）
_NO_START = set("ゃゅょっぁぃぅぇぉャュョッァィゥェォーｰ、。！？…」）")


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    """日本語らしく折り返す。なるべく助詞や句読点のあとで改行する。"""
    lines: list[str] = []
    for para in text.split("\n"):
        while para:
            if font.getlength(para) <= max_w:
                lines.append(para)
                break
            n = 1
            while n < len(para) and font.getlength(para[:n + 1]) <= max_w:
                n += 1
            cut = n
            for k in range(n, max(1, int(n * 0.5)) - 1, -1):  # 行の半分より後ろで、きりのよい場所を探す
                if para[k - 1] in _BREAK_AFTER and (k >= len(para) or para[k] not in _NO_START):
                    cut = k
                    break
            else:
                while cut > 1 and cut < len(para) and para[cut] in _NO_START:
                    cut -= 1
            lines.append(para[:cut])
            para = para[cut:]
    return lines


def _fit(text: str, font_path: str, max_w: int, max_h: int, start: int, minimum: int = 36):
    size = start
    while size >= minimum:
        f = _font(font_path, size)
        lines = _wrap(text, f, max_w)
        if len(lines) > 1 and "\n" not in text:
            # 行の長さをそろえる（「エアコンをよく使／う人に」→「エアコンを／よく使う人に」）
            even = _wrap(text, f, int(f.getlength(text) / len(lines) * 1.12) + 1)
            if len(even) == len(lines):
                lines = even
        lh = int(size * 1.3)
        # 最後の行が1〜2文字だけ（「…しやす／さ」のような泣き別れ）になるなら、もう少し小さくする
        orphan = len(lines) > 1 and len(lines[-1].strip("…！？。、")) <= 2
        if len(lines) * lh <= max_h and not orphan:
            return f, lines, lh
        size -= 4
    f = _font(font_path, minimum)
    return f, _wrap(text, f, max_w), int(minimum * 1.3)


def _text_block(d: ImageDraw.ImageDraw, box, text: str, font_path: str, start: int, fill=INK, minimum: int = 36):
    x0, y0, x1, y1 = box
    f, lines, lh = _fit(text, font_path, int(x1 - x0), int(y1 - y0), start, minimum)
    y = (y0 + y1) / 2 - (len(lines) - 1) * lh / 2
    for line in lines:
        d.text(((x0 + x1) / 2, y), line, font=f, fill=fill, anchor="mm")
        y += lh


# ---------------------------------------------------------------- 背景・固定部分
@lru_cache(maxsize=4)
def _background(font_path: str, header: str, subheader: str) -> Image.Image:
    img = Image.new("RGBA", (W, H))
    top, bot = BG_TOP, BG_BOTTOM
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * k) for i in range(3)) + (255,))
    # 水玉もよう
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dots)
    for yy in range(0, H, 90):
        for xx in range((yy // 90 % 2) * 45, W, 90):
            dd.ellipse([xx - 9, yy - 9, xx + 9, yy + 9], fill=(255, 255, 255, 45))
    img.alpha_composite(dots)
    # 床（ステージ）
    d = ImageDraw.Draw(img)
    d.rectangle([0, 1530, W, H], fill=(120, 53, 15, 255))
    d.rectangle([0, 1530, W, 1545], fill=(250, 204, 21, 255))
    # 上の帯（番組タイトル風）
    d.rectangle([0, 170, W, 330], fill=BANNER + (255,))
    d.rectangle([0, 170, W, 182], fill=GOLD + (255,))
    d.rectangle([0, 318, W, 330], fill=GOLD + (255,))
    hf = _font(font_path, 78)
    d.text((W // 2 + 4, 254), header, font=hf, fill=(90, 10, 10), anchor="mm")
    d.text((W // 2, 250), header, font=hf, fill=(255, 255, 255), anchor="mm")
    sf = _font(font_path, 56)
    sw = sf.getlength(subheader) + 90
    d.rounded_rectangle([W / 2 - sw / 2, 360, W / 2 + sw / 2, 460], radius=50, fill=(255, 255, 255, 255),
                        outline=BANNER + (255,), width=6)
    d.text((W // 2, 410), subheader, font=sf, fill=BANNER, anchor="mm")
    return img


@lru_cache(maxsize=None)
def _rays(size: int, n: int = 16) -> Image.Image:
    """回転させて使う光線。"""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = size / 2
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = a0 + math.pi / n
        d.polygon([(c, c), (c + c * math.cos(a0), c + c * math.sin(a0)),
                   (c + c * math.cos(a1), c + c * math.sin(a1))], fill=(255, 255, 255, 80))
    return im.filter(ImageFilter.GaussianBlur(2))


@lru_cache(maxsize=None)
def _star(size: int) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = size / 2
    pts = []
    for i in range(8):
        r = c if i % 2 == 0 else c * 0.28
        a = math.pi / 4 * i - math.pi / 2
        pts.append((c + r * math.cos(a), c + r * math.sin(a)))
    d.polygon(pts, fill=(255, 255, 255, 255))
    return im


@lru_cache(maxsize=None)
def _cast(role: str, talking: bool, mouth: bool, expr: str, style_key: str) -> Image.Image:
    ch = character.draw(role, mouth_open=mouth, expr=expr)
    scale = 0.98 if talking else 0.88
    return ch.resize((int(ch.width * scale), int(ch.height * scale)), Image.LANCZOS)


# ---------------------------------------------------------------- カード
def _card(plan: VideoPlan, scene: Scene, font_path: str) -> Image.Image:
    """カード（影つき・透明背景）。kind ごとに中身を変える。"""
    x0, y0, x1, y1 = CARD
    cw, chh = x1 - x0, y1 - y0
    im = Image.new("RGBA", (cw + 40, chh + 40), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([14, 20, cw + 14, chh + 20], radius=44, fill=(0, 0, 0, 80))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, cw, chh], radius=44, fill=(255, 255, 255, 250), outline=BANNER + (255,), width=8)
    if scene.kind == "caution":
        # 注意の場面：黄色い地に、黄色と黒のしま模様の帯
        d.rounded_rectangle([0, 0, cw, chh], radius=44, fill=(254, 249, 195, 255), outline=(234, 179, 8, 255), width=8)
        band = Image.new("RGBA", (cw - 40, 34), (250, 204, 21, 255))
        bd = ImageDraw.Draw(band)
        for xx in range(-40, cw, 48):
            bd.polygon([(xx, 34), (xx + 24, 34), (xx + 58, 0), (xx + 34, 0)], fill=(30, 27, 40, 255))
        im.alpha_composite(band, (20, chh - 54))
        d = ImageDraw.Draw(im)

    if scene.kind == "beforeafter":
        half = cw / 2
        d.rounded_rectangle([20, 20, half - 40, chh - 20], radius=30, fill=(229, 231, 235, 255))
        d.rounded_rectangle([half + 40, 20, cw - 20, chh - 20], radius=30, fill=(254, 243, 199, 255))
        tf = _font(font_path, 52)
        d.text((half / 2 - 10, 75), "BEFORE", font=tf, fill=(107, 114, 128), anchor="mm")
        d.text((half * 1.5 + 10, 75), "AFTER", font=tf, fill=BANNER, anchor="mm")
        for em, cx in (("😣", half / 2 - 10), ("😊", half * 1.5 + 10)):
            e = illust.image(em, 130)
            if e:
                im.alpha_composite(e, (int(cx - e.width / 2), 115))
        _text_block(d, (40, 270, half - 60, chh - 40), scene.subtext, font_path, 52, fill=(75, 85, 99))
        _text_block(d, (half + 60, 270, cw - 40, chh - 40), scene.text, font_path, 52, fill=INK)
        # 真ん中の矢印
        d.polygon([(half - 30, chh / 2 - 45), (half + 35, chh / 2), (half - 30, chh / 2 + 45)], fill=BANNER)
        return im

    if scene.kind == "reveal":
        _text_block(d, (40, 30, cw - 40, 130), scene.text, font_path, 56, fill=BANNER)
        _text_block(d, (40, chh - 170, cw - 40, chh - 30), scene.subtext, font_path, 96)
        return im

    if scene.kind == "products" and scene.images:
        n = len(scene.images)
        cell = (cw - 40) / n
        for k, (path, cap) in enumerate(zip(scene.images, scene.choices + [""] * n)):
            try:
                ph = Image.open(path).convert("RGBA")
            except Exception:  # noqa: BLE001
                continue
            ph.thumbnail((int(cell - 30), 270))
            cx = 20 + cell * k + cell / 2
            im.alpha_composite(ph, (int(cx - ph.width / 2), 40 + (270 - ph.height) // 2))
            _text_block(d, (cx - cell / 2 + 10, 330, cx + cell / 2 - 10, 420), cap, font_path, 40, minimum=26)
        _text_block(d, (40, 430, cw - 40, chh - 20), scene.text, font_path, 46, minimum=30)
        return im

    # ふつうのカード（見出し＋小さめの一言）
    top = 70 if scene.label else 40
    if scene.subtext:
        _text_block(d, (60, top, cw - 60, chh - 170), scene.text, font_path, 92)
        # 吹き出し風の一言
        sf = _font(font_path, 54)
        sw = min(cw - 80, sf.getlength(scene.subtext) + 80)
        d.rounded_rectangle([cw / 2 - sw / 2, chh - 150, cw / 2 + sw / 2, chh - 50], radius=50,
                            fill=(254, 226, 226, 255))
        d.text((cw / 2, chh - 100), scene.subtext, font=sf, fill=BANNER, anchor="mm")
    else:
        _text_block(d, (60, top, cw - 60, chh - (70 if scene.kind == "caution" else 40)), scene.text, font_path,
                    104 if scene.kind in ("hook", "cta") else 92)
    return im


def _badge(text: str, font_path: str) -> Image.Image:
    f = _font(font_path, 58)
    w = int(f.getlength(text) + 90)
    im = Image.new("RGBA", (w + 10, 110), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([6, 8, w + 6, 104], radius=48, fill=(0, 0, 0, 70))
    d.rounded_rectangle([0, 0, w, 96], radius=48, fill=GOLD, outline=BANNER, width=6)
    d.text((w / 2, 48), text, font=f, fill=BANNER, anchor="mm")
    return im


# ---------------------------------------------------------------- 1コマ描く
def _frame(t: float, dur: float, speech: float, base: Image.Image, card: Image.Image, badge: Image.Image | None,
           plan: VideoPlan, scene: Scene, font_path: str, seed: int) -> Image.Image:
    img = base.copy()
    x0, y0, x1, y1 = CARD

    # 光線（商品の登場・欲しい！・締め）
    if scene.kind in ("reveal", "cta") or scene.expr == "love":
        r = _rays(1400).rotate(t * 25, resample=Image.BILINEAR)
        img.alpha_composite(r, (W // 2 - 700, (y0 + y1) // 2 - 700))

    # カードがポンッと飛び出す
    # 1本目の最初の場面は、1コマ目からはっきり読めるように飛び出さない（0.5〜1秒で見るか決められるため）
    k = 1.0 if scene.kind == "hook" else _ease_out_back(t / 0.35)
    if k < 0.999 or k > 1.001:
        cw, chh = max(1, int(card.width * k)), max(1, int(card.height * k))
        c = card.resize((cw, chh), Image.BILINEAR)
    else:
        c = card
    cx, cy = (x0 + x1) / 2 + 20, (y0 + y1) / 2 + 20
    img.alpha_composite(c, (int(cx - c.width / 2), int(cy - c.height / 2)))

    # 商品の登場：大きなイラストが回転しながら出てくる
    if scene.kind == "reveal" and scene.emoji:
        kk = _ease_out_back((t - 0.15) / 0.5)
        size = max(1, int(300 * max(kk, 0.01)))
        e = illust.image(scene.emoji, size, angle=(1 - min(1, kk)) * 180 + math.sin(t * 3) * 6)
        if e:
            img.alpha_composite(e, (int(W / 2 - e.width / 2), int((y0 + y1) / 2 - e.height / 2 - 20)))
    elif scene.emoji and scene.kind not in ("beforeafter", "products"):
        bob = math.sin(t * 4) * 10
        e = illust.image(scene.emoji, 150, angle=-10 + math.sin(t * 3) * 6)
        if e:
            img.alpha_composite(e, (int(x1 - e.width + 10), int(y0 - e.height / 2 + bob)))

    # POINT などのバッジが左からすべりこむ
    if badge is not None:
        kb = _ease_out((t - 0.05) / 0.3)
        bx = int(-badge.width + (badge.width + 70) * kb)
        img.alpha_composite(badge, (bx, y0 - 55))

    # キラキラ
    rng = random.Random(seed)
    n_star = 9 if scene.kind in ("reveal", "cta") or scene.expr == "love" else 4
    for i in range(n_star):
        # 文字の上には出さず、カードのまわり（上下のすきまと左右のはし）に光らせる
        side = rng.randrange(4)
        if side == 0:
            sx, sy = rng.randint(80, W - 80), rng.randint(480, 540)
        elif side == 1:
            sx, sy = rng.randint(80, W - 80), rng.randint(1100, 1150)
        else:
            sx, sy = (rng.randint(20, 55) if side == 2 else rng.randint(W - 55, W - 20)), rng.randint(600, 1050)
        ph = rng.uniform(0, math.pi * 2)
        a = (math.sin(t * 5 + ph) + 1) / 2
        if a > 0.35:
            s = _star(int(30 + 40 * a))
            img.alpha_composite(s, (sx - s.width // 2, sy - s.height // 2))

    # 登場人物
    talking_now = t < speech
    for role, px in (("host", 290), ("guest", 790)):
        talking = scene.speaker == role
        mouth = talking and talking_now and int(t / 0.13) % 2 == 0
        expr = (scene.expr or "normal") if role == "guest" else ("happy" if scene.kind in ("cta",) else "normal")
        if talking and scene.kind in ("reveal",) and role == "host":
            expr = "happy"
        if talking:
            glow = Image.new("RGBA", (520, 560), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([20, 20, 500, 540], fill=(255, 255, 255, 120))
            img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(30)), (px - 260, CAST_Y - 560))
        ch = _cast(role, talking, mouth, expr, "")
        bob = int(abs(math.sin(t * 9)) * 10) if (talking and talking_now) else 0
        img.alpha_composite(ch, (int(px - ch.width / 2), int(CAST_Y - ch.height - bob)))
        name = (plan.presenter.get(role) or {}).get("name", "")
        if name:
            d = ImageDraw.Draw(img)
            nf = _font(font_path, 44)
            w = nf.getlength(name) + 60
            d.rounded_rectangle([px - w / 2, CAST_Y - 40, px + w / 2, CAST_Y + 30], radius=35,
                                fill=BANNER if talking else (75, 85, 99))
            d.text((px, CAST_Y - 5), name, font=nf, fill=(255, 255, 255), anchor="mm")

    # 締め：プロフィールのリンクへの矢印（画面左下のチャンネル名のほう）
    if scene.kind == "cta":
        d = ImageDraw.Draw(img)
        bob = int(math.sin(t * 7) * 14)
        f = _font(font_path, 50)
        d.rounded_rectangle([60, 1660 + bob, 700, 1750 + bob], radius=45, fill=(255, 255, 255, 255),
                            outline=BANNER, width=6)
        d.text((380, 1705 + bob), "プロフィールのリンクへ", font=f, fill=BANNER, anchor="mm")
        d.polygon([(110, 1770 + bob), (170, 1770 + bob), (140, 1830 + bob)], fill=(255, 255, 255))
    return img


# ---------------------------------------------------------------- 効果音
SFX = {
    # 名前: ffmpeg の音を作る式
    "pop": "sine=frequency=660:sample_rate=44100:duration=0.12,afade=t=out:st=0.04:d=0.08,volume=0.35",
    "ding": ("sine=frequency=1047:sample_rate=44100:duration=0.5,afade=t=out:st=0.05:d=0.45,volume=0.3",
             "sine=frequency=1319:sample_rate=44100:duration=0.6,afade=t=out:st=0.05:d=0.55,volume=0.3"),
    "jajan": ("sine=frequency=523:sample_rate=44100:duration=0.9,afade=t=out:st=0.3:d=0.6,volume=0.25",
              "sine=frequency=659:sample_rate=44100:duration=0.9,afade=t=out:st=0.3:d=0.6,volume=0.25",
              "sine=frequency=784:sample_rate=44100:duration=0.9,afade=t=out:st=0.3:d=0.6,volume=0.25"),
    "kira": ("sine=frequency=1568:sample_rate=44100:duration=0.25,afade=t=out:st=0.05:d=0.2,volume=0.2",
             "sine=frequency=2093:sample_rate=44100:duration=0.35,afade=t=out:st=0.05:d=0.3,volume=0.2"),
}


def sfx_file(name: str, workdir: Path) -> Path | None:
    spec = SFX.get(name)
    if not spec:
        return None
    out = workdir / f"sfx_{name}.wav"
    if out.exists():
        return out
    parts = spec if isinstance(spec, tuple) else (spec,)
    if len(parts) == 1:
        cmd = ["-f", "lavfi", "-i", parts[0]]
    else:
        # ding / kira は少しずらして鳴らす、jajan は同時に鳴らす（和音）
        cmd = []
        for p in parts:
            cmd += ["-f", "lavfi", "-i", p]
        delays = "".join(
            f"[{i}]adelay={0 if name == 'jajan' else i * 120}|{0 if name == 'jajan' else i * 120}[s{i}];"
            for i in range(len(parts)))
        cmd += ["-filter_complex", delays + "".join(f"[s{i}]" for i in range(len(parts))) +
                f"amix=inputs={len(parts)}:normalize=0[o]", "-map", "[o]"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cmd, "-ac", "1", str(out)], check=True)
    return out


def sfx_for(scene: Scene) -> str | None:
    if scene.kind == "reveal":
        return "jajan"
    if scene.kind in ("beforeafter", "products") or scene.expr == "love":
        return "kira"
    if scene.kind == "item" and scene.speaker == "host":
        return "ding"
    return "pop"


# ---------------------------------------------------------------- 1シーンを動画にする
def render_scene(plan: VideoPlan, scene: Scene, font_path: str, audio: Path, dur: float, speech: float,
                 out: Path, workdir: Path, seed: int) -> None:
    base = _background(font_path, plan.header, plan.subheader)
    card = _card(plan, scene, font_path)
    label = scene.label
    badge = _badge(label, font_path) if label else None
    frames = max(1, int(round(dur * FPS)))

    sfx = sfx_file(sfx_for(scene) or "", workdir)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(audio)]
    if sfx:
        cmd += ["-i", str(sfx)]
        fc = ("[1:a]apad,aresample=44100,aformat=channel_layouts=stereo[v1];"
              "[2:a]aresample=44100,aformat=channel_layouts=stereo,apad[s1];"
              "[v1][s1]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        fc = "[1:a]apad,aresample=44100,aformat=channel_layouts=stereo[a]"
    cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(frames):
            img = _frame(i / FPS, dur, speech, base, card, badge, plan, scene, font_path, seed)
            proc.stdin.write(img.convert("RGB").tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"動画の書き出しに失敗しました: {out}")
