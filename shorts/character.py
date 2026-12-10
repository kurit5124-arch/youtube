"""テレビショッピング風の動画に出る、オリジナルの架空キャラクターを描く。

実在の人物には似せない。図形だけで描くので、外部の画像は使わない。
口を開けた絵と閉じた絵を作り、交互に出して「しゃべっている」ように見せる。
"""
from __future__ import annotations

from PIL import Image, ImageDraw

# 描くときは 2 倍の大きさで描いて縮小し、線をなめらかにする
SS = 2
BASE_W, BASE_H = 400, 520

STYLES = {
    # 司会：短髪・メガネ・ヘッドセット・紺のジャケットに赤ネクタイ
    "host": {"skin": (255, 220, 189), "hair": (45, 35, 30), "hair_style": "short",
             "outfit": (30, 58, 138), "accent": (220, 38, 38), "glasses": True, "headset": True},
    # アシスタント：ボブヘア・ピンクのブラウスにリボン
    "guest": {"skin": (255, 226, 200), "hair": (120, 72, 40), "hair_style": "bob",
              "outfit": (244, 114, 182), "accent": (255, 255, 255), "glasses": False, "headset": False},
}


def _s(v):
    """座標を描画用の大きさにする（数値・座標の並び・点の並びのどれでも）。"""
    if isinstance(v, (list, tuple)):
        return [tuple(int(c * SS) for c in x) if isinstance(x, (list, tuple)) else int(x * SS) for x in v]
    return int(v * SS)


def _heart(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill) -> None:
    d.ellipse(_s([cx - r, cy - r * 0.9, cx, cy + r * 0.1]), fill=fill)
    d.ellipse(_s([cx, cy - r * 0.9, cx + r, cy + r * 0.1]), fill=fill)
    d.polygon(_s([(cx - r * 0.98, cy - r * 0.25), (cx + r * 0.98, cy - r * 0.25), (cx, cy + r)]), fill=fill)


def draw(role: str, mouth_open: bool = False, style: dict | None = None, expr: str = "normal") -> Image.Image:
    """キャラクターの上半身（透明背景, BASE_W x BASE_H）を返す。

    expr: normal（ふつう）/ surprised（びっくり）/ happy（にっこり）/ love（目がハート）
    """
    st = dict(STYLES.get(role, STYLES["host"]), **(style or {}))
    img = Image.new("RGBA", (BASE_W * SS, BASE_H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    skin, hair, outfit, accent = st["skin"], st["hair"], st["outfit"], st["accent"]
    line = (60, 40, 35)

    # 後ろ髪（ボブ）
    if st["hair_style"] == "bob":
        d.rounded_rectangle(_s([75, 95, 325, 330]), radius=_s(90), fill=hair)

    # 体（肩）と首
    d.rounded_rectangle(_s([40, 360, 360, 560]), radius=_s(90), fill=outfit)
    d.rectangle(_s([175, 290, 225, 375]), fill=skin)
    if role == "guest" or st["hair_style"] == "bob":
        # 丸えり＋リボン
        d.ellipse(_s([150, 345, 250, 400]), fill=(255, 255, 255))
        d.polygon(_s([(200, 385), (170, 368), (170, 402)]), fill=(239, 68, 68))
        d.polygon(_s([(200, 385), (230, 368), (230, 402)]), fill=(239, 68, 68))
        d.ellipse(_s([192, 377, 208, 393]), fill=(220, 38, 38))
    else:
        # シャツのえり＋ネクタイ
        d.polygon(_s([(160, 355), (200, 420), (240, 355)]), fill=(255, 255, 255))
        d.polygon(_s([(192, 375), (208, 375), (214, 450), (200, 470), (186, 450)]), fill=accent)
        d.polygon(_s([(188, 362), (212, 362), (208, 380), (192, 380)]), fill=accent)

    # 頭
    d.ellipse(_s([85, 95, 315, 335]), fill=skin)
    # 耳
    d.ellipse(_s([70, 200, 100, 250]), fill=skin)
    d.ellipse(_s([300, 200, 330, 250]), fill=skin)

    # 前髪
    if st["hair_style"] == "bob":
        d.chord(_s([75, 70, 325, 280]), 180, 360, fill=hair)
        d.pieslice(_s([70, 80, 210, 260]), 180, 270, fill=hair)
        d.pieslice(_s([190, 80, 330, 260]), 270, 360, fill=hair)
    else:
        d.chord(_s([80, 75, 320, 250]), 180, 360, fill=hair)
        d.polygon(_s([(95, 165), (150, 150), (120, 195)]), fill=hair)

    # まゆ（びっくりのときは高く上げる）
    by = -14 if expr == "surprised" else 0
    d.arc(_s([125, 170 + by, 175, 200 + by]), 200, 340, fill=line, width=_s(6))
    d.arc(_s([225, 170 + by, 275, 200 + by]), 200, 340, fill=line, width=_s(6))
    # 目
    for cx in (150, 250):
        if expr == "love":
            _heart(d, cx, 220, 22, (239, 68, 68))
        elif expr == "happy":
            d.arc(_s([cx - 18, 210, cx + 18, 240]), 200, 340, fill=(40, 30, 30), width=_s(7))
        elif expr == "surprised":
            d.ellipse(_s([cx - 19, 196, cx + 19, 248]), fill=(255, 255, 255), outline=(40, 30, 30), width=_s(4))
            d.ellipse(_s([cx - 9, 212, cx + 9, 234]), fill=(40, 30, 30))
        else:
            d.ellipse(_s([cx - 16, 200, cx + 16, 245]), fill=(40, 30, 30))
            d.ellipse(_s([cx - 6, 208, cx + 4, 220]), fill=(255, 255, 255))
    # メガネ
    if st["glasses"]:
        d.ellipse(_s([118, 188, 182, 255]), outline=(30, 30, 30), width=_s(5))
        d.ellipse(_s([218, 188, 282, 255]), outline=(30, 30, 30), width=_s(5))
        d.line(_s([182, 220, 218, 220]), fill=(30, 30, 30), width=_s(5))
    # ほっぺ
    blush = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(blush)
    bd.ellipse(_s([108, 252, 148, 276]), fill=(255, 140, 140, 110))
    bd.ellipse(_s([252, 252, 292, 276]), fill=(255, 140, 140, 110))
    img.alpha_composite(blush)
    d = ImageDraw.Draw(img)

    # 口
    if mouth_open and expr == "surprised":
        d.ellipse(_s([186, 268, 214, 306]), fill=(150, 30, 40))
    elif mouth_open:
        d.ellipse(_s([178, 268, 222, 312]), fill=(150, 30, 40))
        d.chord(_s([182, 288, 218, 318]), 0, 180, fill=(250, 140, 150))
    elif expr in ("happy", "love"):
        d.chord(_s([172, 262, 228, 304]), 0, 180, fill=(150, 30, 40))
    else:
        d.arc(_s([170, 255, 230, 295]), 20, 160, fill=line, width=_s(6))

    # ヘッドセット
    if st["headset"]:
        d.arc(_s([75, 70, 325, 310]), 190, 350, fill=(40, 40, 45), width=_s(10))
        d.ellipse(_s([62, 195, 102, 255]), fill=(40, 40, 45))
        d.line(_s([85, 245, 150, 300]), fill=(40, 40, 45), width=_s(6))
        d.ellipse(_s([142, 290, 166, 312]), fill=(40, 40, 45))

    return img.resize((BASE_W, BASE_H), Image.LANCZOS)
