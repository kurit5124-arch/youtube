"""Wikipedia のウィキテキストを読み上げ用の普通の文章に変換する。"""
from __future__ import annotations

import re

_REF_RE = re.compile(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", re.S)
_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_TEMPLATE_RE = re.compile(r"\{\{([^{}]*)\}\}")
_FILE_LINK_RE = re.compile(r"\[\[(?:ファイル|画像|File|Image):[^\[\]]*(?:\[\[[^\]]*\]\][^\[\]]*)*\]\]", re.I)
_LINK_RE = re.compile(r"\[\[([^\[\]|]*)(?:\|([^\[\]]*))?\]\]")
_EXT_LINK_RE = re.compile(r"\[https?://\S+\s*([^\]]*)\]")


def _template(match: re.Match) -> str:
    parts = [p.strip() for p in match.group(1).split("|")]
    name = parts[0].lower()
    if name in ("仮リンク", "ill2", "interlang") and len(parts) > 1:
        return parts[1]
    if name in ("lang", "langwithname") and len(parts) > 2:
        return parts[2]
    if name in ("en", "ruby", "読み仮名", "読み仮名_ruby不使用") and len(parts) > 1:
        return parts[1]
    if name in ("nowrap", "smaller", "small", "large", "big") and len(parts) > 1:
        return parts[1]
    return ""  # 国旗アイコンなどは捨てる


def clean(text: str) -> str:
    text = _COMMENT_RE.sub("", text)
    text = _REF_RE.sub("", text)
    # 入れ子のテンプレートは内側から順に処理
    for _ in range(10):
        new = _TEMPLATE_RE.sub(_template, text)
        if new == text:
            break
        text = new
    text = _FILE_LINK_RE.sub("", text)
    text = _LINK_RE.sub(lambda m: m.group(2) if m.group(2) is not None else m.group(1), text)
    text = _EXT_LINK_RE.sub(lambda m: m.group(1), text)
    text = _TAG_RE.sub("", text)
    text = text.replace("'''", "").replace("''", "")
    text = re.sub(r"[ \t　]+", " ", text)
    text = re.sub(r"[（(]\s*[)）]", "", text)  # 空になった括弧
    return text.strip()


def sections(wikitext: str) -> dict[str, str]:
    """レベル2見出し（== 見出し ==）ごとに本文を分ける。"""
    result: dict[str, str] = {}
    current = None
    buf: list[str] = []
    for line in wikitext.splitlines():
        m = re.match(r"^==\s*([^=].*?)\s*==\s*$", line)
        if m:
            if current is not None:
                result[current] = "\n".join(buf)
            current, buf = m.group(1).strip(), []
        else:
            buf.append(line)
    if current is not None:
        result[current] = "\n".join(buf)
    return result


_EVENT_RE = re.compile(r"^(紀元前)?\s*(\d{1,4})年\s*(?:[（(][^）)]*[）)])?\s*[-–—ー－]\s*(.+)$")


_YEARISH_RE = re.compile(r"^(紀元前)?\d+(年|年代|世紀|月\d+日)$|^\d+月\d+日$")
# 解説に使っても出来事の説明にならないリンク（国・都市・元号など）
_GENERIC_LINKS = {
    "日本", "東京", "大阪", "京都", "江戸", "明治", "大正", "昭和", "平成", "令和", "アメリカ合衆国", "アメリカ",
    "イギリス", "フランス", "ドイツ", "イタリア", "ロシア", "ソビエト連邦", "中国", "中華人民共和国", "中華民国",
    "大韓民国", "朝鮮", "インド", "スペイン", "カナダ", "オーストラリア", "ブラジル", "メキシコ", "オランダ",
    "ニューヨーク", "ロンドン", "パリ", "ベルリン", "モスクワ", "北京", "ワシントンD.C.", "国際連合", "天皇",
    "江戸幕府", "大日本帝国", "神奈川県", "北海道", "沖縄県", "テレビ", "ラジオ",
}
_EVENTISH = ("事件", "戦争", "戦い", "条約", "法", "裁判", "地震", "宣言", "憲法", "会議", "運動", "革命", "協定",
             "台風", "災害", "事故", "開業", "博覧会", "オリンピック", "号", "線", "賞")


def links(text: str) -> list[str]:
    """ウィキテキストの [[リンク先|表示]] のリンク先を順に返す（年・国名などは除く）。"""
    out = []
    for m in _LINK_RE.finditer(_TEMPLATE_RE.sub("", _REF_RE.sub("", text))):
        title = m.group(1).split("#")[0].strip()
        if title and ":" not in title and not _YEARISH_RE.match(title) and title not in _GENERIC_LINKS:
            out.append(title)
    return list(dict.fromkeys(out))


def main_link(titles: list[str]) -> str | None:
    """出来事の中心になっていそうなリンクを1つ選ぶ（事件・条約などの名前を優先、次に長い名前）。"""
    if not titles:
        return None
    return max(titles, key=lambda t: (t.endswith(_EVENTISH), len(t)))


def parse_events(section_text: str, with_links: bool = False) -> list:
    """「* [[1945年]] - ○○が起こる。」形式の行を (年, 内容) にする。

    with_links=True なら (年, 内容, 出来事の中心のリンク先 or None)。
    """
    events = []
    for raw in section_text.splitlines():
        if not raw.startswith("*") or raw.startswith("**") or raw.startswith("*:"):
            continue
        line = clean(raw.lstrip("* ").strip())
        m = _EVENT_RE.match(line)
        if not m:
            continue
        year = int(m.group(2)) * (-1 if m.group(1) else 1)
        body = m.group(3).strip()
        if body:
            if with_links:
                events.append((year, body, main_link(links(raw.split(" - ", 1)[-1]))))
            else:
                events.append((year, body))
    return events


def parse_observances(section_text: str) -> list[tuple[str, str, bool]]:
    """記念日セクションを (名前, 説明, 日本の記念日か) にする。説明は直後の「*:」行。"""
    items: list[tuple[str, str, bool]] = []
    for raw in section_text.splitlines():
        if raw.startswith("*:") or raw.startswith("**:"):
            if items and not items[-1][1]:
                name, _, jp = items[-1]
                items[-1] = (name, clean(raw.lstrip("*: ").strip()), jp)
        elif raw.startswith("*") and not raw.startswith("**"):
            jp = "{{JPN}}" in raw or "{{JPN" in raw or "（日本）" in raw or "(日本)" in raw
            name = clean(raw.lstrip("* ").strip())
            name = re.sub(r"[（(][^）)]*[）)]\s*$", "", name).strip()  # 末尾の(国名)
            if name:
                items.append((name, "", jp))
    return items


def best_observance(items: list[tuple[str, str, bool]]) -> tuple[str, str] | None:
    """紹介する記念日を1つ選ぶ。日本の記念日で説明あり → 説明あり → 日本 → 先頭。"""
    for cond in (lambda x: x[2] and x[1], lambda x: x[1], lambda x: x[2], lambda x: True):
        for it in items:
            if cond(it):
                return it[0], it[1]
    return None
