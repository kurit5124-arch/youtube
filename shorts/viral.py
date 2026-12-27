"""伸びている雑学ショートの定番レイアウトで動画を作る（topics.yaml の style: viral / viral_noir）。

  ┌──────────────────┐
  │ 【犯人の自白】        │ ← シリーズ名（小さめの帯）
  │ 猫が人間に隠してきた   │ ← 動画のタイトル。最初から最後まで出しっぱなし
  │    3つの秘密          │    （太字・黒フチ・キーワードだけ色付き）
  │                    │
  │   ［ 秘密① ］        │
  │      🐈‍⬛ 大きな絵     │ ← 中央に大きなイラスト（ゆっくりズーム）
  │                    │
  │ 字幕が声に合わせて     │ ← 読み上げに合わせて一言ずつ切り替わる字幕
  │ 切り替わる            │    （「」で囲んだ言葉は黄色）
  └──────────────────┘

カード・ページ送りのドットは使わない。シーンの頭に「ドン」という効果音を入れる。
タイトルの {波かっこ} で囲んだ部分は強調色になる。
"""
from __future__ import annotations

import json
import math
import random
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import illust, render, tts
from .models import VideoPlan

W, H, FPS = render.W, render.H, render.FPS

last_total = 0.0  # 直前に作った動画の長さ（秒）

THEMES = {
    # 明るめ（いつもの雑学）
    "viral": {"bg": ((14, 18, 38), (4, 6, 14)), "glow": (90, 120, 255), "hi": (255, 221, 0),
              "tag_bg": (255, 221, 0), "tag_ink": (10, 10, 10), "badge": (255, 60, 60)},
    # 犯人の自白風（黒＋赤い光）
    "viral_noir": {"bg": ((22, 4, 6), (0, 0, 0)), "glow": (200, 20, 30), "hi": (255, 221, 0),
                   "tag_bg": (210, 20, 30), "tag_ink": (255, 255, 255), "badge": (210, 20, 30)},
    # 上下が黒い帯・真ん中に写真（伸びている雑学ショートで一番多い形。上の帯に「つかみ」の一文）
    "viral_band": {"bg": ((0, 0, 0), (0, 0, 0)), "glow": (0, 0, 0), "hi": (255, 221, 0),
                   "tag_bg": (210, 20, 30), "tag_ink": (255, 255, 255), "badge": (210, 20, 30), "band": True},
    # 上にタイトル固定・真ん中に動画（実際の映像を数秒ごとに切り替える）。伸びている動物雑学チャンネルの形
    "viral_clip": {"bg": ((0, 0, 0), (0, 0, 0)), "glow": (0, 0, 0), "hi": (255, 221, 0), "title_hi": (255, 50, 50),
                   "tag_bg": (255, 221, 0), "tag_ink": (10, 10, 10), "badge": (255, 60, 60), "clip": True},
    # 海外（英語）向け: 動画を大きく・後ろは同じ映像のぼかし・1〜3語ずつの大きな字幕で、読んでいる単語を色で追う
    "viral_full": {"bg": ((0, 0, 0), (0, 0, 0)), "glow": (0, 0, 0), "hi": (255, 221, 0), "title_hi": (255, 70, 70),
                   "tag_bg": (255, 221, 0), "tag_ink": (10, 10, 10), "badge": (255, 60, 60), "clip": True,
                   "full": True, "act": (255, 221, 0), "act_quip": (90, 255, 110)},
    # 画面いっぱいの3Dミニストーリー（2026年12月に一番伸びていた雑学チャンネルの形）
    # タイトル帯なし・小さめの白い字幕・オレンジの擬音（ゴシゴシ等）。model3d + model3d_full と一緒に使う
    "viral_story": {"bg": ((0, 0, 0), (0, 0, 0)), "glow": (0, 0, 0), "hi": (255, 196, 60),
                    "tag_bg": (255, 196, 60), "tag_ink": (10, 10, 10), "badge": (255, 120, 40), "story": True,
                    "sfx": (242, 104, 38), "cap_stroke": (60, 36, 20)},
}

# viral_story の画面割り（1080x1920）
STORY_CAP_Y = 1330              # 字幕の中心（画面の7割くらいの高さ。下はYouTubeの表示に隠れるので避ける）
STORY_SFX = [(300, 560), (760, 620), (330, 760), (740, 480)]  # 擬音を出す位置（中心）。順番に使う

# viral_clip の画面割り（1080x1920）
CLIP_Y, CLIP_H = 470, 900       # 動画を置く位置と高さ
CLIP_SHOT = 2.6                 # 1カットの長さ（秒）。これくらいで次の映像に切り替える
CLIP_SHOT_LOOP = 1.7            # loop モードはもっと速く切り替える（目を飽きさせない）
CLIP_CAP_Y = 1590               # 字幕の中心

# viral_full の画面割り（1080x1920）。下のほうはYouTubeの表示に隠れるので字幕は動画の下寄りに重ねる
FULL_Y, FULL_H = 330, 1290      # 動画（くっきり）を置く位置と高さ。まわりは同じ映像のぼかし
FULL_TITLE_Y = 175              # 上のタイトルの中心
FULL_CAP_Y = 1220               # 字幕の中心
FULL_SHOT = 2.2                 # 1カットの長さ（秒）

# viral_band の画面割り（1080x1920）
BAND_PHOTO_Y, BAND_PHOTO_H = 640, 760   # 写真を置く位置と高さ
BAND_TOP_Y = 400                        # 上の帯の「つかみ」の中心
BAND_CAP_Y = 1610                       # 字幕の中心

BOLD_FONTS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
]


def _font(custom: str | None) -> str:
    for p in BOLD_FONTS:
        if Path(p).exists():
            return p
    return render.find_font(custom)


# ------------------------------------------------------------ 色付き・フチ付き文字
def _runs(text: str, open_: str, close: str) -> list[tuple[str, bool]]:
    """'a{b}c' → [('a',False),('b',True),('c',False)]（open_/close は残さない）"""
    out, hi, buf = [], False, ""
    for ch in text:
        if ch == open_ and not hi:
            out.append((buf, False)); buf, hi = "", True
        elif ch == close and hi:
            out.append((buf, True)); buf, hi = "", False
        else:
            buf += ch
    out.append((buf, hi))
    return [(s, h) for s, h in out if s]


PARTICLES = set("はがをにでのともへやよねな")


def _kind(c: str) -> str:
    if "\u3041" <= c <= "\u309f":
        return "hira"
    if "\u30a0" <= c <= "\u30ff":
        return "kata"
    return "kanji" if "\u4e00" <= c <= "\u9fff" else "other"


def _good_break(prev: str, nxt: str) -> bool:
    """改行してよい位置か（単語の途中で切らない）。"""
    if nxt in "「" or prev in "」":
        return True
    if prev in "を" and nxt not in render.NO_START:  # 「〜を」のあとはどこでも切ってよい
        return True
    if prev in PARTICLES and _kind(nxt) in ("kanji", "kata", "other"):
        return True
    return _kind(prev) == "hira" and _kind(nxt) in ("kanji", "kata") and prev in PARTICLES | set("てだるい")


def _wrap_runs(runs, font, max_w):
    """色付きの文字列を行に分ける。2行になるときは左右の長さがそろう位置で切る（「」の中では切らない）。"""
    chars = [(ch, h) for s, h in runs for ch in s]
    width = lambda cs: sum(font.getlength(c) for c, _ in cs)
    if any(c == "\n" for c, _ in chars):
        lines, cur = [], []
        for c in chars:
            if c[0] == "\n":
                lines.append(cur); cur = []
            else:
                cur.append(c)
        return lines + [cur]
    if width(chars) <= max_w:
        return [chars]
    latin = sum(c.isascii() and c.isalpha() for c, _ in chars) > len(chars) // 2
    if latin:  # 英語: スペースでだけ切る。左右の長さがそろう位置を選ぶ
        cands = [i for i in range(1, len(chars)) if chars[i - 1][0] == " "]
        if cands:
            i = min(cands, key=lambda i: max(width(chars[:i]), width(chars[i:])))
            return [chars[:i - 1], chars[i:]]
    best, best_score = None, None
    for i in range(1, len(chars)):
        a, b = chars[:i], chars[i:]
        if b[0][0] in render.NO_START or (a[-1][1] and b[0][1]):  # 行頭禁則・強調の途中
            continue
        # よい切れ目 > 文字の種類が変わるところ（ひらがな→カタカナ等）> 単語の途中
        if _good_break(a[-1][0], b[0][0]):
            cost = 0
        elif _kind(a[-1][0]) != _kind(b[0][0]):
            cost = 600
        else:
            cost = 2000
        score = max(width(a), width(b)) + cost
        if max(width(a), width(b)) <= max_w and (best_score is None or score < best_score):
            best, best_score = i, score
    if best is None:  # どうしても入らないときは幅で折り返す（呼び出し側で文字を小さくする）
        return [chars[:len(chars) // 2], chars[len(chars) // 2:], []]
    return [chars[:best], chars[best:]]


def _draw_rich(img, runs, font_path, center_y, max_w, size, hi, stroke, min_size=48, max_lines=2,
               fill=(255, 255, 255), stroke_fill=(0, 0, 0)):
    while True:
        font = ImageFont.truetype(font_path, size)
        lines = [ln for ln in _wrap_runs(runs, font, max_w) if ln] if size <= min_size else _wrap_runs(runs, font, max_w)
        too_wide = any(sum(font.getlength(c) for c, _ in ln) > max_w for ln in lines)
        # 単語の途中（カタカナ同士・漢字同士）で切れてしまうなら、まず文字を小さくしてみる
        if len(lines) == 2 and lines[0] and lines[1] and size > min_size:
            p, n = lines[0][-1][0], lines[1][0][0]
            if not _good_break(p, n) and _kind(p) == _kind(n) and _kind(p) in ("kata", "kanji"):
                too_wide = True
        if (len(lines) <= max_lines and not too_wide) or size <= min_size:
            break
        size -= 4
    d = ImageDraw.Draw(img)
    lh = int(size * 1.22)
    sw = max(4, int(size * stroke))
    y = center_y - (len(lines) - 1) * lh / 2
    for line in lines:
        total = sum(font.getlength(ch) for ch, _ in line)
        x = W / 2 - total / 2
        for ch, h in line:
            d.text((x, y), ch, font=font, fill=hi if h else fill, anchor="lm",
                   stroke_width=sw, stroke_fill=stroke_fill)
            x += font.getlength(ch)
        y += lh


# ------------------------------------------------------------ 背景・固定部分
def _shade() -> Image.Image:
    """画面いっぱいの3Dの上に文字を読みやすくするため、上と下だけ暗くする透明レイヤー。"""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    px = ImageDraw.Draw(img)
    for y in range(H):
        a = 0.0
        if y < 620:
            a = 200 * (1 - y / 620) ** 1.4
        elif y > 1230:
            a = 215 * ((y - 1230) / (H - 1230)) ** 1.2
        if a > 0:
            px.line([(0, y), (W, y)], fill=(0, 0, 0, int(a)))
    return img


def _base(plan: VideoPlan, th: dict, font_path: str, full: bool = False) -> Image.Image:
    if full:  # 背景は3D側。上下を暗くした透明レイヤーに文字を書く
        img = _shade()
    else:
        top, bottom = th["bg"]
        img = Image.new("RGB", (W, H))
        px = ImageDraw.Draw(img)
        for y in range(H):
            t = y / (H - 1)
            px.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
        img = img.convert("RGBA")
        # 中央のスポットライト
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([W / 2 - 430, 760 - 430, W / 2 + 430, 760 + 430], fill=th["glow"] + (110,))
        img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(120)))

    # シリーズ名の帯
    d = ImageDraw.Draw(img)
    tf = ImageFont.truetype(font_path, 54)
    tag = plan.header
    tw = tf.getlength(tag) + 70
    d.rounded_rectangle([W / 2 - tw / 2, 150, W / 2 + tw / 2, 236], radius=14, fill=th["tag_bg"])
    d.text((W / 2, 193), tag, font=tf, fill=th["tag_ink"], anchor="mm")
    # タイトル（出しっぱなし）
    _draw_rich(img, _runs(plan.headline or plan.subheader, "{", "}"), font_path, 375, W - 90, 112,
               th["hi"], 0.11, min_size=72, max_lines=2)
    return img


def _scene_layer(base, scene, th, font_path, with_emoji=True):
    img = base.copy()
    d = ImageDraw.Draw(img)
    if scene.label and scene.kind == "item":
        bf = ImageFont.truetype(font_path, 62)
        bw = bf.getlength(scene.label) + 80
        by = 610 if with_emoji else 600  # 3Dのときは猫の頭にかからないよう上に
        d.rounded_rectangle([W / 2 - bw / 2, by - 50, W / 2 + bw / 2, by + 50], radius=50, fill=th["badge"],
                            outline=(255, 255, 255), width=6)
        d.text((W / 2, by), scene.label, font=bf, fill=(255, 255, 255), anchor="mm")
    if scene.emoji and with_emoji:
        em = illust.image(scene.emoji, 540)
        if em:
            sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            sh.alpha_composite(em, (int(W / 2 - em.width / 2) + 14, int(930 - em.height / 2) + 20))
            shadow = sh.split()[3].point(lambda v: int(v * 0.55))
            black = Image.new("RGBA", (W, H), (0, 0, 0, 255))
            black.putalpha(shadow)
            img = Image.alpha_composite(img, black.filter(ImageFilter.GaussianBlur(16)))
            img.alpha_composite(em, (int(W / 2 - em.width / 2), int(930 - em.height / 2)))
    return img


# ------------------------------------------------------------ 字幕のタイミング
PHRASE = re.compile(r"[^、。！？!?…]+[、。！？!?…]*")
PUNCT = "、。！？!?… "


def _chunks(narration: str, words: list[tuple[float, float, str]], dur: float, max_chars: int = 12):
    """ナレーションを短い字幕に分け、各字幕の表示開始秒を単語のタイミングから求める。"""
    parts: list[str] = []
    for seg in PHRASE.findall(narration):
        seg = seg.strip()
        if not seg.strip(PUNCT):
            continue
        # 短すぎる区切り（「声……」など）は前とつなげる
        if parts and len(parts[-1].strip(PUNCT)) + len(seg.strip(PUNCT)) <= 7:
            parts[-1] += seg
            continue
        parts.append(seg)
    # 句読点や記号を除いた文字の位置 → 単語の開始時刻
    plain = lambda s: re.sub(r"[\s、。！？!?…「」『』（）()・〜ー]", "", s)
    pos = 0
    char_time = []
    for off, _, w in words:
        for _c in plain(w):
            char_time.append(off)
    out = []
    for p in parts:
        t = char_time[pos] if pos < len(char_time) else (out[-1][0] + 0.8 if out else 0.0)
        shown = p.rstrip(PUNCT).replace("…", "") if p.rstrip(PUNCT) else p
        out.append((max(0.0, t - 0.05), shown))
        pos += len(plain(p))
    if out:
        out[0] = (0.0, out[0][1])
    return out


def _chunks_en(text: str, words: list[tuple[float, float, str]], max_chars: int = 24, force_at: int = -1):
    """英語の字幕: 2〜4語ずつに分ける（句読点の後で区切る）。返り値は (開始秒, 字幕, 先頭の語の番号)。"""
    toks = text.split()
    times = _word_times(toks, words)
    out, cur, start = [], [], 0
    for i, tk in enumerate(toks):
        n = len(" ".join(cur + [tk]))
        last_word = tk[-1] in ",.!?…" and n <= max_chars + 10  # 文の最後の1語だけが次に回らないように
        if cur and (i == force_at or (n > max_chars and not last_word)):
            out.append((times[start], " ".join(cur), start)); cur, start = [], i
        cur.append(tk)
        if tk[-1] in ",.!?…" and (tk[-1] != "," or len(" ".join(cur)) >= 10):
            out.append((times[start], " ".join(cur), start)); cur, start = [], i + 1
    if cur:
        out.append((times[start], " ".join(cur), start))
    out = [(max(0.0, t - 0.05), c.rstrip(",.") if not c.endswith(("!", "?", "…")) else c, k) for t, c, k in out]
    if out:
        out[0] = (0.0, out[0][1], out[0][2])
    return out


def _boom(path: Path) -> None:
    """シーン頭の「ドン」。"""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                    "-i", "sine=frequency=55:sample_rate=24000:duration=0.6",
                    "-f", "lavfi", "-i", "anoisesrc=d=0.6:c=brown:r=24000:a=0.6",
                    "-filter_complex", "[0][1]amix=inputs=2:normalize=0,afade=t=out:st=0.02:d=0.55,"
                    "lowpass=f=180,volume=2.2", "-ac", "1", str(path)], check=True)


# ------------------------------------------------------------ 3Dモデル
MODEL_DIR = Path(__file__).resolve().parent.parent / "model3d"
MODEL_PX, MODEL_Y = 1000, 540  # 画面に置く大きさと上端の位置
FULL_W, FULL_H = 540, 960       # 画面いっぱいの3Dを描く解像度（毛の描画が重いので半分で描いて拡大）


def _mouth_curve(words, n_frames: int, lead: float) -> list[float]:
    """単語を話している間だけ口をパクパク開ける（0〜1）。"""
    out = []
    for f in range(n_frames):
        t = f / FPS - lead
        v = 0.0
        for off, d, _ in words:
            if off <= t <= off + d + 0.04:
                syl = max(1, round(d / 0.13))  # だいたい1音ごとに1回開く
                v = abs(math.sin(math.pi * syl * (t - off) / max(d, 0.05))) * 0.9
                break
        out.append(round(v, 3))
    return out


def _render_3d(plan: VideoPlan, jobs, workdir: Path, lead: float) -> dict[int, Path]:
    """model3d/render.js で各シーンの3Dアニメーションを透過PNGの連番にする。失敗したらイラストで代用。"""
    html = MODEL_DIR / f"{plan.model3d}.html"
    if not html.exists() or not (MODEL_DIR / "node_modules" / "three").exists():
        print(f"[warn] 3Dモデルを描けません（{html.name} か model3d/node_modules がない。cd model3d && npm ci）。イラストで代用します")
        return {}
    scenes, dirs = [], {}
    for i, (s, _audio, seg_dur, _dur, words) in enumerate(jobs):
        d = workdir / f"model_{i:02d}"
        n = max(1, round(seg_dur * FPS))
        scenes.append({"action": s.anim or "talk", "duration": seg_dur, "out": str(d),
                       "mouth": _mouth_curve(words, n, lead) if (s.anim or "talk") not in ("purr",) else []})
        dirs[i] = d
    job = workdir / "model3d_job.json"
    spec = {"model": plan.model3d, "size": MODEL_PX, "fps": FPS, "scenes": scenes}
    if plan.model3d_full:
        spec.update(fullscreen=True, width=FULL_W, height=FULL_H)
    job.write_text(json.dumps(spec), encoding="utf-8")
    try:
        subprocess.run(["node", str(MODEL_DIR / "render.js"), str(job)], check=True, timeout=5400)
    except Exception as e:  # noqa: BLE001
        print(f"[warn] 3Dの描画に失敗したのでイラストで代用します: {e}")
        return {}
    return dirs


# ------------------------------------------------------------ viral_band（写真＋黒帯）
def _cover(path: Path, w: int, h: int) -> Image.Image:
    """写真を w x h いっぱいに切り抜く（中央寄せ）。"""
    im = Image.open(path).convert("RGB")
    sc = max(w / im.width, h / im.height)
    im = im.resize((math.ceil(im.width * sc), math.ceil(im.height * sc)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def _band_photo(scene, th, workdir: Path, i: int) -> Path:
    """中央の写真（なければ絵文字イラスト）を 2倍サイズで用意する（ズーム用）。"""
    w, h = W * 2, BAND_PHOTO_H * 2
    p = Path(scene.photo) if scene.photo else None
    if p and p.exists():
        img = _cover(p, w, h)
    else:
        img = Image.new("RGB", (w, h), (18, 18, 22))
        em = illust.image(scene.emoji, 1100) if scene.emoji else None
        if em:
            img.paste(em, ((w - em.width) // 2, (h - em.height) // 2), em)
    out = workdir / f"photo_{i:02d}.png"
    img.save(out)
    return out


def _band_layer(plan: VideoPlan, scene, th, font_path: str) -> Image.Image:
    """黒帯（上下）と文字。写真の場所は透明にしておき、下に写真を敷く。"""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    ImageDraw.Draw(img).rectangle([0, BAND_PHOTO_Y, W, BAND_PHOTO_Y + BAND_PHOTO_H], fill=(0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    tf = ImageFont.truetype(font_path, 46)
    tag = plan.header
    tw = tf.getlength(tag) + 60
    d.rounded_rectangle([W / 2 - tw / 2, 120, W / 2 + tw / 2, 196], radius=12, fill=th["tag_bg"])
    d.text((W / 2, 158), tag, font=tf, fill=th["tag_ink"], anchor="mm")
    top = scene.top or scene.text
    _draw_rich(img, _runs(top, "{", "}"), font_path, BAND_TOP_Y, W - 80, 104, th["hi"], 0.0,
               min_size=64, max_lines=3)
    if scene.label and scene.kind == "item":
        bf = ImageFont.truetype(font_path, 50)
        bw = bf.getlength(scene.label) + 60
        by = BAND_PHOTO_Y
        d.rounded_rectangle([W / 2 - bw / 2, by - 40, W / 2 + bw / 2, by + 40], radius=40, fill=th["badge"],
                            outline=(255, 255, 255), width=5)
        d.text((W / 2, by), scene.label, font=bf, fill=(255, 255, 255), anchor="mm")
    if scene.credit:
        cf = ImageFont.truetype(font_path, 24)
        d.text((W - 24, BAND_PHOTO_Y + BAND_PHOTO_H + 14), f"写真: {scene.credit}", font=cf,
               fill=(150, 150, 150), anchor="ra")
    return img


def _band_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead) -> Path:
    layer = _band_layer(plan, s, th, font_path)
    lp = workdir / f"band_{i:02d}.png"
    layer.save(lp)
    photo = _band_photo(s, th, workdir, i)
    caps = _chunks(s.narration, words, dur)
    frames = []
    for k, (t0, text) in enumerate(caps):
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        _draw_rich(img, _runs(text, "「", "」"), font_path, BAND_CAP_Y, W - 80, 112, th["hi"], 0.0,
                   min_size=72, max_lines=2)
        p = workdir / f"scene_{i:02d}_{k:02d}.png"
        img.save(p)
        start = 0.0 if k == 0 else lead + t0
        end = lead + caps[k + 1][0] if k + 1 < len(caps) else seg_dur
        frames.append((p, max(0.1, end - start)))
    lst = workdir / f"frames_{i:02d}.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\nduration {d:.3f}\n" for p, d in frames)
                   + f"file '{frames[-1][0].resolve()}'\n", encoding="utf-8")
    seg = workdir / f"seg_{i:02d}.mp4"
    n = max(1, int(seg_dur * FPS))
    # 写真: 最初に少し寄った状態から「ドン」と戻り、そのあとゆっくり寄っていく
    z = f"if(lt(on,6),1.10-0.016*on,1+0.08*on/{n})"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-i", str(audio), "-loop", "1", "-framerate", str(FPS), "-i", str(photo),
                    "-loop", "1", "-framerate", str(FPS), "-i", str(lp),
                    "-filter_complex",
                    f"[2:v]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{BAND_PHOTO_H}:fps={FPS},"
                    f"eq=contrast=1.06:saturation=1.08[ph];"
                    f"color=c=black:s={W}x{H}:r={FPS}[bk];[bk][ph]overlay=0:{BAND_PHOTO_Y}:shortest=1[a];"
                    f"[3:v]format=rgba[ly];[a][ly]overlay=0:0[b];"
                    f"[0:v]fps={FPS},format=rgba[cap];[b][cap]overlay=0:0:eof_action=repeat,format=yuv420p[v]",
                    "-map", "[v]", "-map", "1:a", "-t", f"{seg_dur:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "18", "-c:a", "aac", "-b:a", "192k", str(seg)], check=True)
    print(f"[time]   {seg_dur:5.1f}秒  [{s.label}] 字幕{len(caps)}枚  写真:{Path(s.photo).name if s.photo else 'なし'}")
    return seg


# ------------------------------------------------------------ viral_clip（実際の映像）
def _parse_clip(spec: str) -> tuple[Path, float, float]:
    """'assets/clips/a.mp4@3-9.5' → (パス, 3.0, 9.5)。範囲がなければ全体。"""
    path, _, rng = spec.partition("@")
    p = Path(path)
    if rng:
        a, _, b = rng.partition("-")
        return p, float(a or 0), float(b) if b else _probe_len(p)
    return p, 0.0, _probe_len(p)


def _probe_len(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def _clip_video(scene, seg_dur: float, workdir: Path, i: int, shot_len: float = CLIP_SHOT,
                ch: int = CLIP_H) -> Path | None:
    """シーンの長さぶん、指定の動画を CLIP_SHOT 秒ずつ切り替えてつなげる（1080 x CLIP_H、音なし）。"""
    specs = [_parse_clip(c) for c in scene.clips]
    specs = [(p, a, b) for p, a, b in specs if p.exists() and b - a > 0.5]
    if not specs:
        return None
    shots, t, k, used = [], 0.0, 0, {}
    while t < seg_dur - 0.05:
        p, a, b = specs[k % len(specs)]
        start = used.get(k % len(specs), a)  # 同じ映像を2回使うときは続きから
        if b - start < 1.0:
            start = a
        d = min(shot_len, seg_dur - t, b - start)
        shots.append((p, start, d))
        used[k % len(specs)] = start + d
        t += d
        k += 1
    vf = (f"scale={W}:{ch}:force_original_aspect_ratio=increase,crop={W}:{ch},"
          f"fps={FPS},setsar=1,eq=contrast=1.05:saturation=1.12")
    parts = []
    for j, (p, a, d) in enumerate(shots):
        out = workdir / f"shot_{i:02d}_{j:02d}.mp4"
        # カットの頭で少しだけ寄った画から戻す（「パッ」と切り替わる感じ）
        z = f"scale=w='iw*(1+0.06*max(0,1-t/0.25))':h=-2:eval=frame,crop={W}:{ch}"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{a:.3f}", "-t", f"{d:.3f}", "-i", str(p),
                        "-vf", vf + "," + z, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                        "-pix_fmt", "yuv420p", str(out)], check=True)
        parts.append(out)
    lst = workdir / f"shots_{i:02d}.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    out = workdir / f"clip_{i:02d}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(out)], check=True)
    return out


def _clip_layer(plan: VideoPlan, scene, th, font_path: str) -> Image.Image:
    """上のタイトル（出しっぱなし）・番号・クレジット。動画の場所は透明。"""
    full = bool(th.get("full"))
    cy, chh = (FULL_Y, FULL_H) if full else (CLIP_Y, CLIP_H)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0 if full else 255))
    if not full:
        ImageDraw.Draw(img).rectangle([0, CLIP_Y, W, CLIP_Y + CLIP_H], fill=(0, 0, 0, 0))
    title = plan.headline or plan.subheader
    if full and plan.series:
        # シリーズ名（毎回同じ）: 「このチャンネル＝これ」と覚えてもらう
        sf = ImageFont.truetype(font_path, 40)
        sw_ = sf.getlength(plan.series) + 48
        d0 = ImageDraw.Draw(img)
        d0.rounded_rectangle([W / 2 - sw_ / 2, 34, W / 2 + sw_ / 2, 92], radius=29, fill=th["hi"])
        d0.text((W / 2, 63), plan.series, font=sf, fill=(10, 10, 10), anchor="mm")
    # タイトル: 黄色＋{ }の中は赤、黒フチ（伸びているチャンネルの定番）
    _draw_rich(img, _runs(title, "{", "}"), font_path, (FULL_TITLE_Y + 25 if plan.series else FULL_TITLE_Y) if full else 270, W - 60,
               104 if full else 118, th["title_hi"], 0.14 if full else 0.12,
               min_size=70 if full else 76, max_lines=2, fill=th["hi"])
    d = ImageDraw.Draw(img)
    if scene.label and scene.kind == "item":
        bf = ImageFont.truetype(font_path, 54 if full else 48)
        bw = bf.getlength(scene.label) + 56
        bh = 82 if full else 74
        d.rounded_rectangle([28, cy + 26, 28 + bw, cy + 26 + bh], radius=bh // 2, fill=th["badge"],
                            outline=(255, 255, 255), width=5)
        d.text((28 + bw / 2, cy + 26 + bh / 2), scene.label, font=bf, fill=(255, 255, 255), anchor="mm")
    credit = scene.credit or ((("Footage credits and licenses in description" if plan.lang == "en"
                                else "映像の出典・ライセンスは説明欄")) if scene.clips else "")
    if credit:
        cf = ImageFont.truetype(font_path, 22)
        d.text((W - 20, cy + 14 if full else cy + chh + 10), credit, font=cf, fill=(200, 200, 200), anchor="ra",
               stroke_width=2 if full else 0, stroke_fill=(0, 0, 0))
    return img


def _draw_words(img, toks, active, font_path, center_y, size, fill, act, stroke=0.14, max_w=W - 80):
    """英語の字幕（1〜3語）。いま読んでいる単語だけ色を変える。全部大文字・太い黒フチ。"""
    toks = [t.upper() for t in toks]
    while True:
        font = ImageFont.truetype(font_path, size)
        sp = font.getlength(" ") + size * 0.16  # 太いフチで単語がくっついて見えないよう広めに
        lines, cur = [], []
        for j, t in enumerate(toks):
            if cur and sum(font.getlength(toks[k]) for k in cur) + sp * len(cur) + font.getlength(t) > max_w:
                lines.append(cur); cur = []
            cur.append(j)
        lines.append(cur)
        widest = max(font.getlength(t) for t in toks)
        if (len(lines) <= 2 and widest <= max_w) or size <= 64:
            break
        size -= 6
    d = ImageDraw.Draw(img)
    lh = int(size * 1.12)
    sw = max(5, int(size * stroke))
    y = center_y - (len(lines) - 1) * lh / 2
    for ln in lines:
        total = sum(font.getlength(toks[k]) for k in ln) + sp * (len(ln) - 1)
        x = W / 2 - total / 2
        for k in ln:
            d.text((x, y), toks[k], font=font, fill=act if k == active else fill, anchor="lm",
                   stroke_width=sw, stroke_fill=(0, 0, 0))
            x += font.getlength(toks[k]) + sp
        y += lh


def _clip_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead) -> Path:
    if th.get("full"):
        return _full_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead)
    video = _clip_video(s, seg_dur, workdir, i, CLIP_SHOT_LOOP if plan.loop else CLIP_SHOT)
    if video is None:  # 動画がなければ写真版で代用
        return _band_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead)
    lp = workdir / f"cliplayer_{i:02d}.png"
    _clip_layer(plan, s, th, font_path).save(lp)
    if plan.lang == "en":
        n_narr = len(s.narration.split())
        caps3 = _chunks_en((s.narration + " " + s.quip).strip(), words, force_at=n_narr)
        caps = [(t0, c) for t0, c, _ in caps3]
        quips = [bool(s.quip) and k0 >= n_narr for _, _, k0 in caps3]
    else:
        full = s.narration + s.quip
        caps = _chunks(full, words, dur)
        plain = lambda x: re.sub(r"[\s、。！？!?…「」『』（）()・〜ー]", "", x)
        quip_from = len(plain(s.narration))
        quips, pos = [], 0
        for _, text in caps:
            quips.append(bool(s.quip) and pos >= quip_from)
            pos += len(plain(text))
    frames = []
    for k, (t0, text) in enumerate(caps):
        is_quip = quips[k]
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        # ふつうの字幕は白（「」は黄色）、ツッコミは全部黄色
        if is_quip:  # 強調扱いにすると途中で改行できないので、文字色ごと黄色にする
            _draw_rich(img, [(text.replace("「", "").replace("」", ""), False)], font_path, CLIP_CAP_Y, W - 70, 106,
                       th["hi"], 0.12, min_size=70, max_lines=2, fill=th["hi"])
        else:
            _draw_rich(img, _runs(text, "「", "」"), font_path, CLIP_CAP_Y, W - 70, 106, th["hi"], 0.12,
                       min_size=70, max_lines=2)
        p = workdir / f"scene_{i:02d}_{k:02d}.png"
        img.save(p)
        start = 0.0 if k == 0 else lead + t0
        end = lead + caps[k + 1][0] if k + 1 < len(caps) else seg_dur
        frames.append((p, max(0.1, end - start)))
    lst = workdir / f"frames_{i:02d}.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\nduration {d:.3f}\n" for p, d in frames)
                   + f"file '{frames[-1][0].resolve()}'\n", encoding="utf-8")
    seg = workdir / f"seg_{i:02d}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-i", str(audio), "-i", str(video), "-loop", "1", "-framerate", str(FPS), "-i", str(lp),
                    "-filter_complex",
                    f"color=c=black:s={W}x{H}:r={FPS}[bk];[2:v]setpts=PTS-STARTPTS[cv];"
                    f"[bk][cv]overlay=0:{CLIP_Y}:eof_action=repeat[a];[3:v]format=rgba[ly];[a][ly]overlay=0:0[b];"
                    f"[0:v]fps={FPS},format=rgba[cap];[b][cap]overlay=0:0:eof_action=repeat,format=yuv420p[v]",
                    "-map", "[v]", "-map", "1:a", "-t", f"{seg_dur:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "18", "-c:a", "aac", "-b:a", "192k", str(seg)], check=True)
    print(f"[time]   {seg_dur:5.1f}秒  [{s.label}] 字幕{len(caps)}枚  映像{len(s.clips)}本")
    return seg


EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"


def _boing(path: Path) -> None:
    """ツッコミの瞬間に鳴らす「ボヨン」（自分で合成するので著作権の心配なし）。"""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "aevalsrc='0.55*sin(2*PI*(170+520*exp(-9*t))*t)*exp(-5*t)':s=44100:d=0.42",
                    "-ac", "2", str(path)], check=True)


def _emoji_img(ch: str, size: int) -> Image.Image | None:
    """カラー絵文字を size ピクセル角で（少し傾けて）。フォントがなければ None。"""
    try:
        f = ImageFont.truetype(EMOJI_FONT, 109)
    except OSError:
        return None
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((80, 80), ch, font=f, embedded_color=True, anchor="mm")
    bb = im.getbbox()
    if not bb:
        return None
    im = im.crop(bb).resize((size, size), Image.LANCZOS).rotate(-12, expand=True, resample=Image.BICUBIC)
    return im


def _quip_frame(img: Image.Image, react: str) -> None:
    """ツッコミの字幕の上に、リアクション絵文字をポンと置く（動画の右上）。"""
    if not react:
        return
    em = _emoji_img(react, 210)
    if em is not None:
        img.alpha_composite(em, (W - em.width - 40, FULL_Y + 70))


def _full_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead) -> Path:
    """viral_full: 大きな動画＋ぼかし背景＋1〜3語ずつの字幕（読んでいる単語に色）。
    ツッコミの瞬間は「グッと寄る＋画面が揺れる＋ボヨン音＋リアクション絵文字」で笑いどころを強調する。"""
    video = _clip_video(s, seg_dur, workdir, i, CLIP_SHOT_LOOP if plan.loop else FULL_SHOT, FULL_H)
    if video is None:
        return _band_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead)
    lp = workdir / f"cliplayer_{i:02d}.png"
    _clip_layer(plan, s, th, font_path).save(lp)
    frames = []
    q_at = None  # ツッコミが始まる時刻（シーンの頭から）
    if plan.lang != "en":
        # 日本語: 短いまとまり（12文字まで）ずつ大きく。ツッコミは黄色で大きめ
        full = s.narration + s.quip
        caps = _chunks(full, words, dur, max_chars=11)
        plain = lambda x: re.sub(r"[\s、。！？!?…「」『』（）()・〜ー]", "", x)
        quip_from, pos = len(plain(s.narration)), 0
        for k, (t0, ctext) in enumerate(caps):
            quip = bool(s.quip) and pos >= quip_from
            pos += len(plain(ctext))
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            start = 0.0 if k == 0 else lead + t0
            if quip:
                if q_at is None:
                    q_at = start
                _draw_rich(img, [(ctext.replace("「", "").replace("」", ""), False)], font_path, FULL_CAP_Y,
                           W - 70, 132, th["hi"], 0.15, min_size=80, max_lines=2, fill=th["hi"])
                _quip_frame(img, s.react)
            else:
                _draw_rich(img, _runs(ctext, "「", "」"), font_path, FULL_CAP_Y, W - 80, 118, th["hi"], 0.14,
                           min_size=76, max_lines=2)
            p = workdir / f"scene_{i:02d}_{k:03d}.png"
            img.save(p)
            end = lead + caps[k + 1][0] if k + 1 < len(caps) else seg_dur
            frames.append((p, max(0.1, end - start)))
    else:
        text = (s.narration + " " + s.quip).strip()
        toks = text.split()
        times = _word_times(toks, words)
        n_narr = len(s.narration.split())
        caps = _groups_en(toks, n_narr)
        for c, k0 in enumerate(caps):
            k1 = caps[c + 1] if c + 1 < len(caps) else len(toks)
            chunk = [t.rstrip(",.") if not t.endswith(("!", "?", "…")) else t for t in toks[k0:k1]]
            quip = bool(s.quip) and k0 >= n_narr
            for j in range(k0, k1):
                img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                start = 0.0 if j == 0 else lead + max(0.0, times[j] - 0.05)
                if quip and q_at is None:
                    q_at = start
                _draw_words(img, chunk, j - k0, font_path, FULL_CAP_Y, 126 if quip else 112,
                            th["hi"] if quip else (255, 255, 255), th["act_quip"] if quip else th["act"])
                if quip:
                    _quip_frame(img, s.react)
                p = workdir / f"scene_{i:02d}_{j:03d}.png"
                img.save(p)
                nxt = lead + max(0.0, times[j + 1] - 0.05) if j + 1 < len(toks) else seg_dur
                frames.append((p, max(0.04, nxt - start)))
    lst = workdir / f"frames_{i:02d}.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\nduration {d:.3f}\n" for p, d in frames)
                   + f"file '{frames[-1][0].resolve()}'\n", encoding="utf-8")
    seg = workdir / f"seg_{i:02d}.mp4"
    # ツッコミの瞬間: 0.12秒でグッと寄って（1.18倍）、0.3秒だけ画面を揺らす
    if q_at is not None and plan.funny:
        q = f"{q_at:.3f}"
        z = f"(1+0.18*min(1,max(0,(t-{q})/0.12)))"
        zoom = (f"scale=w='trunc({W}*{z}/2)*2':h=-2:eval=frame,"
                f"crop={W}:{FULL_H}:x='(iw-{W})/2+14*sin(t*95)*between(t,{q},{q}+0.3)':"
                f"y='(ih-{FULL_H})/2+10*cos(t*80)*between(t,{q},{q}+0.3)'")
        boing = workdir / "boing.wav"
        if not boing.exists():
            _boing(boing)
        sfx_in = ["-i", str(boing)]
        afilt = f";[4:a]adelay={int(q_at * 1000)}|{int(q_at * 1000)},volume=0.9[bo];[1:a][bo]amix=inputs=2:normalize=0:duration=first[aout]"
        amap = "[aout]"
    else:
        zoom, sfx_in, afilt, amap = "null", [], "", "1:a"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-i", str(audio), "-i", str(video), "-loop", "1", "-framerate", str(FPS), "-i", str(lp),
                    *sfx_in,
                    "-filter_complex",
                    f"[2:v]setpts=PTS-STARTPTS,split[c1][c2r];[c2r]{zoom}[c2];"
                    f"[c1]scale={W // 4}:{H // 4}:force_original_aspect_ratio=increase,crop={W // 4}:{H // 4},"
                    f"boxblur=12:2,eq=brightness=-0.22:saturation=1.1,scale={W}:{H}[bk];"
                    f"[bk][c2]overlay=0:{FULL_Y}:eof_action=repeat[a];[3:v]format=rgba[ly];[a][ly]overlay=0:0[b];"
                    f"[0:v]fps={FPS},format=rgba[cap];[b][cap]overlay=0:0:eof_action=repeat,format=yuv420p[v]"
                    + afilt,
                    "-map", "[v]", "-map", amap, "-t", f"{seg_dur:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "18", "-c:a", "aac", "-b:a", "192k", str(seg)], check=True)
    print(f"[time]   {seg_dur:5.1f}秒  [{s.label}] 字幕{len(caps)}組  映像{len(s.clips)}本"
          + (f"  ツッコミ{q_at:.1f}秒" if q_at is not None else ""))
    return seg


SMALL = {"a", "an", "the", "in", "on", "at", "to", "of", "and", "so", "their", "they", "up", "it", "its",
         "is", "are", "can", "for", "with", "from", "that", "this", "your", "you", "but", "or", "one", "if"}


def _groups_en(toks: list[str], force_at: int = -1, max_words: int = 3, max_chars: int = 18) -> list[int]:
    """viral_full の字幕: 1〜3語ずつの組（先頭の語の番号を返す）。文の切れ目で区切り、
    a / the / in のような短い語を組の最後に残さない・文の途中で1語だけの組を作らない。"""
    plain = lambda t: re.sub(r"[^a-z0-9']", "", t.lower())
    ends = lambda t: t[-1] in ".!?…"
    # 1) 文（と読点）ごとに分ける。ナレーションとツッコミの境目でも必ず分ける
    parts, cur = [], []
    for i, tk in enumerate(toks):
        if cur and i == force_at:
            parts.append(cur); cur = []
        cur.append(i)
        if ends(tk) or (tk.endswith(",") and len(cur) >= 2):
            parts.append(cur); cur = []
    if cur:
        parts.append(cur)
    # 読点で1語だけ離れた部分（"Instead," / "Stealth mode, on."の"on."）は隣とまとめる
    merged = []
    for pt in parts:
        if merged and (len(pt) == 1 and toks[merged[-1][-1]].endswith(",") and pt[0] != force_at
                       or len(merged[-1]) == 1 and toks[merged[-1][-1]].endswith(",")):
            merged[-1] = merged[-1] + pt
        else:
            merged.append(pt)
    parts = merged
    # 2) それぞれを、なるべく均等に max_words 語・max_chars 文字以内の組にする
    groups = []
    for pt in parts:
        gs = _split_best(pt, toks, max_words, max_chars)
        groups.extend(gs)
    # 3) 文の途中の1語だけの組は、前の組（同じ文）にくっつける
    out = []
    for g in groups:
        if out and len(g) == 1 and g[0] != force_at and not ends(toks[g[0] - 1]) \
                and not toks[g[0] - 1].endswith(",") and len(out[-1]) < max_words + 1:
            out[-1].append(g[0])
        else:
            out.append(list(g))
    return [g[0] for g in out]


def _split_best(pt: list[int], toks: list[str], max_words: int, max_chars: int) -> list[list[int]]:
    """1つの文を字幕の組に分ける一番よい分け方（短い語で終わる・1語だけ・組の数が多い ほど減点）。"""
    plain = lambda t: re.sub(r"[^a-z0-9']", "", t.lower())
    n = len(pt)
    best = [(0.0, [])] + [(float("inf"), [])] * n
    for e in range(1, n + 1):
        for b in range(max(0, e - max_words - 1), e):
            g = pt[b:e]
            text = " ".join(toks[x] for x in g)
            over = len(g) > max_words or len(text) > max_chars
            if over and len(g) > 1:
                cost = 8.0 * (len(g) - max_words if len(g) > max_words else 1)
            else:
                cost = 0.0
            cost += 1.0                                           # 組が増えるほど少し減点
            if e < n and plain(toks[g[-1]]) in SMALL:
                cost += 3.0                                       # "in" "the" で終わる
            if len(g) == 1 and n > 1:
                cost += 2.5                                       # 1語だけ
            c = best[b][0] + cost
            if c < best[e][0]:
                best[e] = (c, best[b][1] + [g])
    return best[n][1]


def _word_times(toks: list[str], words: list[tuple[float, float, str]]) -> list[float]:
    """字幕の各単語が読み上げられる時刻（音声側の単語と順番に照らし合わせる）。"""
    norm = lambda w: re.sub(r"[^0-9a-z]", "", w.lower())
    times, j = [], 0
    for tk in toks:
        n = norm(tk)
        t = times[-1] if times else 0.0
        for k in range(j, min(j + 4, len(words))):
            w = norm(words[k][2])
            if w and n and (n.startswith(w) or w.startswith(n)):
                t, j = words[k][0], k + 1
                break
        times.append(t)
    return times


# ------------------------------------------------------------ viral_story（画面いっぱいの3Dミニストーリー）
def _pon(path: Path) -> None:
    """場面の切りかわりの「ポン」（やわらかい木琴っぽい音）。"""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                    "-i", "sine=f=1046:d=0.35:r=24000", "-f", "lavfi", "-i", "sine=f=1568:d=0.35:r=24000",
                    "-filter_complex", "[0][1]amix=inputs=2:weights=1 0.35,afade=t=out:st=0:d=0.33,volume=0.5",
                    "-ac", "1", str(path)], check=True)


def _sfx_png(text: str, th, font_path: str, out: Path, k: int) -> tuple[int, int]:
    """擬音の文字（オレンジ＋白ふち、少し傾ける）を透明PNGにする。左上の座標を返す。"""
    font = ImageFont.truetype(font_path, 104)
    pad = 40
    w = int(font.getlength(text)) + pad * 2
    img = Image.new("RGBA", (w, 104 + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((pad, pad + 52), text, font=font, fill=th["sfx"], anchor="lm", stroke_width=11, stroke_fill=(255, 250, 238))
    img = img.rotate(6 if k % 2 == 0 else -6, resample=Image.BICUBIC, expand=True)
    img.save(out)
    cx, cy = STORY_SFX[k % len(STORY_SFX)]
    x = min(max(10, cx - img.width // 2), W - img.width - 10)
    return x, cy - img.height // 2


def _story_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead, model_dir) -> Path:
    full = s.narration + s.quip
    caps = _chunks(full, words, dur, max_chars=14)
    frames = []
    for k, (t0, text) in enumerate(caps):
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        _draw_rich(img, _runs(text, "「", "」"), font_path, STORY_CAP_Y, W - 120, 76, th["hi"], 0.13,
                   min_size=60, max_lines=2, stroke_fill=th["cap_stroke"])
        p = workdir / f"scene_{i:02d}_{k:02d}.png"
        img.save(p)
        start = 0.0 if k == 0 else lead + t0
        end = lead + caps[k + 1][0] if k + 1 < len(caps) else seg_dur
        frames.append((p, max(0.1, end - start)))
    lst = workdir / f"frames_{i:02d}.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\nduration {d:.3f}\n" for p, d in frames)
                   + f"file '{frames[-1][0].resolve()}'\n", encoding="utf-8")
    # 擬音: "ゴシゴシ@0.1" → シーンの10%の時点で出して、次の擬音（なければ1.6秒後）まで出す
    marks = []
    for spec in s.sfx:
        text, _, at = spec.partition("@")
        marks.append((text, float(at or 0) * seg_dur))
    inputs, chain, last = [], "", "[bm]"
    for k, (text, t0) in enumerate(marks):
        t1 = min(seg_dur, marks[k + 1][1] if k + 1 < len(marks) else t0 + 1.6, t0 + 1.8)
        sp = workdir / f"sfx_{i:02d}_{k}.png"
        x, y = _sfx_png(text, th, font_path, sp, k + i)
        inputs += ["-loop", "1", "-framerate", str(FPS), "-i", str(sp)]
        n = 4 + k
        # 上からポンと落ちてきて、少し跳ねる
        yexp = f"{y}-46*max(0,1-(t-{t0:.2f})/0.14)+8*sin(min(1,max(0,(t-{t0:.2f}-0.14)/0.2))*PI)"
        chain += (f"[{n}:v]format=rgba[s{k}];{last}[s{k}]overlay=x={x}:y='{yexp}':"
                  f"enable='between(t,{t0:.2f},{t1:.2f})'[o{k}];")
        last = f"[o{k}]"
    seg = workdir / f"seg_{i:02d}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-i", str(audio), "-framerate", str(FPS), "-i", str(model_dir / "f_%05d.jpg"),
                    "-f", "lavfi", "-i", "nullsrc=s=16x16", *inputs,
                    "-filter_complex",
                    f"[2:v]scale={W}:{H}:flags=lanczos,unsharp=5:5:0.5,format=rgba[bm];{chain}"
                    f"[0:v]fps={FPS},format=rgba[cap];{last}[cap]overlay=0:0:eof_action=repeat,format=yuv420p[v]",
                    "-map", "[v]", "-map", "1:a", "-t", f"{seg_dur:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "18", "-c:a", "aac", "-b:a", "192k", str(seg)], check=True)
    print(f"[time]   {seg_dur:5.1f}秒  [{s.label}] 字幕{len(caps)}枚  擬音{len(marks)}  3D:{s.anim}")
    return seg


# ------------------------------------------------------------ 本体
def build(plan: VideoPlan, cfg: dict, workdir: Path, out: Path, allow_silent: bool = False) -> Path:
    th = THEMES.get(plan.style, THEMES["viral"])
    font_path = _font(cfg.get("font"))
    gap = float(cfg.get("scene_gap", 0.2))
    if plan.loop:  # 場面の間の「間」を詰める
        gap = 0.06
    elif th.get("full"):  # 海外向けの形もテンポ重視
        gap = 0.08
    lead = 0.25  # 「ドン」のあとに声が始まるまで
    full = bool(plan.model3d and plan.model3d_full)
    base = _base(plan, th, font_path, full)
    boom = workdir / "boom.wav"
    _pon(boom) if th.get("story") else _boom(boom)

    # 1) 音声と字幕
    jobs = []
    for i, s in enumerate(plan.scenes):
        voice = workdir / f"voice_{i:02d}.mp3"
        said = (s.narration + " " + s.quip).strip() if plan.lang == "en" else s.narration + s.quip
        dur, words = tts.synthesize_words(said, voice, cfg, allow_silent)
        seg_dur = lead + dur + (0.0 if plan.loop and i == len(plan.scenes) - 1 else gap)
        audio = workdir / f"audio_{i:02d}.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(boom), "-i", str(voice),
                        "-filter_complex", f"[1]adelay={int(lead * 1000)}[v];[0][v]amix=inputs=2:normalize=0:duration=longest,"
                        f"apad,atrim=0:{seg_dur:.3f}", "-ar", "44100", "-ac", "2", str(audio)], check=True)
        jobs.append((s, audio, seg_dur, dur, words))

    if th.get("clip"):
        segs = [_clip_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead)
                for i, (s, audio, seg_dur, dur, words) in enumerate(jobs)]
        total = sum(j[2] for j in jobs)
        print(f"[time] 合計 {total:.1f}秒")
        return _finish(plan, cfg, th, segs, total, out)

    if th.get("band"):
        segs = [_band_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead)
                for i, (s, audio, seg_dur, dur, words) in enumerate(jobs)]
        total = sum(j[2] for j in jobs)
        print(f"[time] 合計 {total:.1f}秒")
        return _finish(plan, cfg, th, segs, total, out)

    # 2) 3Dモデルのアニメーション（声に合わせて口を動かす）
    model_dirs = {}
    if plan.model3d:
        model_dirs = _render_3d(plan, jobs, workdir, lead)

    if th.get("story") and full and len(model_dirs) == len(jobs):
        segs = [_story_segment(plan, s, i, audio, seg_dur, dur, words, th, font_path, workdir, lead, model_dirs[i])
                for i, (s, audio, seg_dur, dur, words) in enumerate(jobs)]
        total = sum(j[2] for j in jobs)
        print(f"[time] 合計 {total:.1f}秒")
        return _finish(plan, cfg, th, segs, total, out)

    # 3) 画面を組み立てる
    segs, total = [], 0.0
    for i, (s, audio, seg_dur, dur, words) in enumerate(jobs):
        layer = _scene_layer(base, s, th, font_path, with_emoji=i not in model_dirs)
        caps = _chunks(s.narration, words, dur)
        cap_y = 1560 if full else 1470 if model_dirs else 1390
        frames = []
        use3d = i in model_dirs
        if use3d:  # 背景は1枚、字幕は透明な別レイヤー（猫の上に重ねる）
            bgp = workdir / f"bg_{i:02d}.png"
            (layer if full else layer.convert("RGB")).save(bgp)
        for k, (t0, text) in enumerate(caps):
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0)) if use3d else layer.copy()
            _draw_rich(img, _runs(text, "「", "」"), font_path, cap_y, W - 80, 118, th["hi"], 0.12,
                       min_size=76, max_lines=2)
            p = workdir / f"scene_{i:02d}_{k:02d}.png"
            (img if use3d else img.convert("RGB")).save(p)
            start = 0.0 if k == 0 else lead + t0
            end = lead + caps[k + 1][0] if k + 1 < len(caps) else seg_dur
            frames.append((p, max(0.1, end - start)))
        lst = workdir / f"frames_{i:02d}.txt"
        lst.write_text("".join(f"file '{p.resolve()}'\nduration {d:.3f}\n" for p, d in frames)
                       + f"file '{frames[-1][0].resolve()}'\n", encoding="utf-8")
        seg = workdir / f"seg_{i:02d}.mp4"
        n = max(1, int(seg_dur * FPS))
        enc = ["-map", "[v]", "-map", "1:a", "-t", f"{seg_dur:.3f}", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "18", "-c:a", "aac", "-b:a", "192k", str(seg)]
        if i in model_dirs and full:
            # 3D（背景ごと）を拡大して敷き、その上にタイトル・字幕の透明レイヤーを重ねる
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                            "-i", str(audio), "-framerate", str(FPS), "-i", str(model_dirs[i] / "f_%05d.jpg"),
                            "-loop", "1", "-framerate", str(FPS), "-i", str(bgp),
                            "-filter_complex",
                            f"[2:v]scale={W}:{H}:flags=lanczos,unsharp=5:5:0.6,noise=alls=5:allf=t,"
                            f"vignette=PI/5,format=rgba[m];"
                            f"[3:v]format=rgba[ov];[m][ov]overlay=0:0[bm];"
                            f"[0:v]fps={FPS},format=rgba[cap];[bm][cap]overlay=0:0:eof_action=repeat,format=yuv420p[v]",
                            *enc], check=True)
        elif i in model_dirs:
            # 背景（タイトル・字幕）の上に3Dの猫を重ねる。カメラの動きは3D側でつける
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                            "-i", str(audio), "-framerate", str(FPS), "-i", str(model_dirs[i] / "f_%05d.png"),
                            "-loop", "1", "-framerate", str(FPS), "-i", str(bgp),
                            "-filter_complex",
                            f"[3:v]format=rgba[bg];[2:v]scale={MODEL_PX}:{MODEL_PX}[m];"
                            f"[bg][m]overlay=x=(W-w)/2:y={MODEL_Y}:eof_action=repeat[bm];"
                            f"[0:v]fps={FPS},format=rgba[cap];[bm][cap]overlay=0:0:eof_action=repeat,format=yuv420p[v]",
                            *enc], check=True)
        else:
            # 最初の0.2秒で少し寄って「ドン」と出し、そのあとゆっくりズーム
            z = f"if(lt(on,6),1.06-0.01*on,1+0.04*on/{n})"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                            "-i", str(audio), "-filter_complex",
                            f"[0:v]fps={FPS},scale={W * 2}:{H * 2},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':"
                            f"y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},format=yuv420p[v]", *enc], check=True)
        segs.append(seg)
        total += seg_dur
        print(f"[time]   {seg_dur:5.1f}秒  [{s.label}] 字幕{len(caps)}枚" + (f"  3D:{s.anim}" if i in model_dirs else ""))
    print(f"[time] 合計 {total:.1f}秒")
    return _finish(plan, cfg, th, segs, total, out)


def _finish(plan, cfg, th, segs, total, out):
    bgm = Path(plan.bgm) if plan.bgm and Path(plan.bgm).exists() else None
    if bgm is None:
        bdir = Path(cfg.get("bgm_dir", "assets/bgm"))
        bgms = sorted(p for p in bdir.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg")) if bdir.exists() else []
        bgm = bgms[plan.seed % len(bgms)] if bgms else None
    vol = plan.bgm_volume if plan.bgm_volume is not None else float(cfg.get("bgm_volume", 0.12))
    out.parent.mkdir(parents=True, exist_ok=True)
    render.finalize(segs, total, out, bgm, vol, th["badge"], loop=plan.loop)
    global last_total
    last_total = total
    return out
