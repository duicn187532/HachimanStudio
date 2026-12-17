"""Build the static site from content/*.json and templates/. Run after any edit:

    pip install jinja2          # once
    python3 tools/build_site.py

The admin page (admin/) only edits content/*.json and images; a GitHub Action
runs this script on every push to main, so edits made there go live without
running anything locally.

What it writes:

1. index.html, works.html, growth.html, privacy.html (Chinese) and en/*.html (English), from
   templates/*.html and content/site.json. Each text field in the JSON is
   {"zh": ..., "en": ...}; an empty "en" falls back to the Chinese text and is
   listed as a warning.
2. assets/js/works.js (Chinese) and assets/js/works.en.js (English): the works,
   categories, growth timeline and contact settings, from content/works.json and
   content/site.json. Visitors download only the file for their language and
   the pages render without any extra request.
3. Version numbers on CSS / JS: pages load them with ?v=<content hash>, so a
   browser that cached an old copy fetches the new file as soon as it changes.
4. ads.txt, only when settings.adsense holds an AdSense publisher ID
   (ca-pub- and 16 digits). Games on hachimanstudio.com subdomains may show
   AdSense rewarded ads, and Google reads ads.txt from the root domain.
   With the field empty the file is removed.
5. Stand-alone pages (projects/*.html, games/*.html), from content/articles.json
   (title, lead, facts, cover) and content/articles/<id>.<lang>.html (the text).
   A page is written only for the languages that have a text file.
6. sitemap.xml, listing every page above.
"""
import hashlib
import html
import json
import re
import sys
from pathlib import Path

try:
    from jinja2 import Environment, FileSystemLoader, StrictUndefined
    from markupsafe import Markup
except ImportError:  # pragma: no cover
    sys.exit("jinja2 is required: pip install jinja2")

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://hachimanstudio.com/"
PAGES = ["index.html", "works.html", "growth.html", "privacy.html"]
ASSETS = ["assets/css/style.css", "assets/js/works.js", "assets/js/works.en.js", "assets/js/site.js"]

# Fixed interface text (navigation, buttons, labels). Page content lives in content/site.json.
UI = {
    "zh": {
        "studio": "HACHIMAN STUDIO 八萬工作室",
        "person": "八萬爸",
        "skip": "跳到主要內容",
        "home_aria": "HACHIMAN STUDIO 首頁",
        "menu_aria": "開啟選單",
        "nav_games": "遊戲", "nav_about": "關於", "nav_consult": "概念諮詢", "nav_works": "作品集", "nav_growth": "成長時間線",
        "nav_contact": "聯絡", "nav_cta": "來信聊聊", "nav_privacy": "隱私權政策",
        "game_more": "看介紹",
        "footer_aria": "頁尾",
        "copyright": "© <span data-year>2026</span> HACHIMAN STUDIO 八萬工作室・八萬爸. 八萬、歐雷角色與標誌為八萬爸所有。",
        "visits": "累計瀏覽 <strong data-visits-count></strong> 次",
        "close_aria": "關閉",
        "see_works": "看作品集", "talk": "有想法？來聊聊",
        "hero_alt": "工作室吉祥物：橘色虎斑貓八萬與白貓歐雷趴在一起",
        "hug_alt": "八萬與歐雷依偎在一起",
        "peek_alt": "八萬從桌邊探出頭",
        "legend_aria": "標示說明",
        "legend_short": [
            ("live", "可實際使用", "公開上線，直接打開就能用。"),
            ("demo", "線上示範", "原本介面＋虛構資料，可操作但不儲存。"),
            ("none", "僅介紹", "沒有公開入口，只有介紹。"),
            ("src", "附原始碼", "可在 GitHub 看原始碼。"),
        ],
        "legend_long": [
            ("live", "可實際使用", "公開上線，任何人都能直接打開來用。"),
            ("demo", "線上示範", "原本的介面搭配虛構資料，可以操作，但不會儲存、也不連正式環境。"),
            ("none", "僅介紹", "目前沒有公開入口，只有介紹與截圖。"),
            ("src", "附原始碼", "可以在 GitHub 看到完整原始碼；<span class=\"av av-nosrc\">原始碼未公開</span> 則否。"),
        ],
        "see_all": "看全部作品 →", "see_growth": "看完整成長時間線 →", "email_btn": "寄信諮詢",
        "filter_avail": "可用性", "filter_avail_aria": "依可用性篩選",
        "filter_cat": "類別", "filter_cat_aria": "依類別篩選",
        "empty": "這個條件下沒有作品，換個篩選看看。",
        "timeline_aria": "作品時間線，由新到舊",
        "start": "起點・",
        "all": "全部",
        "stories": "完整介紹", "crumbs_aria": "目前位置", "facts": "基本資料", "updated": "最後更新", "more_pages": "其他作品", "toc": "這一頁",
    },
    "en": {
        "studio": "HACHIMAN STUDIO",
        "person": "Hachiman's Dad",
        "skip": "Skip to main content",
        "home_aria": "HACHIMAN STUDIO home",
        "menu_aria": "Open menu",
        "nav_games": "Games", "nav_about": "About", "nav_consult": "Consulting", "nav_works": "Portfolio", "nav_growth": "Growth",
        "nav_contact": "Contact", "nav_cta": "Email me", "nav_privacy": "Privacy",
        "game_more": "Details",
        "footer_aria": "Footer",
        "copyright": "© <span data-year>2026</span> HACHIMAN STUDIO · Hachiman's Dad. The Hachiman and Olleh characters and logo belong to Hachiman's Dad.",
        "visits": "<strong data-visits-count></strong> views",
        "close_aria": "Close",
        "see_works": "See my work", "talk": "Got an idea? Let's talk",
        "hero_alt": "The mascots: Hachiman, an orange tabby, and Olleh, a white cat, lying together",
        "hug_alt": "Hachiman and Olleh cuddling",
        "peek_alt": "Hachiman peeking over the edge of a desk",
        "legend_aria": "Label guide",
        "legend_short": [
            ("live", "Live", "Publicly available; just open it."),
            ("demo", "Demo", "Original interface with made-up data; nothing is saved."),
            ("none", "Overview only", "No public version, just a description."),
            ("src", "Source code", "The code is on GitHub."),
        ],
        "legend_long": [
            ("live", "Live", "Publicly available; anyone can open and use it."),
            ("demo", "Demo", "The original interface with made-up data. You can use it, but nothing is saved and it never touches a live system."),
            ("none", "Overview only", "No public version yet, just a description and pictures."),
            ("src", "Source code", "The full code is on GitHub; <span class=\"av av-nosrc\">Private source</span> means it is not public."),
        ],
        "see_all": "See all works →", "see_growth": "See the full growth timeline →", "email_btn": "Email me",
        "filter_avail": "Availability", "filter_avail_aria": "Filter by availability",
        "filter_cat": "Category", "filter_cat_aria": "Filter by category",
        "empty": "No works match these filters. Try another combination.",
        "timeline_aria": "Timeline of works, newest first",
        "start": "The start · ",
        "all": "All",
        "stories": "Full stories", "crumbs_aria": "Breadcrumb", "facts": "At a glance", "updated": "Last updated", "more_pages": "More works", "toc": "On this page",
    },
}

WARNINGS = []


def load(name):
    return json.loads((ROOT / "content" / name).read_text(encoding="utf-8"))


def pick(value, lang, where=""):
    """Return the text for a language from a {"zh", "en"} field; English falls back to Chinese."""
    if not isinstance(value, dict):
        return value
    v = value.get(lang)
    if lang == "en" and (v is None or v == "" or v == []):
        zh = value.get("zh")
        if zh not in (None, "", []):
            WARNINGS.append(f"missing English: {where or str(zh)[:60]}")
        return zh
    return v


def strip_tags(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or ""))


def asset_versions():
    return {a: hashlib.sha1((ROOT / a).read_bytes()).hexdigest()[:8] for a in ASSETS}


def stamp(text, versions, prefix=""):
    for a, v in versions.items():
        text = re.sub(r'(["\'])' + re.escape(prefix + a) + r'(\?v=[0-9a-f]+)?\1', r'\1' + prefix + a + "?v=" + v + r"\1", text)
    return text


def load_articles():
    """content/articles.json, each with the languages that have a text file in content/articles/."""
    f = ROOT / "content" / "articles.json"
    out = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    for a in out:
        a["langs"] = [x for x in ("zh", "en") if (ROOT / "content/articles" / f"{a['id']}.{x}.html").exists()]
    return out


def page_of(work_id, articles, lang):
    """Path of a work's own page from the language's root folder, or "" when it has none in this language."""
    return next((a["path"] for a in articles if a["work"] == work_id and lang in a["langs"]), "")


def data_js(site, works, lang, articles=()):
    """The works / timeline / settings data the browser needs, localized."""
    statuses = {s["key"]: s for s in site["statuses"]}
    out_works = []
    for w in works:
        if w.get("hidden"):
            continue
        where = f"work {w['id']}"
        st = statuses.get(w["status"], {"label": {"zh": w["status"], "en": w["status"]}, "live": False})
        # tech names are usually the same in both languages: an empty English list reuses the Chinese one
        stack = w["stack"].get(lang) or w["stack"]["zh"]
        o = {
            "id": w["id"], "date": w["date"], "year": w["year"], "category": w["category"],
            "access": w["access"], "featured": bool(w.get("featured")),
            "status": pick(st["label"], lang, f"status {w['status']}"), "live": bool(st.get("live")),
            "title": pick(w["title"], lang, where + " title"),
            "summary": pick(w["summary"], lang, where + " summary"),
            "role": pick(w["role"], lang, where + " role"),
            "growth": pick(w["growth"], lang, where + " growth"),
            "highlights": pick(w["highlights"], lang, where + " highlights"),
            "stack": stack,
            "cover": w["cover"],
            "links": [{"label": pick(l["label"], lang, where + " link"), "href": l["href"]} for l in w["links"]],
        }
        note = pick(w.get("note") or {}, lang, where + " note")
        if note:
            o["note"] = note
        if w.get("gallery"):
            o["gallery"] = w["gallery"]
        page = page_of(w["id"], articles, lang)
        if page:
            o["page"] = ("en/" if lang == "en" else "") + page
        out_works.append(o)
    g = site["growth_page"]
    data = {
        "site": {k: site["settings"].get(k, "") for k in ("email", "github", "goatcounter")},
        "categories": {"all": UI[lang]["all"], **{c["key"]: pick(c["label"], lang, f"category {c['key']}") for c in site["categories"]}},
        "works": out_works,
        "eras": {e["year"]: {"title": pick(e["title"], lang, f"era {e['year']}"), "text": pick(e["text"], lang, f"era {e['year']}")} for e in g["eras"]},
        "milestones": [{"date": m["date"], "title": pick(m["title"], lang, "milestone"), "text": pick(m["text"], lang, "milestone"), "icon": "brand"} for m in g["milestones"]],
    }
    body = json.dumps(data, ensure_ascii=False, indent=1)
    return ("/* 此檔由 tools/build_site.py 從 content/works.json 與 content/site.json 產生，請勿直接修改。\n"
            "   Generated from content/*.json by tools/build_site.py; do not edit. */\n"
            "window.HS_DATA = " + body + ";\n")


def game_cards(site, works, lang, articles=()):
    """The works in the "game" category, for the games section at the top of the home page."""
    statuses = {s["key"]: s for s in site["statuses"]}
    out = []
    for w in works:
        if w.get("hidden") or w.get("category") != "game":
            continue
        st = statuses.get(w["status"], {"label": {"zh": w["status"], "en": w["status"]}, "live": False})
        out.append({
            "id": w["id"], "cover": w["cover"], "live": bool(st.get("live")),
            "status": pick(st["label"], lang), "title": pick(w["title"], lang), "summary": pick(w["summary"], lang),
            "links": [{"label": pick(l["label"], lang), "href": l["href"]} for l in w["links"]],
            "page": page_of(w["id"], articles, lang),
        })
    return out


def write_sitemap(articles):
    """sitemap.xml: the fixed pages in both languages, then the stand-alone pages with their date."""
    rows = [(("" if n == "index.html" else n), None) for n in PAGES]
    urls = [(BASE + x + p, d) for x in ("", "en/") for p, d in rows]
    urls += [(BASE + ("en/" if x == "en" else "") + a["path"], a["updated"]) for a in articles for x in a["langs"]]
    body = "".join(f"  <url><loc>{u}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>\n" for u, d in urls)
    (ROOT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                      '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n",
                                      encoding="utf-8", newline="\n")


def write_ads_txt(site):
    """ads.txt for AdSense: written when settings.adsense is a publisher ID, removed when it is not.
    Returns the publisher ID that was written, or ""."""
    pub = (site["settings"].get("adsense") or "").strip()
    dest = ROOT / "ads.txt"
    if re.fullmatch(r"ca-pub-\d{16}", pub):
        dest.write_text(f"google.com, {pub[3:]}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8", newline="\n")
        return pub
    if pub:
        WARNINGS.append(f"settings.adsense is not a publisher ID (ca-pub- and 16 digits), ads.txt not written: {pub}")
    if dest.exists():
        dest.unlink()
    return ""


def render_pages(site, works, versions, adsense, articles=()):
    icons = json.loads((ROOT / "templates" / "icons.json").read_text(encoding="utf-8"))
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True,
                      undefined=StrictUndefined, keep_trailing_newline=True)
    meta_key = {"index.html": "index", "works.html": "works", "growth.html": "growth", "privacy.html": "privacy"}
    by_id = {w["id"]: w for w in works}
    for lang in ("zh", "en"):
        ui = UI[lang]
        games = game_cards(site, works, lang, articles)
        mine = [a for a in articles if lang in a["langs"]]
        for name in PAGES + [a["path"] for a in mine]:
            art = next((a for a in mine if a["path"] == name), None)
            # r: back to the site root (assets, demos); p: back to this language's root (other pages)
            p = "../" * name.count("/")
            r = p + ("../" if lang == "en" else "")
            ctx = {
                "lang": lang, "r": r, "p": p, "ui": ui, "site": site, "c": site, "base": BASE,
                "path": "" if name == "index.html" else name,
                "home": "" if name == "index.html" else (p or "./"),
                "both_langs": art is None or len(art["langs"]) == 2,
                "article": art,
                "work": by_id.get(art["work"]) if art else None,
                # on a stand-alone page the list starts after that page, so each page points to different ones
                "stories": [{"id": a["id"], "path": p + a["path"], "cover": a["cover"], "name": pick(a["name"], lang), "lead": pick(a["card"], lang)}
                            for a in (mine[mine.index(art) + 1:] + mine[:mine.index(art)] if art else mine)],
                "meta": {"title": {lang: f"{pick(art['title'], lang)} - {ui['studio']}"}, "description": art["description"]} if art else site["pages"][meta_key[name]],
                "games": games, "adsense": adsense,
                "data_js": "assets/js/works.en.js" if lang == "en" else "assets/js/works.js",
                # page content may hold inline HTML (<strong>, <em>, <br>, <a>); it is written by the site owner
                "t": lambda v, _l=lang: Markup(pick(v, _l) or ""),
                "attr": lambda v, _l=lang: strip_tags(pick(v, _l)),
                "icon": lambda k: Markup(icons.get(k, icons["star"])),
                "asset": lambda a, _r=r: _r + a + "?v=" + versions[a],
                "ld_json": Markup(json.dumps({
                    "@context": "https://schema.org", "@type": "Person", "name": ui["person"], "alternateName": ui["studio"],
                    "url": BASE, "image": BASE + "assets/img/brand/logo-icon.webp", "sameAs": [site["settings"]["github"]],
                }, ensure_ascii=False, separators=(",", ":"))),
            }
            if art:
                src = (ROOT / "content/articles" / f"{art['id']}.{lang}.html").read_text(encoding="utf-8")
                src = '{% from "macros.html" import fig with context %}' + src
                ctx["body"] = Markup(env.from_string(src).render(**ctx))
                ctx["toc"] = re.findall(r'<h2 id="([\w-]+)">(.*?)</h2>', ctx["body"])
                ctx["ld_json"] = Markup(json.dumps(article_ld(art, ctx["work"], lang, ui), ensure_ascii=False, separators=(",", ":")))
            out = env.get_template("article.html" if art else name).render(**ctx)
            # in templates every page-level text is checked once for English fallbacks
            dest = ROOT / ("en/" + name if lang == "en" else name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(out, encoding="utf-8")


def article_ld(art, work, lang, ui):
    """schema.org data for a stand-alone page: a game is a VideoGame, the others are articles about a work."""
    url = BASE + ("en/" if lang == "en" else "") + art["path"]
    me = {"@type": "Person", "name": ui["person"], "url": BASE}
    d = {"@context": "https://schema.org", "name": strip_tags(pick(art["name"], lang)), "url": url,
         "description": strip_tags(pick(art["description"], lang)), "image": BASE + art["og_image"]}
    if work and work.get("category") == "game":
        d.update({"@type": "VideoGame", "author": me, "applicationCategory": "Game", "operatingSystem": "Web, Windows, Android",
                  "inLanguage": ["zh-Hant", "en"], "offers": {"@type": "Offer", "price": "0", "priceCurrency": "TWD"}})
    else:
        d.update({"@type": "Article", "headline": strip_tags(pick(art["title"], lang)), "author": me, "dateModified": art["updated"],
                  "inLanguage": "en" if lang == "en" else "zh-Hant"})
    return d


def check_site(site):
    """Walk site.json once in English so missing translations are reported with their place."""
    def walk(v, path):
        if isinstance(v, dict) and "zh" in v and "en" in v:
            pick(v, "en", path)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{path}.{k}" if path else k)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{path}[{i}]")
    walk(site, "")


def main():
    site, works = load("site.json"), load("works.json")
    ids = [w["id"] for w in works]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        sys.exit("duplicate work id: " + ", ".join(sorted(dup)))
    articles = load_articles()
    (ROOT / "assets/js/works.js").write_text(data_js(site, works, "zh", articles), encoding="utf-8")
    (ROOT / "assets/js/works.en.js").write_text(data_js(site, works, "en", articles), encoding="utf-8")
    check_site(site)
    versions = asset_versions()
    adsense = write_ads_txt(site)
    render_pages(site, works, versions, adsense, articles)
    write_sitemap(articles)
    p = ROOT / "404.html"
    p.write_text(stamp(p.read_text(encoding="utf-8"), versions), encoding="utf-8")
    seen = set()
    for w in WARNINGS:
        if w not in seen:
            seen.add(w)
            print("warning:", w)
    print("asset versions:", ", ".join(f"{Path(a).name}={v}" for a, v in versions.items()))
    print("wrote", ", ".join(PAGES), "and en/" + ", en/".join(PAGES) + (", ads.txt" if adsense else "") + ", sitemap.xml")
    print("stand-alone pages:", ", ".join(f"{a['path']} ({'/'.join(a['langs'])})" for a in articles) or "none")


if __name__ == "__main__":
    main()
