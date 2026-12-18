#!/usr/bin/env python3
"""
생활머니노트(life-money-note) 정적 사이트 생성기
================================================

- content/posts/*.md   : 글 1편 = 파일 1개 (맨 위에 --- 로 감싼 머리말)
- content/pages/*.md   : 소개/문의/개인정보처리방침/이용약관 같은 고정 페이지
- config.json          : 사이트 이름, 주소, 애드센스 ID, 카테고리
- assets/              : style.css 등 그대로 복사되는 파일
- 실행: python3 build.py  →  dist/ 에 완성된 사이트가 만들어집니다.

글을 추가할 때는 content/posts/ 에 .md 파일을 하나 더 쓰고 build.py 를 다시 돌린 뒤
dist/ 를 함께 커밋하면 됩니다. (목록·카테고리·태그·사이트맵·RSS·OG 이미지가 자동 갱신)
"""

import html
import json
import re
import shutil
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
POSTS = CONTENT / "posts"
PAGES = CONTENT / "pages"
ASSETS = ROOT / "assets"
TEMPLATES = ROOT / "templates"
DIST = ROOT / "dist"

# --------------------------------------------------------------------------
# 유틸
# --------------------------------------------------------------------------


def load_config():
    with open(ROOT / "config.json", encoding="utf-8") as f:
        return json.load(f)


def read_template(name):
    return (TEMPLATES / name).read_text(encoding="utf-8")


def render(tpl, **ctx):
    """{{KEY}} 형태의 자리표시자만 치환합니다. CSS의 중괄호와 충돌하지 않습니다."""
    out = tpl
    for key, value in ctx.items():
        out = out.replace("{{" + key + "}}", "" if value is None else str(value))
    # 남은 자리표시자는 빈 문자열로 정리
    return re.sub(r"\{\{[A-Z0-9_]+\}\}", "", out)


def esc(text):
    return html.escape(str(text), quote=True)


def slugify(text):
    text = unicodedata.normalize("NFKC", str(text)).strip().lower()
    text = re.sub(r"[^0-9a-z가-힣\- ]", "", text)
    text = re.sub(r"[\s]+", "-", text)
    return text.strip("-") or "item"


def parse_date(value):
    value = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M", "%Y.%m.%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"날짜 형식을 알 수 없습니다: {value}")


def kr_date(d):
    return f"{d.year}년 {d.month}월 {d.day}일"


def iso_date(d):
    return d.isoformat()


# --------------------------------------------------------------------------
# 아주 작은 마크다운 변환기 (이 사이트에 필요한 문법만 지원)
# --------------------------------------------------------------------------

INLINE_CODE = re.compile(r"`([^`]+)`")


def inline(text):
    """인라인 마크다운 → HTML (HTML 이스케이프 포함)."""
    placeholders = {}

    def stash(m):
        key = f"\x00{len(placeholders)}\x00"
        placeholders[key] = f"<code>{esc(m.group(1))}</code>"
        return key

    text = INLINE_CODE.sub(stash, text)
    text = esc(text)

    # 이미지 → 링크 순서로 처리
    text = re.sub(
        r"!\[([^\]]*)\]\(([^)\s]+)\)",
        lambda m: f'<img src="{m.group(2)}" alt="{m.group(1)}" loading="lazy">',
        text,
    )

    def link(m):
        label, url = m.group(1), m.group(2)
        external = url.startswith("http")
        extra = ' target="_blank" rel="noopener noreferrer"' if external else ""
        return f'<a href="{url}"{extra}>{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r"~~([^~]+)~~", r"<del>\1</del>", text)

    for key, value in placeholders.items():
        text = text.replace(key, value)
    return text


def md_to_html(text, start_index=1):
    """블록 단위 마크다운 → (html, toc)."""
    lines = text.replace("\r\n", "\n").split("\n")
    out = []
    toc = []
    i = 0
    sec = start_index
    para = []

    def flush_para():
        if para:
            joined = " ".join(x.strip() for x in para).strip()
            if joined:
                out.append(f"<p>{inline(joined)}</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # 코드 블록
        if stripped.startswith("```"):
            flush_para()
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            out.append(
                "<pre><code>" + esc("\n".join(code)) + "</code></pre>"
            )
            continue

        # 빈 줄
        if not stripped:
            flush_para()
            i += 1
            continue

        # 구분선
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            flush_para()
            out.append("<hr>")
            i += 1
            continue

        # 제목
        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            flush_para()
            level = len(m.group(1))
            title = m.group(2).strip()
            if level == 1:  # 본문에서는 h2로 낮춰 사용
                level = 2
            if level in (2, 3):
                sec_id = f"sec-{sec}"
                sec += 1
                toc.append((level, sec_id, title))
                out.append(
                    f'<h{level} id="{sec_id}">{inline(title)}'
                    f'<a class="anchor" href="#{sec_id}" aria-hidden="true">#</a></h{level}>'
                )
            else:
                out.append(f"<h{level}>{inline(title)}</h{level}>")
            i += 1
            continue

        # 표
        if "|" in stripped and i + 1 < len(lines) and re.match(
            r"^\s*\|?[\s:\-|]+\|?\s*$", lines[i + 1]
        ):
            flush_para()
            header = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            thead = "".join(f"<th>{inline(c)}</th>" for c in header)
            tbody = "".join(
                "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>"
                for row in rows
            )
            out.append(
                '<div class="table-wrap"><table><thead><tr>'
                + thead
                + "</tr></thead><tbody>"
                + tbody
                + "</tbody></table></div>"
            )
            continue

        # 인용
        if stripped.startswith(">"):
            flush_para()
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            body = " ".join(x for x in buf if x)
            out.append(f'<blockquote><p>{inline(body)}</p></blockquote>')
            continue

        # 목록 (중첩 1단계까지)
        if re.match(r"^([-*+]|\d+\.)\s+", stripped):
            flush_para()
            ordered = bool(re.match(r"^\d+\.", stripped))
            items = []  # (depth, kind, text)
            while i < len(lines):
                raw = lines[i]
                s = raw.strip()
                if not s:
                    # 목록 안쪽 빈 줄은 다음 줄이 목록이면 무시
                    nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
                    if re.match(r"^([-*+]|\d+\.)\s+", nxt):
                        i += 1
                        continue
                    break
                m_item = re.match(r"^([-*+]|\d+\.)\s+(.*)$", s)
                if not m_item:
                    break
                depth = 1 if raw.startswith("  ") or raw.startswith("\t") else 0
                items.append((depth, m_item.group(2)))
                i += 1
            tag = "ol" if ordered else "ul"
            parts = []
            depth0_open = False
            nested_open = False
            for depth, txt in items:
                checkbox = re.match(r"^\[( |x|X)\]\s*(.*)$", txt)
                if checkbox:
                    mark = "☑" if checkbox.group(1).lower() == "x" else "☐"
                    content = f'<span class="chk">{mark}</span> {inline(checkbox.group(2))}'
                    cls = ' class="checklist"'
                else:
                    content = inline(txt)
                    cls = ""
                if depth == 0:
                    if nested_open:
                        parts.append("</ul>")
                        nested_open = False
                    if depth0_open:
                        parts.append("</li>")
                    parts.append(f"<li>{content}")
                    depth0_open = True
                else:
                    if not nested_open:
                        parts.append("<ul>")
                        nested_open = True
                    parts.append(f"<li>{content}</li>")
            if nested_open:
                parts.append("</ul>")
            if depth0_open:
                parts.append("</li>")
            out.append(f'<{tag}{cls if not ordered else ""}>' + "".join(parts) + f"</{tag}>")
            continue

        para.append(line)
        i += 1

    flush_para()
    return "\n".join(out), toc


# --------------------------------------------------------------------------
# 콘텐츠 로딩
# --------------------------------------------------------------------------

FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def parse_front_matter(raw):
    m = FM.match(raw)
    if not m:
        return {}, raw
    meta = {}
    body_lines = raw[m.end():]
    for line in m.group(1).split("\n"):
        if not line.strip() or line.strip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            value = [v.strip().strip('"').strip("'") for v in value[1:-1].split(",") if v.strip()]
        else:
            value = value.strip('"').strip("'")
        meta[key] = value
    return meta, body_lines


def load_markdown_files(folder):
    items = []
    if not folder.exists():
        return items
    for path in sorted(folder.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        meta["_path"] = path
        meta["_body"] = body
        items.append(meta)
    return items


def build_posts(cfg):
    cats = {c["slug"]: c for c in cfg["categories"]}
    posts = []
    for meta in load_markdown_files(POSTS):
        slug = meta.get("slug") or meta["_path"].stem
        category = meta.get("category", "life")
        if isinstance(category, list):
            category = category[0]
        tags = meta.get("tags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        body_html, toc = md_to_html(meta["_body"])
        plain = re.sub(r"<[^>]+>", "", body_html)
        minutes = max(2, round(len(re.findall(r"[가-힣A-Za-z0-9]", plain)) / 500))
        posts.append(
            {
                "slug": slug,
                "title": meta.get("title", slug),
                "description": meta.get("description", ""),
                "date": parse_date(meta.get("date", "2026-01-01")),
                "updated": parse_date(meta["updated"]) if meta.get("updated") else None,
                "category": category,
                "category_name": cats.get(category, {}).get("name", category),
                "tags": tags,
                "author": meta.get("author", cfg["author"]),
                "body": body_html,
                "toc": toc,
                "minutes": minutes,
                "featured": str(meta.get("featured", "")).lower() in ("true", "1", "yes"),
                "source_note": meta.get("source_note", ""),
            }
        )
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return posts


def load_pages():
    pages = []
    for meta in load_markdown_files(PAGES):
        slug = meta.get("slug") or meta["_path"].stem
        body_html, toc = md_to_html(meta["_body"])
        pages.append(
            {
                "slug": slug,
                "title": meta.get("title", slug),
                "description": meta.get("description", ""),
                "updated": parse_date(meta["updated"]) if meta.get("updated") else None,
                "body": body_html,
                "toc": toc,
                "menu": str(meta.get("menu", "true")).lower() not in ("false", "0", "no"),
                "menu_order": int(meta.get("menu_order", 99) or 99),
                "index": str(meta.get("index", "true")).lower() not in ("false", "0", "no"),
            }
        )
    pages.sort(key=lambda p: (p["menu_order"], p["slug"]))
    return pages


# --------------------------------------------------------------------------
# OG 이미지 (Pillow)
# --------------------------------------------------------------------------

FONT_CANDIDATES = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def _font(size):
    from PIL import ImageFont

    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def make_og(title, label, out_path, accent=(18, 80, 123)):
    """1200x630 OG/카드 이미지를 만듭니다."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return False

    W, H = 1200, 630
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    # 위에서 아래로 은은한 배경
    top = (247, 249, 252)
    bottom = (232, 238, 246)
    for y in range(H):
        t = y / H
        draw.line(
            [(0, y), (W, y)],
            fill=(
                int(top[0] + (bottom[0] - top[0]) * t),
                int(top[1] + (bottom[1] - top[1]) * t),
                int(top[2] + (bottom[2] - top[2]) * t),
            ),
        )
    # 왼쪽 강조 바
    draw.rectangle([0, 0, 14, H], fill=accent)
    # 카테고리 칩
    chip_font = _font(30)
    chip_w = draw.textlength(label, font=chip_font)
    draw.rounded_rectangle([80, 88, 80 + chip_w + 56, 88 + 62], radius=31, fill=accent)
    draw.text((108, 101), label, font=chip_font, fill=(255, 255, 255))

    # 제목 줄바꿈
    title_font = _font(64)
    max_w = W - 200
    words = title.split(" ")
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=title_font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:4]

    y = 220
    for line in lines:
        draw.text((80, y), line, font=title_font, fill=(17, 24, 39))
        y += 92

    # 하단 브랜드
    brand_font = _font(30)
    draw.text((80, H - 96), "생활머니노트 · 공식 자료로 확인한 생활금융 정보", font=brand_font, fill=(90, 101, 119))
    draw.line([(80, H - 128), (W - 80, H - 128)], fill=(208, 217, 230), width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    return True


# --------------------------------------------------------------------------
# 페이지 조립
# --------------------------------------------------------------------------


def base_ctx(cfg, pages):
    nav_cats = "".join(
        f'<a href="{cfg["base_url"]}/category/{c["slug"]}/">{esc(c["name"])}</a>'
        for c in cfg["categories"]
    )
    nav_pages = "".join(
        f'<a href="{cfg["base_url"]}/{p["slug"]}/">{esc(p["title"])}</a>'
        for p in pages
        if p["menu"]
    )
    analytics = ""
    ga = cfg.get("analytics", {}).get("ga4_id", "")
    if ga:
        analytics = (
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={ga}"></script>'
            f"<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}"
            f"gtag('js',new Date());gtag('config','{ga}');</script>"
        )
    adsense_head = ""
    adsense_meta = ""
    client = cfg.get("adsense", {}).get("client", "")
    if client:
        adsense_head = (
            f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
            f'?client={client}" crossorigin="anonymous"></script>'
        )
        adsense_meta = f'<meta name="google-adsense-account" content="{esc(client)}">'
    return {
        "SITE_NAME": esc(cfg["site_name"]),
        "SITE_NAME_EN": esc(cfg["site_name_en"]),
        "TAGLINE": esc(cfg["tagline"]),
        "EMAIL": esc(cfg["email"]),
        "OPERATOR": esc(cfg["operator"]),
        "BASE_URL": cfg["base_url"],
        "NAV_CATEGORIES": nav_cats,
        "NAV_PAGES": nav_pages,
        "ANALYTICS": analytics,
        "ADSENSE_HEAD": adsense_head,
        "ADSENSE_META": adsense_meta,
        "ROBOTS": "index,follow,max-image-preview:large",
        "YEAR": date.today().year,
    }


def ad_slot(cfg, position):
    client = cfg.get("adsense", {}).get("client", "")
    slot = cfg.get("adsense", {}).get(f"slot_{position}", "")
    if not client or not slot:
        return (
            f"<!-- 애드센스 광고 영역({position}): config.json 의 adsense.client 와 "
            f"slot_{position} 를 채우면 이 자리에 광고가 표시됩니다 -->\n"
            '<div class="ad-placeholder" aria-hidden="true">광고 영역</div>'
        )
    return (
        f'<ins class="adsbygoogle" style="display:block" data-ad-client="{client}" '
        f'data-ad-slot="{slot}" data-ad-format="auto" data-full-width-responsive="true"></ins>'
        f"<script>(adsbygoogle=window.adsbygoogle||[]).push({{}});</script>"
    )


def post_card(cfg, post):
    cover = f'{cfg["base_url"]}/assets/og/{post["slug"]}.png'
    return f"""
      <article class="card">
        <a class="card-cover" href="{cfg['base_url']}/posts/{post['slug']}/">
          <img src="{cover}" alt="{esc(post['title'])}" loading="lazy" width="1200" height="630">
        </a>
        <div class="card-body">
          <a class="chip" href="{cfg['base_url']}/category/{post['category']}/">{esc(post['category_name'])}</a>
          <h3><a href="{cfg['base_url']}/posts/{post['slug']}/">{esc(post['title'])}</a></h3>
          <p>{esc(post['description'])}</p>
          <div class="meta"><time datetime="{iso_date(post['date'])}">{kr_date(post['date'])}</time><span>{post['minutes']}분 읽기</span></div>
        </div>
      </article>"""


def toc_html(toc):
    if len(toc) < 2:
        return ""
    items = "".join(
        f'<li class="lv{level}"><a href="#{i}">{esc(t)}</a></li>' for level, i, t in toc
    )
    return f'<aside class="toc"><p class="toc-title">이 글의 목차</p><ul>{items}</ul></aside>'


def build():
    cfg = load_config()
    posts = build_posts(cfg)
    pages = load_pages()
    base = base_ctx(cfg, pages)
    tpl_base = read_template("base.html")
    tpl_home = read_template("home.html")
    tpl_post = read_template("post.html")
    tpl_page = read_template("page.html")
    tpl_list = read_template("list.html")
    tpl_404 = read_template("404.html")

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    # 정적 파일
    if ASSETS.exists():
        shutil.copytree(ASSETS, DIST / "assets", dirs_exist_ok=True)
    # static/ 안의 파일은 사이트 최상단에 그대로 복사됩니다.
    # (구글 서치콘솔·네이버 서치어드바이저 소유확인 파일, 파비콘 교체 등에 사용)
    static_dir = ROOT / "static"
    if static_dir.exists():
        for item in static_dir.iterdir():
            if item.name.startswith("README"):
                continue
            target = DIST / item.name
            if item.is_dir():
                shutil.copytree(item, target, dirs_exist_ok=True)
            else:
                shutil.copy2(item, target)

    # OG 이미지
    cat_colors = {
        "tax": (17, 71, 108),
        "insurance": (13, 94, 82),
        "benefit": (124, 45, 18),
        "life": (55, 48, 163),
    }
    make_og(
        "생활금융·세금·지원금, 공식 자료로 확인한 생활 정보",
        "생활머니노트",
        DIST / "assets" / "og" / "default.png",
        (17, 71, 108),
    )
    for p in posts:
        make_og(p["title"], p["category_name"], DIST / "assets" / "og" / f"{p['slug']}.png",
                cat_colors.get(p["category"], (17, 71, 108)))

    def write(rel, content):
        # 구조화 데이터가 없는 페이지는 빈 ld+json 스크립트를 남기지 않습니다.
        content = re.sub(
            r'[ \t]*<script type="application/ld\+json">\s*</script>\n?', "", content
        )
        path = DIST / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    # ---------------- 홈 ----------------
    featured = next((p for p in posts if p["featured"]), posts[0] if posts else None)
    hero = ""
    if featured:
        hero = f"""
    <section class="hero">
      <div class="hero-copy">
        <p class="eyebrow">오늘의 생활금융</p>
        <h1><a href="{cfg['base_url']}/posts/{featured['slug']}/">{esc(featured['title'])}</a></h1>
        <p class="lead">{esc(featured['description'])}</p>
        <div class="meta"><time datetime="{iso_date(featured['date'])}">{kr_date(featured['date'])}</time><span>{featured['minutes']}분 읽기</span><span>{esc(featured['category_name'])}</span></div>
      </div>
      <a class="hero-cover" href="{cfg['base_url']}/posts/{featured['slug']}/">
        <img src="{cfg['base_url']}/assets/og/{featured['slug']}.png" alt="{esc(featured['title'])}" width="1200" height="630">
      </a>
    </section>"""

    cards = "".join(post_card(cfg, p) for p in posts)
    cat_tiles = "".join(
        f"""
      <a class="cat-tile" href="{cfg['base_url']}/category/{c['slug']}/">
        <strong>{esc(c['name'])}</strong>
        <span>{esc(c['description'])}</span>
      </a>"""
        for c in cfg["categories"]
    )
    home_body = render(
        tpl_home,
        HERO=hero,
        FEATURED_CARDS=cards,
        CATEGORY_TILES=cat_tiles,
        POST_COUNT=len(posts),
    )
    home_jsonld = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": cfg["site_name"],
        "url": cfg["base_url"] + "/",
        "description": cfg["description"],
        "inLanguage": "ko-KR",
        "publisher": {
            "@type": "Organization",
            "name": cfg["site_name"],
            "url": cfg["base_url"] + "/",
        },
    }
    write(
        "index.html",
        render(
            tpl_base,
            **base,
            TITLE=f'{cfg["site_name"]} — {cfg["tagline"]}',
            DESCRIPTION=esc(cfg["description"]),
            CANONICAL=cfg["base_url"] + "/",
            OG_TYPE="website",
            OG_IMAGE=cfg["base_url"] + "/assets/og/default.png",
            BODY_CLASS="home",
            CONTENT=home_body,
            JSONLD=json.dumps(home_jsonld, ensure_ascii=False, indent=2),
            RSS="",
        ),
    )

    # ---------------- 글 ----------------
    for idx, p in enumerate(posts):
        url = f"{cfg['base_url']}/posts/{p['slug']}/"
        others = [q for q in posts if q["slug"] != p["slug"]]
        related = [q for q in others if q["category"] == p["category"]][:3]
        if len(related) < 3:
            related += [q for q in others if q not in related][: 3 - len(related)]
        related_html = "".join(
            f'<li><a href="{cfg["base_url"]}/posts/{q["slug"]}/">{esc(q["title"])}</a>'
            f'<span>{esc(q["category_name"])} · {kr_date(q["date"])}</span></li>'
            for q in related
        )
        tags_html = "".join(
            f'<a class="tag" href="{cfg["base_url"]}/tag/{slugify(t)}/">#{esc(t)}</a>' for t in p["tags"]
        )
        source_note = ""
        if p["source_note"]:
            source_note = f'<p class="source-note">{p["source_note"]}</p>'
        body = render(
            tpl_post,
            TITLE=esc(p["title"]),
            DESCRIPTION=esc(p["description"]),
            CATEGORY_NAME=esc(p["category_name"]),
            CATEGORY_URL=f"{cfg['base_url']}/category/{p['category']}/",
            DATE_KR=kr_date(p["date"]),
            DATE_ISO=iso_date(p["date"]),
            UPDATED_KR=kr_date(p["updated"]) if p["updated"] else "",
            MINUTES=p["minutes"],
            AUTHOR=esc(p["author"]),
            TOC=toc_html(p["toc"]),
            ARTICLE=p["body"],
            TAGS=tags_html,
            RELATED=related_html,
            AD_TOP=ad_slot(cfg, "in_article"),
            AD_BOTTOM=ad_slot(cfg, "bottom"),
            SOURCE_NOTE=source_note,
        )
        jsonld = {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": p["title"][:110],
            "description": p["description"],
            "datePublished": iso_date(p["date"]),
            "dateModified": iso_date(p["updated"] or p["date"]),
            "inLanguage": "ko-KR",
            "author": {"@type": "Person", "name": p["author"]},
            "publisher": {
                "@type": "Organization",
                "name": cfg["site_name"],
                "url": cfg["base_url"] + "/",
            },
            "mainEntityOfPage": {"@type": "WebPage", "@id": url},
            "image": f"{cfg['base_url']}/assets/og/{p['slug']}.png",
            "articleSection": p["category_name"],
            "keywords": ", ".join(p["tags"]),
        }
        breadcrumb = {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": cfg["base_url"] + "/"},
                {
                    "@type": "ListItem",
                    "position": 2,
                    "name": p["category_name"],
                    "item": f"{cfg['base_url']}/category/{p['category']}/",
                },
                {"@type": "ListItem", "position": 3, "name": p["title"], "item": url},
            ],
        }
        write(
            f"posts/{p['slug']}/index.html",
            render(
                tpl_base,
                **base,
                TITLE=f"{p['title']} | {cfg['site_name']}",
                DESCRIPTION=esc(p["description"]),
                CANONICAL=url,
                OG_TYPE="article",
                OG_IMAGE=f"{cfg['base_url']}/assets/og/{p['slug']}.png",
                BODY_CLASS="post",
                CONTENT=body,
                JSONLD=json.dumps([jsonld, breadcrumb], ensure_ascii=False, indent=2),
                RSS="",
            ),
        )

    # ---------------- 카테고리 ----------------
    for c in cfg["categories"]:
        items = [p for p in posts if p["category"] == c["slug"]]
        cards = "".join(post_card(cfg, p) for p in items)
        if not cards:
            cards = '<p class="empty">아직 이 분류의 글이 없습니다. 곧 채웁니다.</p>'
        body = render(
            tpl_list,
            HEADING=esc(c["name"]),
            SUBTITLE=esc(c["description"]),
            COUNT=len(items),
            CARDS=cards,
            CRUMB=f'<a href="{cfg["base_url"]}/">{esc(cfg["site_name"])}</a> › {esc(c["name"])}',
        )
        write(
            f"category/{c['slug']}/index.html",
            render(
                tpl_base,
                **base,
                TITLE=f"{c['name']} 글 모음 | {cfg['site_name']}",
                DESCRIPTION=esc(c["description"]),
                CANONICAL=f"{cfg['base_url']}/category/{c['slug']}/",
                OG_TYPE="website",
                OG_IMAGE=f"{cfg['base_url']}/assets/og/default.png",
                BODY_CLASS="archive",
                CONTENT=body,
                JSONLD="",
                RSS="",
            ),
        )

    # ---------------- 태그 ----------------
    tag_map = {}
    for p in posts:
        for t in p["tags"]:
            tag_map.setdefault(slugify(t), {"name": t, "posts": []})["posts"].append(p)
    for key, info in tag_map.items():
        cards = "".join(post_card(cfg, p) for p in info["posts"])
        tag_base = {**base, "ROBOTS": "noindex,follow"}
        body = render(
            tpl_list,
            HEADING=f"#{esc(info['name'])}",
            SUBTITLE=f"{esc(info['name'])} 태그로 묶은 글입니다.",
            COUNT=len(info["posts"]),
            CARDS=cards,
            CRUMB=f'<a href="{cfg["base_url"]}/">{esc(cfg["site_name"])}</a> › #{esc(info["name"])}',
        )
        write(
            f"tag/{key}/index.html",
            render(
                tpl_base,
                **tag_base,
                TITLE=f"#{info['name']} 태그 글 | {cfg['site_name']}",
                DESCRIPTION=esc(f"{info['name']} 태그로 묶은 생활금융 정보 글 모음입니다."),
                CANONICAL=f"{cfg['base_url']}/tag/{key}/",
                OG_TYPE="website",
                OG_IMAGE=f"{cfg['base_url']}/assets/og/default.png",
                BODY_CLASS="archive",
                CONTENT=body,
                JSONLD="",
                RSS="",
            ),
        )

    # ---------------- 고정 페이지 ----------------
    for p in pages:
        body = render(
            tpl_page,
            TITLE=esc(p["title"]),
            DESCRIPTION=esc(p["description"]),
            UPDATED_KR=kr_date(p["updated"]) if p["updated"] else "",
            TOC=toc_html(p["toc"]),
            ARTICLE=p["body"],
        )
        write(
            f"{p['slug']}/index.html",
            render(
                tpl_base,
                **base,
                TITLE=f"{p['title']} | {cfg['site_name']}",
                DESCRIPTION=esc(p["description"]),
                CANONICAL=f"{cfg['base_url']}/{p['slug']}/",
                OG_TYPE="website",
                OG_IMAGE=f"{cfg['base_url']}/assets/og/default.png",
                BODY_CLASS="page",
                CONTENT=body,
                JSONLD="",
                RSS="",
            ),
        )

    # ---------------- 404 ----------------
    body = render(
        tpl_404,
        NAV_CATEGORIES=base["NAV_CATEGORIES"],
    )
    write(
        "404.html",
        render(
            tpl_base,
            **base,
            TITLE=f"페이지를 찾을 수 없습니다 | {cfg['site_name']}",
            DESCRIPTION="요청하신 페이지가 없습니다. 홈이나 카테고리에서 글을 찾아보세요.",
            CANONICAL=f"{cfg['base_url']}/404.html",
            OG_TYPE="website",
            OG_IMAGE=f"{cfg['base_url']}/assets/og/default.png",
            BODY_CLASS="page",
            CONTENT=body,
            JSONLD="",
            RSS="",
        ),
    )

    # ---------------- sitemap / rss / robots / ads.txt ----------------
    urls = [(cfg["base_url"] + "/", posts[0]["date"] if posts else date.today(), "1.0")]
    urls.append((f"{cfg['base_url']}/about/", date.today(), "0.5"))
    for p in posts:
        urls.append((f"{cfg['base_url']}/posts/{p['slug']}/", p["updated"] or p["date"], "0.9"))
    for c in cfg["categories"]:
        urls.append((f"{cfg['base_url']}/category/{c['slug']}/", posts[0]["date"] if posts else date.today(), "0.7"))
    for p in pages:
        urls.append((f"{cfg['base_url']}/{p['slug']}/", p["updated"] or date.today(), "0.4"))
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    seen = set()
    for loc, lastmod, prio in urls:
        if loc in seen:
            continue
        seen.add(loc)
        sitemap.append(
            f"  <url><loc>{loc}</loc><lastmod>{iso_date(lastmod)}</lastmod>"
            f"<changefreq>weekly</changefreq><priority>{prio}</priority></url>"
        )
    sitemap.append("</urlset>")
    write("sitemap.xml", "\n".join(sitemap))

    rss_items = []
    for p in posts[:20]:
        rss_items.append(
            f"""    <item>
      <title>{esc(p['title'])}</title>
      <link>{cfg['base_url']}/posts/{p['slug']}/</link>
      <guid isPermaLink="true">{cfg['base_url']}/posts/{p['slug']}/</guid>
      <pubDate>{datetime.combine(p['date'], datetime.min.time()).strftime('%a, %d %b %Y 09:00:00 +0900')}</pubDate>
      <description>{esc(p['description'])}</description>
      <category>{esc(p['category_name'])}</category>
    </item>"""
        )
    rss = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{esc(cfg['site_name'])}</title>
    <link>{cfg['base_url']}/</link>
    <atom:link href="{cfg['base_url']}/rss.xml" rel="self" type="application/rss+xml"/>
    <description>{esc(cfg['description'])}</description>
    <language>ko</language>
    <lastBuildDate>{datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')}</lastBuildDate>
{''.join(rss_items)}
  </channel>
</rss>
"""
    write("rss.xml", rss)

    write(
        "robots.txt",
        f"""User-agent: *
Allow: /

Sitemap: {cfg['base_url']}/sitemap.xml
""",
    )

    adsense_client = cfg.get("adsense", {}).get("client", "")
    ads_txt_lines = ["# 생활머니노트 ads.txt"]
    if adsense_client:
        pub_id = adsense_client.replace("ca-", "", 1)
        ads_txt_lines.append(f"google.com, {pub_id}, DIRECT, f08c47fec0942fa0")
    else:
        ads_txt_lines.append("# config.json 의 adsense.client 를 채우면 이 ads.txt 에 자동으로 반영됩니다.")
    write("ads.txt", "\n".join(ads_txt_lines) + "\n")

    print(
        f"빌드 완료: 글 {len(posts)}편, 페이지 {len(pages)}개, 태그 {len(tag_map)}개 → {DIST}"
    )


if __name__ == "__main__":
    build()
