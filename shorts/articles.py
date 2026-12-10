"""ネタ帳（topics.yaml）から、Google 検索で読まれる記事ページを作る。

動画の台本（hook / points / benefit / for_whom）をそのまま文章にして、
最後に合う商品リンク（楽天・Amazon）を付けます。YouTube のショートだけだと
「プロフィールのリンク」からしか人が来ないので、検索からの入口を増やすための仕組みです。

  site/articles/<id>.html   … 1ネタ1記事
  site/sitemap.xml          … Google に記事の場所を知らせる
  site/robots.txt
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import date
from pathlib import Path

from . import affiliate

_ARTICLE_CSS = """
article h1{font-size:1.45rem;line-height:1.4}
article h2{font-size:1.15rem;margin:28px 0 8px;padding-left:10px;border-left:4px solid var(--accent)}
article p{margin:8px 0}.lead{font-size:1.02rem}
.crumb{font-size:.8rem;color:var(--muted)}.crumb a{color:var(--muted)}
.box{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:16px 0}
.toc ol{margin:4px 0;padding-left:1.4em}
.related a{display:block;padding:6px 0;color:var(--text)}
"""


def slug(topic: dict) -> str:
    """記事のファイル名。商品紹介ネタは動画の説明欄・まとめページのテーマIDと同じにする。"""
    if topic.get("products"):
        return affiliate.topic_theme(str(topic.get("title", "")), topic["products"])["id"]
    return "t-" + hashlib.md5(str(topic.get("title", "")).encode("utf-8")).hexdigest()[:8]


def headline(topic: dict) -> str:
    """検索結果に出るタイトル。"""
    title = str(topic.get("title", ""))
    if topic.get("article_title"):
        return str(topic["article_title"])
    if topic.get("products"):
        n = len(topic.get("points") or [])
        return f"{title}｜失敗しないポイント{n}つとおすすめ【{date.today().year}年】"
    return f"{title}{len(topic.get('points') or [])}選｜人に話したくなる豆知識"


def _text(s: str) -> str:
    return re.sub(r"\s*\n\s*", "", str(s or ""))


def _theme_for(topic: dict, cfg: dict) -> dict | None:
    """記事の下に載せる商品。商品紹介ネタはその商品、雑学ネタは合うテーマを選ぶ。"""
    if topic.get("products"):
        return affiliate.topic_theme(str(topic.get("title", "")), topic["products"])
    from .models import Scene, VideoPlan
    plan = VideoPlan(header="", subheader=str(topic.get("title", "")), title=str(topic.get("title", "")),
                     description="", tags=[str(x) for x in topic.get("tags", [])],
                     scenes=[Scene(text=_text(p.get("text")), narration=str(p.get("narration", "")))
                             for p in topic.get("points") or []])
    return affiliate.choose_theme(plan, cfg)


def article_url(cfg: dict, topic: dict) -> str:
    base = affiliate.site_url(cfg)
    return f"{base}articles/{slug(topic)}.html" if base else ""


def _products_html(theme: dict, cfg: dict) -> str:
    e = html.escape
    rows = []
    for it in theme.get("items") or []:
        links = affiliate.item_links(it, cfg)
        if not links:
            continue
        btns = "".join(f'<a href="{e(l.url)}" target="_blank" rel="sponsored noopener">{e(l.shop)}で見る</a>'
                       for l in links)
        rows.append(f'<div class="item"><div class="name">{e(it["name"])}</div>'
                    f'<div class="comment">{e(it.get("comment", ""))}</div><div class="btns">{btns}</div></div>')
    return "".join(rows)


def _page(topic: dict, cfg: dict, theme: dict | None, related: list[dict]) -> str:
    e = html.escape
    title = str(topic.get("title", ""))
    h1 = headline(topic)
    points = topic.get("points") or []
    is_product = bool(topic.get("products"))
    lead = str(topic.get("hook") or f"{title}を紹介します。")
    desc = (lead + " " + "、".join(_text(p.get("text")) for p in points))[:120]
    url = article_url(cfg, topic)

    body = [f'<p class="lead">{e(lead)}</p>']
    if is_product:
        body.append(f"<p>この記事では、{e(title.replace('の選び方', ''))}を買う前にチェックしたいポイントを"
                    f"{len(points)}つにしぼって紹介します。最後におすすめの商品もまとめています。</p>")
    toc = "".join(f"<li>{e(_text(p.get('text')))}</li>" for p in points)
    body.append(f'<div class="box toc"><strong>この記事でわかること</strong><ol>{toc}</ol></div>')
    for i, p in enumerate(points, 1):
        label = f"ポイント{i}" if is_product else f"その{i}"
        body.append(f"<h2>{label}：{e(_text(p.get('text')))}</h2><p>{e(p.get('narration', ''))}</p>")
    for key, head in (("benefit", "使うとどう変わる？"), ("for_whom", "こんな人におすすめ")):
        b = topic.get(key)
        if b:
            body.append(f"<h2>{head}</h2><p>{e(b.get('narration') or _text(b.get('text')))}</p>")

    prod = _products_html(affiliate.enrich_theme(theme, cfg), cfg) if theme else ""
    if prod:
        body.append(f'<h2 id="items">{e(theme["name"])}</h2>'
                    f'<p class="pr">【PR】以下のリンクはアフィリエイト広告です。購入されると運営者に紹介料が入ることがあります。</p>'
                    f'<section>{prod}</section>')
    if related:
        links = "".join(f'<a href="{e(slug(t))}.html">{e(headline(t))}</a>' for t in related)
        body.append(f'<div class="box related"><strong>あわせて読みたい</strong>{links}</div>')

    ld = {"@context": "https://schema.org", "@type": "Article", "headline": h1, "description": desc,
          "inLanguage": "ja", "dateModified": date.today().isoformat()}
    if url:
        ld["mainEntityOfPage"] = url
    notice = f"<p>{e(affiliate.AMAZON_NOTICE)}</p>" if cfg.get("amazon_tag") else ""
    canonical = f'<link rel="canonical" href="{e(url)}">' if url else ""
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(h1)}</title><meta name="description" content="{e(desc)}">{canonical}
<meta property="og:type" content="article"><meta property="og:title" content="{e(h1)}">
<meta property="og:description" content="{e(desc)}">{f'<meta property="og:url" content="{e(url)}">' if url else ''}
<meta name="twitter:card" content="summary">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>{affiliate._CSS}{_ARTICLE_CSS}</style></head>
<body><main><p class="crumb"><a href="../">{e(cfg.get('site_title', 'トップ'))}</a> ＞ {e(title)}</p>
<p class="pr">【PR】この記事にはアフィリエイト広告が含まれます。</p>
<article><h1>{e(h1)}</h1>{"".join(body)}</article>
<footer>{notice}<p>価格・在庫は各ショップでご確認ください。内容は一般的な情報で、効果を保証するものではありません。</p>
<p><a href="../">← 記事一覧に戻る</a>　<a href="../privacy.html">プライバシーポリシー</a></p></footer></main></body></html>
"""


def build(cfg: dict, out_dir: Path, topics: list[dict]) -> list[tuple[dict, str]]:
    """記事ページを作り、(ネタ, 相対パス) の一覧を返す。"""
    usable = [t for t in topics if t.get("title") and t.get("points")]
    adir = out_dir / "articles"
    adir.mkdir(parents=True, exist_ok=True)
    made = []
    for t in usable:
        # 同じ種類（商品紹介／雑学）の次の3本を「あわせて読みたい」に
        same = [x for x in usable if bool(x.get("products")) == bool(t.get("products"))]
        k = same.index(t)
        related = (same[k + 1:] + same[:k])[:3]
        theme = _theme_for(t, cfg)
        (adir / f"{slug(t)}.html").write_text(_page(t, cfg, theme, related), encoding="utf-8")
        made.append((t, f"articles/{slug(t)}.html"))
    _sitemap(cfg, out_dir, [p for _, p in made])
    return made


def _sitemap(cfg: dict, out_dir: Path, paths: list[str]) -> None:
    base = affiliate.site_url(cfg)
    today = date.today().isoformat()
    if base:
        urls = "".join(f"<url><loc>{html.escape(base + p)}</loc><lastmod>{today}</lastmod></url>"
                       for p in [""] + paths)
        (out_dir / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', encoding="utf-8")
    robots = "User-agent: *\nAllow: /\n" + (f"Sitemap: {base}sitemap.xml\n" if base else "")
    (out_dir / "robots.txt").write_text(robots, encoding="utf-8")
