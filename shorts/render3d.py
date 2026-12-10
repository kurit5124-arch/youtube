"""3D版の「今日は何の日クイズ」。

3Dのスタジオ（moshimo/sim3d の studio 場面：日めくりカレンダー・動く主人公・紙ふぶき）を
1本つづきで書き出し、その上にクイズの文字カード（透明なPNG）を重ねる。

  config.yaml の  render3d: true  か、main.py --3d で使われる。
  3Dの書き出しには Node.js と Playwright（Chromium）が必要。
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import illust, render
from .models import Scene, VideoPlan

W, H, FPS = render.W, render.H, render.FPS
SR = 44100
SIM = Path(__file__).resolve().parent.parent / "moshimo" / "sim3d"
WEEK = "月火水木金土日"

# カードの位置（3Dのカレンダーの前。下には主人公が見える）
CX0, CY0, CX1 = 60, 545, W - 60


def _outlined(d: ImageDraw.ImageDraw, xy, text, font, fill=(255, 255, 255), stroke=(20, 16, 50), sw=10, anchor="mm"):
    d.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=sw, stroke_fill=stroke)


def draw_overlay(plan: VideoPlan, scene: Scene, font_path: str, accent) -> Image.Image:
    """背景なし（透明）の文字レイヤー。"""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    navy = (20, 16, 50)

    # 見出し（上）
    _outlined(d, (W // 2, 250), plan.header, ImageFont.truetype(font_path, 92), sw=12)
    sub_font = ImageFont.truetype(font_path, 62)
    sw_ = sub_font.getlength(plan.subheader) + 80
    d.rounded_rectangle([W / 2 - sw_ / 2, 330, W / 2 + sw_ / 2, 425], radius=48, fill=accent, outline=(255, 255, 255), width=5)
    d.text((W // 2, 378), plan.subheader, font=sub_font, fill=navy, anchor="mm")

    if scene.kind == "hook":
        # カレンダーを見せるのでカードは出さない。主人公の下に大きな文字
        f = ImageFont.truetype(font_path, 120)
        lines = [l for l in scene.text.split("\n") if l] or [scene.text]
        y = 1600 - (len(lines) - 1) * 70
        for line in lines:
            _outlined(d, (W // 2, y), line, f, fill=accent, sw=14)
            y += 140
        if scene.label:
            lf = ImageFont.truetype(font_path, 58)
            lw = lf.getlength(scene.label) + 70
            d.rounded_rectangle([W / 2 - lw / 2, 1395, W / 2 + lw / 2, 1485], radius=45, fill=(255, 79, 163), outline=(255, 255, 255), width=5)
            d.text((W // 2, 1440), scene.label, font=lf, fill=(255, 255, 255), anchor="mm")
        return img

    # カードの高さは中身で決める
    if scene.choices:
        q_h, row_h, gap_y = 230, 96, 20
        cy1 = CY0 + 70 + q_h + 20 + 3 * (row_h + gap_y) + 30
    else:
        cy1 = 1150 if scene.kind != "outro" else 1110
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle([CX0 + 10, CY0 + 16, CX1 + 10, cy1 + 16], radius=46, fill=(0, 0, 0, 110))
    img = Image.alpha_composite(img, card.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([CX0, CY0, CX1, cy1], radius=46, fill=(255, 255, 255, 238), outline=accent + (255,), width=6)

    if scene.label:
        lf = ImageFont.truetype(font_path, 58)
        lw = lf.getlength(scene.label) + 70
        col = (34, 197, 94) if scene.reveal else accent
        d.rounded_rectangle([W / 2 - lw / 2, CY0 - 48, W / 2 + lw / 2, CY0 + 48], radius=48, fill=col, outline=(255, 255, 255), width=5)
        d.text((W // 2, CY0), scene.label, font=lf, fill=(255, 255, 255) if scene.reveal else navy, anchor="mm")

    if scene.choices:
        font, lines, lh = render.fit_text(scene.text, font_path, CX1 - CX0 - 110, q_h, start=64, minimum=34)
        y = CY0 + 70 + (q_h - len(lines) * lh) / 2 + lh / 2
        for line in lines:
            d.text((W // 2, y), line, font=font, fill=(25, 25, 35), anchor="mm")
            y += lh
        if scene.emoji:
            em = illust.image(scene.emoji, 130, angle=-10)
            if em:
                img.alpha_composite(em, (int(CX1 - em.width + 25), int(CY0 - em.height / 2 - 5)))
                d = ImageDraw.Draw(img)
        size = 62
        while size > 38:
            cf = ImageFont.truetype(font_path, size)
            room = (CX1 - CX0 - 100) - 120 - cf.getlength(scene.reveal_label) - 30
            if max(cf.getlength(c) for c in scene.choices) <= room:
                break
            size -= 2
        cf = ImageFont.truetype(font_path, size)
        top = CY0 + 70 + q_h + 20
        for i, ch in enumerate(scene.choices):
            y0 = top + i * (row_h + gap_y)
            box = [CX0 + 45, y0, CX1 - 45, y0 + row_h]
            if scene.reveal and i == scene.answer:
                d.rounded_rectangle(box, radius=row_h // 2, fill=(34, 197, 94))
                d.text((box[0] + 55, y0 + row_h / 2), ch, font=cf, fill=(255, 255, 255), anchor="lm")
                d.text((box[2] - 55, y0 + row_h / 2), scene.reveal_label, font=cf, fill=(255, 255, 255), anchor="rm")
            elif scene.reveal:
                d.rounded_rectangle(box, radius=row_h // 2, fill=(229, 231, 235))
                d.text((box[0] + 55, y0 + row_h / 2), ch, font=cf, fill=(160, 160, 170), anchor="lm")
            else:
                d.rounded_rectangle(box, radius=row_h // 2, fill=(243, 244, 246), outline=accent, width=6)
                d.text((box[0] + 55, y0 + row_h / 2), ch, font=cf, fill=(25, 25, 35), anchor="lm")
    else:
        top_y, bottom_y = CY0 + 75, cy1 - 55
        if scene.emoji:
            em = illust.image(scene.emoji, 150, angle=-8)
            if em:
                img.alpha_composite(em, (int(CX1 - em.width + 25), int(CY0 - em.height / 2 - 5)))
                d = ImageDraw.Draw(img)
        if scene.subtext:
            hf, hl, hlh = render.fit_text(scene.text, font_path, CX1 - CX0 - 100, 170, start=76, minimum=42)
            sf, sl, slh = render.fit_text(scene.subtext, font_path, CX1 - CX0 - 110,
                                          bottom_y - top_y - len(hl) * hlh - 25, start=48, minimum=28)
            block = len(hl) * hlh + 25 + len(sl) * slh
            y = (top_y + bottom_y) / 2 - block / 2 + hlh / 2
            for line in hl:
                d.text((W // 2, y), line, font=hf, fill=(25, 25, 35), anchor="mm")
                y += hlh
            y += 25 - hlh / 2 + slh / 2
            for line in sl:
                d.text((W // 2, y), line, font=sf, fill=(70, 70, 85), anchor="mm")
                y += slh
        else:
            font, lines, lh = render.fit_text(scene.text, font_path, CX1 - CX0 - 110, bottom_y - top_y,
                                              start=100 if scene.kind == "outro" else 76)
            y = (top_y + bottom_y) / 2 - (len(lines) - 1) * lh / 2
            for line in lines:
                d.text((W // 2, y), line, font=font, fill=(25, 25, 35), anchor="mm")
                y += lh

    if scene.countdown:
        # 主人公の顔にかからないよう右よせ
        cx, cy, r = 880, 1330, 92
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent, outline=(255, 255, 255), width=8)
        d.text((cx, cy), str(scene.countdown), font=ImageFont.truetype(font_path, 124), fill=navy, anchor="mm")
    return img


# ------------------------------------------------------------------ 3D
def _date_params(plan: VideoPlan) -> dict:
    m = re.match(r"(\d+)月(\d+)日", plan.subheader)
    month, day = (int(m.group(1)), int(m.group(2))) if m else (1, 1)
    date = dt.date.fromordinal(plan.seed) if plan.seed > 0 else dt.date(2000, month, day)
    if (date.month, date.day) != (month, day):
        date = dt.date(2000, month, day)
    prev = date - dt.timedelta(days=1)
    holiday = any(s.label == "今日は祝日" for s in plan.scenes) or "祝日" in plan.title
    return {"month": month, "day": day, "weekday": "祝" if holiday else WEEK[date.weekday()],
            "prev_month": prev.month, "prev_day": prev.day, "prev_weekday": WEEK[prev.weekday()]}


def _kind(s: Scene) -> str:
    if s.kind in ("hook", "outro"):
        return s.kind
    if s.countdown:
        return "countdown"
    if s.reveal:
        return "reveal"
    return "question" if s.choices else "item"


def _node_env() -> dict:
    env = os.environ.copy()
    if "NODE_PATH" not in env:
        try:
            env["NODE_PATH"] = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
        except FileNotFoundError:
            pass
    return env


def render_3d(params: dict, total: float, workdir: Path, scale: float = 1.0) -> Path:
    w, h = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
    key = hashlib.sha1(json.dumps([params, round(total, 3), w, h], sort_keys=True).encode()
                       + (SIM / "scenes.js").read_bytes() + (SIM / "character.js").read_bytes()).hexdigest()[:12]
    out = workdir / f"studio_{key}"
    n = max(1, round(total * FPS))
    if out.exists() and len(list(out.glob("*.jpg"))) >= n:
        print(f"[3d] キャッシュを使います {out}")
        return out
    shutil.rmtree(out, ignore_errors=True)
    print(f"[3d] スタジオを書き出し中（{n}コマ {w}x{h}）… 数十分かかることがあります")
    subprocess.run(["node", str(SIM / "render.js"), "studio", json.dumps(params, ensure_ascii=False),
                    f"{total:.3f}", str(FPS), str(out), str(w), str(h)], check=True, env=_node_env())
    return out


def _load_audio(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def build(plan: VideoPlan, audios: list[tuple[Path, float]], cfg: dict, workdir: Path, font: str, gap: float) -> tuple[Path, float]:
    """1本つづきの3D映像＋文字＋声。戻り値は (動画, 秒数)。BGM とバーは render.finalize で。"""
    accent = render.accent_of(plan)
    starts, t = [], 0.0
    for _, d in audios:
        starts.append(t)
        t += d
    total = t

    # 3Dに渡す場面の流れ（いつ・何の場面か・いつしゃべっているか）
    segs = []
    for s, (a, d), t0 in zip(plan.scenes, audios, starts):
        seg = {"t": round(t0, 3), "d": round(d, 3), "k": _kind(s)}
        if s.narration and not s.countdown:
            off = 0.6 if s.reveal else 0.0
            talk = max(0.3, d - gap - (0.9 if s.reveal else 0.0))
            seg["talk"] = [round(t0 + off, 3), round(t0 + off + talk, 3)]
        segs.append(seg)
    params = {"date": _date_params(plan), "accent": list(accent), "segs": segs}
    frames_dir = render_3d(params, total, workdir, float(cfg.get("render3d_scale", 1.0)))

    # 声をつなげる（各場面の長さにそろえる）
    track = np.zeros(int(total * SR) + SR, dtype=np.float32)
    for (a, d), t0 in zip(audios, starts):
        x = _load_audio(a)[: int(d * SR)]
        i = int(t0 * SR)
        track[i:i + len(x)] += x[: len(track) - i]
    wav = workdir / "voice_all.f32"
    track[: int(total * SR)].clip(-1, 1).tofile(wav)

    overlays = [draw_overlay(plan, s, font, accent) for s in plan.scenes]
    for i, o in enumerate(overlays):
        o.save(workdir / f"overlay_{i:02d}.png")

    seg = workdir / "seg_3d.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(wav),
                            "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-t", f"{total:.3f}", str(seg)],
                           stdin=subprocess.PIPE)
    n = max(1, round(total * FPS))
    files = sorted(frames_dir.glob("*.jpg"))
    idx = 0
    for f in range(n):
        tt = f / FPS
        while idx + 1 < len(starts) and tt >= starts[idx + 1]:
            idx += 1
        bg = Image.open(files[min(f, len(files) - 1)]).convert("RGBA")
        if bg.size != (W, H):
            bg = bg.resize((W, H), Image.LANCZOS)
        ov = overlays[idx]
        u = tt - starts[idx]
        if idx > 0 and u < 0.2 and not plan.scenes[idx].countdown and not plan.scenes[idx - 1].countdown:
            # 前のカードからふわっと切りかえ
            ov = Image.blend(overlays[idx - 1], ov, u / 0.2)
        bg.alpha_composite(ov)
        enc.stdin.write(bg.convert("RGB").tobytes())
        if f % 300 == 0:
            print(f"[3d] 合成 {f}/{n}")
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg で3D動画を作れませんでした")
    return seg, total
