"""「ソラの宇宙ヤバ図鑑」の絵：キャラ（ソラ・コメット）と天体をプログラムで描く。"""
from __future__ import annotations

import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

# ---------------------------------------------------------------- キャラ
def _robot(mouth: float, blink: bool, s: int = 300) -> Image.Image:
    """宇宙ロボ「ソラ」：丸い頭のロボット。アンテナの先が光る。mouth=0〜1 で口の開き。"""
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    k = s / 300
    # アンテナ
    d.line([150 * k, 60 * k, 150 * k, 22 * k], fill=(180, 190, 210), width=int(8 * k))
    d.ellipse([136 * k, 6 * k, 164 * k, 34 * k], fill=(255, 214, 64), outline=(255, 245, 180), width=int(3 * k))
    # 体
    d.rounded_rectangle([88 * k, 210 * k, 212 * k, 292 * k], radius=int(30 * k), fill=(70, 120, 220),
                        outline=(30, 60, 140), width=int(6 * k))
    d.ellipse([132 * k, 232 * k, 168 * k, 268 * k], fill=(255, 214, 64))
    # 頭
    d.rounded_rectangle([40 * k, 56 * k, 260 * k, 220 * k], radius=int(70 * k), fill=(236, 242, 252),
                        outline=(120, 140, 180), width=int(7 * k))
    d.rounded_rectangle([66 * k, 86 * k, 234 * k, 196 * k], radius=int(50 * k), fill=(24, 34, 64))
    # 目
    for ex in (112, 188):
        if blink:
            d.line([(ex - 18) * k, 132 * k, (ex + 18) * k, 132 * k], fill=(120, 230, 255), width=int(8 * k))
        else:
            d.ellipse([(ex - 17) * k, 112 * k, (ex + 17) * k, 152 * k], fill=(120, 230, 255))
            d.ellipse([(ex - 6) * k, 118 * k, (ex + 4) * k, 130 * k], fill=(255, 255, 255))
    # 口
    h = 4 + 22 * mouth
    d.rounded_rectangle([128 * k, (170 - h / 2) * k, 172 * k, (170 + h / 2) * k], radius=int(8 * k),
                        fill=(120, 230, 255))
    # ほっぺ
    for cx in (84, 216):
        d.ellipse([(cx - 12) * k, 160 * k, (cx + 12) * k, 176 * k], fill=(255, 140, 170))
    return im


def _alien(mouth: float, blink: bool, s: int = 300) -> Image.Image:
    """宇宙人の子「コメット」：緑の丸い体に大きな目、頭に触角。"""
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    k = s / 300
    for sx in (-1, 1):  # 触角
        d.line([150 * k, 80 * k, (150 + sx * 60) * k, 22 * k], fill=(90, 190, 90), width=int(8 * k))
        d.ellipse([(150 + sx * 60 - 16) * k, 6 * k, (150 + sx * 60 + 16) * k, 38 * k], fill=(255, 120, 200))
    d.ellipse([40 * k, 60 * k, 260 * k, 290 * k], fill=(120, 220, 110), outline=(60, 150, 70), width=int(7 * k))
    # 大きな目
    if blink:
        d.arc([82 * k, 120 * k, 218 * k, 200 * k], 200, 340, fill=(20, 40, 20), width=int(9 * k))
    else:
        d.ellipse([88 * k, 104 * k, 212 * k, 200 * k], fill=(255, 255, 255), outline=(40, 80, 40), width=int(5 * k))
        d.ellipse([122 * k, 120 * k, 178 * k, 186 * k], fill=(30, 30, 60))
        d.ellipse([132 * k, 128 * k, 150 * k, 146 * k], fill=(255, 255, 255))
    # 口
    h = 3 + 26 * mouth
    d.ellipse([130 * k, (232 - h / 2) * k, 170 * k, (232 + h / 2) * k], fill=(80, 30, 50))
    for cx in (80, 220):
        d.ellipse([(cx - 14) * k, 214 * k, (cx + 14) * k, 232 * k], fill=(255, 150, 170))
    return im


@lru_cache(maxsize=64)
def character(who: str, mouth_q: int, blink: bool, size: int) -> Image.Image:
    """who = sora / comet。mouth_q = 0〜4（口の開きを5段階にしてキャッシュ）"""
    f = _robot if who == "sora" else _alien
    return f(mouth_q / 4, blink, size)


# ---------------------------------------------------------------- 天体
PALETTE = {
    "venus": [(255, 214, 140), (220, 160, 80), (250, 230, 180)],
    "neptune": [(70, 110, 230), (40, 70, 180), (120, 170, 255)],
    "uranus": [(150, 225, 230), (110, 190, 200), (190, 240, 245)],
    "jupiter": [(220, 180, 140), (180, 120, 80), (240, 220, 190)],
    "saturn": [(235, 210, 150), (200, 170, 110), (245, 230, 190)],
    "mars": [(220, 100, 60), (170, 60, 40), (240, 150, 110)],
    "earth": [(60, 120, 220), (40, 160, 90), (230, 240, 255)],
    "moon": [(200, 200, 205), (150, 150, 160), (225, 225, 230)],
    "pluto": [(210, 180, 150), (150, 120, 100), (245, 235, 220)],
    "titan": [(230, 170, 70), (190, 130, 50), (245, 200, 120)],
    "star": [(255, 120, 80), (200, 60, 40), (255, 180, 130)],
}


def _sphere(size: int, cols, bands: bool, phase: float, seed: int, spots=()) -> Image.Image:
    base = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    c1, c2, c3 = cols
    d.ellipse([0, 0, size - 1, size - 1], fill=c1)
    rng = random.Random(seed)
    if bands:
        for i in range(9):
            y = size * (0.12 + i * 0.09) + 6 * math.sin(phase + i)
            col = c2 if i % 2 else c3
            d.rectangle([0, y, size, y + size * 0.05], fill=col + (150,))
    else:
        for _ in range(14):  # まだら模様（ゆっくり流れる）
            r = rng.uniform(0.05, 0.16) * size
            x = (rng.uniform(0, 1) * size + phase * size * 0.08) % (size * 1.3) - size * 0.15
            y = rng.uniform(0.15, 0.85) * size
            d.ellipse([x - r, y - r * 0.7, x + r, y + r * 0.7], fill=(c2 if rng.random() < .6 else c3) + (170,))
    for (sx, sy, sr, col) in spots:
        d.ellipse([sx * size - sr * size, sy * size - sr * size * 0.6, sx * size + sr * size, sy * size + sr * size * 0.6],
                  fill=col)
    base = base.filter(ImageFilter.GaussianBlur(size * 0.01))
    # 丸く切り抜いて、立体っぽい影
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
    shade = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for i in range(30):
        a = int(6 * i)
        off = size * (0.30 + i * 0.012)
        sd.ellipse([off, off * 0.6, size + off, size + off * 0.6], fill=(0, 0, 20, min(170, a)))
    shade = shade.filter(ImageFilter.GaussianBlur(size * 0.06))
    out = Image.alpha_composite(base, shade)
    hl = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(hl).ellipse([size * .18, size * .12, size * .48, size * .38], fill=(255, 255, 255, 70))
    out = Image.alpha_composite(out, hl.filter(ImageFilter.GaussianBlur(size * 0.05)))
    out.putalpha(Image.composite(out.getchannel("A"), Image.new("L", (size, size), 0), mask))
    return out


def _glow(img: Image.Image, color, radius: float, alpha: int = 120) -> Image.Image:
    w, h = img.size
    pad = int(radius * 2)
    canvas = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    g = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(g).ellipse([pad * 0.6, pad * 0.6, w + pad * 1.4, h + pad * 1.4], fill=color + (alpha,))
    canvas = Image.alpha_composite(canvas, g.filter(ImageFilter.GaussianBlur(radius)))
    canvas.alpha_composite(img, (pad, pad))
    return canvas


def body(kind: str, size: int, t: float = 0.0) -> Image.Image:
    """天体の絵。kind: sun / blackhole / saturn / jupiter / earth / moon / mars / venus / neptune / uranus /
    pluto / titan / star / iss / lightning / water / meteor / galaxy"""
    phase = t * 0.6
    if kind == "sun":
        s = _sphere(size, [(255, 200, 60), (255, 150, 30), (255, 230, 120)], False, phase, 1)
        return _glow(s, (255, 170, 40), size * 0.18)
    if kind == "star":
        s = _sphere(size, PALETTE["star"], False, phase, 2)
        return _glow(s, (255, 110, 70), size * 0.2)
    if kind == "blackhole":
        im = Image.new("RGBA", (int(size * 1.6), int(size * 1.6)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        c = im.width / 2
        for i in range(40):  # 回る光の円盤
            a = phase * 2 + i * 0.4
            r = size * (0.55 + 0.25 * (i % 5) / 5)
            col = (255, 180 - i * 2, 60 + i, 200)
            d.arc([c - r, c - r * 0.35, c + r, c + r * 0.35], math.degrees(a), math.degrees(a) + 40, fill=col,
                  width=max(2, int(size * 0.02)))
        im = im.filter(ImageFilter.GaussianBlur(size * 0.01))
        d = ImageDraw.Draw(im)
        d.ellipse([c - size * 0.33, c - size * 0.33, c + size * 0.33, c + size * 0.33], fill=(0, 0, 0, 255),
                  outline=(255, 200, 120, 230), width=max(2, int(size * 0.015)))
        return im
    if kind == "saturn":
        s = _sphere(size, PALETTE["saturn"], True, phase, 3)
        im = Image.new("RGBA", (int(size * 2.0), int(size * 1.3)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        cx, cy = im.width / 2, im.height / 2
        ring = [cx - size * 0.95, cy - size * 0.25, cx + size * 0.95, cy + size * 0.25]
        d.ellipse(ring, outline=(230, 210, 160, 230), width=int(size * 0.07))
        im.alpha_composite(s, (int(cx - size / 2), int(cy - size / 2)))
        d = ImageDraw.Draw(im)
        d.arc(ring, 0, 180, fill=(240, 220, 170, 255), width=int(size * 0.07))  # 手前の輪
        return im
    if kind == "jupiter":
        return _sphere(size, PALETTE["jupiter"], True, phase, 4, spots=[(0.62, 0.64, 0.10, (190, 70, 50, 230))])
    if kind == "earth":
        return _glow(_sphere(size, PALETTE["earth"], False, phase, 5), (90, 160, 255), size * 0.06)
    if kind == "moon":
        s = _sphere(size, PALETTE["moon"], False, phase * 0.2, 6)
        d = ImageDraw.Draw(s)
        rng = random.Random(7)
        for _ in range(9):
            r = rng.uniform(0.04, 0.09) * size
            x, y = rng.uniform(0.2, 0.8) * size, rng.uniform(0.2, 0.8) * size
            d.ellipse([x - r, y - r, x + r, y + r], fill=(160, 160, 168, 200), outline=(130, 130, 140, 220), width=2)
        return s
    if kind == "pluto":
        return _sphere(size, PALETTE["pluto"], False, phase * 0.3, 8,
                       spots=[(0.42, 0.55, 0.13, (250, 240, 230, 240)), (0.58, 0.55, 0.13, (250, 240, 230, 240))])
    if kind in PALETTE:
        return _sphere(size, PALETTE[kind], kind in ("venus", "neptune", "uranus", "titan"), phase,
                       hash(kind) % 100)
    if kind == "galaxy":
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        rng = random.Random(9)
        c = size / 2
        for i in range(900):
            arm = i % 2
            r = rng.random() ** 0.6 * size * 0.48
            a = r / size * 9 + arm * math.pi + phase * 0.5 + rng.gauss(0, 0.25)
            x, y = c + r * math.cos(a), c + r * math.sin(a) * 0.55
            v = 255 - int(r / size * 300)
            d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(max(120, v), max(120, v), 255, 220))
        return _glow(im.filter(ImageFilter.GaussianBlur(1)), (150, 130, 255), size * 0.05, 40)
    if kind == "lightning":
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        pts = [(size * .55, 0), (size * .35, size * .45), (size * .52, size * .45), (size * .38, size)]
        d.line(pts, fill=(255, 255, 160, 255), width=int(size * 0.06), joint="curve")
        return _glow(im, (255, 240, 120), size * 0.08, 35)
    if kind == "water":
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse([size * .2, size * .35, size * .8, size * .95], fill=(90, 170, 255, 255))
        d.polygon([(size * .5, size * .02), (size * .23, size * .55), (size * .77, size * .55)], fill=(90, 170, 255, 255))
        d.ellipse([size * .32, size * .55, size * .45, size * .7], fill=(220, 240, 255, 200))
        return im
    if kind == "meteor":
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for i in range(20):
            d.line([size * .2 + i * 6, size * .2 + i * 6, size * .75, size * .75], fill=(255, 200 - i * 6, 100, 30 + i * 8),
                   width=int(size * 0.02 + i))
        d.ellipse([size * .65, size * .65, size * .85, size * .85], fill=(170, 140, 120, 255))
        return _glow(im, (255, 160, 80), size * 0.05, 30)
    if kind == "iss":
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        c = size / 2
        d.rectangle([c - size * .08, c - size * .06, c + size * .08, c + size * .06], fill=(220, 220, 230))
        d.line([c - size * .45, c, c + size * .45, c], fill=(200, 200, 210), width=int(size * .02))
        for sx in (-1, 1):
            for k in (0.18, 0.34):
                x = c + sx * size * k
                d.rectangle([x - size * .06, c - size * .2, x + size * .06, c + size * .2], fill=(60, 90, 170),
                            outline=(150, 180, 240), width=2)
        return im
    return _sphere(size, PALETTE["moon"], False, phase, 0)


# ---------------------------------------------------------------- 背景の星
class Starfield:
    def __init__(self, w: int, h: int, seed: int = 0, n: int = 260):
        rng = random.Random(seed)
        self.w, self.h = w, h
        self.stars = [(rng.uniform(0, w), rng.uniform(0, h), rng.choice((1, 1, 1, 2, 2, 3)), rng.uniform(0, 6.28),
                       rng.choice((0.3, 0.6, 1.0))) for _ in range(n)]
        g = Image.new("RGB", (w, h))
        gd = ImageDraw.Draw(g)
        top, bot = (8, 10, 36), (30, 12, 60)
        for y in range(h):
            k = y / h
            gd.line([0, y, w, y], fill=tuple(int(a + (b - a) * k) for a, b in zip(top, bot)))
        neb = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        nd = ImageDraw.Draw(neb)
        for _ in range(5):
            r = rng.uniform(250, 520)
            x, y = rng.uniform(0, w), rng.uniform(0, h)
            nd.ellipse([x - r, y - r, x + r, y + r], fill=rng.choice([(120, 60, 200, 60), (40, 120, 220, 55),
                                                                         (220, 70, 160, 45)]))
        self.base = Image.alpha_composite(g.convert("RGBA"), neb.filter(ImageFilter.GaussianBlur(120))).convert("RGB")

    def draw(self, t: float) -> Image.Image:
        im = self.base.copy()
        d = ImageDraw.Draw(im)
        for x, y, r, ph, sp in self.stars:
            yy = (y + t * 12 * sp) % self.h  # 奥の星ほどゆっくり流れる
            a = 0.55 + 0.45 * math.sin(t * 2.2 + ph)
            v = int(255 * a)
            d.ellipse([x - r, yy - r, x + r, yy + r], fill=(v, v, min(255, v + 20)))
        return im
