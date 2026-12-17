"""無料の音声合成（Edge TTS）。使えないときは無音で代用する。"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


async def _edge(text: str, out: Path, voice: str, rate: str, pitch: str) -> None:
    """音声を保存し、言葉ごとの読み上げタイミングを <out>.marks.json に保存する（字幕用）。"""
    import edge_tts

    marks = []
    with open(out, "wb") as f:
        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                st = chunk["offset"] / 1e7
                marks.append([round(st, 3), round(st + chunk["duration"] / 1e7, 3), chunk["text"]])
    marks_path(out).write_text(json.dumps(marks, ensure_ascii=False), encoding="utf-8")


def marks_path(audio: Path) -> Path:
    return audio.with_suffix(".marks.json")


def load_marks(audio: Path, shift: float = 0.0) -> list[tuple[float, float, str]]:
    """字幕用の言葉ごとのタイミング。無ければ空。shift 秒うしろにずらす。"""
    p = marks_path(audio)
    if not p.exists():
        return []
    try:
        return [(a + shift, b + shift, t) for a, b, t in json.loads(p.read_text(encoding="utf-8"))]
    except (ValueError, TypeError):
        return []


def _silent(text: str, out: Path) -> None:
    secs = max(1.5, len(text) * 0.13)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
         "-t", f"{secs:.2f}", "-c:a", "libmp3lame", str(out)],
        check=True,
    )


def _piper(text: str, out: Path, model: str, speed: float = 1.0) -> None:
    """オフラインの音声合成 piper（pip install piper-tts）。言葉ごとのタイミングは取れない。"""
    wav = out.with_suffix(".piper.wav")
    subprocess.run(["piper", "-m", model, "-f", str(wav), "--length_scale", f"{1 / max(0.5, speed):.3f}"],
                   input=text, text=True, capture_output=True, check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "libmp3lame", "-q:a", "2", str(out)],
                   check=True)
    wav.unlink(missing_ok=True)
    marks_path(out).unlink(missing_ok=True)


def synthesize(text: str, out: Path, cfg: dict, allow_silent: bool = False, voice: dict | None = None) -> float:
    """text を out (mp3) に保存して長さ（秒）を返す。voice で声（name/rate/pitch）を上書きできる。"""
    vc = dict(cfg.get("voice", {}), **(voice or {}))
    try:
        for attempt in range(3):
            try:
                asyncio.run(_edge(text, out, vc.get("name", "ja-JP-NanamiNeural"),
                                  vc.get("rate", "+15%"), vc.get("pitch", "+0Hz")))
                if out.exists() and out.stat().st_size > 0:
                    break
            except Exception:
                if attempt == 2:
                    raise
        else:
            raise RuntimeError("音声が空でした")
    except Exception as e:  # noqa: BLE001
        model = vc.get("piper_model") or os.environ.get("PIPER_MODEL")
        if model and Path(model).exists():  # Edge TTS につながらないときの予備（オフラインの piper）
            print(f"[warn] Edge TTS が使えないので piper で読み上げます ({type(e).__name__})")
            _piper(text, out, model, vc.get("piper_speed", 1.0))
            return duration(out)
        if not allow_silent:
            raise RuntimeError(f"音声合成に失敗しました: {e}") from e
        print(f"[warn] 音声合成できないので無音で代用します ({type(e).__name__})")
        _silent(text, out)
    return duration(out)


def tick(out: Path, high: bool = False) -> None:
    """カウントダウンの「ピッ」（1秒）。"""
    f = 1320 if high else 880
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", f"sine=frequency={f}:sample_rate=24000:duration=0.09",
         "-af", "afade=t=out:st=0.03:d=0.06,volume=0.5,apad=whole_dur=1.0",
         "-ac", "1", "-c:a", "libmp3lame", str(out)],
        check=True,
    )


def prepend_chime(path: Path) -> None:
    """正解発表の「ピンポン」を音声の頭に付ける（0.6秒）。"""
    tmp = path.with_name(path.stem + "_c.mp3")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "sine=frequency=988:sample_rate=24000:duration=0.18",
         "-f", "lavfi", "-i", "sine=frequency=784:sample_rate=24000:duration=0.42",
         "-i", str(path),
         "-filter_complex",
         "[0]afade=t=out:st=0.1:d=0.08,volume=0.45[a];[1]afade=t=out:st=0.1:d=0.3,volume=0.45[b];"
         "[2]aresample=24000,aformat=channel_layouts=mono[c];[a][b][c]concat=n=3:v=0:a=1[o]",
         "-map", "[o]", "-c:a", "libmp3lame", str(tmp)],
        check=True,
    )
    tmp.replace(path)
