"""外国人向け（英語）の日本の雑学・文化ショート "Japan in 60 Seconds"。

画面の型（伸びている雑学ショートの型を英語向けに）：
- 紺色の背景に日の丸の赤い円、桜の花びらがゆっくり舞う
- 上に一言をずっと出しておく（白い極太＋黒ふち、大事な言葉は黄色）
- まん中に大きなイラスト（文ごとにポンと出る）、その上に「#3 NO TIPPING」のような見出し
- 下に声と合わせた字幕（音を消して見る人向け）
フレームは Pillow で1枚ずつ描いて ffmpeg に流し込む。
"""
from __future__ import annotations

import datetime as dt
import math
import random
import re
import subprocess
from functools import lru_cache
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

from . import animate, illust, tts
from .models import Scene, VideoPlan

W, H, FPS = 1080, 1920, 30
HOOK_Y = 300
LABEL_Y = 640
EMOJI_Y = 1060
CAP_Y = 1560
GAP = 0.18
NAVY_TOP, NAVY_BOT = (18, 24, 58), (6, 8, 24)
RED = (214, 32, 48)
YELLOW = (255, 214, 0)
WHITE = (255, 255, 255)
FONT_DIRS = ["/usr/share/fonts/opentype/inter/", "assets/fonts/"]


# ---------------------------------------------------------------- 台本
def plan(date: dt.date, cfg: dict, stories_path: Path, index: int | None = None) -> VideoPlan:
    stories = yaml.safe_load(stories_path.read_text(encoding="utf-8")) or []
    i = (index if index is not None else date.toordinal()) % len(stories)
    s = stories[i]
    name = cfg.get("channel_name", "Japan in 60 Seconds")
    tag = cfg.get("hashtag", "#JapanIn60")
    scenes, label = [], ""
    for em, lab, say in s["lines"]:
        label = lab or label
        scenes.append(Scene(kind="item", text=s["hook"], narration=say, label=label, emoji=em))
    emo = s.get("emoji", "🇯🇵")
    desc = "\n".join([f"{s['title']} {emo}", ""] + [x[2] for x in s["lines"]] + [
        "", "Short, fun facts about Japanese culture, everyday life and travel.",
        "", "Voice is synthetic (text-to-speech). Illustrations: Noto Emoji (Apache 2.0).",
        "", f"{tag} #Japan #JapaneseCulture #JapanTravel #shorts"])
    return VideoPlan(header=name, subheader=s["title"], scenes=scenes,
                     title=f"{s['title']} {emo} {tag}"[:100], description=desc,
                     tags=["Japan", "Japanese culture", "Japan travel", "Japan facts", "culture shock", s["title"]],
                     seed=date.toordinal(), max_seconds=float(cfg.get("max_seconds", 58)), layout="japan")


# ---------------------------------------------------------------- 文字
@lru_cache(maxsize=64)
def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    for d in FONT_DIRS:
        for name in (f"Inter-{weight}.otf", f"InterDisplay-{weight}.otf"):
            p = Path(d) / name
            if p.exists():
                return ImageFont.truetype(str(p), size)
    return ImageFont.truetype("DejaVuSans-Bold.ttf", size)


def _wrap(text: str, f, max_w: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if f.getlength(t) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _balanced(text: str, f, max_w: int) -> list[str]:
    """2行になるなら、なるべく同じ長さに分ける（下の行が1語だけ、を防ぐ）。"""
    lines = _wrap(text, f, max_w)
    if len(lines) != 2:
        return lines
    words = text.split()
    best = min(range(1, len(words)), key=lambda k: abs(f.getlength(" ".join(words[:k])) - f.getlength(" ".join(words[k:]))))
    a, b = " ".join(words[:best]), " ".join(words[best:])
    return [a, b] if max(f.getlength(a), f.getlength(b)) <= max_w else lines


def hook_img(hook: str) -> Image.Image:
    """上の一言（{ } は黄色）。"""
    img = Image.new("RGBA", (W, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rows = [[(p.strip("{}"), p.startswith("{")) for p in re.split(r"(\{[^}]*\})", ln) if p] for ln in hook.split("\n")]
    size = 104
    while size > 56 and max(sum(font("Black", size).getlength(t) for t, _ in r) for r in rows) > W - 80:
        size -= 4
    f = font("Black", size)
    lh = int(size * 1.18)
    top = 210 - lh * (len(rows) - 1) // 2
    for k, r in enumerate(rows):
        x = (W - sum(f.getlength(t) for t, _ in r)) / 2
        for t, hi in r:
            d.text((x, top + k * lh), t, font=f, fill=YELLOW if hi else WHITE, anchor="lm",
                   stroke_width=max(8, size // 10), stroke_fill=(0, 0, 0))
            x += f.getlength(t)
    return img


def label_img(text: str) -> Image.Image:
    """「#3 NO TIPPING」の赤い札。#3 の部分は黄色。"""
    f = font("Black", 68)
    m = re.match(r"(#\d+)\s+(.*)", text)
    parts = [(m.group(1) + "  ", YELLOW), (m.group(2), WHITE)] if m else [(text, WHITE)]
    tw = sum(f.getlength(t) for t, _ in parts)
    pw, ph = int(tw + 90), 120
    img = Image.new("RGBA", (pw + 20, ph + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((14, 16, pw + 14, ph + 16), radius=28, fill=(0, 0, 0, 140))  # 影
    d.rounded_rectangle((6, 6, pw + 6, ph + 6), radius=28, fill=RED, outline=WHITE, width=5)
    x = 6 + (pw - tw) / 2
    for t, c in parts:
        d.text((x, 6 + ph / 2), t, font=f, fill=c, anchor="lm")
        x += f.getlength(t)
    return img


def caption_img(text: str) -> Image.Image:
    """下の字幕（白い極太＋黒ふち）。2行まで。"""
    text = text.strip()
    size = 84
    f = font("ExtraBold", size)
    lines = _balanced(text, f, W - 140)
    while len(lines) > 2 and size > 54:
        size -= 4
        f = font("ExtraBold", size)
        lines = _balanced(text, f, W - 140)
    img = Image.new("RGBA", (W, 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lh = int(size * 1.22)
    cy = 150 - (len(lines) - 1) * lh // 2
    for k, ln in enumerate(lines):
        d.text((W / 2, cy + k * lh), ln, font=f, fill=WHITE, anchor="mm",
               stroke_width=max(8, size // 9), stroke_fill=(0, 0, 0))
    return img


# ---------------------------------------------------------------- 背景
def background(name: str) -> Image.Image:
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOT)))
    # 日の丸の円（光のにじみつき）
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    for r in range(470, 380, -6):
        a = int(60 * (1 - (r - 380) / 90))
        g.ellipse((W / 2 - r, EMOJI_Y - r, W / 2 + r, EMOJI_Y + r), fill=(*RED, a))
    g.ellipse((W / 2 - 380, EMOJI_Y - 380, W / 2 + 380, EMOJI_Y + 380), fill=(*RED, 255))
    img.paste(glow, (0, 0), glow)
    # チャンネル名
    d = ImageDraw.Draw(img)
    d.text((W / 2, H - 150), name.upper(), font=font("Bold", 34), fill=(190, 196, 230), anchor="mm")
    return img


class Petals:
    """桜の花びら（決まった乱数でゆっくり落ちる）。"""

    def __init__(self, seed: int, n: int = 22):
        r = random.Random(seed)
        self.p = [(r.uniform(0, W), r.uniform(0, H), r.uniform(40, 90), r.uniform(10, 22), r.uniform(0, 6.28),
                   r.uniform(0.6, 1.4)) for _ in range(n)]

    def draw(self, img: Image.Image, t: float) -> None:
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for x0, y0, speed, size, ph, sway in self.p:
            y = (y0 + speed * t) % (H + 60) - 30
            x = x0 + 40 * math.sin(t * sway + ph)
            w = size * (0.55 + 0.45 * abs(math.sin(t * 1.7 + ph)))  # くるくる回って見える
            d.ellipse((x - w, y - size * 0.6, x + w, y + size * 0.6), fill=(255, 183, 206, 190))
        img.paste(layer, (0, 0), layer)


def _ease_back(x: float) -> float:
    """少し行きすぎて戻る（ポンと出る動き）。"""
    x = min(1.0, max(0.0, x))
    c = 1.9
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


# ---------------------------------------------------------------- 字幕のタイミング
def _chunks(text: str, marks: list, speech: float, t0: float) -> list[tuple[float, float, str]]:
    if marks:
        return animate.caption_chunks(text, marks, speech, t0, max_chars=26)
    # タイミングが無いとき（piper）は、文字数で割り振る。句読点や約26文字で区切る
    parts, cur = [], ""
    for w in text.split():
        cur = f"{cur} {w}".strip()
        if len(cur) >= 26 or cur[-1] in ".,!?":
            parts.append(cur)
            cur = ""
    if cur:
        parts.append(cur)
    # 句読点のあとは少し間があるので、その分も足して割る
    weights = [len(p) + (6 if p[-1] in ".,!?" else 0) for p in parts]
    total = sum(weights) or 1
    out, t = [], t0
    for p, wgt in zip(parts, weights):
        d = speech * wgt / total
        out.append((t, t + d, p))
        t += d
    return out


# ---------------------------------------------------------------- 組み立て
def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg に失敗: {r.stderr[-800:]}")


def build(p: VideoPlan, cfg: dict, work: Path, out: Path, allow_silent: bool = False) -> None:
    work.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)

    # 1) 声（文ごと）
    starts, durs, caps, t = [], [], [], 0.0
    for i, s in enumerate(p.scenes):
        a = work / f"v{i:02d}.mp3"
        d = tts.synthesize(s.narration, a, cfg, allow_silent=allow_silent)
        seg = d + GAP + (0.8 if i == len(p.scenes) - 1 else 0)
        caps += _chunks(s.narration, tts.load_marks(a, t), d, t)
        starts.append(t)
        durs.append(seg)
        t += seg
    total = t
    if total > p.max_seconds:
        print(f"[warn] {total:.1f}秒あります（目安 {p.max_seconds:.0f}秒）")
    # 字幕は次の字幕まで出しておく（チラつき防止）
    caps = [(a, caps[k + 1][0] if k + 1 < len(caps) and caps[k + 1][0] - b < 1.5 else b, x)
            for k, (a, b, x) in enumerate(caps)]

    pads = []
    for i, d in enumerate(durs):
        pa = work / f"p{i:02d}.wav"
        _run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(work / f"v{i:02d}.mp3"), "-af",
              f"aresample=44100,apad=whole_dur={d:.3f}", "-t", f"{d:.3f}", "-ac", "1", str(pa)])
        pads.append(pa)
    lst = work / "voice.txt"
    lst.write_text("".join(f"file '{x.resolve()}'\n" for x in pads), encoding="utf-8")
    voice = work / "voice.wav"
    _run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(voice)])

    # 2) 部品の絵
    bg = background(p.header)
    hook = hook_img(p.scenes[0].text)
    petals = Petals(p.seed)
    labels = {s.label: label_img(s.label) for s in p.scenes if s.label}
    cap_imgs = [caption_img(x) for _, _, x in caps]
    emo_cache: dict[tuple[str, int], Image.Image] = {}

    def emoji(ch: str, size: int) -> Image.Image | None:
        key = (ch, size)
        if key not in emo_cache:
            emo_cache[key] = illust.image(ch, size)
        return emo_cache[key]

    # 3) フレームを描いて ffmpeg に流す
    bgm_files = sorted(Path(cfg.get("bgm_dir", "assets/bgm")).glob("*.mp3"))
    bgm = random.Random(p.seed).choice(bgm_files) if bgm_files else None
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", str(voice)]
    vol = float(cfg.get("bgm_volume", 0.1))
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", str(bgm), "-filter_complex",
                f"[2:a]volume={vol},afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[bg];"
                f"[1:a]volume=0.8[vo];[vo][bg]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89[a]", "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-af", "volume=0.8,alimiter=limit=0.89", "-map", "0:v", "-map", "1:a"]
    cmd += ["-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    n = int(math.ceil(total * FPS))
    si, ci = 0, 0
    for fi in range(n):
        t = fi / FPS
        while si + 1 < len(p.scenes) and t >= starts[si + 1]:
            si += 1
        while ci + 1 < len(caps) and t >= caps[ci + 1][0]:
            ci += 1
        s = p.scenes[si]
        dt_s = t - starts[si]
        frame = bg.copy()
        petals.draw(frame, t)
        # イラスト：文が変わるたびにポンと出て、あとはふわふわ浮く
        changed = si == 0 or p.scenes[si - 1].emoji != s.emoji
        k = _ease_back(dt_s / 0.35) if changed else 1.0
        size = max(8, int(500 * k)) if k < 1.0 else 500
        im = emoji(s.emoji, size)
        if im is not None:
            fy = EMOJI_Y + int(14 * math.sin(t * 2.2))
            frame.paste(im, (W // 2 - im.width // 2, fy - im.height // 2), im)
        # 見出しの札：見出しが変わるときだけ飛び出す
        lab = labels.get(s.label)
        if lab is not None:
            first = next(j for j, x in enumerate(p.scenes) if x.label == s.label)
            k = _ease_back((t - starts[first]) / 0.4)
            im = lab if k >= 1.0 else lab.resize((max(1, int(lab.width * k)), max(1, int(lab.height * k))))
            frame.paste(im, (W // 2 - im.width // 2, LABEL_Y - im.height // 2), im)
        frame.paste(hook, (0, HOOK_Y - 210), hook)
        if caps and caps[ci][0] <= t <= caps[ci][1] + 0.05:
            ca = cap_imgs[ci]
            frame.paste(ca, (0, CAP_Y - 150), ca)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode(errors="replace")
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg に失敗: {err[-800:]}")
    print(f"[video] {out} ({total:.1f}秒, 字幕{len(caps)}枚)")
