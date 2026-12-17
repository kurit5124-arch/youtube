#!/usr/bin/env python3
"""YouTube ショート動画を自動生成（＋アップロード）する。

使い方:
  python main.py                      # 今日の「今日は何の日」動画を作る
  python main.py --source topics      # topics.yaml の雑学ネタで作る
  python main.py --date 2026-12-25    # 日付を指定
  python main.py --upload             # 作ったあと YouTube に投稿
  python main.py --channel affiliate  # 別チャンネル（channels/affiliate/ の設定）で作る
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from shorts import affiliate, pipeline, sources, upload

ROOT = Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", help="channels/<名前>/ の設定で作る（既定: リポジトリ直下の設定＝メインチャンネル）")
    ap.add_argument("--source", choices=["auto", "today", "topics"], help="ネタの取り方（既定: config.yaml）")
    ap.add_argument("--date", help="YYYY-MM-DD（既定: 日本時間の今日）")
    ap.add_argument("--topic-index", type=int, help="topics.yaml の何番目を使うか（0始まり）")
    ap.add_argument("--slot", type=int, default=0, help="1日に複数本の雑学を出すときの何本目か（0始まり）")
    ap.add_argument("--upload", action="store_true", help="YouTube にアップロードする")
    ap.add_argument("--allow-silent", action="store_true", help="音声合成できないとき無音で続行（動作確認用）")
    ap.add_argument("--no-affiliate", action="store_true", help="説明欄にアフィリエイトリンクを入れない")
    ap.add_argument("--out", default="output", help="出力フォルダ")
    ap.add_argument("--wikitext-file", help="Wikipedia を取りに行かずにこのファイルを使う（動作確認用）")
    args = ap.parse_args()

    # チャンネルごとの設定フォルダ（config.yaml / topics.yaml / affiliate.yaml）
    cdir = ROOT / "channels" / args.channel if args.channel else ROOT
    if not (cdir / "config.yaml").exists():
        print(f"[error] {cdir / 'config.yaml'} がありません", file=sys.stderr)
        return 2
    cfg = yaml.safe_load((cdir / "config.yaml").read_text(encoding="utf-8")) or {}
    tz = ZoneInfo(cfg.get("timezone", "Asia/Tokyo"))
    date = dt.date.fromisoformat(args.date) if args.date else dt.datetime.now(tz).date()
    source = args.source or cfg.get("source", "auto")

    if cfg.get("style") == "footage":  # ソラの宇宙ヤバ図鑑：NASA の本物の映像で1本1テーマ
        from shorts import footage
        plan = footage.plan(date, cfg, cdir / "stories.yaml", args.topic_index)
        print(f"[plan] {plan.title}")
        for s in plan.scenes:
            print(f"   - [{s.label}] {s.narration}")
        out = Path(args.out) / f"{date.isoformat()}_space.mp4"
        os.chdir(ROOT)
        footage.build(plan, cfg, Path(args.out) / "work" / f"{date.isoformat()}_space", out, allow_silent=args.allow_silent)
        print(f"[done] {out}")
        return _upload(args, out, plan, cfg)

    if cfg.get("style") == "japan":  # 外国人向け（英語）の日本の雑学・文化
        from shorts import japan
        plan = japan.plan(date, cfg, cdir / "stories.yaml", args.topic_index)
        print(f"[plan] {plan.title}")
        for s in plan.scenes:
            print(f"   - [{s.label}] {s.narration}")
        out = Path(args.out) / f"{date.isoformat()}_japan.mp4"
        os.chdir(ROOT)
        japan.build(plan, cfg, Path(args.out) / "work" / f"{date.isoformat()}_japan", out, allow_silent=args.allow_silent)
        print(f"[done] {out}")
        return _upload(args, out, plan, cfg)

    if args.wikitext_file:
        plan = sources.plan_today(date, cfg, Path(args.wikitext_file).read_text(encoding="utf-8"))
        source = "today"
    else:
        plan = sources.make_plan(source, date, cfg, cdir, args.topic_index, args.slot)
    if not args.no_affiliate:
        affiliate.apply(plan, affiliate.load(cdir))
    print(f"[plan] {plan.title}")
    for s in plan.scenes:
        print(f"   - [{s.label}] {s.narration}")

    prefix = f"{args.channel}_" if args.channel else ""
    name = f"{date.isoformat()}_{prefix}{source}{args.slot if source == 'topics' else ''}_{sources.slug(plan)}"
    out = Path(args.out) / f"{name}.mp4"
    os.chdir(ROOT)
    pipeline.build_video(plan, cfg, Path(args.out) / "work" / name, out, allow_silent=args.allow_silent)
    print(f"[done] {out}")

    return _upload(args, out, plan, cfg)


def _upload(args, out, plan, cfg) -> int:
    if args.upload:
        if not upload.credentials_available():
            print("[error] YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN が設定されていません", file=sys.stderr)
            return 2
        vid = upload.upload(out, plan, cfg)
        print(f"[uploaded] https://youtube.com/shorts/{vid}")
        gh = os.environ.get("GITHUB_STEP_SUMMARY")
        if gh:
            with open(gh, "a", encoding="utf-8") as f:
                f.write(f"### 投稿しました\n- {plan.title}\n- https://youtube.com/shorts/{vid}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
