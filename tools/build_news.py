"""뉴스 페이지 만들기: news/data.json → news/index.html(목록) + news/<slug>/index.html(기사) + sitemap.xml.

사용법:  python tools/build_news.py
- 기사 추가 = news/data.json 맨 앞에 항목 하나 추가 → 이 스크립트 실행 → git 커밋·푸시 → Vercel이 자동 반영.
- 나중에 INNO&C GMP에서 대표 승인 → 같은 방식으로 자동 게시할 수 있게 만든 구조.
- 외부 언론 기사는 요약 + '원문 보기' 링크로만 싣는다(전문 옮겨 싣기 금지 — 신문사 게재 권리).
"""
from __future__ import annotations

import html
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://innonc.com"
NEWS = ROOT / "news"


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


HEAD_COMMON = """<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/img/icons/favicon-32.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<meta name="theme-color" content="#000000">
<meta property="og:site_name" content="INNO&amp;C"><meta property="og:locale" content="ko_KR">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@800;900&family=Noto+Sans+KR:wght@400;500;700;900&display=swap" rel="stylesheet">
<style>
:root{--ink:#111;--sub:#333;--mute:#767676;--line:#e3e3e3;--gray:#f2f3f5}
*{box-sizing:border-box}body{margin:0;background:#fff;color:var(--ink);font:16px/1.8 "Noto Sans KR",system-ui,sans-serif;word-break:keep-all;-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}
.wrap{max-width:1180px;margin:0 auto;padding:0 max(3vw,18px)}
.disp{font-family:"Inter Tight","Noto Sans KR",sans-serif;font-weight:900;letter-spacing:-.04em;line-height:.95;text-transform:uppercase;margin:0}
.eyebrow{font-size:13px;letter-spacing:.14em;text-transform:uppercase;font-weight:500;color:var(--mute);margin:0 0 14px}
.tag{display:inline-block;background:var(--ink);color:#fff;font-size:12px;letter-spacing:.12em;padding:3px 10px;font-weight:700}
.pill{display:inline-flex;align-items:center;gap:16px;border:1.5px solid var(--ink);border-radius:40px;padding:10px 24px;font-size:16px}
.pill:hover{background:var(--ink);color:#fff}
</style>"""

def build_header() -> str:
    """홈(index.html) 상단 메뉴를 그대로 가져와 뉴스 페이지에 쓴다."""
    src = (ROOT / "index.html").read_text(encoding="utf-8")
    m = re.search(r'(<style>(?:(?!</style>).)*?\.hdr\{.*?</style>)\s*(<header class="hdr">.*?</header>)', src, re.S)
    css, html_ = m.group(1), m.group(2)
    html_ = html_.replace('href="#home"', 'href="/"').replace('href="#', 'href="/#').replace('src="img/', 'src="/img/')
    html_ = html_.replace('<button class="cta" data-contact>', '<a class="cta" href="/#qa">').replace('<span class="circ">↗</span></button>', '<span class="circ">↗</span></a>')
    js = "<script>document.getElementById('burger').onclick=()=>document.getElementById('nav').classList.toggle('open')</script>"
    return f"{css}\n<style>.hdr .wrap{{max-width:1640px}}.nav a.cta{{color:inherit;font-size:16px;letter-spacing:.04em;padding:1px 6px}}.nav a.cta:hover{{text-decoration:none}}</style>\n{html_}\n{js}"


HEADER = build_header()

FOOTER_KEYS = (".ftr", ".info", ".fb")


def _css_blocks(css: str):
    """CSS를 최상위 규칙 단위로 나눈다. (선택자, 본문) 목록. @media는 본문에 안쪽 규칙 문자열."""
    out, i, n = [], 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            break
        sel = css[i:j].strip()
        depth, k = 1, j + 1
        while k < n and depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        out.append((sel, css[j + 1:k - 1]))
        i = k
    return out


def _footer_css(css: str) -> str:
    keep = []
    for sel, body in _css_blocks(css):
        sel = re.sub(r"/\*.*?\*/", "", sel, flags=re.S).strip()
        if sel.startswith("@media"):
            inner = [f"{s2}{{{b2}}}" for s2, b2 in _css_blocks(body)
                     if any(k in re.sub(r"/\*.*?\*/", "", s2, flags=re.S) for k in FOOTER_KEYS)]
            if inner:
                keep.append(f"{sel}{{{''.join(x.strip() for x in inner)}}}")
        elif any(k in sel for k in FOOTER_KEYS):
            keep.append(f"{sel}{{{body}}}")
    return "\n".join(keep)


def build_footer() -> str:
    """홈(index.html) 푸터를 그대로 가져와 뉴스 페이지에 쓴다. 홈 푸터를 고치면 이 스크립트만 다시 돌리면 같아진다."""
    src = (ROOT / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<footer class="ftr">.*?</footer>', src, re.S)
    html_ = m.group(0)
    css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", src, re.S))
    rules = _footer_css(css)
    html_ = re.sub(r"<style[^>]*>.*?</style>", "", html_, flags=re.S)
    html_ = html_.replace('href="#home"', 'href="/"').replace('href="#', 'href="/#').replace('src="img/', 'src="/img/')
    html_ = re.sub(r"\s*data-contact(=\"[^\"]*\")?", "", html_)
    extra = ".ftr{margin-top:80px;line-height:1.7}.ftr .wrap{max-width:1640px}"
    return f"<style>{rules}\n{extra}</style>\n{html_}"


FOOTER = build_footer()


def list_page(posts: list[dict]) -> str:
    items = []
    for p in posts:
        items.append(f"""<a class="it" href="/news/{esc(p['slug'])}/">
  <div class="meta"><span class="tag">{esc(p['category'])}</span><time datetime="{esc(p['date'])}">{esc(p['date'].replace('-', '.'))}</time>{(' · ' + esc(p['source'])) if p.get('source') else ''}</div>
  <h2>{esc(p['title'])}</h2><p>{esc(p['summary'])}</p><span class="more">자세히 보기 →</span></a>""")
    return f"""<!DOCTYPE html>
<html lang="ko"><head>
<title>NEWS — 이노앤씨 INNO&amp;C 소식</title>
<meta name="description" content="이노앤씨(INNO&amp;C)의 언론 보도·칼럼·브랜드 소식. 핀스앤에이스, 스윗롤즈, 피스카스 펫케어 국내 유통 이야기.">
<link rel="canonical" href="{SITE}/news/">
<meta property="og:type" content="website"><meta property="og:url" content="{SITE}/news/">
<meta property="og:title" content="NEWS — 이노앤씨 INNO&amp;C 소식"><meta property="og:image" content="{SITE}/img/og.jpg">
{HEAD_COMMON}
<style>
.top{{padding:80px 0 40px;border-bottom:1.5px solid var(--ink)}}.top h1{{font-size:clamp(64px,11vw,150px)}}
.top p{{margin:18px 0 0;color:var(--sub)}}
.it{{display:block;padding:36px 0;border-bottom:1px solid var(--line)}}.it:hover h2{{text-decoration:underline;text-underline-offset:6px}}
.meta{{display:flex;gap:12px;align-items:center;font-size:14px;color:var(--mute)}}
.it h2{{font-size:clamp(22px,2.6vw,30px);margin:14px 0 8px;line-height:1.4;font-weight:900;letter-spacing:-.02em}}
.it p{{margin:0;color:var(--sub);max-width:820px}}.more{{display:inline-block;margin-top:12px;font-size:14px;font-weight:700}}
</style></head><body>
{HEADER}
<main class="wrap">
<section class="top"><p class="eyebrow">INNO&amp;C Newsroom</p><h1 class="disp">News.</h1>
<p>언론 보도와 칼럼, 브랜드 소식을 전합니다.</p></section>
{''.join(items) or '<p style="padding:40px 0">곧 소식을 전해 드릴게요.</p>'}
</main>
{FOOTER}
</body></html>
"""


def article_page(p: dict, posts: list[dict]) -> str:
    url = f"{SITE}/news/{p['slug']}/"
    body = "".join(f"<p>{esc(x)}</p>" for x in p.get("body", []))
    src = ""
    if p.get("source_url"):
        src = (f"""<div class="src"><div><b>원문</b> {esc(p.get('source', ''))} · {esc(p['date'].replace('-', '.'))}<br>
<span>이 글은 원문 기사를 소개하는 요약입니다. 전문은 언론사 페이지에서 볼 수 있어요.</span></div>
<a class="pill" href="{esc(p['source_url'])}" target="_blank" rel="noopener">원문 보기 <span>↗</span></a></div>""")
    others = [o for o in posts if o["slug"] != p["slug"]][:3]
    more = "".join(f'<li><a href="/news/{esc(o["slug"])}/">{esc(o["title"])}</a> <time>{esc(o["date"])}</time></li>'
                   for o in others)
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": p["title"], "datePublished": p["date"],
          "description": p["summary"], "mainEntityOfPage": url, "inLanguage": "ko",
          "author": {"@type": "Person", "name": p.get("author", "").split("·")[0].strip() or "INNO&C"},
          "publisher": {"@type": "Organization", "name": "INNO&C Co., Ltd", "@id": f"{SITE}/#org",
                        "logo": {"@type": "ImageObject", "url": f"{SITE}/img/logo-primary-black.svg"}},
          "image": f"{SITE}/img/og.jpg"}
    if p.get("source_url"):
        ld["isBasedOn"] = p["source_url"]
    return f"""<!DOCTYPE html>
<html lang="ko"><head>
<title>{esc(p['title'])} — 이노앤씨 INNO&amp;C NEWS</title>
<meta name="description" content="{esc(p['summary'])}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="article"><meta property="og:url" content="{url}">
<meta property="og:title" content="{esc(p['title'])}"><meta property="og:description" content="{esc(p['summary'])}">
<meta property="og:image" content="{SITE}/img/og.jpg"><meta name="twitter:card" content="summary_large_image">
<meta property="article:published_time" content="{esc(p['date'])}">
{HEAD_COMMON}
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>
.art{{max-width:820px;margin:0 auto;padding:70px 0 0}}
.back{{font-size:14px;color:var(--mute)}}.back:hover{{color:var(--ink)}}
.meta{{display:flex;gap:12px;align-items:center;font-size:14px;color:var(--mute);margin:34px 0 18px}}
.art h1{{font-size:clamp(30px,4.4vw,52px);line-height:1.3;letter-spacing:-.03em;font-weight:900;margin:0}}
.by{{margin:22px 0 0;padding-bottom:30px;border-bottom:1.5px solid var(--ink);color:var(--sub);font-size:15px}}
.lead{{font-size:19px;font-weight:700;margin:36px 0 10px;line-height:1.8}}
.art p{{font-size:17px;color:var(--sub)}}
.src{{display:flex;justify-content:space-between;align-items:center;gap:20px;flex-wrap:wrap;background:var(--gray);padding:24px 28px;margin:44px 0}}
.src span{{font-size:13px;color:var(--mute)}}
.rel{{border-top:1px solid var(--line);padding-top:24px}}.rel ul{{padding:0;list-style:none;margin:10px 0 0}}.rel li{{padding:6px 0}}
.rel time{{color:var(--mute);font-size:13px;margin-left:8px}}
</style></head><body>
{HEADER}
<main class="wrap"><article class="art">
<a class="back" href="/news/">← NEWS 목록</a>
<div class="meta"><span class="tag">{esc(p['category'])}</span><time datetime="{esc(p['date'])}">{esc(p['date'].replace('-', '.'))}</time>{(' · ' + esc(p['source'])) if p.get('source') else ''}</div>
<h1>{esc(p['title'])}</h1>
<p class="by">{esc(p.get('author', ''))}</p>
<p class="lead">{esc(p['summary'])}</p>
{body}
{src}
{('<div class="rel"><p class="eyebrow">More News</p><ul>' + more + '</ul></div>') if more else ''}
</article></main>
{FOOTER}
</body></html>
"""


def sitemap(posts: list[dict]) -> str:
    today = date.today().isoformat()
    urls = [(f"{SITE}/", today, "weekly", "1.0"), (f"{SITE}/news/", posts[0]["date"] if posts else today, "weekly", "0.8")]
    urls += [(f"{SITE}/news/{p['slug']}/", p["date"], "monthly", "0.6") for p in posts]
    rows = "\n".join(f"  <url><loc>{u}</loc><lastmod>{d}</lastmod><changefreq>{c}</changefreq><priority>{pr}</priority></url>"
                     for u, d, c, pr in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}\n</urlset>\n'


def check(posts: list[dict]) -> None:
    seen = set()
    for p in posts:
        for k in ("slug", "date", "category", "title", "summary"):
            if not p.get(k):
                raise SystemExit(f"빠진 칸: {k} — {p.get('slug') or p.get('title')}")
        date.fromisoformat(p["date"])
        if p["slug"] in seen or "/" in p["slug"]:
            raise SystemExit(f"slug 중복·잘못됨: {p['slug']}")
        seen.add(p["slug"])


def main() -> None:
    posts = json.loads((NEWS / "data.json").read_text(encoding="utf-8"))
    check(posts)
    posts.sort(key=lambda p: p["date"], reverse=True)
    (NEWS / "index.html").write_text(list_page(posts), encoding="utf-8")
    for p in posts:
        d = NEWS / p["slug"]
        d.mkdir(exist_ok=True)
        (d / "index.html").write_text(article_page(p, posts), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(sitemap(posts), encoding="utf-8")
    print(f"뉴스 {len(posts)}건 페이지와 sitemap.xml 을 만들었어요.")


if __name__ == "__main__":
    main()
