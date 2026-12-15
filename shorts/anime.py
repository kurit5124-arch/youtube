"""アニメ風の動く画面（みんなの裁判用）。

1 フレームずつ描いて ffmpeg に流し込む。
- キャラクター（絵文字のステッカー）が声の大きさに合わせて弾む＝しゃべっているように見える
- 吹き出しの文字が 1 文字ずつ出る
- 集中線・ポップイン・画面の揺れ・「勝訴」のハンコなど、マンガ／アニメの演出
"""
from __future__ import annotations

import math
import random
import re
from functools import lru_cache
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import illust
from .models import Scene, VideoPlan
from .render import FPS, H, W, emoji_image, wrap

# (背景の色1, 背景の色2, 集中線の色, アクセント)
THEMES = [
    ((255, 214, 92), (255, 140, 66), (255, 246, 214), (230, 57, 70)),
    ((120, 214, 255), (88, 120, 255), (224, 244, 255), (255, 92, 141)),
    ((255, 170, 205), (190, 110, 255), (255, 232, 245), (60, 60, 200)),
    ((160, 235, 170), (40, 170, 140), (232, 255, 236), (255, 120, 40)),
    ((70, 86, 160), (26, 34, 80), (96, 114, 194), (240, 186, 50)),   # 4: チャンネルの色（紺と金）
]
INK = (24, 24, 32)
RED = (230, 57, 70)
BLUE = (40, 110, 230)


# ---------------------------------------------------------------- 小道具
def _ease_back(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _ease_in_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _ease_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def envelope(audio: Path, frames: int) -> np.ndarray:
    """音声の大きさ（0〜1）をフレームごとに返す。口パク代わりの弾みに使う。"""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(audio), "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    hop = 16000 // FPS
    env = np.array([np.sqrt(np.mean(x[i * hop:(i + 1) * hop] ** 2)) if i * hop < len(x) else 0.0
                    for i in range(frames)])
    if env.max() > 0:
        env = env / env.max()
    return np.convolve(env, np.ones(3) / 3, mode="same")


def sticker(text: str, height: int) -> Image.Image | None:
    """絵文字を白フチ＋影つきのステッカーにする。"""
    im = emoji_image(text, height)
    if im is None:
        return None
    pad = 24
    base = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
    base.alpha_composite(im, (pad, pad))
    a = base.getchannel("A").filter(ImageFilter.MaxFilter(17))
    out = Image.new("RGBA", base.size, (0, 0, 0, 0))
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 90))
    shadow.putalpha(a.filter(ImageFilter.GaussianBlur(6)).point(lambda v: v * 0.45))
    out.alpha_composite(shadow, (6, 10))
    white = Image.new("RGBA", base.size, (255, 255, 255, 255))
    white.putalpha(a)
    out.alpha_composite(white)
    out.alpha_composite(base)
    return out


def _paste_scaled(img: Image.Image, im: Image.Image, cx: float, cy: float, sx: float, sy: float | None = None,
                  angle: float = 0.0) -> None:
    sy = sx if sy is None else sy
    if sx <= 0.01 or sy <= 0.01:
        return
    w, h = max(1, int(im.width * sx)), max(1, int(im.height * sy))
    t = im.resize((w, h), Image.BILINEAR)
    if angle:
        t = t.rotate(angle, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(t, (int(cx - t.width / 2), int(cy - t.height / 2)))


def _outlined(d: ImageDraw.ImageDraw, xy, text, font, fill=(255, 255, 255), stroke=INK, width=10, anchor="mm"):
    d.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=width, stroke_fill=stroke)


def _speed_lines(theme, seed: int, strength: float) -> Image.Image:
    """集中線の背景。"""
    c1, c2, line, _ = theme
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(0, H, 4):
        t = y / H
        d.rectangle([0, y, W, y + 4], fill=tuple(int(a + (b - a) * t) for a, b in zip(c1, c2)))
    rng = random.Random(seed)
    cx, cy = W / 2, H * 0.42
    r = 2400
    n = 90
    for i in range(n):
        a = (i + rng.random() * 0.6) / n * 2 * math.pi
        w = rng.uniform(0.004, 0.018) * strength
        inner = rng.uniform(300, 520)
        pts = [(cx + math.cos(a - w) * r, cy + math.sin(a - w) * r),
               (cx + math.cos(a + w) * r, cy + math.sin(a + w) * r),
               (cx + math.cos(a) * inner, cy + math.sin(a) * inner)]
        d.polygon(pts, fill=line)
    # スクリーントーン風のドット
    tone = Image.new("L", (W, H), 0)
    td = ImageDraw.Draw(tone)
    for y in range(0, H, 28):
        for x in range((y // 28 % 2) * 14, W, 28):
            td.ellipse([x - 3, y - 3, x + 3, y + 3], fill=40)
    img.paste(Image.new("RGB", (W, H), (255, 255, 255)), (0, 0), tone)
    return img


def _bubble(d: ImageDraw.ImageDraw, box, tail_to=None, fill=(255, 255, 255), outline=INK):
    x0, y0, x1, y1 = box
    if tail_to:
        tx, ty = tail_to
        mx = min(max(tx, x0 + 90), x1 - 90)
        base_y = y1 if ty > y1 else y0
        d.polygon([(mx - 45, base_y), (mx + 45, base_y), (tx, ty)], fill=fill, outline=outline, width=8)
    d.rounded_rectangle(box, radius=56, fill=fill, outline=outline, width=8)
    if tail_to:  # しっぽと吹き出しのつなぎ目の線を消す
        tx, ty = tail_to
        mx = min(max(tx, x0 + 90), x1 - 90)
        base_y = y1 if ty > y1 else y0
        d.line([(mx - 37, base_y), (mx + 37, base_y)], fill=fill, width=12)


_PUNCT = set("、。，．！？!?「」『』（）()・…ー〜 　\n")
_SMALL = set("ゃゅょっぁぃぅぇぉャュョッァィゥェォ")


def _read_weight(ch: str) -> float:
    """1 文字を読み上げるのにかかるおおよその長さ（かな 1 文字 = 1）。"""
    if ch in _PUNCT:
        return 0.0
    if ch in _SMALL:
        return 0.5
    if "\u4e00" <= ch <= "\u9fff" or ch == "々":
        return 1.8   # 漢字は 2 音くらい
    if ch.isdigit():
        return 1.3
    if ch.isascii():
        return 1.2
    return 1.0


HIGHLIGHT = (222, 38, 38)
KEYWORDS = ("違憲", "合憲", "無罪", "有罪", "逆転", "賠償", "死刑", "差別", "最高裁", "違法", "罰金", "無期懲役")
_NUMS = set("0123456789０１２３４５６７８９,.，．%％")
_UNITS = set("万億千円年月日歳人件倍か分秒")


def _highlight_mask(line: str) -> list[bool]:
    """赤くする文字（数字＋単位、キーワード）。"""
    m = [False] * len(line)
    i = 0
    while i < len(line):
        if line[i] in _NUMS and line[i] not in ",.，．":
            j = i
            while j < len(line) and (line[j] in _NUMS or (j > i and line[j] in _UNITS)):
                j += 1
            for k in range(i, j):
                m[k] = True
            i = j
            continue
        i += 1
    for kw in KEYWORDS:
        start = line.find(kw)
        while start >= 0:
            for k in range(start, start + len(kw)):
                m[k] = True
            start = line.find(kw, start + 1)
    return m


class _TextBlock:
    """吹き出しの中の文字（1 文字ずつ表示）。"""

    def __init__(self, text: str, font_path: str, max_w: int, max_h: int, start: int = 78, minimum: int = 40):
        size = start
        while True:
            self.font = ImageFont.truetype(font_path, size)
            self.lines = wrap(text, self.font, max_w)
            self.lh = int(size * 1.32)
            if len(self.lines) * self.lh <= max_h or size <= minimum:
                break
            size -= 4
        self.total = sum(len(s) for s in self.lines)
        w = np.cumsum([_read_weight(c) for c in "".join(self.lines)]) if self.total else np.zeros(0)
        self._cum = w / w[-1] if self.total and w[-1] > 0 else np.linspace(0, 1, self.total)

    def shown_at(self, progress: float) -> int:
        """読み上げの進み具合（0〜1）に合わせて、何文字目まで出すか。"""
        if progress >= 0.999:
            return self.total
        return int(np.searchsorted(self._cum, progress, side="right"))

    @property
    def height(self) -> int:
        return len(self.lines) * self.lh

    def draw(self, d, cx: float, top: float, shown: int, fill=INK):
        left_n = shown
        y = top + self.lh / 2
        for ln in self.lines:
            part = ln[:max(0, left_n)]
            left_n -= len(ln)
            # 行の位置は全文で決めておき、文字が増えても左右に動かないようにする
            x0 = cx - self.font.getlength(ln) / 2
            mask = _highlight_mask(ln)
            k = 0
            while k < len(part):  # 数字やキーワードは赤く（音なしで見ても要点が伝わる）
                j = k
                while j < len(part) and mask[j] == mask[k]:
                    j += 1
                d.text((x0 + self.font.getlength(ln[:k]), y), part[k:j], font=self.font,
                       fill=HIGHLIGHT if mask[k] else fill, anchor="lm")
                k = j
            y += self.lh


# ---------------------------------------------------------------- 立ち絵
class Character:
    """ナレーター（ずんだもん など）の立ち絵。口を閉じた絵と開いた絵があれば口パクする。"""

    def __init__(self, cc: dict):
        self.height = int(cc.get("height", 600))
        self.closed = self._load(cc.get("image"))
        self.open = self._load(cc.get("mouth_open")) or self.closed
        self.flip = bool(cc.get("flip", False))

    def _load(self, path: str | None) -> Image.Image | None:
        if not path or not Path(path).exists():
            return None
        im = Image.open(path).convert("RGBA")
        box = im.getbbox()
        im = im.crop(box) if box else im
        im = im.resize((max(1, round(im.width * self.height / im.height)), self.height), Image.LANCZOS)
        return im

    @property
    def ok(self) -> bool:
        return self.closed is not None

    def draw(self, img: Image.Image, t: float, env: float, enter: float = 1.0) -> None:
        im = self.open if env > 0.28 else self.closed
        if self.flip:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        # 立ち絵は画面の右下。下の方はショートの文字と重なるので少し下にはみ出させる
        breathe = math.sin(t * 2.4) * 6
        x = W - im.width * 0.78 + (1 - _ease_out(enter)) * 500
        y = H - self.height + 120 - breathe - env * 10
        img.alpha_composite(im, (int(x), int(y)))


_CHAR_CACHE: dict[str, Character] = {}


def character(cfg: dict) -> Character | None:
    cc = cfg.get("character") or {}
    if not cc.get("enabled", True) or not cc.get("image"):
        return None
    key = repr(sorted(cc.items()))
    if key not in _CHAR_CACHE:
        _CHAR_CACHE[key] = Character(cc)
    ch = _CHAR_CACHE[key]
    return ch if ch.ok else None


# ---------------------------------------------------------------- 1 場面ぶんの描画
EMOTION_FX = {"❗", "💦", "💢", "😢", "😭", "❓", "‼️", "😡", "😱", "✨"}


def _camera(img: Image.Image, z: float, cx: float, cy: float) -> Image.Image:
    """(cx, cy) を中心に z 倍に寄った絵（はみ出さないように中心をずらす）。"""
    if z <= 1.001:
        return img
    cw, ch = W / z, H / z
    x0 = min(max(cx - cw / 2, 0), W - cw)
    y0 = min(max(cy - ch / 2, 0), H - ch)
    return img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))


def _drop(d, x, y, r, fill, alpha=255):
    d.polygon([(x, y - r * 1.8), (x - r * 0.95, y - r * 0.2), (x + r * 0.95, y - r * 0.2)], fill=fill + (alpha,))
    d.ellipse([x - r, y - r, x + r, y + r], fill=fill + (alpha,), outline=INK + (alpha,), width=max(2, int(r / 6)))


def _marks(img: Image.Image, expr: str, hx: float, hy: float, r: float, t: float) -> bool:
    """マンガの感情記号（怒りマーク・汗・ガーン線・どんより線・キラキラ）を動かして描く。描いたら True。"""
    if expr not in ("angry", "worried", "shock", "sad", "happy"):
        return False
    size = int(r * 4.6)
    ox, oy = int(hx - size / 2), int(hy - size / 2)
    hx, hy = hx - ox, hy - oy
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    lw = max(4, int(r / 14))
    if expr == "angry":  # 脈打つ怒りマーク
        p = 1 + 0.25 * abs(math.sin(t * 7))
        x, y, s = hx + r * 0.78, hy - r * 0.78, r * 0.32 * p
        for ang in (45, 135, 225, 315):
            a = math.radians(ang)
            ax, ay = x + math.cos(a) * s * 0.55, y + math.sin(a) * s * 0.55
            d.arc([ax - s * 0.5, ay - s * 0.5, ax + s * 0.5, ay + s * 0.5], ang + 90, ang + 270,
                  fill=(230, 40, 50, 255), width=lw + 3)
    elif expr == "worried":  # こめかみから流れる汗
        for n in range(2):
            u = (t * 0.9 + n * 0.5) % 1.0
            al = int(255 * min(1.0, (1 - u) * 2.5))
            _drop(d, hx + r * (1.02 - n * 2.04), hy - r * 0.45 + u * r * 0.7, r * 0.11, (120, 190, 255), al)
    elif expr == "shock":  # 頭のまわりのギザギザ線
        flick = 1 + 0.18 * math.sin(t * 30)
        for n in range(7):
            a = math.radians(-160 + n * 23.3)
            r0, r1 = r * 1.15, r * (1.15 + 0.38 * flick)
            d.line([(hx + math.cos(a) * r0, hy + math.sin(a) * r0), (hx + math.cos(a) * r1, hy + math.sin(a) * r1)],
                   fill=INK + (255,), width=lw + 2)
    elif expr == "sad":  # どんより線と落ちる涙
        for n in range(5):
            x = hx - r * 0.7 + n * r * 0.35
            pts = [(x + math.sin(t * 4 + n + yy * 0.05) * r * 0.05, hy - r * 1.55 + yy) for yy in range(0, int(r * 0.6), 6)]
            if len(pts) > 1:
                d.line(pts, fill=(120, 90, 190, 170), width=lw)
        for n in range(2):
            u = (t * 1.2 + n * 0.5) % 1.0
            _drop(d, hx + (-0.36 if n == 0 else 0.36) * r, hy + r * 0.3 + u * r * 0.9, r * 0.08, (110, 180, 255),
                  int(255 * (1 - u)))
    elif expr == "happy":  # まわるキラキラ
        for n in range(3):
            a = t * 1.6 + n * 2.1
            x, y = hx + math.cos(a) * r * 1.3, hy - r * 0.5 + math.sin(a) * r * 0.5
            s = r * 0.16 * (0.7 + 0.3 * math.sin(t * 9 + n))
            d.polygon([(x, y - s), (x + s * 0.28, y - s * 0.28), (x + s, y), (x + s * 0.28, y + s * 0.28),
                       (x, y + s), (x - s * 0.28, y + s * 0.28), (x - s, y), (x - s * 0.28, y - s * 0.28)],
                      fill=(255, 214, 60, 255), outline=INK + (255,))
    _composite_clipped(img, layer, ox, oy)
    return True


def _composite_clipped(img: Image.Image, layer: Image.Image, x: int, y: int) -> None:
    """画面の外にはみ出していても重ねられる alpha_composite。"""
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(layer.width, img.width - x), min(layer.height, img.height - y)
    if sx1 > sx0 and sy1 > sy0:
        img.alpha_composite(layer.crop((sx0, sy0, sx1, sy1)), (x + sx0, y + sy0))


@lru_cache(maxsize=512)
def _glyph(ch: str, font_path: str, size: int, color: tuple) -> Image.Image:
    """縁どりした 1 文字の画像（大きな文字を 1 文字ずつ動かすため）。"""
    f = ImageFont.truetype(font_path, size)
    pad = 24
    w = int(f.getlength(ch)) + pad * 2
    im = Image.new("RGBA", (max(w, 10), size + pad * 2 + 20), (0, 0, 0, 0))
    _outlined(ImageDraw.Draw(im), (im.width / 2, im.height / 2), ch, f, fill=color, stroke=(255, 255, 255), width=16)
    return im


def _transition(out: Image.Image, q: float, kind: str, theme) -> Image.Image:
    """場面の切り替え（q: 0→1）。毎回同じにならないよう 5 種類を順番に使う。"""
    if kind == "slide":
        moved = Image.new("RGB", (W, H), theme[1])
        moved.paste(out, (int((1 - q) * W * 0.6), 0))
        return moved
    if kind == "flash":
        return Image.blend(Image.new("RGB", (W, H), (255, 255, 255)), out, q)
    if kind == "zoom":
        zz = 1.25 - 0.25 * q
        zw, zh = int(W * zz), int(H * zz)
        return out.resize((zw, zh), Image.BILINEAR).crop(((zw - W) // 2, (zh - H) // 2, (zw - W) // 2 + W, (zh - H) // 2 + H))
    cover = Image.new("RGB", (W, H), theme[1])
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    if kind == "iris":  # 丸く開いていく
        r = q * 1.15 * math.hypot(W, H) / 2
        md.ellipse([W / 2 - r, H / 2 - r, W / 2 + r, H / 2 + r], fill=255)
        res = Image.composite(out, cover, mask)
        ImageDraw.Draw(res).ellipse([W / 2 - r, H / 2 - r, W / 2 + r, H / 2 + r], outline=theme[3], width=18)
        return res
    # wipe: 斜めの金色の帯が通りすぎる
    edge = -700 + q * (W + 1400)
    md.polygon([(edge + 350, 0), (W + 400, 0), (W + 400, H), (edge - 350, H)], fill=255)
    res = Image.composite(cover, out, mask)
    ImageDraw.Draw(res).polygon([(edge + 350, 0), (edge + 420, 0), (edge - 280, H), (edge - 350, H)], fill=theme[3])
    return res


class SceneAnimator:
    def _typed(self, b: "_TextBlock", t: float, delay: float = 0.15) -> int:
        if self.progress is not None:
            # 字幕は声より少しだけ先に出すと読みやすい（0.15 秒）
            i = min(int((t + 0.15) * FPS), len(self.progress) - 1)
            return b.shown_at(float(self.progress[i]))
        return int(b.total * min(1.0, max(0.0, (t - delay) / self.type_until)))

    def __init__(self, plan: VideoPlan, scene: Scene, idx: int, total: int, font_path: str, dur: float,
                 narrator: Character | None = None, env=None):
        self.plan, self.s, self.idx, self.total, self.fp, self.dur = plan, scene, idx, total, font_path, dur
        self.narrator = narrator
        rng = random.Random(plan.seed)
        pick = rng.randrange(4)
        self.theme = THEMES[plan.palette] if plan.palette is not None and plan.palette < len(THEMES) else THEMES[pick]
        self.mascot_on = bool(getattr(plan, "palette", None) == 4)  # チャンネルの色のときはハンケツくんも出す
        strong = scene.kind in ("hook", "verdict") or scene.reveal
        self.bgs = [_speed_lines(self.theme, plan.seed * 100 + idx * 7 + k, 1.6 if strong else 1.0)
                    for k in range(3)]
        self.f = lambda n: ImageFont.truetype(font_path, n)  # noqa: E731
        self.role = "left" if "原告" in scene.label else "right" if "被告" in scene.label else "center"
        big = 300 if scene.kind in ("hook", "outro") else 250
        self.char = sticker(scene.emoji, big) if scene.emoji else None
        text = scene.text.strip("「」")
        if scene.choices:
            self.block = _TextBlock(text, font_path, 780, 220, start=70)
        elif scene.kind in ("hook", "outro"):
            self.block = None
        else:
            self.block = _TextBlock(text, font_path, 800, 320 if narrator else 380, start=76)
        self.type_until = max(0.6, (dur - 0.4) * 0.75)  # 声の情報が無いとき、この秒数で全文が出る
        self.progress = None
        if env is not None and len(env):
            voiced = (np.asarray(env) > 0.1).astype(float)
            if voiced.sum() > 0:
                self.progress = np.cumsum(voiced) / voiced.sum()
        self.art = scene.art or {}
        if self.art:
            self.bg_art, self.front_art = illust.background(self.art.get("bg", "home"), plan.seed)
            self.cast = self.art.get("cast", [])
            self.fx = {k: sticker(c["fx"], 120) for k, c in enumerate(self.cast) if c.get("fx")}
            self.block = _TextBlock(scene.text.strip("「」"), font_path, 840, 320, start=66) if scene.text else None

    def _header(self, d):
        _outlined(d, (W // 2, 250), self.plan.header, self.f(96), fill=(255, 255, 255), width=12)
        tag = self.plan.subheader
        tf = self.f(54)
        tw = tf.getlength(tag) + 70
        d.rounded_rectangle([W / 2 - tw / 2, 330, W / 2 + tw / 2, 410], radius=40, fill=INK)
        d.text((W // 2, 370), tag, font=tf, fill=(255, 255, 255), anchor="mm")

    def _label(self, img, t):
        if not self.s.label or self.s.kind == "hook":
            return
        col = RED if self.role == "left" else BLUE if self.role == "right" else self.theme[3]
        f = self.f(62)
        w = int(f.getlength(self.s.label) + 80)
        tag = Image.new("RGBA", (w + 20, 120), (0, 0, 0, 0))
        td = ImageDraw.Draw(tag)
        td.rectangle([14, 18, w + 14, 108], fill=INK)
        td.rectangle([4, 8, w + 4, 98], fill=col)
        light = (col[0] * 299 + col[1] * 587 + col[2] * 114) / 1000 > 170
        td.text((w // 2 + 4, 53), self.s.label, font=f, fill=INK if light else (255, 255, 255), anchor="mm")
        k = _ease_back(t / 0.3)
        x = {"left": 60 + w / 2, "right": W - 60 - w / 2}.get(self.role, W / 2)
        _paste_scaled(img, tag, x - (1 - k) * (600 if self.role == "left" else -600 if self.role == "right" else 0),
                      500, 1.0, angle=-4 if self.role != "right" else 4)

    # --- イラストの場面
    def _stage(self, t: float, talk: float, speaker, enter_anim: bool = True) -> Image.Image:
        """背景＋人物の「引きの絵」。人物は横から跳ねて登場し、表情に合わせた身ぶりとマンガ記号で動く。"""
        img = self.bg_art.copy()
        for k, c in enumerate(self.cast):
            # 登場：跳ねずに、歩いて入ってくる（0.75 秒、ゆっくり止まる）
            q = 1.0 if (self.idx == 0 or not enter_anim) else min(1.0, max(0.0, (t - k * 0.15) / 0.75))
            if q <= 0:
                continue
            im = self._person_img(c, k, t, talk, speaker)
            sc = float(c.get("scale", 1.0))
            spk = speaker == k
            expr = c.get("expr", "neutral")
            # 呼吸（胸がふくらむ程度）と、しゃべるときの小さなうなずき
            breathe = math.sin(t * 1.6 + k * 1.9) * 0.006
            nod = talk * spk
            sx = sc * (1 - breathe * 0.4)
            sy = sc * (1 + breathe - 0.008 * nod)
            side = -1 if c.get("x", 0.5) < 0.5 else 1
            e = _ease_in_out(q)
            walking = q < 1
            step = abs(math.sin(q * math.pi * 3)) * 14 if walking else 0  # 足を運ぶたびに少し上下
            hop = step + nod * 6 + math.sin(t * 1.1 + k * 2.3) * 2.5
            # 重心移動：ゆっくり左右に体が揺れる。歩くときは進む方向へ前かがみ
            lean = math.sin(t * 0.9 + k * 1.7) * 1.2 + nod * math.sin(t * 7) * 1.0
            if walking:
                lean += -side * 4 * math.sin(math.pi * q)
            # 驚きは小さくのけぞってから戻る、怒りは前に踏み込む
            react = 0.0
            if expr == "shock":
                r = min(1.0, t / 0.6)
                react = side * 26 * math.sin(math.pi * r) * (1 - r * 0.3)
                lean += side * 5 * math.sin(math.pi * r)
            elif expr == "angry":
                r = min(1.0, t / 0.8)
                react = -side * 18 * math.sin(math.pi * r)
            elif expr == "sad":
                sy *= 0.99
            cx = c.get("x", 0.5) * W + react + (1 - e) * side * 520
            feet = c.get("y", illust.FLOOR_Y)
            w, h = int(im.width * sx), int(im.height * sy)
            if w < 2 or h < 2:
                continue
            body = int(400 * sc)
            img.alpha_composite(illust.shadow(int(body * 0.7)), (int(cx - body * 0.35), int(feet - 30)))
            pim = im.resize((w, h), Image.BILINEAR)
            if abs(lean) > 0.05:  # 足もとを軸に体を傾ける
                pim = pim.rotate(lean, resample=Image.BILINEAR, center=(w / 2, h - 10))
            img.alpha_composite(pim, (int(cx - w / 2), int(feet - h - hop)))
            hx, hy = cx, feet - h - hop + illust.HEAD[1] * sy
            drew = _marks(img, expr, hx, hy, 140 * sc, t + k * 0.37)
            fx = self.fx.get(k)
            if fx is not None and not (drew and c.get("fx") in EMOTION_FX):
                _paste_scaled(img, fx, cx + body * 0.38, feet - h - hop + 60 + math.sin(t * 2.5) * 6, 0.9)
        # 法廷の机は裁判官だけのときに置く（原告などが机に隠れて見えなくならないように）
        if self.front_art is not None and (self.art.get("bg") != "courtroom" or
                                           (self.cast and all(c.get("who") == "judge" for c in self.cast))):
            img.alpha_composite(self.front_art)
        return img

    def _camera_stage(self, img: Image.Image, t: float, speaker) -> Image.Image:
        """引きの絵だけをカメラで動かす（字幕などの文字は動かさない）。

        しゃべっている人がいれば、その人にゆっくり寄る。いなければ左右にゆっくり流す。
        """
        if self.idx == 0:
            return _camera(img, 1.0 + 0.04 * min(1.0, t / max(self.dur, 0.1)), W / 2, H / 2 + 200)
        if speaker is not None and speaker < len(self.cast):
            q = _ease_out((t - 0.3) / 1.2)
            tx = self.cast[speaker].get("x", 0.5) * W
            z = 1.0 + 0.12 * q
            return _camera(img, z, W / 2 + (tx - W / 2) * q, H / 2 + 280 * q)
        u = min(1.0, t / max(self.dur, 0.1))
        d = 1 if self.idx % 2 else -1
        return _camera(img, 1.07, W / 2 + d * (u - 0.5) * 70, H / 2 + 120)

    # --- いろいろなカット（伸びている漫画動画チャンネルのように、場面ごとに見せ方を変える）
    def _shot(self) -> str:
        if self.art.get("shot"):
            return self.art["shot"]
        if self.idx == 0 or self.art.get("recon") or not self.mascot_on:
            return "wide"
        scenes = self.plan.scenes
        if self.art.get("bg") == "courtroom":
            n = sum(1 for s in scenes[:self.idx] if (s.art or {}).get("bg") == "courtroom")
            return "document" if n % 2 == 1 else "wide"
        if not self.cast:
            return "wide"
        k = sum(1 for s in scenes[1:self.idx] if s.art and (s.art or {}).get("bg") != "courtroom"
                and not (s.art or {}).get("recon"))
        return ("closeup", "panels", "wide")[k % 3]

    def _person_img(self, c: dict, k: int, t: float, talk: float, speaker) -> Image.Image:
        expr = c.get("expr", "neutral")
        pose = c.get("pose")
        if pose is None:
            pose = "talk" if speaker == k and expr in ("neutral", "serious") else illust.POSE_OF_EXPR.get(expr, "idle")
        # 腕の動きは 16 コマでなめらかに。速さも人の身ぶりに近いゆっくりめ
        speed = {"talk": 0.9, "fist": 1.8, "shock": 1.3, "cheer": 1.1}.get(pose, 0.45)
        ph = int((t + k * 0.4) * speed * 16) % 16
        im = illust.person(c.get("who", "man"), expr, speaker == k and talk > 0.25,
                           (t + k * 1.3) % 3.4 < 0.12, bool(c.get("bike")), pose, ph)
        return im.transpose(Image.FLIP_LEFT_RIGHT) if c.get("flip") else im

    def _shot_closeup(self, i: int, t: float, talk: float, speaker) -> Image.Image:
        """しゃべっている人の顔のアップ。背景は集中線。"""
        img = self.bgs[(i // 3) % 3].convert("RGBA")
        k = speaker if speaker is not None and speaker < len(self.cast) else 0
        c = self.cast[k]
        im = self._person_img(c, k, t, talk, speaker)
        sc = 2.05 * (1 + 0.15 * (1 - _ease_out(t / 0.25)))
        hop = talk * 8 + illust.bob(t, k)
        w, h = int(im.width * sc), int(im.height * sc)
        fcx, fcy = W / 2, 1380
        img.alpha_composite(im.resize((w, h), Image.BILINEAR),
                            (int(fcx - illust.HEAD[0] * sc), int(fcy - illust.HEAD[1] * sc - hop)))
        drew = _marks(img, c.get("expr", "neutral"), fcx, fcy - hop, 140 * sc, t)
        fx = self.fx.get(k)
        if fx is not None and not (drew and c.get("fx") in EMOTION_FX):
            _paste_scaled(img, fx, fcx + 170 * sc, fcy - 170 * sc + math.sin(t * 6) * 10, 1.5)
        return img

    def _shot_panels(self, i: int, t: float, talk: float, speaker) -> Image.Image:
        """漫画のコマ割り：上は引きの絵、下はもう一人の顔のアップ。"""
        img = Image.new("RGBA", (W, H), self.theme[1] + (255,))
        dots = ImageDraw.Draw(img)
        for y in range(0, H, 34):
            for x in range((y // 34 % 2) * 17, W, 34):
                dots.ellipse([x - 3, y - 3, x + 3, y + 3], fill=self.theme[2] + (255,))
        stage = self._stage(t, talk, speaker, enter_anim=False)
        p1 = stage.crop((0, 930, W, 1450)).resize((940, 452), Image.BILINEAR)
        k2 = 1 if len(self.cast) > 1 else 0
        c2 = self.cast[k2]
        face = Image.new("RGBA", (940, 452), self.theme[0] + (255,))
        im = self._person_img(c2, k2, t, talk, speaker)
        sc = 1.45
        hop = (talk * 16 if speaker == k2 else 0)
        face.alpha_composite(im.resize((int(im.width * sc), int(im.height * sc)), Image.BILINEAR),
                             (int(470 - illust.HEAD[0] * sc), int(250 - illust.HEAD[1] * sc - hop)))
        drew = _marks(face, c2.get("expr", "neutral"), 470, 250 - hop, 140 * sc, t)
        fx = self.fx.get(k2)
        if fx is not None and not (drew and c2.get("fx") in EMOTION_FX):
            _paste_scaled(face, fx, 470 + 150 * sc, 110, 1.1)
        for n, (panel, cy, ang, delay, side) in enumerate(((p1, 1185, -1.5, 0.0, -1), (face, 1655, 1.5, 0.22, 1))):
            q = _ease_out((t - delay) / 0.25) if self.idx else 1.0
            if q <= 0:
                continue
            fr = Image.new("RGBA", (panel.width + 20, panel.height + 20), INK + (255,))
            fr.alpha_composite(panel, (10, 10))
            _paste_scaled(img, fr, W / 2 + side * (1 - q) * W, cy, 1.0, angle=ang)
        return img

    def _shot_document(self, t: float) -> Image.Image:
        """判決文の紙。大事な言葉にマーカーが引かれ、ハンコが押される。"""
        img = self.bg_art.filter(ImageFilter.GaussianBlur(10))
        img.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 90)))
        pw, ph = 900, 800
        paper = Image.new("RGBA", (pw + 24, ph + 24), (0, 0, 0, 0))
        pd = ImageDraw.Draw(paper)
        pd.rectangle([14, 16, pw + 18, ph + 20], fill=(0, 0, 0, 90))
        pd.rectangle([0, 0, pw, ph], fill=(252, 248, 236), outline=INK, width=4)
        pd.text((pw / 2, 90), self.art.get("doc_title", "判　決"), font=self.f(84 if len(self.art.get("doc_title", "判　決")) <= 6 else 60), fill=INK, anchor="mm")
        pd.text((80, 200), self.art.get("doc_sub", "主　文"), font=self.f(46), fill=INK, anchor="lm")
        for k, ln in enumerate((0.82, 0.7, 0.86)):
            pd.rectangle([80, 520 + k * 60, 80 + (pw - 160) * ln, 540 + k * 60], fill=(200, 196, 186))
        key = self.art.get("big") or self.s.label
        kf = self.f(130)
        while kf.getlength(key) > pw - 140 and kf.size > 60:
            kf = self.f(kf.size - 8)
        kw = kf.getlength(key)
        m = _ease_out((t - 0.35) / 0.5)  # 蛍光マーカーが左から引かれる
        if m > 0:
            hl = Image.new("RGBA", paper.size, (0, 0, 0, 0))
            ImageDraw.Draw(hl).rectangle([pw / 2 - kw / 2 - 16, 350, pw / 2 - kw / 2 - 16 + (kw + 32) * m, 430],
                                         fill=(255, 226, 60, 190))
            paper.alpha_composite(hl)
        pd = ImageDraw.Draw(paper)
        pd.text((pw / 2, 345), key, font=kf, fill=INK, anchor="mm")
        q = _ease_out(t / 0.3) if self.idx else 1.0
        _paste_scaled(img, paper, W / 2, 1330 + (1 - q) * 700, 1.0, angle=-2)
        s_ = (t - 0.9) / 0.2  # ハンコ
        if s_ > 0:
            st = Image.new("RGBA", (260, 260), (0, 0, 0, 0))
            sd = ImageDraw.Draw(st)
            sd.ellipse([10, 10, 250, 250], outline=(210, 30, 30), width=14)
            sd.text((130, 130), self.art.get("stamp", "判決"), font=self.f(84), fill=(210, 30, 30), anchor="mm")
            _paste_scaled(img, st, W / 2 + 270, 1560, 2.0 - 1.0 * _ease_out(s_), angle=-14)
        return img

    def _illust_frame(self, i: int, env: float) -> Image.Image:
        t = i / FPS
        recon = self.art.get("recon")
        talk = env * (1 if t < self.dur - 0.2 else 0)
        speaker = None if recon else self.art.get("speaker")
        shot = self._shot()
        if recon:  # 出来事を 3D で再現（人物のイラストは出さない）
            from . import scene3d
            img = scene3d.frame(recon, t, self.dur)
        elif shot == "closeup":
            img = self._shot_closeup(i, t, talk, speaker)
        elif shot == "panels":
            img = self._shot_panels(i, t, talk, speaker)
        elif shot == "document":
            img = self._shot_document(t)
        else:
            img = self._camera_stage(self._stage(t, talk, speaker), t, speaker)
        d = ImageDraw.Draw(img)
        self._header(d)
        self._label(img, t)
        if recon:  # 本物の映像ではないことをはっきり示す
            tf = self.f(40)
            tw = tf.getlength("再現イメージ") + 44
            d.rounded_rectangle([W - 60 - tw, 1700, W - 60, 1760], radius=14, fill=(0, 0, 0, 150))
            d.text((W - 60 - tw / 2, 1730), "再現イメージ", font=tf, fill=(255, 255, 255), anchor="mm")
        if self.block:  # 字幕（上の方の吹き出し。1 文字ずつ出る）
            b = self.block
            top = 560
            k = 1.0 if self.idx == 0 else _ease_back((t - 0.05) / 0.3)
            if k > 0:
                layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                ld = ImageDraw.Draw(layer)
                box = [70, top, W - 70, top + b.height + 80]
                tail = None
                if speaker is not None and speaker < len(self.cast) and shot == "wide":
                    tail = (self.cast[speaker].get("x", 0.5) * W, box[3] + 90)
                _bubble(ld, box, tail)
                shown = b.total if self.idx == 0 else self._typed(b, t)
                b.draw(ld, W / 2, top + 40, shown)
                if abs(k - 1) < 1e-3:
                    img.alpha_composite(layer)
                else:
                    ccx, ccy = W / 2, (box[1] + box[3]) / 2
                    _paste_scaled(img, layer, ccx * (1 - k) + W * k / 2, ccy * (1 - k) + H * k / 2, k)
        self._avatar(img, t, talk)
        big = None if shot == "document" else self.art.get("big")
        if self.art.get("cta_mini"):
            t_cta = max(0.0, self._word_time("チャンネル", 0.6) - 0.35)
            if t >= t_cta:  # 大きな文字を「チャンネル登録」ボタンに切り替える
                big = None
                self._cta_mini(img, t, t_cta)
        if big:  # 大きな数字・言葉をドンと出す（1 文字ずつ落ちてくる。数字はカウントアップ）
            self._big_text(img, t, big)
        out = img.convert("RGB")
        if self.art.get("cta"):
            self._cta(img, t)
        out = img.convert("RGB") if self.art.get("cta") else out
        if (big and (0.0 if self.idx == 0 else 0.25) < t < 0.7) or self.art.get("shake") and t < 0.45:
            amp = 16 * (1 - min(1, (t % 0.45) / 0.45))
            out = out.transform(out.size, Image.AFFINE, (1, 0, random.uniform(-amp, amp), 0, 1, random.uniform(-amp, amp)),
                                fillcolor=(0, 0, 0))
        if self.idx > 0 and self.mascot_on and t < 0.26:
            out = _transition(out, _ease_out(t / 0.26), ("slide", "wipe", "zoom", "iris", "flash")[self.idx % 5],
                              self.theme)
        # 画面が止まって見えないよう、ゆっくり寄る（大きな文字が出た瞬間は少し強く寄る）
        z = 1.0 + 0.035 * (t / max(self.dur, 0.1))
        if big:
            tb = 0.0 if self.idx == 0 else 0.25
            if t >= tb:
                z += 0.05 * math.exp(-(t - tb) * 6)
        if z > 1.001:
            zw, zh = int(W * z), int(H * z)
            out = out.resize((zw, zh), Image.BILINEAR).crop(((zw - W) // 2, (zh - H) // 2, (zw - W) // 2 + W, (zh - H) // 2 + H))
        self._progress(out, t)
        return out

    def _progress(self, out: Image.Image, t: float) -> None:
        """画面のいちばん上の「あとどれくらい」バー（最後まで見てもらうため）。"""
        if not self.mascot_on:
            return
        u = min(1.0, (self.idx + min(1.0, t / max(self.dur, 0.1))) / max(1, self.total))
        d = ImageDraw.Draw(out)
        d.rectangle([0, 0, W, 14], fill=(20, 24, 50))
        d.rectangle([0, 0, int(W * u), 14], fill=self.theme[3])

    def _big_text(self, img: Image.Image, t: float, big: str) -> None:
        color = tuple(self.art.get("big_color", (255, 70, 70)))
        y = self.art.get("big_y", 1060)
        badge = None
        if big.startswith(("結論：", "結論:")):
            badge, big = "結論", big[3:]
        t0 = 0.0 if self.idx == 0 else 0.25
        shown = big
        m = re.search(r"\d[\d,]*", big)
        if m and self.idx > 0:  # 数字はカウントアップ
            target = int(m.group().replace(",", ""))
            q = _ease_out((t - t0) / 0.6)
            cur = int(round(target * q))
            txt = f"{cur:,}" if "," in m.group() else str(cur)
            shown = big[:m.start()] + txt + big[m.end():]
        bw = 0
        bf = self.f(96)
        if badge:
            bw = int(bf.getlength(badge) + 60)
        maxw = 900 - (bw + 30 if badge else 0)
        f = self.f(170)
        while f.getlength(big) > maxw and f.size > 80:
            f = self.f(f.size - 10)
        widths = [f.getlength(ch) for ch in shown]
        total_w = sum(widths) + (bw + 30 if badge else 0)
        layer = Image.new("RGBA", (W, 360), (0, 0, 0, 0))
        x = W / 2 - total_w / 2
        if badge:  # 金色の「結論」バッジ（ハンコのように押される）
            kb = 1.0 if self.idx == 0 else _ease_back((t - t0 + 0.08) / 0.25)
            if kb > 0:
                tag = Image.new("RGBA", (bw + 16, 150), (0, 0, 0, 0))
                td = ImageDraw.Draw(tag)
                td.rounded_rectangle([10, 14, bw + 10, 144], radius=22, fill=INK)
                td.rounded_rectangle([2, 4, bw + 2, 134], radius=22, fill=self.theme[3], outline=INK, width=7)
                td.text((bw / 2 + 2, 69), badge, font=bf, fill=(26, 34, 80), anchor="mm")
                _paste_scaled(layer, tag, x + bw / 2, 180 + (math.sin(t * 5) * 4 if self.idx == 0 else 0),
                              kb * (1 + 0.05 * math.sin(t * 6)), angle=-6)
            x += bw + 30
        for n, ch in enumerate(shown):
            cw = widths[n]
            if self.idx == 0:  # 最初の画面は全部見せたまま、文字が波打つ
                k, dy = 1.0, math.sin(t * 6 - n * 0.7) * 7
            else:
                k, dy = _ease_out((t - t0 - n * 0.045) / 0.2), 0.0
            if k > 0:
                g = _glyph(ch, self.fp, f.size, color)
                _paste_scaled(layer, g, x + cw / 2, 180 + dy - (1 - k) * 120, 1.0 + (1 - k) * 1.3)
            x += cw
        _paste_scaled(img, layer, W / 2, y, 1.0, angle=-3)

    def _mascot_expr(self) -> str:
        if self.s.choices:
            return "happy"
        if self.idx == 0:
            return "shock"
        bg = (self.art or {}).get("bg")
        if bg == "courtroom":
            return "serious"
        if any(c.get("expr") in ("angry", "sad") for c in (self.art or {}).get("cast", [])):
            return "worried"
        return "neutral"

    def _avatar(self, img: Image.Image, t: float, talk: float) -> None:
        """解説役ハンケツくんのアイコン（字幕の右上。声に合わせて口が動く）。"""
        if not self.mascot_on:
            return
        k = 1.0 if self.idx == 0 else _ease_back((t - 0.05) / 0.3)
        if k <= 0:
            return
        im = illust.mascot(self._mascot_expr(), talk > 0.25, (t + 0.7) % 3.1 < 0.12)
        bob = math.sin(t * 5) * 4 - talk * 8
        _paste_scaled(img, im, W - 160, 462 + bob, 0.72 * k)

    def sfx_events(self) -> list[tuple[str, float]]:
        """この場面で鳴らす効果音（名前, 秒）。"""
        ev: list[tuple[str, float]] = []
        if self.idx > 0:
            ev.append(("whoosh", 0.0))
        if self.art.get("big"):
            court = (self.art.get("bg") == "courtroom" or self.art.get("shot") == "document") and self.mascot_on
            ev.append(("gavel" if court else "impact", 0.0 if self.idx == 0 else 0.25))
        if self.art.get("cta_mini"):
            ev.append(("pop", self._word_time("登録", 0.75)))
        if self.s.choices:
            ev += [("pop", 0.5), ("pop", 0.75)]
            if self.mascot_on:
                ev.append(("gavel", self._word_time("任せた", 0.85) - 0.3 if self.block else self.dur * 0.85))
        return ev

    def _word_time(self, word: str, fallback: float) -> float:
        """字幕の中の word を読み上げ終わる時刻（声の進みから逆算）。"""
        b = self.block
        text = "".join(b.lines) if b else ""
        pos = text.find(word)
        if pos < 0 or self.progress is None:
            return self.dur * fallback
        need = pos + len(word)
        for i in range(len(self.progress)):
            if b.shown_at(float(self.progress[i])) >= need:
                return i / FPS
        return self.dur * fallback

    def _narr_time(self, word: str, fallback: float) -> float:
        """読み上げ全体（字幕に出ない部分も含む）の中で word を言い終える時刻。"""
        narr = self.s.narration or ""
        pos = narr.rfind(word)
        if pos < 0 or self.progress is None or not narr:
            return self.dur * fallback
        frac = (pos + len(word)) / len(narr)
        idx = np.searchsorted(np.asarray(self.progress, dtype=float), frac)
        return min(int(idx), len(self.progress) - 1) / FPS

    def _cta_mini(self, img: Image.Image, t: float, t_in: float) -> None:
        """最初の場面の「チャンネル登録」ボタン（言った瞬間に指がタップ）。"""
        k = _ease_back((t - t_in) / 0.3)
        if k <= 0:
            return
        t_tap = self._word_time("登録", 0.75)
        tapped = t > t_tap + 0.1
        y = self.art.get("big_y", 1010)
        layer = Image.new("RGBA", (760, 200), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.rounded_rectangle([18, 30, 748, 186], radius=78, fill=(0, 0, 0, 90))
        ld.rounded_rectangle([8, 18, 738, 174], radius=78, fill=(120, 120, 128) if tapped else (230, 33, 23),
                             outline=INK, width=7)
        ld.text((373, 96), "登録済み ✓" if tapped else "チャンネル登録", font=self.f(72), fill=(255, 255, 255), anchor="mm")
        pulse = 1 + (0.04 * math.sin(t * 10) if not tapped else 0)
        _paste_scaled(img, layer, W / 2, y, k * pulse)
        hand = emoji_image("👆", 130)
        if hand is not None and t_tap - 0.6 < t < t_tap + 0.8:
            hy = y + 150 + max(0.0, t_tap - t) * 260
            _paste_scaled(img, hand, W / 2 + 140, hy, 0.88 if t_tap < t < t_tap + 0.15 else 1.0)

    def _cta(self, img: Image.Image, t: float) -> None:
        """「チャンネル登録」「高評価」のボタン。指がタップして登録済みになる。"""
        k = _ease_back((t - 0.2) / 0.35)
        if k <= 0:
            return
        t_sub, t_like = self._word_time("登録", 0.5), self._word_time("高評価", 0.68)
        tapped = t > t_sub + 0.1
        y = self.art.get("cta_y", 1060)
        layer = Image.new("RGBA", (W, 240), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        bx0, bx1 = 90, 640
        ld.rounded_rectangle([bx0 + 8, 30, bx1 + 8, 170], radius=70, fill=(0, 0, 0, 90))
        ld.rounded_rectangle([bx0, 20, bx1, 160], radius=70, fill=(120, 120, 128) if tapped else (230, 33, 23),
                             outline=INK, width=6)
        ld.text(((bx0 + bx1) / 2, 90), "登録済み" if tapped else "チャンネル登録", font=self.f(60),
                fill=(255, 255, 255), anchor="mm")
        lx0, lx1 = 680, 990
        ld.rounded_rectangle([lx0 + 8, 30, lx1 + 8, 170], radius=70, fill=(0, 0, 0, 90))
        ld.rounded_rectangle([lx0, 20, lx1, 160], radius=70, fill=(255, 255, 255), outline=INK, width=6)
        thumb = emoji_image("👍", 84)
        if thumb is not None:
            pop = 1 + 0.25 * max(0.0, 1 - abs(t - t_like - 0.1) / 0.2) if t > t_like - 0.1 else 1.0
            th = thumb.resize((int(thumb.width * pop), int(thumb.height * pop)))
            layer.alpha_composite(th, (int(lx0 + 95 - th.width / 2), int(90 - th.height / 2)))
        ld.text((lx0 + 215, 90), "高評価", font=self.f(50), fill=INK, anchor="mm")
        _paste_scaled(img, layer, W / 2, y, k)
        # 指（タップする手）
        hand = emoji_image("👆", 120)
        if hand is not None and t_sub - 0.7 < t < t_like + 0.9:
            if t < t_sub:
                hx, hy = (bx0 + bx1) / 2 + 60, y + 150 + (t_sub - t) * 230
            elif t < t_like:
                q = (t - t_sub) / (t_like - t_sub)
                hx, hy = (bx0 + bx1) / 2 + 60 + q * ((lx0 + 95) - (bx0 + bx1) / 2 - 60), y + 150
            else:
                hx, hy = lx0 + 95, y + 150
            press = 0.88 if (t_sub < t < t_sub + 0.15) or (t_like < t < t_like + 0.15) else 1.0
            _paste_scaled(img, hand, hx, hy, press)

    def frame(self, i: int, env: float) -> Image.Image:
        if self.art:
            return self._illust_frame(i, env)
        t = i / FPS
        s = self.s
        bg = self.bgs[(i // 3) % 3].convert("RGBA")  # 線が少しずつ揺れる（アニメの「ゆらぎ」）
        img = bg.copy()
        d = ImageDraw.Draw(img)
        self._header(d)
        talk = env * (1 if t < self.dur - 0.2 else 0)
        if self.narrator:
            self.narrator.draw(img, t + self.idx * 3.1, talk, enter=t / 0.4 if self.idx == 0 else 1.0)
            d = ImageDraw.Draw(img)
        self._label(img, t)

        if s.kind == "hook":
            self._hook(img, d, t, talk)
        elif s.choices:
            self._choices(img, d, t, talk)
            if self.mascot_on:
                self._mascot_big(img, t, talk)
            else:
                self._avatar(img, t, talk)
            if s.teaser:
                self._teaser(img, t)
        elif s.kind == "outro":
            self._outro(img, d, t, talk)
        else:
            self._talk(img, d, t, talk)

        out = img.convert("RGB")
        # 登場の瞬間に画面を揺らす
        if s.kind == "hook" and t < 0.45 or (s.reveal and 0.6 < t < 0.95):
            amp = 18 * (1 - (t % 0.45) / 0.45)
            out = out.transform(out.size, Image.AFFINE, (1, 0, random.uniform(-amp, amp), 0, 1,
                                                         random.uniform(-amp, amp)), fillcolor=self.theme[1])
        if self.idx > 0 and self.mascot_on and t < 0.26:
            out = _transition(out, _ease_out(t / 0.26), ("slide", "wipe", "zoom", "iris", "flash")[self.idx % 5],
                              self.theme)
        self._progress(out, t)
        return out

    def _teaser(self, img: Image.Image, t: float) -> None:
        """「次回予告」の帯（「次回」と言う少し前に、下から滑り込む）。"""
        k = self._teaser_k(t)
        if k <= 0:
            return
        bw, bh = 960, 250
        band = Image.new("RGBA", (bw + 16, bh + 16), (0, 0, 0, 0))
        bd = ImageDraw.Draw(band)
        bd.rounded_rectangle([12, 14, bw + 12, bh + 14], radius=36, fill=(0, 0, 0, 110))
        bd.rounded_rectangle([0, 0, bw, bh], radius=36, fill=(26, 34, 80), outline=self.theme[3], width=10)
        tag = "次回予告"
        tf = self.f(56)
        tw = tf.getlength(tag) + 60
        bd.rounded_rectangle([40, 28, 40 + tw, 108], radius=20, fill=self.theme[3])
        bd.text((40 + tw / 2, 68), tag, font=tf, fill=(26, 34, 80), anchor="mm")
        f = self.f(84)
        while f.getlength(self.s.teaser) > bw - 80 and f.size > 44:
            f = self.f(f.size - 4)
        _outlined(bd, (bw / 2, 172), self.s.teaser, f, fill=(255, 255, 255), stroke=INK, width=8)
        # 右上に「🔔 登録」ボタン。「登録」と言った瞬間に指がタップして登録済みになる
        if "登録" in (self.s.narration or "").split("次回")[-1]:
            t_tap = self._narr_time("ル登録", 0.95)
            tapped = t > t_tap + 0.1
            bx0, bx1 = bw - 330, bw - 30
            bd.rounded_rectangle([bx0, 24, bx1, 112], radius=44, fill=(120, 120, 128) if tapped else (230, 33, 23),
                                 outline=INK, width=5)
            bell = emoji_image("✅" if tapped else "🔔", 54)
            if bell is not None:
                ring = 0 if tapped else math.sin(t * 14) * 12
                band.alpha_composite(bell.rotate(ring, resample=Image.BILINEAR), (bx0 + 22, 41))
            bd.text((bx0 + 190, 68), "登録済み" if tapped else "登録", font=self.f(50 if tapped else 56),
                    fill=(255, 255, 255), anchor="mm")
        pulse = 1 + 0.02 * math.sin(t * 8)
        cy = 1460 + (1 - k) * 700
        _paste_scaled(img, band, W / 2, cy, pulse)
        if "登録" in (self.s.narration or "").split("次回")[-1]:
            hand = emoji_image("👆", 120)
            if hand is not None and t_tap - 0.6 < t < t_tap + 0.8:
                hx = W / 2 - bw / 2 + bw - 180
                hy = cy - bh / 2 + 68 + 120 + max(0.0, t_tap - t) * 240
                _paste_scaled(img, hand, hx, hy, 0.88 if t_tap < t < t_tap + 0.15 else 1.0)

    def _teaser_k(self, t: float) -> float:
        if not self.s.teaser:
            return 0.0
        t_in = max(0.0, self._narr_time("次回", 0.8) - 0.45)
        return max(0.0, min(1.0, (t - t_in) / 0.35))

    def _mascot_big(self, img: Image.Image, t: float, talk: float) -> None:
        """投票の場面：ハンケツくんが大きく出てきて、最後の決めぜりふで木づちを鳴らす。"""
        k = _ease_back((t - 0.1) / 0.4)
        if k <= 0:
            return
        hit = self._word_time("任せた", 0.85) - 0.3 if self.block else self.dur * 0.85
        jump = math.sin(math.pi * min(1.0, max(0.0, (t - hit + 0.25) / 0.35))) * 60 if t > hit - 0.25 else 0
        expr = "happy" if t > hit else "neutral"
        im = illust.mascot(expr, talk > 0.25, (t + 0.7) % 3.1 < 0.12)
        bob = math.sin(t * 4) * 10 - talk * 14 - jump
        dy = 230 * _ease_out(self._teaser_k(t))  # 次回予告の帯に場所をゆずる
        _paste_scaled(img, im, W / 2, 1650 + dy + bob, 1.15 * k, angle=math.sin(t * 3) * 4)
        mal = emoji_image("🔨", 150)
        if mal is not None:
            swing = -40 + 75 * _ease_out((t - hit + 0.15) / 0.15) if t > hit - 0.15 else -40
            _paste_scaled(img, mal, W / 2 + 230, 1600 + dy + bob, k, angle=swing)

    # --- 種類ごとの描き方
    def _hook(self, img, d, t, talk):
        if self.char:
            k = _ease_back(t / 0.4)
            bob = math.sin(t * 6) * 10
            _paste_scaled(img, self.char, W / 2, 820 + bob - talk * 25, k * (1 + talk * 0.05), k * (1 - talk * 0.03))
        k = _ease_out((t - 0.15) / 0.3)
        if k > 0:
            title = self.s.text
            f = self.f(120)
            while f.getlength(title) > 960 and f.size > 60:
                f = self.f(f.size - 6)
            layer = Image.new("RGBA", (W, 240), (0, 0, 0, 0))
            _outlined(ImageDraw.Draw(layer), (W // 2, 120), title, f, fill=(255, 255, 255), width=14)
            _paste_scaled(img, layer, W / 2, 1230, 1.6 - 0.6 * k)
        ft = self.f(58)
        tag = self.s.label
        w = ft.getlength(tag) + 60
        d.rectangle([W / 2 - w / 2, 1360, W / 2 + w / 2, 1440], fill=self.theme[3])
        d.text((W // 2, 1400), tag, font=ft, fill=(255, 255, 255), anchor="mm")

    def _talk(self, img, d, t, talk):
        # キャラクター
        cx = {"left": 270, "right": W - 270}.get(self.role, W / 2)
        cy = (1170 if self.narrator else 1290) if self.role != "center" else 780
        if self.char:
            k = _ease_back(t / 0.35)
            bob = math.sin(t * 5 + self.idx) * 8
            _paste_scaled(img, self.char, cx, cy + bob - talk * 30, k * (1 + talk * 0.06), k * (1 - talk * 0.04),
                          angle=math.sin(t * 9) * talk * 6)
        # 吹き出し
        b = self.block
        if self.role == "center":
            top = 1010
            box = [80, top, W - 80, top + b.height + 90]
            tail = (W / 2, 930) if self.char else None
        else:
            top = 600 if self.narrator else 640
            box = [80, top, W - 80, top + b.height + 90]
            tail = (cx, cy - 140)
        k = _ease_back((t - 0.1) / 0.3)
        if k <= 0:
            return
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        _bubble(ld, box, tail)
        shown = self._typed(b, t, 0.2)
        b.draw(ld, W / 2, box[1] + 45, shown)
        if abs(k - 1) < 1e-3:
            img.alpha_composite(layer)
        else:
            ccx, ccy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            region = layer.crop((0, 0, W, H))
            _paste_scaled(img, region, W / 2 + (ccx - W / 2) * (1 - k), H / 2 + (ccy - H / 2) * (1 - k), k)

    def _choices(self, img, d, t, talk):
        s, b = self.s, self.block
        box = [80, 600, W - 80, 600 + b.height + 90]
        _bubble(d, box)
        if s.reveal or s.kind == "verdict":
            shown = b.total
        elif self.progress is not None:
            # 読み上げは問いかけのあとに決めぜりふや次回予告まで続くので、問いかけの部分だけで字幕を出し切る
            i = min(int((t + 0.15) * FPS), len(self.progress) - 1)
            narr = s.narration or ""
            q = narr.find("？") + 1 or len(narr) or 1
            shown = min(b.total, int(b.total * float(self.progress[i]) * len(narr) / q))
        else:
            shown = self._typed(b, t)
        b.draw(d, W / 2, box[1] + 45, shown)
        y0 = box[3] + 70
        for n, ch in enumerate(s.choices):
            col = RED if n == 0 else BLUE
            delay = 0.5 + n * 0.25 if not s.reveal else 0
            k = _ease_back((t - delay) / 0.35)
            if k <= 0:
                continue
            win = s.reveal and s.answer == n
            lose = s.reveal and s.answer is not None and s.answer != n
            pulse = 1 + (0.03 * math.sin(t * 8 + n) if not s.reveal else 0)
            panel = Image.new("RGBA", (920, 200), (0, 0, 0, 0))
            pd = ImageDraw.Draw(panel)
            fillc = (200, 200, 205) if lose else col
            pd.rounded_rectangle([14, 18, 914, 194], radius=40, fill=INK)
            pd.rounded_rectangle([4, 6, 904, 182], radius=40, fill=fillc, outline=INK, width=8)
            f = self.f(76)
            while f.getlength(ch) > 800 and f.size > 40:
                f = self.f(f.size - 4)
            _outlined(pd, (454, 94), ch, f, fill=(255, 255, 255), width=6)
            sx = (1 - k) * (-900 if n == 0 else 900)
            _paste_scaled(img, panel, W / 2 + sx, y0 + n * 240 + 100, pulse * (1.06 if win else 1.0))
            if win:
                self._stamp(img, t, W / 2 + 330, y0 + n * 240 + 20)

    def _stamp(self, img, t, x, y):
        k = (t - 0.6) / 0.25
        if k <= 0:
            return
        word = self.s.badge or "勝訴"
        f = self.f(92)
        w = int(f.getlength(word) + 70)
        st = Image.new("RGBA", (w + 20, 160), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st)
        sd.rounded_rectangle([10, 10, w + 10, 150], radius=18, outline=RED, width=12, fill=(255, 255, 255, 230))
        sd.text((w // 2 + 10, 80), word, font=f, fill=RED, anchor="mm")
        scale = 2.4 - 1.4 * _ease_out(k)
        _paste_scaled(img, st, x, y, scale, angle=-14)

    def _outro(self, img, d, t, talk):
        if self.char:
            k = _ease_back(t / 0.35)
            _paste_scaled(img, self.char, W / 2, 760 + math.sin(t * 6) * 12 - talk * 25, k * (1 + talk * 0.05))
        y = 1080
        for ln in self.s.text.split("\n"):
            _outlined(d, (W // 2, y), ln, self.f(104), fill=(255, 255, 255), width=12)
            y += 140
        for n, (letter, col) in enumerate((("A", RED), ("B", BLUE))):
            r = 90 * (1 + 0.08 * math.sin(t * 7 + n * math.pi))
            x = W / 2 + (-170 if n == 0 else 170)
            d.ellipse([x - r, 1560 - r, x + r, 1560 + r], fill=col, outline=INK, width=8)
            _outlined(d, (x, 1560), letter, self.f(110), width=6)


def render_segment(plan: VideoPlan, scene: Scene, idx: int, total: int, font_path: str,
                   audio: Path, dur: float, out: Path, cfg: dict | None = None) -> None:
    frames = max(1, int(round(dur * FPS)))
    env = envelope(audio, frames)
    anim = SceneAnimator(plan, scene, idx, total, font_path, dur, character(cfg or {}), env)
    inputs = ["-i", str(audio)]
    fc = "[1:a]apad,aresample=44100,aformat=channel_layouts=stereo[v0]"
    mix = ["[v0]"]
    events = anim.sfx_events() if (cfg or {}).get("sfx", True) and (scene.art or (scene.choices and anim.mascot_on)) else []
    for k, (name, at) in enumerate(events):
        from . import sfx
        inputs += ["-i", str(sfx.path(name, out.parent))]
        ms = max(0, int(at * 1000))
        fc += (f";[{k + 2}:a]aresample=44100,aformat=channel_layouts=stereo,"
               f"adelay={ms}|{ms},volume={0.55 if name != 'impact' else 0.8}[s{k}]")
        mix.append(f"[s{k}]")
    if len(mix) > 1:
        fc += f";{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0[a]"
    else:
        fc = fc.replace("[v0]", "[a]")
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         *inputs,
         "-filter_complex", fc,
         "-map", "0:v", "-map", "[a]", "-t", f"{dur:.3f}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", str(out)],
        stdin=subprocess.PIPE,
    )
    try:
        for i in range(frames):
            proc.stdin.write(anim.frame(i, float(env[i])).tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("アニメの書き出しに失敗しました")
