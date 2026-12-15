"""「ソラの宇宙ヤバ図鑑」：宇宙ロボ・ソラと宇宙人の子・コメットが「宇宙のヤバすぎる〇〇3選」を紹介する。

伸びている宇宙・科学系ショート（962チャンネルの分析）の型をもとに設計：
- 名前のある個性的なキャラの掛け合い（ペケッツくん・デカボー・ゆっくり解説系が伸びていた）
- 「〇〇3選」を第3位→第1位で（最後まで見たくなる）
- タイトルは「？」にしない（伸びていない側は50%が「？」）、絵文字＋チャンネル独自のハッシュタグ1つ
- 約70〜80秒、1日1本、18時
"""
from __future__ import annotations

import datetime as dt
import math
import random
import subprocess
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

from . import animate, render, space_art, tts
from .models import Scene, VideoPlan

W, H, FPS = render.W, render.H, render.FPS
GOLD = (255, 210, 70)

VOICES = {
    "sora": {"name": "ja-JP-KeitaNeural", "rate": "+12%", "pitch": "+12Hz"},
    "comet": {"name": "ja-JP-NanamiNeural", "rate": "+18%", "pitch": "+35Hz"},
}


# ---------------------------------------------------------------- 台本
def plan(date: dt.date, cfg: dict, topics_path: Path, index: int | None = None) -> VideoPlan:
    topics = yaml.safe_load(topics_path.read_text(encoding="utf-8")) or []
    i = (index if index is not None else date.toordinal()) % len(topics)
    t = topics[i]
    rng = random.Random(date.toordinal())
    name = cfg.get("channel_name", "ソラの宇宙ヤバ図鑑")
    tag = cfg.get("hashtag", "#ソラの宇宙")
    items = t["items"][:3]
    ranks = [3, 2, 1][: len(items)]

    sc = [Scene(kind="hook", label="hook", text=f"{t['title']}3選", talker="sora", narration=t["hook"],
                subtext="|".join(x["visual"] for x in items)),
          Scene(kind="item", label="hook", text=f"{t['title']}3選", talker="comet", keep_card=True,
                narration=rng.choice(["えっ、知りたい！教えてソラ！", "ヤバいって、どのくらい！？", "早く教えて！"]),
                subtext="|".join(x["visual"] for x in items))]
    for r, it in zip(ranks, items):
        sc.append(Scene(kind="item", label=f"第{r}位", text=it["name"], talker="sora", emoji=it["visual"],
                        narration=f"第{r}位、{it['name']}！{it['say']}", group=0))
        sc.append(Scene(kind="item", label=f"第{r}位", text=it["name"], talker="comet", emoji=it["visual"],
                        keep_card=True, narration=it["react"], group=0))
    sc.append(Scene(kind="outro", label="outro", text="どれが一番ヤバかった？", talker="comet",
                    narration="どれが一番ヤバかった？3、2、1でコメントしてね！",
                    subtext="|".join(f"{r}:{x['name']}:{x['visual']}" for r, x in zip(ranks, items))))
    emo = t.get("emoji") or rng.choice(["🤯", "😱", "🪐"])
    desc = "\n".join([f"{name}｜{t['title']}3選", ""] +
                     [f"第{r}位 {x['name']}：{x['say']}" for r, x in zip(ranks, items)] +
                     ["", "どれが一番ヤバかった？コメントで教えてね！", "毎日18時ごろ、ソラとコメットが宇宙のヤバい話を紹介しています。",
                      "", "※キャラクターはオリジナルで、音声は合成音声です。", "", f"{tag} #宇宙 #雑学 #科学"])
    return VideoPlan(header=name, subheader=t["title"], scenes=sc, title=f"{t['title']}3選{emo} {tag}"[:100],
                     description=desc, tags=["宇宙", "雑学", "科学", "宇宙雑学", t["title"]],
                     seed=date.toordinal(), max_seconds=float(cfg.get("max_seconds", 90)), layout="space")


# ---------------------------------------------------------------- 絵
def _outlined(d: ImageDraw.ImageDraw, xy, text, font, fill=(255, 255, 255), stroke=(10, 10, 30), sw=None, anchor="mm"):
    d.text(xy, text, font=font, fill=fill, anchor=anchor, stroke_width=sw or max(4, font.size // 10), stroke_fill=stroke)


def _ease_back(x: float) -> float:
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _paste_center(frame: Image.Image, im: Image.Image, cx: float, cy: float, scale: float = 1.0):
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
    frame.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)


def _speaking(t: float, marks: list) -> bool:
    return any(a - 0.05 <= t <= b + 0.05 for a, b, _ in marks) if marks else True


def render_scene(p: VideoPlan, s: Scene, font: str, audio: Path, dur: float, out: Path, t0: float,
                 caps: list, marks: list, stars: space_art.Starfield) -> None:
    f_brand = render._font(font, 44)
    f_title = render._font(font, 76)
    f_rank = render._font(font, 150)
    f_name = render._font(font, 96)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", str(audio),
           "-filter_complex", "[1:a]apad,aresample=44100,aformat=channel_layouts=stereo[a]",
           "-map", "0:v", "-map", "[a]", "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    vis_cache: dict = {}

    def vis(kind: str, size: int, T: float):
        key = (kind, size, int(T * 6))  # 1秒に6コマだけ描き直す（回転を軽く）
        if key not in vis_cache:
            vis_cache.clear() if len(vis_cache) > 12 else None
            vis_cache[key] = space_art.body(kind, size, T)
        return vis_cache[key]

    try:
        for fno in range(max(1, int(round(dur * FPS)))):
            t = fno / FPS
            T = t0 + t
            frame = stars.draw(T)
            d = ImageDraw.Draw(frame)
            # 上：チャンネル名と今日のテーマ
            bw = f_brand.getlength(p.header) + 70
            d.rounded_rectangle([W / 2 - bw / 2, 118, W / 2 + bw / 2, 186], radius=34, fill=(255, 255, 255))
            d.text((W / 2, 152), p.header, font=f_brand, fill=(30, 30, 80), anchor="mm")
            if s.label != "hook":
                _outlined(d, (W / 2, 250), f"{p.subheader}3選", f_title)

            pop = 1.0 if s.keep_card else min(1.0, t / 0.4)
            if s.label == "hook":
                # 3つの天体がまわる＋大きなタイトル
                kinds = (s.subtext or "").split("|")
                for k, kind in enumerate(kinds):
                    a = T * 0.8 + k * 2 * math.pi / max(1, len(kinds))
                    _paste_center(frame, vis(kind, 300, T), W / 2 + 300 * math.cos(a), 760 + 190 * math.sin(a),
                                  0.4 + 0.6 * _ease_back(pop))
                d = ImageDraw.Draw(frame)
                tf, lines, lh = render.fit_text(s.text, font, W - 140, 320, start=130, minimum=70)
                y = 760 - (len(lines) - 1) * lh / 2
                for ln in lines:
                    _outlined(d, (W / 2, y), ln, tf, fill=GOLD, sw=10)
                    y += lh
            elif s.label.startswith("第"):
                bob = 14 * math.sin(T * 1.6)
                _paste_center(frame, vis(s.emoji, 480, T), W / 2, 760 + bob, max(0.05, _ease_back(pop)))
                d = ImageDraw.Draw(frame)
                rs = 1.0 if s.keep_card else (1.6 - 0.6 * min(1, t / 0.25))
                rf = render._font(font, int(150 * rs))
                _outlined(d, (W / 2, 440), s.label, rf, fill=GOLD, sw=12)
                nf, nl, nlh = render.fit_text(s.text, font, W - 120, 220, start=96, minimum=56)
                y = 1100 - (len(nl) - 1) * nlh / 2
                for ln in nl:
                    _outlined(d, (W / 2, y), ln, nf, sw=9)
                    y += nlh
            else:  # outro：3つを並べて「どれが一番？」
                rows = [x.split(":") for x in (s.subtext or "").split("|") if x]
                for k, (r, nm, kind) in enumerate(rows):
                    cx = 200 + k * 340
                    _paste_center(frame, vis(kind, 220, T), cx, 650 + 10 * math.sin(T * 2 + k), _ease_back(pop))
                    d = ImageDraw.Draw(frame)
                    _outlined(d, (cx, 820), f"{r}", render._font(font, 90), fill=GOLD, sw=8)
                    nf, nl, nlh = render.fit_text(nm, font, 300, 120, start=44, minimum=30)
                    yy = 900
                    for ln in nl:
                        _outlined(d, (cx, yy), ln, nf, sw=5)
                        yy += nlh
                tf, lines, lh = render.fit_text(s.text, font, W - 120, 200, start=90, minimum=56)
                y = 1100
                for ln in lines:
                    _outlined(d, (W / 2, y), ln, tf, fill=GOLD, sw=9)
                    y += lh

            # 下：キャラ（しゃべっている方が大きく跳ねて口が動く）
            for who, cx in (("sora", 270), ("comet", 810)):
                talking = s.talker == who
                speak = talking and _speaking(t, marks)
                mouth = int(round(abs(math.sin(T * 14)) * 4)) if speak else 0
                blink = (T * 1.0 + (0.5 if who == "comet" else 0)) % 3.2 < 0.12
                size = 330 if talking else 270
                im = space_art.character(who, mouth, blink, size)
                if not talking:
                    im = im.copy()
                    im.putalpha(im.getchannel("A").point(lambda v: int(v * 0.7)))
                bounce = -abs(math.sin(T * 5)) * 16 if speak else 4 * math.sin(T * 1.5)
                frame.paste(im, (int(cx - im.width / 2), int(1650 - im.height + bounce)), im)
            if caps:
                cur = next((c for a, b, c in caps if a <= t < b), None)
                if cur:
                    animate.draw_caption(frame, cur, font, y=1290)
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg でシーンの動画化に失敗しました")


def robot_voice(path: Path) -> None:
    """ソラの声を少しだけロボットっぽく（短いエコーで金属っぽさ）。聞き取りやすさは保つ。"""
    tmp = path.with_name(path.stem + "_fx.mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
                    "-af", "aecho=0.85:0.5:14|22:0.35|0.2,highpass=f=120", "-c:a", "libmp3lame", str(tmp)], check=True)
    tmp.replace(path)


def build(p: VideoPlan, cfg: dict, workdir: Path, out: Path, allow_silent: bool = False) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    font = render.find_font(cfg.get("font"))
    gap = float(cfg.get("scene_gap", 0.15))
    audios = []
    for i, s in enumerate(p.scenes):
        a = workdir / f"voice_{i:02d}.mp3"
        dur = tts.synthesize(s.narration, a, cfg, allow_silent, VOICES[s.talker])
        if s.talker == "sora" and cfg.get("robot_voice", True):
            robot_voice(a)
        audios.append((a, dur + gap + (0.35 if s.kind == "outro" else 0)))
    total = sum(x for _, x in audios)
    print(f"[time] 合計 {total:.1f}秒")
    stars = space_art.Starfield(W, H, p.seed)
    segs, t0 = [], 0.0
    for i, (s, (a, dur)) in enumerate(zip(p.scenes, audios)):
        marks = tts.load_marks(a)
        caps = animate.caption_chunks(s.narration, marks, max(0.5, dur - gap))
        seg = workdir / f"seg_{i:02d}.mp4"
        render_scene(p, s, font, a, dur, seg, t0, caps, marks, stars)
        segs.append(seg)
        t0 += dur
    bgm_dir = Path(cfg.get("bgm_dir", "assets/bgm_space"))
    bgms = sorted(x for x in bgm_dir.glob("*.mp3")) if bgm_dir.exists() else []
    bgm = bgms[p.seed % len(bgms)] if bgms else None
    out.parent.mkdir(parents=True, exist_ok=True)
    render.finalize(segs, total, out, bgm, float(cfg.get("bgm_volume", 0.13)), GOLD)
    return out
