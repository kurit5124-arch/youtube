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
    anim: str = ""               # 3Dモデルの動き（intro / talk / purr / lick / outro）
    top: str = ""                # style: viral_band で画面上の黒帯に出す「つかみ」の一文（{ }で強調）
    photo: str = ""              # style: viral_band で中央に出す写真（assets/photos/...）
    credit: str = ""             # 写真の作者・ライセンス（画面の下に小さく出す）
    clips: list[str] = field(default_factory=list)  # style: viral_clip で流す動画（"ファイル@開始-終了" 秒）
    quip: str = ""               # style: viral_clip でナレーションのあとに言うツッコミ（字幕は黄色）
    react: str = ""              # style: viral_full でツッコミの瞬間にポンと出すリアクション絵文字（😂 など）
    sfx: list[str] = field(default_factory=list)  # style: viral_story で出す擬音（"ゴシゴシ@0.1" = シーンの10%の時点）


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
    voice: dict = field(default_factory=dict)  # この動画だけ声を変える（config の voice: に上書き）
    style: str = ""              # 見た目（"" = いつもの / "noir" = 犯人の自白風）
    bgm: str = ""                # この動画だけ使う BGM ファイル（空なら bgm_dir から日替わり）
    bgm_volume: float | None = None
    headline: str = ""           # style: viral のとき画面上部に出しっぱなしにするタイトル（{ }で強調）
    model3d: str = ""            # 3Dモデルのアニメーションを入れる（model3d/<名前>.html。例: cat）
    model3d_full: bool = False   # True なら背景ごと3Dで画面いっぱいに描く（例: fox）
    lang: str = "ja"             # "en" なら英語版（英語の声・単語ごとの字幕・スペースでだけ改行）
    funny: bool = False          # style: viral_full でツッコミの瞬間に「寄り＋揺れ＋ボヨン音」を入れる
    series: str = ""             # style: viral_full で一番上に毎回同じ名前で出すシリーズ名（覚えてもらう・登録の理由になる）
    loop: bool = False           # 視聴維持率モード: 締めのあいさつなし・最後の一言が最初につながる・テンポ速め
