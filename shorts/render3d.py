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


# イラスト（絵文字）→ 3D模型（moshimo/sim3d/props.js）。opt は色などの違い
PROP_OF_EMOJI: dict[str, tuple[str, dict]] = {}
for _k, _ems, _opt in [
    ("scroll", "📜", {}), ("mic", "🎤", {}), ("note", "🎵🎹🎸", {}), ("crown", "👑", {}),
    ("hardhat", "👷✊", {}), ("tv", "📺📡📻", {}), ("train", "🚄🚃🚉🚇", {}), ("plane", "✈️🛫", {}),
    ("rocket", "🚀🛰️🌕", {}), ("ship", "🚢⚓", {}), ("car", "🚗🚌🚚🚲", {}), ("tower", "🗼🌉", {}),
    ("building", "🏢🏨🏦🏬🏪", {}), ("castle", "🏯", {}), ("torii", "⛩️🛕", {}), ("temple", "🏛️", {}),
    ("ballot", "🗳️", {}), ("scales", "⚖️", {}), ("kabuto", "⚔️🎖️🤼🥋", {}), ("dove", "🕊️🐦", {}),
    ("globe", "🌍🌐", {}), ("trophy", "🏅🏆🥇⛳🏃⛷️🏊💪", {}),
    ("ball", "⚽", {"v": "soccer"}), ("ball", "⚾", {"v": "baseball"}), ("ball", "🏀", {"v": "basket"}),
    ("ball", "🎾", {"v": "tennis"}), ("ball", "🏉", {"v": "rugby"}),
    ("book", "📖📚✏️", {}), ("newspaper", "📰", {}), ("gradcap", "🏫🎓", {}), ("bulb", "💡🔋", {}),
    ("atom", "⚛️🔬", {}), ("computer", "💻📱📞🎮", {}), ("robot", "🤖", {}), ("camera", "📷🎬🎞️", {}),
    ("cake", "🎂🍰🍫🍦🍬🍡", {}), ("gift", "🎉📅🗓️🎌🎎🎍💐👔", {}), ("bowl", "🍜🍚🍙🍛🍲🍳🍽️🍣🍕🍔🍞🍖🥚🧀", {}),
    ("cup", "☕🍵🥛🍶🍺🍷", {}),
    ("fruit", "🍎", {}), ("fruit", "🍊", {"c": 0xFF8C1A}), ("fruit", "🍓🍅", {"c": 0xE5383B}),
    ("fruit", "🍌", {"c": 0xFFD43B}), ("fruit", "🍇", {"c": 0x7B2CBF}), ("fruit", "🥕", {"c": 0xFF7A1A}),
    ("animal", "🐱🐯🦁🐵", {}), ("animal", "🐶🐴🐮🐷🐾", {"c": 0xC68B59, "ear": "ball"}),
    ("animal", "🐼", {"c": 0xFFFFFF, "ear": "ball", "earc": 0x111111, "patch": True}),
    ("animal", "🐻🐨", {"c": 0x8B5A2B, "ear": "ball"}), ("animal", "🐰", {"c": 0xFFFFFF, "ear": "long"}),
    ("animal", "🐘🦒🐧🐔🦖🐢🐛🐜🐝🦋", {"c": 0x9AA5B1, "ear": "ball"}),
    ("fish", "🐟🐙", {}), ("fish", "🐳🐬", {"c": 0x4D7CFE}), ("fish", "🎏", {"c": 0xE5383B}),
    ("flower", "🌸", {}), ("flower", "🌻", {"c": 0xFFD43B, "cc": 0x6B3B1F}), ("flower", "🌹🌺💕💝", {"c": 0xE5383B}),
    ("tree", "🌳🌲🌿🎋", {}), ("tree", "🎄", {"xmas": True}), ("mountain", "⛰️🗻🗾", {}),
    ("mountain", "🌋", {"volcano": True}), ("water", "🌊💧🏞️☔🏝️♨️🌀", {}), ("fire", "🔥💥🚒", {}),
    ("siren", "🚨👮", {}), ("heart", "💑💒", {}), ("letter", "✉️📮", {}), ("money", "💴📈", {}),
    ("flag", "🚩", {}), ("people", "🧒👴👘", {}), ("star", "⭐🌙🌈⚡⛅", {}), ("star", "☀️", {"sun": True}),
    ("snowman", "⛄", {}), ("pumpkin", "🎃👹", {}), ("pill", "🏥🩺💊🦷", {}), ("question", "❓🕰️", {}),
]:
    for _e in re.findall(r".\ufe0f?", _ems):
        PROP_OF_EMOJI.setdefault(_e, (_k, _opt))

# 巻物・画面などに書く言葉が見つからないときに使う絵文字ごとの言葉
WORD_PROPS = {"scroll", "tv", "book", "newspaper", "computer"}


# 絵文字より先に見る言葉（文の主役になりやすい言葉）
PROP_KEYWORDS: list[tuple[str, str]] = [
    ("歌合戦", "mic"), ("歌手", "mic"), ("即位", "crown"), ("天皇", "crown"), ("皇太子", "crown"), ("戴冠", "crown"),
    ("憲法", "scroll"), ("条約", "scroll"), ("宣言", "scroll"), ("勅", "scroll"), ("新嘗", "bowl"), ("収穫", "bowl"),
    ("新幹線", "train"), ("開業", "train"), ("ロケット", "rocket"), ("打ち上げ", "rocket"), ("人工衛星", "rocket"),
    ("飛行機", "plane"), ("空港", "plane"), ("五輪", "trophy"), ("オリンピック", "trophy"), ("優勝", "trophy"),
    ("テレビ", "tv"), ("ラジオ", "tv"), ("地震", "siren"), ("噴火", "mountain"), ("台風", "water"),
]


def prop_for(scene: Scene) -> dict:
    """シーンの言葉から3D模型を選ぶ。"""
    text = scene.text + scene.subtext
    if scene.kind == "outro":
        return {"key": "trophy", "word": "", "opt": {}}
    em = scene.emoji or illust.pick_one(text, fallback="❓")
    key, opt = PROP_OF_EMOJI.get(em) or PROP_OF_EMOJI.get(em.replace("\ufe0f", "")) or ("question", {})
    kw = next(((k, p) for k, p in PROP_KEYWORDS if k in text), None)
    if kw:
        key, opt = kw[1], ({"volcano": True} if kw[0] == "噴火" else {})
        em = ""
    word = ""
    if key in WORD_PROPS:
        word = (kw[0] if kw else "") or next((k for k, e in illust.KEYWORDS if k in text and e == em), "")
        if word:
            # 前後の漢字・カタカナもつなげる（憲法 → 大日本帝国憲法）
            m = re.search(r"[\u4e00-\u9fff\u30a0-\u30ffー]*" + re.escape(word) + r"[\u4e00-\u9fff\u30a0-\u30ffー]*", text)
            if m and len(m.group(0)) <= 8:
                word = m.group(0)
        if not word:
            m = re.search(r"「(.+?)」", text)
            word = m.group(1)[:6] if m else ""
    return {"key": key, "word": word, "opt": opt}


def _outlined(d: ImageDraw.ImageDraw, xy, text, font, fill=(255, 255, 255), stroke=(20, 16, 50), sw=10, anchor="mm"):
    d.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=sw, stroke_fill=stroke)


def draw_header(plan: VideoPlan, font_path: str, accent) -> Image.Image:
    """画面上の見出し（ずっと同じ）。"""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    navy = (20, 16, 50)
    _outlined(d, (W // 2, 250), plan.header, ImageFont.truetype(font_path, 92), sw=12)
    sub_font = ImageFont.truetype(font_path, 62)
    sw_ = sub_font.getlength(plan.subheader) + 80
    d.rounded_rectangle([W / 2 - sw_ / 2, 330, W / 2 + sw_ / 2, 425], radius=48, fill=accent, outline=(255, 255, 255), width=5)
    d.text((W // 2, 378), plan.subheader, font=sub_font, fill=navy, anchor="mm")
    return img


def draw_overlay(plan: VideoPlan, scene: Scene, font_path: str, accent) -> Image.Image:
    """背景なし（透明）の文字カード。見出しは draw_header。"""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    navy = (20, 16, 50)

    if scene.kind == "hook":
        # カレンダーを見せるのでカードは出さない。カレンダーの下に「3択クイズに挑戦！」
        lf = ImageFont.truetype(font_path, 64)
        txt = (scene.label or "3択クイズ") + "に挑戦！"
        lw = lf.getlength(txt) + 90
        d.rounded_rectangle([W / 2 - lw / 2, 1135, W / 2 + lw / 2, 1235], radius=50, fill=(255, 79, 163), outline=(255, 255, 255), width=6)
        d.text((W // 2, 1185), txt, font=lf, fill=(255, 255, 255), anchor="mm")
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
        # カードの右上（下の3Dの主人公と模型にかからないように）
        cx, cy, r = CX1 - 70, CY0 - 10, 88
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


def render_3d(params: dict, total: float, workdir: Path, scale: float = 1.0, fps: int = FPS) -> Path:
    w, h = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
    key = hashlib.sha1(json.dumps([params, round(total, 3), w, h, fps], sort_keys=True).encode()
                       + b"".join((SIM / f).read_bytes() for f in ("scenes.js", "character.js", "props.js"))).hexdigest()[:12]
    out = workdir / f"studio_{key}"
    n = max(1, round(total * fps))
    if out.exists() and len(list(out.glob("*.jpg"))) >= n:
        print(f"[3d] キャッシュを使います {out}")
        return out
    shutil.rmtree(out, ignore_errors=True)
    print(f"[3d] スタジオを書き出し中（{n}コマ {w}x{h}）… 数十分かかることがあります")
    subprocess.run(["node", str(SIM / "render.js"), "studio", json.dumps(params, ensure_ascii=False),
                    f"{total:.3f}", str(fps), str(out), str(w), str(h)], check=True, env=_node_env())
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
        if seg["k"] != "hook":
            seg["prop"] = prop_for(s)
        segs.append(seg)
    # 同じ問題（問題→カウント→正解）は同じ模型に
    for s, seg in zip(plan.scenes, segs):
        if s.group:
            first = next(g for g, sc in zip(segs, plan.scenes) if sc.group == s.group)
            seg["prop"] = first["prop"]
    # はじまりは「今日は何の日」の模型を先に見せる
    obs = next((g for g in segs if g["k"] == "item" and "prop" in g), None)
    if obs:
        segs[0]["prop"] = obs["prop"]
    fps = int(cfg.get("render3d_fps", 60))
    params = {"date": _date_params(plan), "accent": list(accent), "segs": segs}
    print("[3d] 模型: " + " / ".join(f"{sc.text[:10]}→{g['prop']['key']}" for sc, g in zip(plan.scenes, segs)
                                       if "prop" in g and not sc.countdown and not sc.reveal))
    frames_dir = render_3d(params, total, workdir, float(cfg.get("render3d_scale", 1.0)), fps)

    # 声をつなげる（各場面の長さにそろえる）
    track = np.zeros(int(total * SR) + SR, dtype=np.float32)
    for (a, d), t0 in zip(audios, starts):
        x = _load_audio(a)[: int(d * SR)]
        i = int(t0 * SR)
        track[i:i + len(x)] += x[: len(track) - i]
    wav = workdir / "voice_all.f32"
    track[: int(total * SR)].clip(-1, 1).tofile(wav)

    header = draw_header(plan, font, accent)
    overlays = [draw_overlay(plan, s, font, accent) for s in plan.scenes]
    for i, o in enumerate(overlays):
        o.save(workdir / f"overlay_{i:02d}.png")

    def same_card(a: Scene, b: Scene) -> bool:
        return a.text == b.text and a.choices == b.choices and a.kind == b.kind

    seg = workdir / "seg_3d.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(fps), "-i", "-", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(wav),
                            "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-t", f"{total:.3f}", str(seg)],
                           stdin=subprocess.PIPE)
    n = max(1, round(total * fps))
    files = sorted(frames_dir.glob("*.jpg"))
    idx = 0
    for f in range(n):
        tt = f / fps
        while idx + 1 < len(starts) and tt >= starts[idx + 1]:
            idx += 1
        bg = Image.open(files[min(f, len(files) - 1)]).convert("RGBA")
        if bg.size != (W, H):
            bg = bg.resize((W, H), Image.LANCZOS)
        bg.alpha_composite(header)
        u = tt - starts[idx]
        cur, prev = plan.scenes[idx], plan.scenes[idx - 1] if idx > 0 else None
        if cur.kind == "hook":
            # 日めくりが終わってからラベルを出す
            k = (u - 1.8) / 0.4
            if k > 0:
                bg.alpha_composite(_scaled(overlays[idx], 0.82 + 0.18 * _back_out(k), min(1.0, k * 2.5)))
        elif prev is not None and same_card(prev, cur) and not cur.reveal:
            bg.alpha_composite(overlays[idx])                       # カウントダウン：カードはそのまま
        elif prev is not None and same_card(prev, cur) and u < 0.3:
            k = u / 0.3                                             # 正解：ポンと少しふくらむ
            mixed = Image.blend(overlays[idx - 1], overlays[idx], min(1.0, k * 2))
            bg.alpha_composite(_scaled(mixed, 1 + 0.04 * float(np.sin(k * np.pi)), 1.0))
        elif u < 0.4:
            k = u / 0.4                                             # 新しいカード：ポンと出る
            if prev is not None and k < 0.35:
                bg.alpha_composite(_scaled(overlays[idx - 1], 1 - 0.1 * k / 0.35, 1 - k / 0.35))
            bg.alpha_composite(_scaled(overlays[idx], 0.82 + 0.18 * _back_out(k), min(1.0, k * 2.5)))
        else:
            bg.alpha_composite(overlays[idx])
        enc.stdin.write(bg.convert("RGB").tobytes())
        if f % 600 == 0:
            print(f"[3d] 合成 {f}/{n}")
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg で3D動画を作れませんでした")
    return seg, total


def _back_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    c = 1.7
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def _scaled(layer: Image.Image, k: float, alpha: float) -> Image.Image:
    """カードを中心から k 倍・透明度 alpha にする。"""
    box = layer.getbbox()
    if not box or alpha <= 0:
        return Image.new("RGBA", (W, H), (0, 0, 0, 0))
    part = layer.crop(box)
    if abs(k - 1) > 0.002:
        part = part.resize((max(1, int(part.width * k)), max(1, int(part.height * k))), Image.BILINEAR)
    if alpha < 1:
        a = part.getchannel("A").point(lambda v: int(v * alpha))
        part.putalpha(a)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    out.alpha_composite(part, (int(cx - part.width / 2), int(cy - part.height / 2)))
    return out

