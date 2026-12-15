"""動画の中身を表すデータ構造。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Scene:
    """1枚のスライド（＝ナレーション1区切り）。"""

    text: str            # 画面に大きく出す文字
    narration: str       # 読み上げる文章
    label: str = ""      # カード上部の小見出し（例: 1945年 / その1）
    kind: str = "item"   # hook / item / outro
    group: int = 0       # 同じ問題に属するシーンは同じ番号（尺調整で一緒に外す）
    choices: list[str] = field(default_factory=list)  # クイズの選択肢
    answer: int | None = None    # 正解の番号（reveal のとき強調）
    reveal: bool = False         # 正解発表シーンか
    countdown: int | None = None # カウントダウン表示（3,2,1）
    emoji: str = ""              # このシーンのイラスト
    subtext: str = ""            # text の下に小さめに出す説明
    speaker: str = ""            # しゃべる人（host / guest）。空ならナレーション
    expr: str = ""               # アシスタントの表情（surprised / happy / love）
    images: list[str] = field(default_factory=list)  # 商品写真（ローカルのファイル）
    talker: str = ""             # 掛け合い解説でしゃべるキャラ（hakase / joshu）
    keep_card: bool = False      # 前の場面と同じカード（飛び出しアニメなし）


@dataclass
class VideoPlan:
    """1本のショート動画の設計図。"""

    header: str                  # 画面上部の見出し（例: 今日は何の日？）
    subheader: str               # 見出しの下（例: 11月20日）
    scenes: list[Scene]
    title: str                   # YouTube のタイトル
    description: str             # YouTube の説明文
    tags: list[str] = field(default_factory=list)
    seed: int = 0                # 配色などのランダム要素を固定するため
    emojis: list[str] = field(default_factory=list)  # 背景に散らすイラスト
    max_seconds: float | None = None  # この動画の最大秒数（None なら config の max_seconds）
    products: list[dict] = field(default_factory=list)  # 紹介する商品（affiliate 用。topics.yaml の products:）
    presenter: dict = field(default_factory=dict)  # テレビショッピング風の登場人物（config の presenter:）
    layout: str = ""             # "talk" = 下にキャラが並ぶ掛け合い解説
    cast: dict = field(default_factory=dict)  # 掛け合いのキャラ {"hakase": {"name","emoji"}, ...}
