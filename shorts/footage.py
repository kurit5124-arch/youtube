"""「ソラの宇宙ヤバ図鑑」：NASA の本物の映像で、宇宙の雑学を1本1テーマで紹介する。

一番伸びている雑学ショート（動物ふしぎ発見・世界ノStory など）の画面の型：
- 黒い背景、まん中に本物の映像
- 画面の上に「ツッコミ」の一言をずっと出しておく（白い太字＋黒ふち、大事な言葉は黄色）
- 下に声と合わせた字幕（数字は黄色）
- 1本1テーマ、約40〜60秒、タイトルは「？」にしないで言い切る
"""
from __future__ import annotations

import datetime as dt
import json
import random
import re
import subprocess
import urllib.parse
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

from . import animate, render, tts
from .models import Scene, VideoPlan

W, H, FPS = 1080, 1920, 30
BOX_Y, BOX_H = 285, 1350           # 映像を置く場所（横いっぱい・縦長。まわりは同じ映像をぼかして敷く）
CAP_Y = 1470                       # 字幕の中心（映像の下のほうに重ねる）
HOOK_Y = 470                       # 上の一言の中心（映像の上のほうに重ねる）
YELLOW = (255, 221, 0)
RED = (255, 38, 38)
SERIF = ["/usr/share/fonts/opentype/noto/NotoSerifCJK-Black.ttc", "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
         "/usr/share/fonts/noto-cjk/NotoSerifCJK-Black.ttc"]
GAP = 0.12                         # 文と文のあいだ（秒）
FOOTAGE = Path("assets/footage.yaml")
NASA = "https://images-assets.nasa.gov/video/"


# ---------------------------------------------------------------- 台本
def plan(date: dt.date, cfg: dict, stories_path: Path, index: int | None = None) -> VideoPlan:
    stories = yaml.safe_load(stories_path.read_text(encoding="utf-8")) or []
    i = (index if index is not None else date.toordinal()) % len(stories)
    s = stories[i]
    name = cfg.get("channel_name", "ソラの宇宙ヤバ図鑑")
    tag = cfg.get("hashtag", "#ソラの宇宙")
    scenes = [Scene(kind="item", label=clip, text=s["hook"], narration=say) for clip, say in s["lines"]]
    emo = s.get("emoji") or random.Random(date.toordinal()).choice(["🤯", "🌌", "🪐"])
    desc = "\n".join([f"{s['title']}{emo}", ""] + [say for _, say in s["lines"]] + [
        "", "毎日18時ごろ、宇宙のヤバい話を本物の映像で紹介しています。",
        "", "映像：NASA（images.nasa.gov）", "※NASA がこのチャンネルを推薦しているわけではありません。音声は合成音声です。",
        "", f"{tag} #宇宙 #雑学 #宇宙雑学 #shorts"])
    return VideoPlan(header=name, subheader=s["title"], scenes=scenes,
                     title=f"{s['title']}{emo} {tag}"[:100], description=desc,
                     tags=["宇宙", "雑学", "宇宙雑学", "NASA", "科学", s["title"]],
                     seed=date.toordinal(), max_seconds=float(cfg.get("max_seconds", 70)), layout="footage")


# ---------------------------------------------------------------- 映像を取ってくる
def _catalog() -> dict:
    return yaml.safe_load(FOOTAGE.read_text(encoding="utf-8"))


def fetch_clip(name: str, cache: Path) -> Path:
    """NASA の動画から必要な部分だけ取ってきて、1080x1350 に切り抜いて保存する（前後に再生して長さを2倍にしておく）。
    高画質版（large）が無ければ medium を使う。"""
    cat = _catalog()
    src, start, dur, *rest = cat["clips"][name]
    zoom = float(rest[0]) if rest else 1.0
    out = cache / f"{name}.mp4"
    if out.exists() and out.stat().st_size > 0:
        return out
    cache.mkdir(parents=True, exist_ok=True)
    nid = cat["sources"][src]
    sw, sh = int(W * zoom), int(BOX_H * zoom)
    vf = (f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={W}:{BOX_H},fps={FPS},format=yuv420p,"
          f"split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0")
    for attempt, size in enumerate(["large", "large", "medium", "medium"]):
        url = NASA + urllib.parse.quote(f"{nid}/{nid}~{size}.mp4")
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(start), "-t", str(dur), "-i", url, "-an",
                            "-filter_complex", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(out)],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return out
    raise RuntimeError(f"映像 {name} を取ってこられませんでした: {r.stderr[-300:]}")


# ---------------------------------------------------------------- 絵
def _font(size: int):
    return render._font(render.find_font(), size)


def _rich(text: str) -> list[list[tuple[str, bool]]]:
    """'あいう{えお}' → 行ごとに [(文字, 黄色か)]"""
    lines = []
    for line in text.split("\n"):
        parts = re.split(r"(\{[^}]*\})", line)
        lines.append([(p.strip("{}"), p.startswith("{")) for p in parts if p])
    return lines


def _serif(size: int):
    for p in SERIF:
        if Path(p).exists():
            return render._font(p, size)
    return _font(size)


def _draw_rich_line(d: ImageDraw.ImageDraw, cy: int, parts, font, sw: int) -> None:
    """上の一言：赤い極太の文字＋黒ふち（大事な言葉は黄色）。"""
    total = sum(font.getlength(t) for t, _ in parts)
    x = (W - total) / 2
    for t, hi in parts:
        d.text((x, cy), t, font=font, fill=YELLOW if hi else RED, anchor="lm",
               stroke_width=sw, stroke_fill=(0, 0, 0))
        x += font.getlength(t)


def base_frame(hook: str, name: str) -> Image.Image:
    """映像の上に重ねる透明な絵：上の一言・文字を読みやすくする影・チャンネル名。"""
    # 上下をうっすら暗くして文字を読みやすく
    shade = Image.new("L", (1, H), 0)
    for y in range(H):
        if y < 760:
            v = int(190 * (1 - y / 760) ** 1.2)
        elif y > CAP_Y - 260:
            v = int(170 * min(1, (y - (CAP_Y - 260)) / 260))
        else:
            v = 0
        shade.putpixel((0, y), v)
    img = Image.merge("RGBA", (*Image.new("RGB", (W, H), (0, 0, 0)).split(), shade.resize((W, H))))
    d = ImageDraw.Draw(img)
    lines = _rich(hook)
    size = 118
    while size > 60:
        f = _serif(size)
        if max(sum(f.getlength(t) for t, _ in ln) for ln in lines) <= W - 70:
            break
        size -= 4
    f = _serif(size)
    lh = int(size * 1.25)
    top = HOOK_Y - lh * (len(lines) - 1) // 2
    for k, ln in enumerate(lines):
        _draw_rich_line(d, top + k * lh, ln, f, max(9, size // 9))
    # 映像の下：チャンネル名と出典（小さく）
    by = BOX_Y + BOX_H + 50
    d.ellipse((40, by - 26, 92, by + 26), fill=(255, 221, 0, 255))
    d.text((66, by), "宙", font=_font(32), fill=(0, 0, 0, 255), anchor="mm")
    d.text((106, by), name, font=_font(30), fill=(230, 230, 230, 255), anchor="lm", stroke_width=3,
           stroke_fill=(0, 0, 0, 255))
    d.text((W - 40, by), "映像：NASA", font=_font(26), fill=(200, 200, 200, 255), anchor="rm", stroke_width=3,
           stroke_fill=(0, 0, 0, 255))
    return img


NUM = re.compile(r"[0-9０-９][0-9０-９.,．万億千百]*[0-9０-９万億千百]?(?:キロ|メートル|トン|時間|分|秒|度|倍|年|個|人|回|%|割)?")


BREAK_AFTER = "、はがをにでともへのか"


def _split2(text: str, f, max_w: int) -> list[str]:
    """1行に入らなければ、まん中に近い「区切りやすい所」（、や助詞のあと）で2行に分ける。"""
    if f.getlength(text) <= max_w:
        return [text]
    mid = len(text) / 2
    cands = [i + 1 for i, ch in enumerate(text[:-1]) if ch in BREAK_AFTER and 3 <= i + 1 <= len(text) - 3]
    if cands:
        k = min(cands, key=lambda i: abs(i - mid))
        if abs(k - mid) <= len(text) * 0.3:
            return [text[:k], text[k:]]
    return render.wrap(text, f, max_w)


def caption_png(text: str, out: Path) -> None:
    """下の字幕（白い太字＋黒ふち、数字は黄色）。2行まで。"""
    text = text.strip().rstrip("。、")
    img = Image.new("RGBA", (W, 330), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    size = 80
    f = _font(size)
    lines = _split2(text, f, W - 110)
    while (len(lines) > 2 or max(f.getlength(x) for x in lines) > W - 70) and size > 50:
        size -= 4
        f = _font(size)
        lines = _split2(text, f, W - 110)
    lh = int(size * 1.3)
    cy = 165 - (len(lines) - 1) * lh // 2
    for k, ln in enumerate(lines):
        parts, pos = [], 0
        for m in NUM.finditer(ln):
            if m.start() > pos:
                parts.append((ln[pos:m.start()], False))
            parts.append((m.group(), True))
            pos = m.end()
        if pos < len(ln):
            parts.append((ln[pos:], False))
        total = sum(f.getlength(t) for t, _ in parts)
        x = (W - total) / 2
        for t, hi in parts:
            d.text((x, cy + k * lh), t, font=f, fill=YELLOW if hi else (255, 255, 255), anchor="lm",
                   stroke_width=max(7, size // 10), stroke_fill=(0, 0, 0))
            x += f.getlength(t)
    img.save(out)


# ---------------------------------------------------------------- 組み立て
def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg に失敗: {r.stderr[-800:]}")


def _bgm(cfg: dict, seed: int) -> Path | None:
    d = Path(cfg.get("bgm_dir", "assets/bgm"))
    files = sorted(d.glob("*.mp3")) if d.exists() else []
    return random.Random(seed).choice(files) if files else None


def build(p: VideoPlan, cfg: dict, work: Path, out: Path, allow_silent: bool = False) -> None:
    work.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    cache = Path(cfg.get("footage_cache", "output/footage_cache"))
    voice = cfg.get("voice", {})

    # 1) 声
    durs, caps, t = [], [], 0.0
    for i, s in enumerate(p.scenes):
        a = work / f"v{i:02d}.mp3"
        d = tts.synthesize(s.narration, a, cfg, allow_silent=allow_silent, voice=voice)
        seg = d + GAP + (0.6 if i == len(p.scenes) - 1 else 0)
        caps += animate.caption_chunks(s.narration, tts.load_marks(a, t), d, t, max_chars=20)
        durs.append(seg)
        t += seg
    total = t
    # 文と文のあいだで字幕が消えてチラつかないよう、次の字幕まで出しておく
    caps = [(0.0 if k == 0 else a, caps[k + 1][0] if k + 1 < len(caps) and caps[k + 1][0] - b < 1.5 else b, x)
            for k, (a, b, x) in enumerate(caps)]
    if total > p.max_seconds:
        print(f"[warn] {total:.1f}秒あります（目安 {p.max_seconds:.0f}秒）")

    # 2) 映像（文ごとに指定の映像。同じ映像が続くときは続きから）
    used: dict[str, float] = {}
    parts = []
    for i, (s, d) in enumerate(zip(p.scenes, durs)):
        src = fetch_clip(s.label, cache)
        length = tts.duration(src)
        off = used.get(s.label, 0.0) % max(0.5, length - 0.5)
        used[s.label] = off + d
        seg = work / f"f{i:02d}.mp4"
        _run(["ffmpeg", "-loglevel", "error", "-y", "-stream_loop", "-1", "-i", str(src), "-ss", f"{off:.2f}",
              "-t", f"{d:.3f}", "-an", "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
              "-crf", "18", str(seg)])
        parts.append(seg)
    lst = work / "footage.txt"
    lst.write_text("".join(f"file '{x.resolve()}'\n" for x in parts), encoding="utf-8")
    footage = work / "footage.mp4"
    _run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(footage)])

    # 3) 声をつなぐ
    alist = work / "voice.txt"
    pads = []
    for i, d in enumerate(durs):
        pa = work / f"p{i:02d}.wav"
        _run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(work / f"v{i:02d}.mp3"), "-af",
              f"aresample=44100,apad=whole_dur={d:.3f}", "-t", f"{d:.3f}", "-ac", "1", str(pa)])
        pads.append(pa)
    alist.write_text("".join(f"file '{x.resolve()}'\n" for x in pads), encoding="utf-8")
    voice_wav = work / "voice.wav"
    _run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(alist), "-c", "copy", str(voice_wav)])

    # 4) 背景・字幕の画像
    bg = work / "base.png"
    base_frame(p.scenes[0].text, p.header).save(bg)
    cap_files = []
    for k, (a, b, txt) in enumerate(caps):
        cf = work / f"c{k:03d}.png"
        caption_png(txt, cf)
        cap_files.append((cf, a, min(b, total)))
    (work / "captions.json").write_text(json.dumps([(str(c), a, b) for c, a, b in cap_files], ensure_ascii=False),
                                        encoding="utf-8")

    # 5) 全部重ねる
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", str(bg),
           "-i", str(footage), "-i", str(voice_wav)]  # 0:上に重ねる絵 1:映像 2:声
    bgm = _bgm(cfg, p.seed)
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", str(bgm)]
    for c, _, _ in cap_files:
        cmd += ["-i", str(c)]
    first = 4 if bgm else 3
    fc = [f"[1:v]setpts=PTS-STARTPTS,split[fa][fb]",
          f"[fb]scale=-2:{H * 2 // 3},crop={W * 2 // 3}:{H * 2 // 3},gblur=sigma=18,eq=brightness=-0.18,"
          f"scale={W}:{H},setsar=1[blur]",
          f"[blur][fa]overlay=0:{BOX_Y}[bgv]", "[bgv][0:v]overlay=0:0[v0]"]
    last = "v0"
    for k, (_, a, b) in enumerate(cap_files):
        fc.append(f"[{last}][{first + k}:v]overlay=0:{CAP_Y - 165}:enable='between(t,{a:.3f},{b:.3f})'[v{k + 1}]")
        last = f"v{k + 1}"
    vol = float(cfg.get("bgm_volume", 0.12))
    if bgm:
        fc.append(f"[3:a]volume={vol},afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[bg]")
        fc.append("[2:a]volume=1.0[vo];[vo][bg]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        fc.append("[2:a]anull[a]")
    cmd += ["-filter_complex", ";".join(fc), "-map", f"[{last}]", "-map", "[a]", "-t", f"{total:.3f}",
            "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    _run(cmd)
    print(f"[video] {out} ({total:.1f}秒, 字幕{len(cap_files)}枚)")
