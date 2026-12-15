"""台本 → 音声 → 映像 → (アップロード) をまとめて実行する。"""
from __future__ import annotations

import json
from pathlib import Path

from . import animate, render, tts, tvshow
from .models import VideoPlan


def build_video(plan: VideoPlan, cfg: dict, workdir: Path, out: Path, allow_silent: bool = False) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    font = render.find_font(cfg.get("font"))
    max_len = plan.max_seconds or float(cfg.get("max_seconds", 58))
    gap = float(cfg.get("scene_gap", 0.35))

    # 1) 音声。長すぎたら item シーン（クイズなら1問まるごと）を後ろから削る
    audios: list[tuple[Path, float]] = []
    for i, s in enumerate(plan.scenes):
        a = workdir / f"voice_{i:02d}.mp3"
        if s.countdown:
            tts.tick(a, high=s.countdown == 1)
            audios.append((a, 1.0))
        elif s.reveal:
            dur = tts.synthesize(s.narration, a, cfg, allow_silent)
            tts.prepend_chime(a)
            audios.append((a, dur + 0.6 + gap + 0.3))  # 正解を見せる時間を少し長めに
        else:
            voice = (plan.presenter.get(s.speaker) or {}).get("voice") if s.speaker else None
            if s.talker:  # 掛け合い解説：キャラごとの声
                voice = (plan.cast.get(s.talker) or {}).get("voice") or (
                    {"name": "ja-JP-KeitaNeural", "rate": "+12%", "pitch": "-4Hz"} if s.talker == "hakase"
                    else {"name": "ja-JP-NanamiNeural", "rate": "+22%", "pitch": "+18Hz"})
            audios.append((a, tts.synthesize(s.narration, a, cfg, allow_silent, voice) + gap))
    print(f"[time] 合計 {sum(d for _, d in audios):.1f}秒 / 上限 {max_len}秒")
    for s_, (_, d) in zip(plan.scenes, audios):
        print(f"[time]   {d:5.1f}秒  [{s_.label}] {s_.narration[:30]}")
    while sum(d for _, d in audios) > max_len:
        items = [i for i, s in enumerate(plan.scenes) if s.kind == "item"]
        groups = sorted({plan.scenes[i].group for i in items})
        if len(items) <= 1 or (groups != [0] and len(groups) <= 1):
            break
        drop = [i for i in items if plan.scenes[i].group == groups[-1]] if groups != [0] else [items[-1]]
        print(f"[info] {max_len}秒に収めるため「{plan.scenes[drop[0]].text[:15]}…」を外します")
        for i in reversed(drop):
            del plan.scenes[i], audios[i]

    # 2) スライド画像 + シーンごとの動画
    segs = []
    t0 = 0.0
    use_anim = bool(cfg.get("animate", False))
    for i, (s, (a, dur)) in enumerate(zip(plan.scenes, audios)):
        img = workdir / f"scene_{i:02d}.png"
        seg = workdir / f"seg_{i:02d}.mp4"
        if s.speaker and plan.presenter:
            # テレビショッピング風：1コマずつ動きをつけて描く
            tvshow.render_scene(plan, s, font, a, dur, max(0.3, dur - gap), seg, workdir, plan.seed * 100 + i)
        elif use_anim:
            render.draw_scene(plan, s, i, len(plan.scenes), font, img)  # 確認用の静止画
            caps = None
            # 問題の場面はカードに同じ文があるので字幕は出さない
            if cfg.get("captions", True) and s.narration and not s.countdown and not (s.choices and not s.reveal):
                shift = 0.6 if s.reveal else 0.0  # 正解発表はチャイムの分うしろにずれる
                speech = max(0.5, dur - gap - shift - (0.3 if s.reveal else 0.0))
                caps = animate.caption_chunks(s.narration, tts.load_marks(a, shift), speech, t_start=shift)
            animate.render_segment(plan, s, i, len(plan.scenes), font, a, dur, seg, t0=t0, captions=caps)
        else:
            img = workdir / f"scene_{i:02d}.png"
            render.draw_scene(plan, s, i, len(plan.scenes), font, img)
            render.render_segment(img, a, dur, seg, zoom=0.0 if s.choices else 0.06)
        segs.append(seg)
        t0 += dur

    # 3) 結合・BGM・プログレスバー
    total = sum(d for _, d in audios)
    bgm_dir = Path(cfg.get("bgm_dir", "assets/bgm"))
    bgms = sorted(p for p in bgm_dir.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg")) if bgm_dir.exists() else []
    bgm = bgms[plan.seed % len(bgms)] if bgms else None
    out.parent.mkdir(parents=True, exist_ok=True)
    render.finalize(segs, total, out, bgm, float(cfg.get("bgm_volume", 0.12)), render.accent_of(plan))

    meta = {"title": plan.title, "description": plan.description, "tags": plan.tags,
            "duration": round(total, 2), "scenes": [s.__dict__ for s in plan.scenes]}
    out.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
