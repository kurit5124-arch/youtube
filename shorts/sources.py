"""動画のネタを集めて VideoPlan（台本）を作る。

- today : Wikipedia 日本語版の「○月○日」ページから「今日は何の日」を自動作成
- topics: topics.yaml に書いた雑学ネタを日替わりで使う
"""
from __future__ import annotations

import datetime as dt
import os
import random
import re
import time
from pathlib import Path

import requests
import yaml

from . import illust, wikitext
from .models import Scene, VideoPlan

WIKI_API = "https://ja.wikipedia.org/w/api.php"
WIKI_RAW = "https://ja.wikipedia.org/w/index.php"
# Wikimedia の決まり: ボットは何者か・連絡先（URL）を名乗る
USER_AGENT = os.environ.get(
    "WIKI_USER_AGENT",
    "DailyShortsQuizBot/1.1 (https://github.com/%s; automated daily quiz video) python-requests"
    % os.environ.get("GITHUB_REPOSITORY", "kurit5124-arch/youtube"),
)


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith(("。", "！", "？", "!", "?", "…")) else text + "。"


def _shorten(text: str, limit: int) -> str:
    """長すぎる文は最初の句点・読点で切る。"""
    if len(text) <= limit:
        return text
    for sep in ("。", "（", "(", "、"):
        idx = text.find(sep)
        if 8 <= idx <= limit:
            return text[:idx]
    return text[: limit - 1] + "…"


# ---------------------------------------------------------------- today
def fetch_date_wikitext(date: dt.date, attempts: int = 6) -> str:
    """「○月○日」ページの本文を取る。混雑（429 など）なら待ってやり直す。"""
    page = f"{date.month}月{date.day}日"
    headers = {"User-Agent": USER_AGENT, "Api-User-Agent": USER_AGENT}
    last: Exception | None = None
    for n in range(attempts):
        for how in ("api", "raw"):
            try:
                if how == "api":
                    r = requests.get(WIKI_API, headers=headers, timeout=30, params={
                        "action": "parse", "page": page, "prop": "wikitext", "format": "json",
                        "formatversion": 2, "redirects": 1, "maxlag": 5})
                    r.raise_for_status()
                    data = r.json()
                    if "parse" not in data:
                        raise RuntimeError(data.get("error", data))
                    return data["parse"]["wikitext"]
                r = requests.get(WIKI_RAW, headers=headers, timeout=30,
                                 params={"title": page, "action": "raw"})
                r.raise_for_status()
                if "== できごと ==" in r.text or "==できごと==" in r.text or "できごと" in r.text:
                    return r.text
                raise RuntimeError("ページの形式が想定と違います")
            except Exception as e:  # noqa: BLE001
                last = e
                retry_after = 0
                if isinstance(e, requests.HTTPError) and e.response is not None:
                    try:
                        retry_after = int(e.response.headers.get("Retry-After", "0"))
                    except ValueError:
                        retry_after = 0
                print(f"[warn] Wikipedia 取得失敗 ({how}, {n + 1}回目): {e}")
        if n < attempts - 1:
            wait = max(retry_after, min(15 * 2 ** n, 90))
            print(f"[info] {wait}秒待ってやり直します")
            time.sleep(wait)
    raise RuntimeError(f"Wikipedia から取得できませんでした: {last}")


def plan_today(date: dt.date, cfg: dict, wikitext_src: str | None = None) -> VideoPlan:
    src = wikitext_src if wikitext_src is not None else fetch_date_wikitext(date)
    secs = wikitext.sections(src)
    events = wikitext.parse_events(next((v for k, v in secs.items() if "できごと" in k or "出来事" in k), ""))
    obs = wikitext.parse_observances(next((v for k, v in secs.items() if "記念日" in k), ""))
    if not events:
        raise RuntimeError("Wikipedia から出来事を取得できませんでした")

    tc = cfg.get("today", {})
    rng = random.Random(date.toordinal())
    min_year = tc.get("min_year", 1600)
    max_chars = tc.get("max_chars", 60)

    if tc.get("format", "quiz") == "story":
        links = wikitext.event_links(next((v for k, v in secs.items() if "できごと" in k or "出来事" in k), ""))
        use_obs = tc.get("include_observance", True)
        best = wikitext.best_observance(obs) if use_obs else None
        return _story_today(date, events, links, best, japan_holiday(date), cfg, rng)

    quiz = tc.get("format", "quiz") == "quiz"
    if quiz:
        # クイズは3問を58秒に収めるため、1文目が短い出来事だけを使う
        qmax = tc.get("quiz_max_chars", 36)
        firsts = [(y, re.split(r"[。]", t)[0].strip()) for y, t in events]
        good = [(y, t) for y, t in firsts if y >= min_year and 6 <= len(t) <= qmax]
        if len(good) < 3:
            good = [(y, t) for y, t in firsts if 6 <= len(t) <= qmax + 15]
    else:
        good = [(y, _shorten(t, max_chars)) for y, t in events if y >= min_year and 6 <= len(t)]
    if len(good) < 3:
        good = [(y, _shorten(t, max_chars)) for y, t in events]
    # 日本関連を少し優先しつつランダムに選ぶ
    jp_words = ("日本", "東京", "大阪", "京都", "江戸", "幕府", "天皇", "昭和", "平成", "令和", "明治", "大正", "国鉄", "JR", "NHK")
    weights = [3 if any(w in t for w in jp_words) else 1 for _, t in good]
    picked: list[tuple[int, str]] = []
    pool = list(zip(good, weights))
    for _ in range(min(tc.get("num_events", 3), len(pool))):
        choice = rng.choices(range(len(pool)), weights=[w for _, w in pool])[0]
        picked.append(pool.pop(choice)[0])
    picked.sort()

    md = f"{date.month}月{date.day}日"
    if quiz:
        use_obs = tc.get("include_observance", True)
        best = wikitext.best_observance(obs) if use_obs else None
        jp_list = [(n, d) for n, d, jp in obs if jp] if use_obs else []
        return _quiz_today(date, md, picked, best, cfg, rng, holiday=japan_holiday(date), jp_list=jp_list)
    scenes = [Scene(kind="hook", label="TODAY", text=f"{md}は\n何の日？",
                    narration=f"今日、{md}は何の日？思わず話したくなる出来事を紹介します。")]

    obs_used = None
    best = wikitext.best_observance(obs) if tc.get("include_observance", True) else None
    if best:
        name, desc = best
        obs_used = name
        desc = _shorten(desc, 45) if desc else ""
        scenes.append(Scene(kind="item", label="記念日", text=f"「{name}」",
                            narration=_sentence(f"まず今日は、{name}") + (_sentence(desc) if desc else "")))

    for y, t in picked:
        year = f"紀元前{-y}年" if y < 0 else f"{y}年"
        scenes.append(Scene(kind="item", label=year, text=t, narration=_sentence(f"{year}、{t}")))

    scenes.append(Scene(kind="outro", label="SEE YOU", text="明日の\n「何の日」もお楽しみに！",
                        narration=cfg.get("outro_narration", "明日もお楽しみに！チャンネル登録よろしくお願いします。")))

    lines = [f"{md}は何の日？今日起きた歴史上の出来事を紹介します。", ""]
    if obs_used:
        lines.append(f"■ 記念日：{obs_used}")
    lines += [f"■ {('紀元前%d' % -y) if y < 0 else y}年：{t}" for y, t in picked]
    lines += ["", f"出典：Wikipedia「{md}」 https://ja.wikipedia.org/wiki/{md}",
              "（CC BY-SA 4.0 で提供されている文章をもとに作成しています）", "",
              "#今日は何の日 #雑学 #歴史 #shorts"]

    return VideoPlan(
        header="今日は何の日？", subheader=md, scenes=scenes,
        title=f"【今日は何の日】{md}に起きた出来事 #shorts",
        description="\n".join(lines),
        tags=["今日は何の日", md, "雑学", "歴史", "shorts"],
        seed=date.toordinal(),
    )


def _year_str(y: int) -> str:
    return f"紀元前{-y}年" if y < 0 else f"{y}年"


def _year_choices(y: int, rng: random.Random, this_year: int) -> tuple[list[int], int]:
    """正解の年 y と、それっぽいハズレ2つを作る。正解の位置（A/B/C）もランダムにする。"""
    age = this_year - y
    step = 5 if age < 60 else 10 if age < 200 else 25
    for pos in rng.sample([0, 1, 2], 3):  # 正解を A・B・C のどこに置くか（無理なら次の候補）
        below = [y - k * step for k in rng.sample(range(1, 5), 4)]
        above = [y + k * step for k in rng.sample(range(1, 5), 4) if y + k * step <= this_year]
        below = [c for c in below if (y < 0) == (c < 0)]
        need_below, need_above = pos, 2 - pos
        if len(below) >= need_below and len(above) >= need_above:
            years = sorted([y] + below[:need_below] + above[:need_above])
            return years, years.index(y)
    years = sorted([y, y - step, y - 2 * step])
    return years, years.index(y)


LETTERS = "ABC"


def _ago(years: int) -> str:
    """正解のあとのひとこと：「今から〇年前！」"""
    if years <= 0:
        return ""
    if years >= 100:
        return f"今から{years}年も前！"
    return f"今から{years}年前！"


def episode_no(date: dt.date, tc: dict) -> int | None:
    """シリーズの回数（#24 など）。config の today.series_start から数える。"""
    start = tc.get("series_start")
    if not start:
        return None
    n = (date - dt.date.fromisoformat(str(start))).days + 1
    return n if n > 0 else None


def _first_sentences(text: str, limit: int) -> str:
    """説明文を、limit 文字以内に収まるところまで文単位で切る。"""
    out = ""
    for sent in [x for x in re.split(r"(?<=。)", text) if x.strip()]:
        if len(out) + len(sent) > limit:
            break
        out += sent
    return out or _shorten(text, limit)


def japan_holiday(date: dt.date) -> str | None:
    """日本の祝日ならその名前（振替休日も含む）。"""
    try:
        import jpholiday
    except ImportError:
        return None
    return jpholiday.is_holiday_name(date)


def _quiz_today(date, md, picked, obs, cfg, rng, holiday: str | None = None,
                jp_list: list[tuple[str, str]] | None = None) -> VideoPlan:
    """obs = (記念日の名前, 説明) または None。holiday = 祝日名。jp_list = 日本の記念日 [(名前, 説明)]"""
    tc = cfg.get("today", {})
    jp_list = jp_list or []
    if holiday:
        # 祝日を一番に紹介する（説明は Wikipedia の記念日欄から探す）
        desc = next((d for n, d in jp_list + ([obs] if obs else []) if d and (holiday in n or n in holiday)), "")
        obs = (holiday, desc or "国民の祝日です。")
    obs_name, obs_desc = obs if obs else ("", "")
    obs_emoji = illust.pick_one(obs_name + obs_desc, fallback="🎌" if holiday else "📅") if obs else "📅"

    # ---- 人気の雑学・クイズ系ショートの型 ----
    # 1) 最初の1〜2秒でいきなり挑戦状（前置きしない）
    # 2) 問題はだんだん難しく（最後まで見たくなる）
    # 3) 「ちなみに今日は〇〇の日」はおまけとして最後に短く
    # 4) 最後はコメントへの問いかけ → 最初に戻るループ
    others = [n for n, _ in jp_list if n != obs_name and not (holiday and (holiday in n or n in holiday))]
    others = [n if len(n) <= 18 else n[:17] + "…" for n in dict.fromkeys(others)][: int(tc.get("jp_observances_max", 3))]

    ep = episode_no(date, tc)
    # 人気の知識系チャンネルは「毎回同じ進行役」がいる → 進行役キャラを固定して覚えてもらう
    host, host_em = tc.get("host_name", "ふくろう博士"), tc.get("host_emoji", "🦉")
    scenes = [Scene(kind="hook", label=f"{host} #{ep}" if ep else host, text="全問正解\nできたら天才",
                    emoji=host_em, narration="全問わかったら天才！")]

    jp_words = ("日本", "東京", "大阪", "京都", "江戸", "幕府", "天皇", "昭和", "平成", "令和", "明治", "大正", "NHK", "JR")

    def ease(e):  # 小さいほどかんたん：最近の出来事・日本の出来事ほどかんたん
        y, t = e
        return (date.year - y) / 40 - (1.0 if any(w in t for w in jp_words) else 0)

    levels = ["かんたん", "ふつう", "むずかしい"]
    ordered = sorted(picked, key=ease)
    answers = []
    for n, (y, t) in enumerate(ordered, 1):
        years, ans = _year_choices(y, rng, date.year)
        choices = [f"{LETTERS[i]}  {_year_str(v)}" for i, v in enumerate(years)]
        t = t.rstrip("。")
        em = illust.pick_one(t, fallback="❓")
        lv = levels[min(n - 1, len(levels) - 1)] if len(ordered) > 1 else ""
        label = f"第{n}問・{lv}" if lv else f"第{n}問"
        scenes.append(Scene(kind="item", group=n, label=label, text=t, choices=choices, emoji=em,
                            narration=_sentence(f"第{n}問。{t}") + "何年？"))
        for c in (3, 2, 1):
            scenes.append(Scene(kind="item", group=n, label=label, text=t, choices=choices, emoji=em,
                                countdown=c, narration=""))
        scenes.append(Scene(kind="item", group=n, label="正解！", text=t, choices=choices, answer=ans, emoji=em,
                            reveal=True, narration=f"正解は{LETTERS[ans]}、{_year_str(y)}！" + _ago(date.year - y)))
        answers.append((y, t))

    # おまけ：今日は何の日（短く）
    if obs:
        short = _first_sentences(obs_desc, tc.get("observance_max_chars", 40)) if obs_desc else ""
        lead = f"ちなみに今日は祝日、{obs_name}！" if holiday else f"ちなみに今日は、{obs_name}！"
        scenes.append(Scene(kind="item", label="ちなみに今日は", text=f"「{obs_name}」", subtext=short,
                            emoji=obs_emoji, narration=lead + (_sentence(short) if short else "")))

    scenes.append(Scene(kind="outro", label="何問正解？", text="何問正解した？\nコメントで教えて！",
                        subtext="友達にも出してみてね！毎日18時に更新", emoji=host_em,
                        narration=cfg.get("quiz_outro_narration", "何問正解した？コメントで教えて！友達にも出してみてね！")))

    lines = [f"{md}に起きた出来事、何年かわかる？全問正解できたら天才！", "何問正解したかコメントで教えてね。",
             "毎日18時ごろ、ふくろう博士の「今日は何の日クイズ」を投稿しています。", ""]
    if obs:
        head = f"■ 今日は祝日「{obs_name}」" if holiday else f"■ 今日は「{obs_name}」"
        lines += [head, obs_desc, ""] if obs_desc else [head, ""]
    if others:
        lines += ["■ 日本の記念日：" + "、".join(others), ""]
    lines += ["▼ クイズの答え（ネタバレ注意）", "", "", ""]
    lines += [f"■ {_year_str(y)}：{t}" for y, t in answers]
    lines += ["", f"出典：Wikipedia「{md}」 https://ja.wikipedia.org/wiki/{md}",
              "（CC BY-SA 4.0 で提供されている文章をもとに作成しています）",
              "イラスト：Noto Emoji（Google / SIL Open Font License）", "",
              "#今日は何の日 #雑学 #豆知識 #歴史 #クイズ"]
    emojis = [obs_emoji] + [s.emoji for s in scenes if s.choices and s.emoji not in ("❓",)]
    plan = VideoPlan(
        header="今日は何の日クイズ", subheader=md, scenes=scenes,
        # 人気の知識系ショートの型：問いかけより言い切り＋気持ちの言葉＋絵文字＋ジャンルのタグ
        title=((f"【{md}・{obs_name}】" if obs else f"【{md}】") +
               rng.choice(["今日起きた出来事がすごすぎた😳", "今日起きた出来事が意外すぎた😳", "今日の歴史がすごすぎた😱"]) +
               " #今日は何の日 #雑学 #豆知識 #歴史")[:100],
        description="\n".join(lines),
        tags=["クイズ", "3択クイズ", "今日は何の日", md, obs_name, *others, "祝日" if holiday else "記念日",
              "雑学", "歴史", "shorts"],
        seed=date.toordinal(),
        emojis=list(dict.fromkeys(emojis)),
        max_seconds=float(tc.get("quiz_max_seconds", 70)),
    )
    return plan



# ---------------------------------------------------------------- story（掛け合い解説）
WIKI_SUMMARY = "https://ja.wikipedia.org/api/rest_v1/page/summary/"
GENERIC_LINKS = {"日本", "東京", "東京都", "大阪", "京都", "アメリカ合衆国", "アメリカ", "イギリス", "フランス", "ドイツ",
                 "イタリア", "中国", "中華人民共和国", "ロシア", "ソビエト連邦", "韓国", "大韓民国", "北朝鮮", "インド",
                 "日本国政府", "内閣総理大臣", "天皇", "国際連合", "世界", "ヨーロッパ", "アジア"}


def fetch_summary(title: str) -> str:
    """Wikipedia の記事の要約（最初の数文）。取れなければ空。"""
    from urllib.parse import quote
    if os.environ.get("SUMMARY_FILE"):  # 動作確認用：ネットを使わずファイルから読む
        import json
        return json.loads(Path(os.environ["SUMMARY_FILE"]).read_text(encoding="utf-8")).get(title, "")
    headers = {"User-Agent": USER_AGENT, "Api-User-Agent": USER_AGENT}
    for n in range(3):
        try:
            r = requests.get(WIKI_SUMMARY + quote(title.replace(" ", "_"), safe=""), headers=headers, timeout=20)
            if r.status_code == 404:
                return ""
            r.raise_for_status()
            return r.json().get("extract", "") or ""
        except Exception as e:  # noqa: BLE001
            print(f"[warn] 要約の取得に失敗 ({title}, {n + 1}回目): {e}")
            time.sleep(3 * (n + 1))
    return ""


def _clean_summary(text: str) -> list[str]:
    """要約を読み上げやすい文に分ける（読み仮名・英語表記のカッコを取る）。"""
    text = re.sub(r"[（(][^（）()]*[）)]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    out = []
    for sent in re.split(r"(?<=。)", text):
        sent = sent.strip()
        if len(sent) < 8:
            continue
        out.append(sent if len(sent) <= 70 else _shorten(sent.rstrip("。"), 70) + "。")
    return out


_PAST = [("の放送開始", "の放送が始まった"), ("の運行開始", "の運行が始まった"), ("の営業開始", "の営業が始まった"),
         ("される", "された"), ("れる", "れた"), ("する", "した"), ("なる", "なった"), ("まる", "まった"),
         ("開始", "開始した"), ("発生", "発生した"), ("開業", "開業した"), ("開通", "開通した"), ("開幕", "開幕した"),
         ("誕生", "誕生した"), ("成立", "成立した"), ("完成", "完成した"), ("竣工", "竣工した"), ("創刊", "創刊された"),
         ("開催", "開催された"), ("制定", "制定された"), ("採択", "採択された"), ("設立", "設立された"),
         ("発売", "発売された"), ("公開", "公開された"), ("放送", "放送された"), ("締結", "締結された"),
         ("発表", "発表された"), ("施行", "施行された"), ("公布", "公布された"), ("初演", "初演された")]


def _past(text: str) -> str:
    """Wikipedia の「〜される」「〜開始」を「〜された」「〜開始した」に（昔の出来事として話すため）。"""
    t = text.rstrip("。")
    for a, b in _PAST:
        if t.endswith(a):
            return t[: -len(a)] + b
    return t


def _headline(text: str, limit: int = 26) -> str:
    t = re.split(r"。", text)[0].strip()
    if len(t) > limit:
        k = t.find("、")
        t = t[:k] if 6 <= k <= limit else t[: limit - 1] + "…"
    return t


def _story_today(date, events, links, obs, holiday, cfg, rng, summaries: dict | None = None) -> VideoPlan:
    """人気の知識系チャンネルの型：決まった進行役（博士）と聞き手（助手）の掛け合いで、1つの出来事を物語として解説する。"""
    tc = cfg.get("today", {})
    md = f"{date.month}月{date.day}日"
    cast = tc.get("cast") or {"hakase": {"name": "ふくろう博士", "emoji": "🦉"},
                              "joshu": {"name": "ひよこ", "emoji": "🐥"}}
    min_year = tc.get("min_year", 1600)
    jp_words = ("日本", "東京", "大阪", "京都", "江戸", "幕府", "天皇", "昭和", "平成", "令和", "明治", "大正", "国鉄", "JR", "NHK")

    cands = [(y, t) for y, t in events if y >= min_year and 6 <= len(t) <= 80] or list(events)
    weights = [3 if any(w in t for w in jp_words) else 1 for _, t in cands]
    order = []
    pool = list(zip(cands, weights))
    while pool:
        k = rng.choices(range(len(pool)), weights=[w for _, w in pool])[0]
        order.append(pool.pop(k)[0])

    # 解説に使う出来事：記事の要約が取れるものを選ぶ（いちばん具体的なリンク＝後ろのリンクから試す）
    main, body = order[0], []
    for y, t in order[: int(tc.get("story_candidates", 6))]:
        for title in reversed(links.get(t, [])):
            if title in GENERIC_LINKS:
                continue
            ext = summaries.get(title, "") if summaries is not None else fetch_summary(title)
            sents = _clean_summary(ext)
            if sum(len(x) for x in sents) >= 30:
                main, body = (y, t), sents[:3]
                break
        if body:
            break
    y, t = main
    ago = date.year - y
    head = _past(_headline(t))
    year = _year_str(y)
    others = [e for e in order if e != main]
    em_main = illust.pick_one(t + "".join(body), fallback="📜")

    H, J = "hakase", "joshu"
    hn = cast[H]["name"]
    react1 = rng.choice(["えっ、それってどういうことですか？", "なにそれ、くわしく教えてください！", "えっ、初めて聞きました！"])
    react2 = rng.choice(["へぇ〜！知らなかったです！", "そんなことがあったんですね！", "すごい…！話したくなります！"])
    ago_txt = f"{ago}年前の今日" if ago > 0 else "今日"

    hook_label = f"{ago_txt}（{year}）"
    scenes = [Scene(kind="hook", label=hook_label, text=head, emoji=em_main, talker=H,
                    narration=f"{ago_txt}、{head}んじゃ！"),
              Scene(kind="item", label=hook_label, text=head, emoji=em_main, talker=J,
                    keep_card=True, narration=react1)]
    if body:
        for n, sent in enumerate(body):
            sc = Scene(kind="item", group=0 if n == 0 else 2, label=f"{hn}の解説", text=sent.rstrip("。"),
                       emoji=illust.pick_one(sent, fallback=em_main), talker=H, narration=sent)
            scenes.append(sc)
            if n == 0 and len(body) >= 2:  # 聞き手の合いの手で「続きが気になる」流れに
                scenes.append(Scene(kind="item", group=2, label=sc.label, text=sc.text, emoji=sc.emoji, talker=J,
                                    keep_card=True, narration=rng.choice(["それで、どうなったんですか？",
                                                                          "もっと知りたいです！"])))
    else:
        scenes.append(Scene(kind="item", label=f"{hn}の解説", text=t.rstrip("。"), emoji=em_main, talker=H,
                            narration=_sentence(f"{year}の今日、{_past(t)}")))
    scenes.append(Scene(kind="item", group=scenes[-1].group, label=scenes[-1].label, text=scenes[-1].text,
                        emoji=scenes[-1].emoji, talker=J, keep_card=True, narration=react2))
    if others:
        y2, t2 = others[0]
        scenes.append(Scene(kind="item", group=1, label=f"{_year_str(y2)}・{md}", text=_headline(t2, 40),
                            emoji=illust.pick_one(t2, fallback="📅"), talker=H,
                            narration=_sentence(f"ほかにも{_year_str(y2)}の今日は、{_past(_headline(t2, 40))}")))
    if obs:
        on, od = obs
        if holiday:
            on = holiday
        short = _first_sentences(od, 36) if od else ""
        lead = f"ちなみに今日は祝日、{on}でもあるんじゃ。" if holiday else f"ちなみに今日は、{on}でもあるんじゃ。"
        scenes.append(Scene(kind="item", label="ちなみに今日は", text=f"「{on}」", subtext=short,
                            emoji=illust.pick_one(on + od, fallback="🗓️"), talker=H, narration=lead + short))
    scenes.append(Scene(kind="outro", label="知ってた？", text="知ってた？\nコメントで教えて！",
                        subtext="毎日18時に更新", emoji="💬", talker=J,
                        narration=tc.get("story_outro", "みんなは知ってた？コメントで教えてね！")))

    emo = rng.choice(["😱", "😳", "🤯"])
    # 伸びているチャンネルの型：「？」の問いかけにしない・気持ちの絵文字・ハッシュタグは1つだけ
    # （伸びていないチャンネルは「？」タイトル38%・タグ2個以上が多かった）
    title = f"{ago_txt}、{head}…{emo} #今日は何の日"
    src_titles = [x for x in reversed(links.get(t, [])) if x not in GENERIC_LINKS][:1]
    lines = [f"{ago_txt}（{year}{md}）、{t}", ""]
    lines += [x for x in body] + [""] if body else []
    if others:
        lines += ["■ ほかの今日の出来事"] + [f"・{_year_str(a)}：{b}" for a, b in others[:4]] + [""]
    if obs:
        lines += [f"■ 今日は「{holiday or obs[0]}」", ""]
    lines += ["毎日18時ごろ、ふくろう博士とひよこが「今日は何の日」を解説しています。", "",
              f"出典：Wikipedia「{md}」 https://ja.wikipedia.org/wiki/{md}"]
    lines += [f"出典：Wikipedia「{x}」 https://ja.wikipedia.org/wiki/{x.replace(' ', '_')}" for x in src_titles]
    lines += ["（CC BY-SA 4.0 で提供されている文章をもとに作成しています）",
              "イラスト：Noto Emoji（Google / SIL Open Font License）", "", "#今日は何の日 #雑学 #歴史 #豆知識"]
    return VideoPlan(header="今日は何の日", subheader=md, scenes=scenes, title=title[:100],
                     description="\n".join(lines),
                     tags=["今日は何の日", md, "雑学", "歴史", "豆知識", head[:20]],
                     seed=date.toordinal(), emojis=list(dict.fromkeys([em_main] + [x.emoji for x in scenes if x.emoji])),
                     max_seconds=float(tc.get("story_max_seconds", 65)), layout="talk", cast=cast)


# ---------------------------------------------------------------- topics
def plan_topic(date: dt.date, cfg: dict, topics_path: Path, index: int | None = None, slot: int = 0) -> VideoPlan:
    """雑学ネタ帳から1本作る。1日に複数本出すときは slot（0,1,…）で別のネタになる。"""
    topics = yaml.safe_load(topics_path.read_text(encoding="utf-8")) or []
    # months: [12] のような季節ネタは、その月だけ使う
    if index is None:
        topics = [t for t in topics if not t.get("months") or date.month in t["months"]]
    if not topics:
        raise RuntimeError(f"{topics_path} にネタがありません")
    per_day = int(cfg.get("topics_per_day", 2))
    # dates: ["12-24"] のように日付を指定したネタは、その日に優先して使う（1本目のみ）
    md = f"{date.month:02d}-{date.day:02d}"
    pinned = [t for t in topics if md in [str(x) for x in t.get("dates", [])]] if index is None and slot == 0 else []
    if pinned:
        i, t = topics.index(pinned[0]), pinned[0]
    elif index is None and cfg.get("product_ratio") and any(x.get("products") for x in topics):
        # 商品紹介（products: のあるネタ）を product_ratio 日、雑学を 1 日の割合で出す
        ratio = int(cfg["product_ratio"])
        day = date.toordinal() * per_day + slot
        cyc, pos = divmod(day, ratio + 1)
        prods = [x for x in topics if x.get("products")]
        others = [x for x in topics if not x.get("products")] or prods
        t = prods[(cyc * ratio + pos) % len(prods)] if pos < ratio else others[cyc % len(others)]
        i = topics.index(t)
    else:
        i = index if index is not None else date.toordinal() * per_day + slot
        i %= len(topics)
        t = topics[i]

    title = t["title"]
    main_em = t.get("emoji") or illust.pick_one(title, fallback="💡")
    hook = t.get("hook", f"{title}、知ってた？")
    scenes = [Scene(kind="hook", label=t.get("label", "雑学"), text=t.get("hook_text", title), emoji=main_em,
                    narration=_sentence(hook))]
    point_ems = []
    for n, p in enumerate(t["points"], 1):
        if isinstance(p, dict):
            text, narr = p["text"], p.get("narration", p["text"])
            em = p.get("emoji") or illust.pick_one(text, fallback=main_em)
        else:
            text = narr = str(p)
            em = illust.pick_one(text, fallback=main_em)
        point_ems.append(em)
        scenes.append(Scene(kind="item", label=f"その{n}", text=text, emoji=em, narration=_sentence(narr)))
    # 商品紹介用：使ったあとの姿（benefit）と、こんな人におすすめ（for_whom）。尺調整で削られない
    for key, label, default_em in (("benefit", "あると…", "✨"), ("for_whom", "こんな人に", "🙋")):
        b = t.get(key)
        if b:
            scenes.append(Scene(kind="benefit", label=label, text=b["text"], emoji=b.get("emoji", default_em),
                                narration=_sentence(b.get("narration", b["text"]))))
    scenes.append(Scene(kind="outro", label="SEE YOU", text=t.get("outro_text", "チャンネル登録\nしてね！"),
                        emoji="🙌",
                        narration=t.get("outro", cfg.get("outro_narration", "明日もお楽しみに！チャンネル登録よろしくお願いします。"))))

    tv = bool(cfg.get("presenter") and t.get("products"))
    header = t.get("header", "知ってた？")
    base_scenes = list(scenes)  # 説明欄は、掛け合いに組み替える前の台本から作る
    if tv:
        scenes = _tv_style(scenes, t, date.toordinal() * per_day + slot)
        header = "【PR】お買いものチェック"

    tags = t.get("tags", ["雑学", "shorts"])
    desc = t.get("description") or "\n".join(
        [t["hook"] if t.get("benefit") and t.get("hook") else f"{title}を紹介します。", ""] + [f"■ {s.text}" for s in base_scenes if s.kind == "item"] +
        ([""] + [f"▼ {s.narration}" for s in base_scenes if s.kind == "benefit"] if t.get("benefit") else []) +
        ([f"⚠ 注意：{_sentence(t['caution'].get('narration', t['caution']['text']))}"] if t.get("caution") else []) +
        ["", "イラスト：Noto Emoji（Google / SIL Open Font License）"] +
        (["※登場人物は架空のキャラクターで、音声は合成音声です。"] if tv else []) +
        ["", " ".join("#" + x for x in tags)])
    return VideoPlan(header=header, subheader=title, scenes=scenes,
                     title=t.get("youtube_title", f"【雑学】{title} #shorts"),
                     description=desc, tags=tags, seed=date.toordinal() * per_day + slot,
                     emojis=list(dict.fromkeys([main_em] + point_ems)),
                     products=list(t.get("products") or []),
                     presenter=dict(cfg.get("presenter") or {}) if tv else {})


REACTIONS = ["なるほど〜！", "へぇ〜、知らなかったです！", "それは大事ですね！", "たしかに！", "それ、気になってました！"]


def _tv_style(scenes: list[Scene], t: dict, seed: int) -> list[Scene]:
    """商品紹介をテレビショッピング風の掛け合いにする。

    お悩み（ミナ）→ ジャジャーン！今日のテーマ（店長）→ POINT 1〜3（ミナの反応は2回）→
    ここに注意（正直な注意点）→ ビフォー・アフター → 「欲しい！」（目がハート）→
    コメントへの問いかけとプロフィールのリンクへ（「こんな人に」は説明欄だけ）。
    伸びている商品紹介ショートは短め（中央値44秒）なので、テンポよくまとめる。
    """
    rng = random.Random(seed)
    item = re.sub(r"の選び方$", "", t["title"])
    reacts = REACTIONS[:]
    rng.shuffle(reacts)
    hook = scenes[0]
    out = [Scene(kind="hook", label="お悩み", text=hook.text, subtext="買う前に知りたい3つのこと", emoji=hook.emoji,
                 speaker="guest", narration=_sentence(t.get("pain") or hook.narration)),
           Scene(kind="reveal", label="", text="今日のテーマはコレ！", subtext=item, emoji=hook.emoji,
                 speaker="host", narration=f"そんなお悩みに！今日は{item}の選び方！")]
    points = [s for s in scenes if s.kind == "item"]
    for n, s in enumerate(points, 1):
        s.speaker, s.group, s.label = "host", n, f"POINT {n}"
        out.append(s)
        if n in (1, len(points)):  # 反応は最初と最後のポイントだけ（テンポ重視）
            r = reacts[(n - 1) % len(reacts)]
            out.append(Scene(kind="item", group=n, label=f"POINT {n}", text=s.text, subtext=r, emoji=s.emoji,
                             speaker="guest", expr="surprised" if n == 1 else "happy", narration=r))
    if t.get("caution"):
        c = t["caution"]
        out.append(Scene(kind="caution", label="ここに注意", text=c["text"], emoji="⚠️", speaker="host",
                         narration=_sentence(c.get("narration", c["text"]))))
    before = hook.text  # 改行はそのまま（「朝、のどが／カラカラ…」）
    for s in scenes:
        if s.kind == "benefit" and s.label == "あると…":
            out.append(Scene(kind="beforeafter", label="", text=s.text, subtext=before, speaker="host",
                             narration=s.narration))
            out.append(Scene(kind="talk", label="", text=s.text, subtext="それ、欲しいです！", emoji="😍",
                             speaker="guest", expr="love", narration="それ、欲しいです！"))
        # 「こんな人に」（for_whom）は説明欄だけに入れて、動画はテンポよく
    out.append(Scene(kind="cta", label="", text="おすすめは\nプロフィールの\nリンクから！",
                     subtext="どのPOINTが大事？コメントしてね", emoji="👇", speaker="host",
                     narration="どのポイントが大事？コメントで教えてね！"))
    return out


def make_plan(source: str, date: dt.date, cfg: dict, root: Path, topic_index: int | None = None,
              slot: int = 0) -> VideoPlan:
    if source == "today":
        return plan_today(date, cfg)
    if source == "topics":
        return plan_topic(date, cfg, root / "topics.yaml", topic_index, slot)
    if source == "auto":
        try:
            return plan_today(date, cfg)
        except Exception as e:  # noqa: BLE001 - 失敗したら手持ちネタで代用
            print(f"[warn] today の作成に失敗したので topics を使います: {e}")
            return plan_topic(date, cfg, root / "topics.yaml", topic_index, slot)
    raise ValueError(f"unknown source: {source}")


def slug(plan: VideoPlan) -> str:
    return re.sub(r"[^\w\-]+", "_", plan.subheader)[:40]
