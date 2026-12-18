#!/usr/bin/env python3
"""청운회 살림노트 — 정적 블로그 생성기

글 하나 = `_posts/` 안의 파일 하나. 이 스크립트를 실행하면
홈 목록·글 상세·태그별 목록·RSS 피드·sitemap·robots가 모두 다시 만들어진다.

    python3 build.py

입력
    _posts/<파일명>.html | .md   앞부분 YAML front matter + 본문
    _pages/<이름>.html | .md     소개·문의·개인정보처리방침 같은 고정 페이지
출력(저장소 루트)
    index.html, page/N/index.html, posts/<슬러그>/index.html,
    tags/index.html, tags/<태그>/index.html,
    about/ contact/ privacy/ (있는 _pages 만큼),
    feed.xml, sitemap.xml, robots.txt
"""
from __future__ import annotations

import html
import os
import re
import shutil
import sys
from datetime import date, datetime, timezone, timedelta
from urllib.parse import quote

import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
POSTS_DIR = os.path.join(ROOT, "_posts")
PAGES_DIR = os.path.join(ROOT, "_pages")

SITE = {
    "title": "청운회 살림노트",
    "short": "청운회 살림노트",
    "author": "청운(김성길)",
    "url": "https://sgkim8100.github.io",
    "lang": "ko",
    "description": (
        "강화도 밭에서 직접 사고 써 본 농자재와 도구, 계절마다 챙기는 일을 "
        "기록하는 살림노트입니다."
    ),
    "github": "https://github.com/sgkim8100/sgkim8100.github.io",
}
PER_PAGE = 10
KST = timezone(timedelta(hours=9))

# build.py가 만들지 않고 저장소에 직접 두는 독립 페이지 (sitemap에만 추가)
EXTRA_PAGES = [("yearend", "2026-12-18")]


# ---------------------------------------------------------------- utilities
def esc(t: str) -> str:
    return html.escape(t or "", quote=True)


FILE_RE = re.compile(r"\.[A-Za-z0-9]{2,5}$")


def _join(parts) -> tuple[str, bool]:
    segs = [p.strip("/") for p in parts if p]
    path = "/" + "/".join(segs)
    return path, (bool(FILE_RE.search(segs[-1])) if segs else False)


def url(*parts: str) -> str:
    """사이트 절대 URL. 한글 경로는 퍼센트 인코딩한다."""
    path, is_file = _join(parts)
    if path == "/":
        return SITE["url"] + "/"
    out = SITE["url"] + quote(path, safe="/")
    return out if is_file else out + "/"


def rel_url(*parts: str) -> str:
    path, is_file = _join(parts)
    if path == "/":
        return "/"
    out = quote(path, safe="/")
    return out if is_file else out + "/"


def dt_str(d: date) -> str:
    return f"{d.year}년 {d.month}월 {d.day}일"


def parse_date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return datetime.strptime(str(v).strip(), "%Y-%m-%d").date()


def strip_tags(s: str) -> str:
    s = re.sub(r"<br\s*/?>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(re.sub(r"\s+", " ", s)).strip()


def first_paragraph(body: str) -> str:
    for m in re.finditer(r"<p[^>]*>(.*?)</p>", body, re.S):
        text = strip_tags(m.group(1))
        if len(text) > 40:
            return text
    return strip_tags(body)


def excerpt(text: str, n: int = 130) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    cut = text[:n]
    for sep in ("다. ", "요. ", ". "):
        i = cut.rfind(sep)
        if i > n * 0.5:
            return cut[: i + len(sep)].strip()
    return cut.rstrip() + "…"


def reading_time(body: str) -> int:
    return max(1, round(len(strip_tags(body)) / 500))


def markdown_to_html(text: str) -> str:
    try:
        import markdown  # type: ignore

        return markdown.markdown(
            text, extensions=["extra", "sane_lists", "nl2br"], output_format="html5"
        )
    except Exception:  # 아주 단순한 대체 변환기
        out, buf, in_ul, in_ol = [], [], False, False

        def flush_para():
            if buf:
                out.append("<p>" + esc(" ".join(buf)) + "</p>")
                buf.clear()

        for line in text.splitlines():
            s = line.strip()
            if not s:
                flush_para()
                if in_ul:
                    out.append("</ul>")
                    in_ul = False
                if in_ol:
                    out.append("</ol>")
                    in_ol = False
                continue
            m = re.match(r"^(#{2,3})\s+(.*)$", s)
            if m:
                flush_para()
                lvl = len(m.group(1))
                out.append(f"<h{lvl}>{esc(m.group(2))}</h{lvl}>")
                continue
            if s.startswith(("- ", "* ")):
                flush_para()
                if not in_ul:
                    out.append("<ul>")
                    in_ul = True
                out.append(f"<li>{esc(s[2:])}</li>")
                continue
            m = re.match(r"^\d+\.\s+(.*)$", s)
            if m:
                flush_para()
                if not in_ol:
                    out.append("<ol>")
                    in_ol = True
                out.append(f"<li>{esc(m.group(1))}</li>")
                continue
            buf.append(s)
        flush_para()
        if in_ul:
            out.append("</ul>")
        if in_ol:
            out.append("</ol>")
        return "\n".join(out)


def enforce_sponsor_links(body: str) -> str:
    """제휴 링크는 항상 sponsored/nofollow/noopener 로 연다."""
    def fix(m: re.Match) -> str:
        tag = m.group(0)
        href_m = re.search(r'href="([^"]+)"', tag)
        if not href_m:
            return tag
        href = href_m.group(1)
        if not re.match(r"https?://(link\.coupang\.com|[\w.-]*coupang\.com)/", href):
            return tag
        tag = re.sub(r'\s(rel|target)="[^"]*"', "", tag)
        return re.sub(
            r"<a\b",
            '<a target="_blank" rel="sponsored nofollow noopener"',
            tag,
            count=1,
        )

    return re.sub(r"<a\b[^>]*>", fix, body)


# ------------------------------------------------------------------ loading
class Doc:
    def __init__(self, path: str):
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        meta, body = {}, raw
        m = re.match(r"^---\n(.*?)\n---\n?(.*)$", raw, re.S)
        if m:
            meta = yaml.safe_load(m.group(1)) or {}
            body = m.group(2)
        self.path = path
        self.meta = meta
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.kind = "md" if path.lower().endswith(".md") else "html"
        self.body_raw = body
        self.body = markdown_to_html(body) if self.kind == "md" else body.strip()
        self.body = enforce_sponsor_links(self.body)
        self.title = str(meta.get("title") or self.name).strip()
        self.description = str(meta.get("description") or "").strip()
        self.tags = [str(t).strip() for t in (meta.get("tags") or []) if str(t).strip()]
        self.thumbnail = str(meta.get("thumbnail") or "").strip()
        self.slug = str(meta.get("slug") or "").strip()
        self.date = parse_date(meta["date"]) if meta.get("date") else None
        self.order = int(meta.get("order") or 0)
        self.disclosure = str(meta.get("disclosure") or "").strip()

    @property
    def html_path(self) -> str:
        if not self.slug:
            self.slug = self.name
        return "posts/" + self.slug

    @property
    def summary(self) -> str:
        return self.description or excerpt(first_paragraph(self.body))


def load_posts() -> list[Doc]:
    posts = []
    for f in sorted(os.listdir(POSTS_DIR)):
        if f.startswith(".") or not f.lower().endswith((".html", ".md")):
            continue
        d = Doc(os.path.join(POSTS_DIR, f))
        if not d.date:
            m = re.match(r"^(\d{4}-\d{2}-\d{2})", d.name)
            if not m:
                print(f"건너뜀(날짜 없음): {f}", file=sys.stderr)
                continue
            d.date = parse_date(m.group(1))
        posts.append(d)
    posts.sort(key=lambda p: (p.date, p.name), reverse=True)
    return posts


def load_pages() -> list[Doc]:
    pages = []
    if not os.path.isdir(PAGES_DIR):
        return pages
    for f in sorted(os.listdir(PAGES_DIR)):
        if f.startswith(".") or not f.lower().endswith((".html", ".md")):
            continue
        d = Doc(os.path.join(PAGES_DIR, f))
        if not d.slug:
            d.slug = re.sub(r"^\d+-", "", d.name)
        if not d.description:
            d.description = excerpt(first_paragraph(d.body), 150)
        pages.append(d)
    pages.sort(key=lambda p: (p.order, p.slug))
    return pages


# ----------------------------------------------------------------- templates
def head(title: str, description: str, canonical: str, og_image: str = "",
         og_type: str = "website", extra: str = "") -> str:
    img = og_image or url("assets/images/og-default.jpg")
    return f"""<!doctype html>
<html lang="{SITE['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta name="author" content="{esc(SITE['author'])}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:site_name" content="{esc(SITE['title'])}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(img)}">
<meta property="og:locale" content="ko_KR">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(img)}">
<meta name="robots" content="index,follow">
<link rel="alternate" type="application/rss+xml" title="{esc(SITE['title'])}" href="/feed.xml">
<link rel="stylesheet" href="/assets/style.css">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
{extra}
</head>
<body>"""


def header_html(current: str = "") -> str:
    nav = [("홈", "/", "home"), ("태그", "/tags/", "tags"), ("소개", "/about/", "about"),
           ("문의", "/contact/", "contact")]
    bits = []
    for label, href, key in nav:
        mark = ' aria-current="page"' if key == current else ""
        bits.append(f'<a href="{href}"{mark}>{esc(label)}</a>')
    items = "".join(bits)
    return f"""<a class="skip" href="#main">본문으로 바로 가기</a>
<header class="site-head">
  <div class="wrap head-inner">
    <a class="brand" href="/">
      <span class="brand-mark" aria-hidden="true">靑</span>
      <span class="brand-text">
        <strong>{esc(SITE['title'])}</strong>
        <small>강화도 밭에서 쓰는 살림 기록</small>
      </span>
    </a>
    <nav class="site-nav" aria-label="주요 메뉴">{items}</nav>
  </div>
</header>"""


def footer_html() -> str:
    y = datetime.now(KST).year
    return f"""<footer class="site-foot">
  <div class="wrap">
    <p class="foot-links">
      <a href="/about/">소개</a>
      <a href="/contact/">문의</a>
      <a href="/privacy/">개인정보처리방침</a>
      <a href="/feed.xml">RSS</a>
    </p>
    <p class="foot-note">© {y} {esc(SITE['author'])} · {esc(SITE['title'])}</p>
    <p class="foot-note small">
      이 사이트의 글에는 쿠팡 파트너스 등 제휴 링크가 포함될 수 있으며,
      링크를 통한 구매 시 일정액의 수수료를 받을 수 있습니다. 가격과 정보는 작성 시점 기준입니다.
    </p>
  </div>
</footer>
</body>
</html>"""


def tag_list_html(tags: list[str]) -> str:
    if not tags:
        return ""
    chips = "".join(
        f'<a class="chip" href="{rel_url("tags", t)}" rel="tag">#{esc(t)}</a>' for t in tags
    )
    return f'<div class="chips">{chips}</div>'


def post_card(p: Doc) -> str:
    thumb = (
        f'<a class="card-thumb" href="{rel_url(p.html_path)}" tabindex="-1" aria-hidden="true">'
        f'<img src="{rel_url(p.thumbnail)}" alt="" width="320" height="213" loading="lazy"></a>'
        if p.thumbnail
        else ""
    )
    tags = "".join(f'<span class="mini-tag">#{esc(t)}</span>' for t in p.tags[:3])
    return f"""  <article class="card">
    {thumb}
    <div class="card-body">
      <p class="card-meta"><time datetime="{p.date.isoformat()}">{dt_str(p.date)}</time><span class="dot">·</span>읽는 데 {reading_time(p.body)}분</p>
      <h2 class="card-title"><a href="{rel_url(p.html_path)}">{esc(p.title)}</a></h2>
      <p class="card-summary">{esc(excerpt(p.summary, 120))}</p>
      <p class="card-tags">{tags}</p>
    </div>
  </article>"""


def page_wrap(title: str, description: str, canonical: str, body: str,
              current: str = "", og_image: str = "", og_type: str = "website",
              extra_head: str = "") -> str:
    return (
        head(title, description, canonical, og_image, og_type, extra_head)
        + header_html(current)
        + f'<main id="main" class="wrap">\n{body}\n</main>\n'
        + footer_html()
    )


# -------------------------------------------------------------------- pages
def build_index(posts: list[Doc], pg: int) -> str:
    total_pages = max(1, -(-len(posts) // PER_PAGE))
    chunk = posts[(pg - 1) * PER_PAGE: pg * PER_PAGE]
    if pg == 1:
        title = f"{SITE['title']} — 강화도 밭에서 쓰는 농자재·살림 기록"
        canonical = url()
        lead = f"""<section class="hero">
    <h1>청운회 살림노트</h1>
    <p>강화도 밭에서 직접 사고 써 본 농자재와 도구, 계절마다 챙기는 일을 하나씩 정리합니다.
    사과·배·복숭아 같은 과수와 고추·토마토·수박을 함께 키우며 확인한 것들입니다.</p>
  </section>"""
    else:
        title = f"{SITE['title']} — 글 목록 {pg}쪽"
        canonical = url("page", str(pg))
        lead = f'<h1 class="page-title">{pg}쪽</h1>'
    cards = "\n".join(post_card(p) for p in chunk)
    pager = ""
    if total_pages > 1:
        bits = []
        if pg > 1:
            bits.append(f'<a class="pg" href="{rel_url("page", str(pg - 1)) if pg > 2 else "/"}">← 이전 글</a>')
        bits.append(f'<span class="pg-info">{pg} / {total_pages}</span>')
        if pg < total_pages:
            bits.append(f'<a class="pg" href="{rel_url("page", str(pg + 1))}">다음 글 →</a>')
        pager = f'<nav class="pager" aria-label="글 목록 쪽 넘기기">{"".join(bits)}</nav>'
    promo = ""
    if pg == 1:
        promo = """  <aside class="promo" aria-label="공유용 모음 페이지">
    <p class="promo-kicker">공유용 모음 페이지</p>
    <a href="/yearend/">
      <strong>연말 홈데코 5종 모음 — 크리스마스 트리·무드등·줄조명</strong>
      <span>가격과 쿠팡 링크를 한 페이지에 모았습니다. 밴드·카카오스토리·문자에 붙여 넣어 공유하기 좋은 페이지 →</span>
    </a>
  </aside>"""
    body = f"{lead}\n{promo}\n  <div class=\"cards\">\n{cards}\n  </div>\n  {pager}"
    extra = ""
    if pg == 1:
        ld = {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": SITE["title"],
            "url": SITE["url"] + "/",
            "inLanguage": "ko-KR",
            "author": {"@type": "Person", "name": SITE["author"]},
        }
        extra = '<script type="application/ld+json">' + json_dumps(ld) + "</script>"
    return page_wrap(title, SITE["description"], canonical, body, "home", extra_head=extra)


def build_post(p: Doc, posts: list[Doc]) -> str:
    idx = posts.index(p)
    newer = posts[idx - 1] if idx > 0 else None
    older = posts[idx + 1] if idx + 1 < len(posts) else None
    description = excerpt(p.summary, 155)
    canon = url(p.html_path)
    og = url(p.thumbnail) if p.thumbnail else ""
    disclosure = (
        f'<p class="disclosure"><strong>알림</strong> {esc(p.disclosure)}</p>'
        if p.disclosure
        else ""
    )
    thumb = (
        f'<figure class="post-hero"><img src="{rel_url(p.thumbnail)}" alt="{esc(p.title)}" '
        f'width="1400" height="933"></figure>'
        if p.thumbnail
        else ""
    )
    nav = []
    if newer:
        nav.append(
            f'<a class="pn prev" href="{rel_url(newer.html_path)}"><span>최신 글</span>'
            f"<strong>{esc(newer.title)}</strong></a>"
        )
    if older:
        nav.append(
            f'<a class="pn next" href="{rel_url(older.html_path)}"><span>이전 글</span>'
            f"<strong>{esc(older.title)}</strong></a>"
        )
    ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": p.title,
        "description": description,
        "datePublished": p.date.isoformat(),
        "dateModified": str(p.meta.get("updated") or p.date.isoformat()),
        "inLanguage": "ko-KR",
        "mainEntityOfPage": canon,
        "author": {"@type": "Person", "name": SITE["author"]},
        "publisher": {"@type": "Organization", "name": SITE["title"]},
        "keywords": ", ".join(p.tags),
    }
    if og:
        ld["image"] = og
    extra = '<script type="application/ld+json">' + json_dumps(ld) + "</script>"
    body = f"""<article class="post">
    <header class="post-head">
      <p class="post-meta"><time datetime="{p.date.isoformat()}">{dt_str(p.date)}</time><span class="dot">·</span>{esc(SITE['author'])}<span class="dot">·</span>읽는 데 {reading_time(p.body)}분</p>
      <h1>{esc(p.title)}</h1>
      {disclosure}
    </header>
    {thumb}
    <div class="post-body">
{p.body}
    </div>
    {tag_list_html(p.tags)}
    <nav class="post-nav" aria-label="다른 글">{"".join(nav)}</nav>
  </article>"""
    return page_wrap(
        f"{p.title} — {SITE['title']}", description, canon, body, "", og, "article", extra
    )


def build_tags_index(posts: list[Doc]) -> str:
    counts: dict[str, int] = {}
    for p in posts:
        for t in p.tags:
            counts[t] = counts.get(t, 0) + 1
    items = "\n".join(
        f'      <li><a href="{rel_url("tags", t)}">#{esc(t)}</a><span class="count">{n}</span></li>'
        for t, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    )
    body = f"""<h1 class="page-title">태그</h1>
    <p class="page-lead">궁금한 주제를 눌러 관련 글을 모아 보세요. 모두 {len(counts)}개 태그, {len(posts)}편의 글입니다.</p>
    <ul class="tag-cloud">
{items}
    </ul>"""
    return page_wrap(
        f"태그 — {SITE['title']}",
        f"{SITE['title']}의 태그별 글 목록입니다.",
        url("tags"),
        body,
        "tags",
    )


def build_tag(tag: str, tagged: list[Doc]) -> str:
    cards = "\n".join(post_card(p) for p in tagged)
    body = f"""<h1 class="page-title">#{esc(tag)}</h1>
    <p class="page-lead">이 태그가 붙은 글 {len(tagged)}편입니다.</p>
    <div class="cards">
{cards}
    </div>
    <p class="back"><a href="/tags/">← 전체 태그 보기</a></p>"""
    return page_wrap(
        f"#{tag} — {SITE['title']}",
        f"{tag} 태그가 붙은 글 목록입니다.",
        url("tags", tag),
        body,
        "tags",
    )


def build_static_page(d: Doc) -> str:
    body = f"""<article class="page">
    <h1 class="page-title">{esc(d.title)}</h1>
    <div class="post-body">
{d.body}
    </div>
  </article>"""
    return page_wrap(
        f"{d.title} — {SITE['title']}",
        d.description,
        url(d.slug),
        body,
        d.slug,
    )


def build_404() -> str:
    body = """<article class="page">
    <h1 class="page-title">페이지를 찾을 수 없습니다</h1>
    <p class="page-lead">주소가 바뀌었거나 글을 내렸을 수 있습니다. 아래에서 다시 찾아보세요.</p>
    <p><a href="/">홈으로 가기</a> · <a href="/tags/">태그로 찾기</a> · <a href="/about/">소개</a> · <a href="/contact/">문의</a></p>
  </article>"""
    return page_wrap("페이지를 찾을 수 없습니다 — " + SITE["title"], "요청하신 페이지를 찾을 수 없습니다.", url("404.html"), body, "")


def build_feed(posts: list[Doc]) -> str:
    now = datetime.now(KST).strftime("%a, %d %b %Y %H:%M:%S +0900")
    items = []
    for p in posts[:20]:
        link = url(p.html_path)
        desc = excerpt(p.summary, 400)
        items.append(
            f"""    <item>
      <title>{esc(p.title)}</title>
      <link>{esc(link)}</link>
      <guid isPermaLink="true">{esc(link)}</guid>
      <pubDate>{p.date.strftime("%a, %d %b %Y")} 09:00:00 +0900</pubDate>
      <description>{esc(desc)}</description>
      <content:encoded><![CDATA[{p.body}]]></content:encoded>
{''.join(f"      <category>{esc(t)}</category>{chr(10)}" for t in p.tags)}    </item>"""
        )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{esc(SITE['title'])}</title>
    <link>{SITE['url']}/</link>
    <atom:link href="{SITE['url']}/feed.xml" rel="self" type="application/rss+xml"/>
    <description>{esc(SITE['description'])}</description>
    <language>ko</language>
    <lastBuildDate>{now}</lastBuildDate>
{chr(10).join(items)}
  </channel>
</rss>
"""


def build_sitemap(posts: list[Doc], pages: list[Doc], tags: list[str]) -> str:
    entries = [(url(), max([p.date for p in posts], default=date.today()))]
    entries += [(url(p.html_path), p.date) for p in posts]
    entries += [(url("tags"), date.today())]
    entries += [(url("tags", t), max([p.date for p in posts if t in p.tags], default=date.today())) for t in tags]
    entries += [(url(d.slug), date.today()) for d in pages]
    entries += [(url(path), parse_date(d)) for path, d in EXTRA_PAGES]
    total = max(1, -(-len(posts) // PER_PAGE))
    entries += [(url("page", str(n)), date.today()) for n in range(2, total + 1)]
    urls = "\n".join(
        f"  <url><loc>{esc(u)}</loc><lastmod>{d.isoformat()}</lastmod></url>" for u, d in entries
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{urls}
</urlset>
"""


def json_dumps(obj) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


# --------------------------------------------------------------------- main
def write(rel: str, text: str) -> None:
    path = os.path.join(ROOT, rel, "index.html")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_raw(rel: str, text: str) -> None:
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path) or ROOT, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def clean_outputs(posts: list[Doc], pages: list[Doc], tags: list[str], total_pages: int) -> None:
    """이전 빌드에서 남은 글·태그·쪽 디렉터리를 지운다(원본은 _posts/_pages 에 있음)."""
    keep = {
        "posts": {p.slug for p in posts},
        "tags": set(tags),
        "page": {str(n) for n in range(2, total_pages + 1)},
    }
    for name, kept in keep.items():
        base = os.path.join(ROOT, name)
        if not os.path.isdir(base):
            continue
        for entry in os.listdir(base):
            full = os.path.join(base, entry)
            if os.path.isdir(full) and entry not in kept:
                shutil.rmtree(full)


def main() -> int:
    os.makedirs(POSTS_DIR, exist_ok=True)
    os.makedirs(PAGES_DIR, exist_ok=True)
    posts = load_posts()
    pages = load_pages()
    tags = sorted({t for p in posts for t in p.tags})
    total_pages = max(1, -(-len(posts) // PER_PAGE))
    clean_outputs(posts, pages, tags, total_pages)

    # 홈 / 쪽 나눔
    write_raw("index.html", build_index(posts, 1))
    for n in range(2, total_pages + 1):
        write_raw(f"page/{n}/index.html", build_index(posts, n))

    for p in posts:
        write(p.html_path, build_post(p, posts))
    for d in pages:
        write(d.slug, build_static_page(d))
    write("tags", build_tags_index(posts))
    for t in tags:
        write(f"tags/{t}", build_tag(t, [p for p in posts if t in p.tags]))

    write_raw("feed.xml", build_feed(posts))
    write_raw("404.html", build_404())
    write_raw("sitemap.xml", build_sitemap(posts, pages, tags))
    write_raw(
        "robots.txt",
        "User-agent: *\nAllow: /\n\nSitemap: "
        + SITE["url"]
        + "/sitemap.xml\n",
    )
    write_raw(".nojekyll", "")
    print(
        f"빌드 완료: 글 {len(posts)}편, 태그 {len(tags)}개, 고정 페이지 {len(pages)}개, 쪽 {total_pages}개"
    )
    for p in posts:
        print(f"  {rel_url(p.html_path)}  {p.title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
