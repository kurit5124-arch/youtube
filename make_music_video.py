#!/usr/bin/env python3
"""かっこいい曲を自動作曲し、イラストを音に合わせて動かしたミュージックビデオを作る。

使い方:
  python make_music_video.py                         # 作曲 → イラスト → 縦型MV（ショート向け）
  python make_music_video.py --seed 3                # 別の曲・別の景色にする
  python make_music_video.py --landscape             # 横型 1920x1080・約3分（通常動画向け）
  python make_music_video.py --title "MIDNIGHT RUN"  # タイトル文字を変える
  python make_music_video.py --audio song.mp3        # 手持ちの曲（Suno などで作った曲）を使う
  python make_music_video.py --image art.png         # 手持ちのイラスト（AIで描いた絵など）を動かす
  python make_music_video.py --preview 8             # 最初の8秒だけ作って確認
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from musicvideo.analyze import analyze
from musicvideo.compose import compose
from musicvideo.future import compose_future
from musicvideo.walker import compose_walker
from musicvideo.rave import compose_rave
from musicvideo.mello import compose_mello
from musicvideo.vocaloid import compose_vocaloid
from musicvideo import scenes
from musicvideo.render import render_video
from musicvideo.thumbnail import make_thumbnails


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--style", choices=["rave", "mello", "vocaloid", "walker", "future", "hard", "edm", "synthwave"], default="rave",
                    help="曲の雰囲気 rave=今どきのフューチャーレイブ（既定） / future=明るくエモいフューチャーベース / walker=切ないメロディックEDM＋女性ボーカル / hard=激しいダークシンセ / edm=フェス系EDM / synthwave=ゆったりめ")
    ap.add_argument("--title", help="画面に出す曲名（既定: hard=OVERDRIVE, edm=SKYLINE, synthwave=NEON DRIVE）")
    ap.add_argument("--subtitle", help="曲名の下の小さい文字")
    ap.add_argument("--seed", type=int, default=7, help="作曲と景色のパターン（数字を変えると別の曲に）")
    ap.add_argument("--ai-song", type=Path, help="学習した AI が作ったメロディとコード（ml/generate.py の出力 json）を使う")
    ap.add_argument("--melody-seed", type=int, help="メロディだけ変える（コード・音色・映像はそのまま）")
    ap.add_argument("--key", type=int, default=None, help="曲の高さを半音いくつ上下するか（例: -3 で F#マイナー）")
    ap.add_argument("--hue", type=float, default=None, help="映像の色味を回す角度（例: -40 で青っぽく、20 で赤っぽく）")
    ap.add_argument("--bpm", type=float, help="テンポ（既定: hard=140, synthwave=128）")
    ap.add_argument("--length", choices=["short", "long"],
                    help="曲の長さ short=約1分 / long=約3分（既定: 縦型は short、横型は long）")
    ap.add_argument("--audio", type=Path, help="自分の曲を使う（mp3/wav）。省略すると自動作曲")
    ap.add_argument("--vocals", action="store_true",
                    help="walker スタイルに合成の女性ボーカルを入れる（既定は歌なし。合成の歌声は機械っぽさが残るため）")
    ap.add_argument("--voice", default="en-US-JennyNeural", help="ボーカルの声（edge-tts の声の名前。walker スタイルで使う）")
    ap.add_argument("--scene", choices=["auto", "neon", "city", "aurora", "space"], default="auto",
                    help="動く絵 auto=毎回ちがう背景（既定） / neon=夕日とグリッドと車 / city=夜空と海辺の街 / "
                         "aurora=オーロラの雪山と湖 / space=宇宙と惑星")
    ap.add_argument("--visual-seed", type=int, help="背景の配置（山やビルの形など）を固定したいときの番号")
    ap.add_argument("--image", type=Path, help="自分のイラストを動かす。省略するとプログラムで描く")
    ap.add_argument("--landscape", action="store_true", help="横型 1920x1080 にする（既定は縦型 1080x1920）")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--preview", type=float, help="最初の N 秒だけ描画する（確認用）")
    ap.add_argument("--workers", type=int, help="並列数（既定: CPU 数）")
    ap.add_argument("--out", type=Path, default=Path("output"), help="出力フォルダ")
    args = ap.parse_args()
    genre = {"rave": "FUTURE RAVE", "mello": "FUTURE BASS", "vocaloid": "J-POP", "walker": "MELODIC EDM", "future": "FUTURE BASS", "hard": "DARKSYNTH", "edm": "EDM",
             "synthwave": "SYNTHWAVE"}[args.style]
    args.title = args.title or {"rave": "AFTERIMAGE", "mello": "STAY", "vocaloid": "HOSHIZORA", "walker": "SNOWLIGHT", "future": "AFTERGLOW", "hard": "OVERDRIVE", "edm": "SKYLINE",
                                "synthwave": "NEON DRIVE"}[args.style]

    args.subtitle = args.subtitle or f"{genre}  ·  ORIGINAL TRACK"

    W, H = (1920, 1080) if args.landscape else (1080, 1920)
    slug = "".join(c if c.isalnum() else "_" for c in args.title.lower()).strip("_") or "music_video"
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    if args.audio:
        audio = args.audio
        print(f"[1/3] 曲: {audio}")
    else:
        audio = args.out / f"{slug}{'_landscape' if args.landscape else ''}.mp3"
        length = args.length or ("long" if args.landscape else "short")
        print(f"[1/3] 作曲中…（{args.style}, seed={args.seed}, {length}）")
        if args.style == "vocaloid":
            compose_vocaloid(audio, seed=args.seed, bpm=args.bpm, title=args.title, length=length,
                             key=2 if args.key is None else args.key)
        elif args.style == "mello":
            compose_mello(audio, seed=args.seed, bpm=args.bpm, title=args.title, length=length,
                          key=-2 if args.key is None else args.key, voice=args.voice)
        elif args.style == "rave":
            compose_rave(audio, seed=args.seed, bpm=args.bpm, title=args.title, length=length,
                         key=-4 if args.key is None else args.key)
        elif args.style == "walker":
            compose_walker(audio, seed=args.seed, bpm=args.bpm, title=args.title, length=length,
                           key=-6 if args.key is None else args.key, voice=args.voice,
                           vocals=args.vocals)
        elif args.style == "future":
            compose_future(audio, seed=args.seed, bpm=args.bpm, title=args.title, length=length,
                           key=-4 if args.key is None else args.key)
        else:
            compose(audio, seed=args.seed, bpm=args.bpm, title=args.title, length=length, style=args.style,
                    key=args.key or 0, melody_seed=args.melody_seed,
                    ai_song=json.loads(args.ai_song.read_text(encoding="utf-8")) if args.ai_song else None)
        print(f"      → {audio}")

    print("[2/3] 音を解析中…")
    feats = analyze(audio, fps=args.fps)

    if args.image:
        kind, vseed = "image", args.seed
        args.hue = args.hue or 0.0
    else:
        # 背景は毎回ちがうものを選ぶ（--scene で固定もできる）
        kind, args.hue, vseed = scenes.choose(args.scene, args.hue, args.visual_seed)
        print(f"      背景: {kind}（色味 {args.hue:+.0f}°, 配置 {vseed}）")
    opts = dict(title=args.title, subtitle=args.subtitle, seed=vseed, hue=args.hue)
    if kind in ("city", "aurora") and args.style == "walker":
        opts["snow"] = True
    if args.image:
        opts["image"] = args.image
    suffix = "_landscape" if args.landscape else ""
    video = args.out / f"{slug}{suffix}.mp4"
    thumb = args.out / f"{slug}{suffix}_thumb.jpg"
    print(f"[3/3] 映像を描画中…（{W}x{H}, {args.fps}fps）")
    # 歌詞テロップ（自動作曲した歌入りの曲なら、作曲時に保存した歌詞のタイミングを使う）
    side_lyr = Path(audio).with_suffix(".sections.json")
    lyrics = None
    if side_lyr.exists():
        lyr = json.loads(side_lyr.read_text(encoding="utf-8")).get("lyrics")
        if lyr:
            lyrics = [(x["start"], x["end"], x["text"]) for x in lyr]
    render_video(audio, feats, video, W, H, kind=kind, opts=opts, seconds=args.preview, lyrics=lyrics,
                 workers=args.workers, thumbnail=thumb)

    if not args.image:
        print("[+] サムネイルを作成中…（a/b/c の3種類）")
        bpm = f"{args.bpm or {'hard': 140, 'future': 140, 'walker': 90, 'rave': 128, 'mello': 100, 'vocaloid': 165}.get(args.style, 128):g}"
        make_thumbnails(audio, args.title, args.out / f"{slug}{suffix}", genre=genre, bpm=bpm, seed=vseed, hue=args.hue,
                        scene=kind)

    # 使った素材のクレジット（説明文の最後に入れる）
    from musicvideo import piano_samples
    credits = []
    side = Path(audio).with_suffix(".sections.json")
    ours = side.exists() and json.loads(side.read_text(encoding="utf-8")).get("style") in ("walker", "future", "rave", "mello", "vocaloid")
    if ours and piano_samples.available():
        credits.append(piano_samples.CREDIT)
    # 説明文とハッシュタグを、曲調と背景に合わせて作る
    scene_word = {"neon": "夕日とネオンの道", "city": "夜の海辺の街", "aurora": "オーロラの雪山と湖",
                  "space": "宇宙と惑星", "image": "イラスト"}.get(kind, "イラスト")
    style_tags = {"rave": ["#edm", "#futurerave", "#electronicmusic"], "mello": ["#futurebass", "#edm", "#chillmusic"],
                  "vocaloid": ["#ボカロ風", "#jpop", "#オリジナル曲", "#カノン進行"],
                  "walker": ["#melodicedm", "#edm", "#electronicmusic"], "future": ["#futurebass", "#edm"],
                  "hard": ["#darksynth", "#synthwave"], "edm": ["#edm", "#electronicmusic"],
                  "synthwave": ["#synthwave", "#retrowave"]}.get(args.style, ["#edm"])
    gname = genre if args.style in ('edm', 'future', 'walker', 'rave', 'mello', 'vocaloid') else genre.title()
    description = (f"{args.title} — プログラムで自動作曲したオリジナルの {gname} と、"
                   f"音に合わせて動く「{scene_word}」の映像。\n")
    if args.style == "vocaloid":
        description += ("\nカノン進行で作った、ボカロ風のオリジナル曲です。"
                        "\n※ 歌声は合成音声です（VOCALOID は使っていません）。メロディ・歌詞はオリジナルです。\n")
    if args.style == "mello":
        description += ("\nつらい夜をすごしている人へ。元気じゃなくても大丈夫。ひとりで抱えこまず、"
                        "信頼できる人や相談窓口（厚生労働省「まもろうよ こころ」）に話してみてください。\n"
                        "\n※ ボーカルは合成音声です。メロディ・歌詞はオリジナルです。\n")
    description += "\n" + " ".join(style_tags + ["#originalmusic"] + ([] if args.landscape else ["#shorts"]))
    if credits:
        description += "\n\n" + "\n".join(credits)
    tags = [t.lstrip("#") for t in style_tags] + ["original music", "music visualizer"]
    meta = {
        "title": f"{args.title} | {genre if args.style in ('edm', 'future', 'walker', 'rave', 'mello', 'vocaloid') else genre.title()} Original Track",
        "description": description,
        "tags": tags,
        "credits": credits,
        "video": str(video),
        "audio": str(audio),
        "thumbnail": str(thumb),
    }
    (args.out / f"{slug}{suffix}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] {video}（{time.time() - t0:.0f}秒）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
