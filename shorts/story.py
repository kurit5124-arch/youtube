"""実話・解説系のストーリー動画（イラスト＋アニメ風）の台本を stories.yaml から作る。"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import yaml

from .models import Scene, VideoPlan


EARLY_CTA = "チャンネル登録と高評価して見てね！"
# 最後の「次回予告」のあとに、登録する理由といっしょにお願いする（ただ「登録して」より登録されやすい）
END_SUB = "見逃さないように、チャンネル登録してね！"
CATCHPHRASE = "判決は、キミに任せたのだ！"   # 毎回の締めの決めぜりふ


def _s(text: str) -> str:
    text = text.strip()
    return text if text.endswith(("。", "！", "？", "!", "?", "…")) else text + "。"


def load(path: Path) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


def plan_story(st: dict, date: dt.date) -> VideoPlan:
    scenes: list[Scene] = []
    early = st.get("early_cta", True)  # 最初の場面のあとに「チャンネル登録して最後まで見てね」
    end_cta = st.get("end_cta", False)  # 最後の「次回もお楽しみに」場面（離脱が多いので既定では入れない）
    for n, sc in enumerate(st["scenes"]):
        if not end_cta and (sc.get("art") or {}).get("cta"):
            continue
        if sc.get("choices"):
            narr = _s(sc["narration"])
            if not end_cta:  # 投票で終わる。最後の一言で最初の問いに戻る（ループ）
                narr += st.get("catchphrase", CATCHPHRASE)
            teaser = st.get("next_teaser", "")
            if teaser:  # 次の回へのバトン（シリーズを続けて見てもらい、登録につなげる）
                narr += f"次回、{teaser}" + ("" if teaser.endswith(("？", "?", "！")) else "。")
                narr += st.get("end_sub", END_SUB)
            scenes.append(Scene(kind="case", label=sc.get("label", "あなたはどう思う？"), text=sc["text"],
                                choices=[f"A {sc['choices'][0]}", f"B {sc['choices'][1]}"],
                                narration=narr, teaser=teaser))
        else:
            # 字幕は読み上げとまったく同じ文にする（captions: summary のときだけ text の要約を出す）
            narr = _s(sc["narration"])
            art = dict(sc.get("art", {}))
            if n == 0 and early:
                narr += st.get("early_cta_text", EARLY_CTA)
                art["cta_mini"] = True
            text = sc.get("text", "") if st.get("captions") == "summary" else narr
            scenes.append(Scene(kind="hook" if n == 0 else "case", label=sc.get("label", ""), text=text,
                                narration=narr, art=art))
    tags = st.get("tags", ["shorts"])
    return VideoPlan(header=st.get("header", st["title"]), subheader=st.get("subheader", ""), scenes=scenes,
                     title=st.get("youtube_title", st["title"]), description=st.get("description", ""),
                     tags=tags, seed=date.toordinal() + len(st["title"]), style="anime",
                     palette=st.get("palette", 4),  # 4 = チャンネルの色（紺と金）＋ハンケツくん
                     bgm=st.get("bgm", ""), category_id=st.get("category_id"))


# ---------------------------------------------------------------- 投稿の記録（毎日の自動投稿用）
def load_history(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8") or "[]") if path.exists() else []


def next_index(stories: list[dict], history: list[dict]) -> int | None:
    """まだ投稿していない最初の台本の番号（タイトルで判定）。"""
    done = {h["title"] for h in history}
    return next((i for i, st in enumerate(stories) if st["title"] not in done and not st.get("skip")), None)


def record(path: Path, history: list[dict], st: dict, video_id: str, date: dt.date) -> None:
    history.append({"title": st["title"], "subheader": st.get("subheader", ""), "video_id": video_id,
                    "date": date.isoformat()})
    path.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
