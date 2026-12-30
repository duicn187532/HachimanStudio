"""Build the static site from content/ and templates/. Run after any edit:

    pip install -r tools/requirements.txt     # once
    python3 tools/build_site.py

The admin page (admin/) only edits content/*.json and images; a GitHub Action
runs this script on every push to main, so edits made there go live without
running anything locally.

What it reads:

- content/site.json    text of the fixed pages and the site settings
- content/games.json   one entry per game: status, mode, genre, links, pictures
- content/news.json    announcements and update logs, one entry per event
- content/works.json   the portfolio (everything that is not a game)
- content/articles.json and content/articles/<id>.<lang>.html   stand-alone pages of works
- content/games/<id>.<lang>.html   the introduction on each game's page
- content/thumbs.json  the small copies made by tools/make_thumbs.py

Each text field in the JSON is {"zh": ..., "en": ...}; an empty "en" falls back
to the Chinese text and is listed as a warning.

What it writes (Chinese at the root, English in en/):

1. The fixed pages in PAGES, and 404.html.
2. games/<id>.html for every game, with its announcements and update log taken
   from content/news.json, so an entry is written once and shows up on the news
   page, the home page and the game's own page.
3. projects/*.html, from content/articles.json (none for a work that is hidden).
4. assets/js/works.js and works.en.js: the data behind the detail windows on the
   works page.
5. sitemap.xml, and ads.txt when settings.adsense holds a publisher ID.

Style sheets and scripts are linked with ?v=<content hash>, so a browser that
cached an old copy fetches the new file as soon as it changes.

The build stops with an error, and leaves the published pages as they were, when
the content cannot be right: an unknown game in the news, a missing picture, a
broken link between pages. Everything else is a warning.
"""
import hashlib
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

try:
    from jinja2 import Environment, FileSystemLoader, StrictUndefined
    from markupsafe import Markup
except ImportError:  # pragma: no cover
    sys.exit("jinja2 is required: pip install -r tools/requirements.txt")

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://hachimanstudio.com/"

# file, template, menu item it belongs to, key in site.json "pages"
PAGES = [
    ("index.html", "index.html", "home", "index"),
    ("games/index.html", "games.html", "games", "games"),
    ("news/index.html", "news.html", "news", "news"),
    ("services.html", "services.html", "services", "services"),
    ("works.html", "works.html", "works", "works"),
    ("about.html", "about.html", "about", "about"),
    ("growth.html", "growth.html", "about", "growth"),
    ("contact.html", "contact.html", "contact", "contact"),
    ("privacy.html", "privacy.html", "", "privacy"),
]
ASSETS = ["assets/js/atlas.js", "assets/css/style.css", "assets/js/works.js", "assets/js/works.en.js", "assets/js/site.js", "assets/js/alive.js", "assets/js/social.js"]
OG_IMAGE = {"zh": "assets/img/og-image.jpg", "en": "assets/img/og-image-en.jpg"}   # share picture of the fixed pages

STAGES = ("full", "demo", "dev")        # 正式／試玩／試做
MODES = ("single", "online")            # 單機／線上
ORIGINS = ("own", "partner", "workplace", "course")   # 自主開發／與夥伴合作／任職單位內部工具／課程專案
NEWS_TYPES = ("notice", "release", "update")   # 公告／上線／更新

# Fixed interface text (navigation, buttons, labels). Page content lives in content/site.json.
UI = {
    "zh": {
        "studio": "HACHIMAN STUDIO 八萬工作室",
        "person": "八萬爸",
        "skip": "跳到主要內容",
        "home_aria": "八萬工作室首頁",
        "menu_aria": "選單", "nav_aria": "主要選單", "footer_aria": "頁尾",
        "nav_games": "遊戲", "nav_guides": "攻略", "nav_wiki": "圖鑑", "nav_devlog": "開發誌", "nav_news": "最新消息", "nav_services": "接案服務", "nav_works": "作品案例",
        "nav_about": "關於", "nav_contact": "聯絡", "nav_growth": "成長時間線", "nav_privacy": "隱私權政策",
        "all_games": "遊戲庫",
        "support_title": "請八萬、歐雷吃罐罐", "support_text": "我們希望大家開心玩遊戲。遊戲要開發、上架、租伺服器，每一樣都有開銷；玩得開心的話，歡迎抖內支持一下。", "support_note": "贊助不會換到遊戲裡的任何好處。付款在 itch.io 完成（PayPal 或信用卡），金額自己決定。", "support_btn": "抖內支持", "support_link": "支持我們",
        "footer_studio": "工作室", "footer_follow": "追蹤", "line_stickers": "LINE 貼圖",
        "copyright": "© <span data-year>2026</span> HACHIMAN STUDIO 八萬工作室。八萬、歐雷的角色與標誌為八萬爸所有。",
        "visits": "累計瀏覽 <strong data-visits-count></strong> 次",
        "close_aria": "關閉",
        "st_plays": "點擊", "st_up": "讚", "st_down": "倒讚", "st_comments": "留言",
        "cm_title": "留言", "cm_name": "暱稱（可以不填）", "cm_body": "想說什麼", "cm_send": "送出", "cm_rules": "留言會公開顯示，請不要寫個人資料或網址。", "cm_review": "送出後我看過才會顯示。",
        "crumbs_aria": "目前位置",
        "stage": {"full": "正式", "demo": "試玩", "dev": "試做"},
        "mode": {"single": "單機", "online": "線上"},
        "news_type": {"notice": "公告", "release": "上線", "update": "更新"},
        "studio_news": "工作室",
        "f_stage": "狀態", "f_mode": "遊玩方式", "f_genre": "類型", "f_players": "人數", "f_platforms": "平台",
        "f_languages": "語言", "f_price": "價格", "f_updated": "最近更新", "f_date": "日期", "f_game": "遊戲", "f_type": "種類",
        "all": "全部", "filter_aria": "篩選",
        "play": "開始玩", "intro": "看介紹", "not_yet": "還不能玩",
        "games_empty": "沒有符合的遊戲，換個條件看看。", "news_empty": "這個條件下還沒有消息。",
        "see_all_games": "看全部遊戲", "see_all_news": "看全部消息", "see_all_works": "看全部作品", "see_services": "看服務內容",
        "see_about": "認識工作室", "see_growth": "看成長時間線", "home_btn": "回到首頁",
        "log_title": "公告與更新日誌", "log_none": "還沒有公告。有新消息會寫在這裡。", "log_older": "更早的紀錄",
        "other_games": "其他遊戲", "toc": "這一頁", "facts": "基本資料", "updated": "最後更新", "more_works": "其他作品",
        "shots": "遊戲畫面", "prev": "上一張", "next": "下一張",
        "examples": "做過的例子", "step": "步驟",
        "role": "負責的部分", "source": "原始碼", "highlights": "重點", "stack": "技術", "f_origin": "來源",
        "work_more": "做法與連結", "work_closed": "這個專案沒有公開，想了解細節歡迎來信。", "full_case": "看完整案例",
        "similar_lead": "有類似的需求？看看接案服務的「", "similar_tail": "」，概念諮詢不收費。",
        "og_alt": "八萬工作室分享圖：「自己做遊戲，也接案做工具。」旁邊是橘貓八萬和白貓歐雷", "shot_of": "{}的畫面截圖",
        "filter_cat": "類別", "filter_avail": "體驗方式",
        "access": {"live": "可直接使用", "demo": "線上示範", "none": "僅介紹"},
        "origin": {"own": "自主開發", "partner": "與夥伴合作", "workplace": "任職單位內部工具", "course": "課程專案"},
        "works_empty": "這個條件下沒有作品，換個條件看看。",
        "work_open": "看介紹",
        "email_btn": "寄信給工作室", "discord_btn": "到 Discord 回報",
        "mail_subject": "委託或諮詢", "mail_alt": "按鈕沒反應的話，直接寄到 ",
        "follow_lead": "追蹤工作室：", "wait_news": "到 Discord 等消息",
        "growth_label": "學到的事", "start": "起點",
        "duo_alt": "橘色虎斑貓八萬趴在前面，白貓歐雷坐在旁邊抬頭看",
        "hug_alt": "八萬與歐雷依偎在一起",
        "new_tab": "（另開分頁）", "motion_pause": "暫停動畫", "motion_play": "播放動畫",
        "sep": "・",
    },
    "en": {
        "studio": "HACHIMAN STUDIO",
        "person": "Hachiman's Dad",
        "skip": "Skip to main content",
        "home_aria": "HACHIMAN STUDIO home",
        "menu_aria": "Menu", "nav_aria": "Main menu", "footer_aria": "Footer",
        "nav_games": "Games", "nav_guides": "Guides", "nav_wiki": "Atlas", "nav_devlog": "Devlog", "nav_news": "News", "nav_services": "Services", "nav_works": "Work",
        "nav_about": "About", "nav_contact": "Contact", "nav_growth": "Growth timeline", "nav_privacy": "Privacy policy",
        "all_games": "Game library",
        "support_title": "Treat Hachiman and Orei to a can of tuna", "support_text": "We want you to simply enjoy the games. Making them, getting them into stores and running servers all cost money, so if you had a good time, a tip is very welcome.", "support_note": "Tipping gives no advantage in any game. You pay on itch.io (PayPal or card) and choose the amount.", "support_btn": "Support us", "support_link": "Support us",
        "footer_studio": "Studio", "footer_follow": "Follow", "line_stickers": "LINE stickers",
        "copyright": "© <span data-year>2026</span> HACHIMAN STUDIO. The Hachiman and Orei characters and the logo belong to Hachiman's Dad.",
        "visits": "<strong data-visits-count></strong> views",
        "close_aria": "Close",
        "st_plays": "Clicks", "st_up": "Like", "st_down": "Dislike", "st_comments": "Comments",
        "cm_title": "Comments", "cm_name": "Nickname (optional)", "cm_body": "Your comment", "cm_send": "Send", "cm_rules": "Comments are public. Please don't include personal details or links.", "cm_review": "Comments appear after I have read them.",
        "crumbs_aria": "Breadcrumb",
        "stage": {"full": "Released", "demo": "Playable demo", "dev": "In development"},
        "mode": {"single": "Single-player", "online": "Online"},
        "news_type": {"notice": "Notice", "release": "Launch", "update": "Update"},
        "studio_news": "Studio",
        "f_stage": "Status", "f_mode": "Mode", "f_genre": "Genre", "f_players": "Players", "f_platforms": "Platforms",
        "f_languages": "Languages", "f_price": "Price", "f_updated": "Last update", "f_date": "Date", "f_game": "Game", "f_type": "Type",
        "all": "All", "filter_aria": "Filter",
        "play": "Play", "intro": "Read more", "not_yet": "Not playable yet",
        "games_empty": "No games match. Try another combination.", "news_empty": "No news here yet.",
        "see_all_games": "See all games", "see_all_news": "See all news", "see_all_works": "See all work", "see_services": "See the services",
        "see_about": "About the studio", "see_growth": "See the growth timeline", "home_btn": "Back to the home page",
        "log_title": "Notices and update log", "log_none": "No notices yet. News about this game will appear here.", "log_older": "Older entries",
        "other_games": "Other games", "toc": "On this page", "facts": "At a glance", "updated": "Last updated", "more_works": "More work",
        "shots": "Screenshots", "prev": "Previous", "next": "Next",
        "examples": "Examples", "step": "Step",
        "role": "My part", "source": "Source code", "highlights": "Highlights", "stack": "Technology", "f_origin": "Origin",
        "work_more": "Details and links", "work_closed": "This project is not public. You are welcome to email about it.", "full_case": "Full case study",
        "similar_lead": "Have a similar need? See “", "similar_tail": "” under Services. Concept consulting is free.",
        "og_alt": "HACHIMAN STUDIO share card: “Original games, and tools built to order.” with Hachiman the orange tabby and Orei the white cat", "shot_of": "Screenshot of {}",
        "filter_cat": "Category", "filter_avail": "Availability",
        "access": {"live": "Ready to use", "demo": "Online demo", "none": "Overview only"},
        "origin": {"own": "Studio project", "partner": "Made with partners", "workplace": "Internal workplace tool", "course": "Course project"},
        "works_empty": "Nothing matches. Try another combination.",
        "work_open": "Read more",
        "email_btn": "Email the studio", "discord_btn": "Report on Discord",
        "mail_subject": "Project or question", "mail_alt": "If the button does nothing, write to ",
        "follow_lead": "Follow the studio: ", "wait_news": "Follow on Discord",
        "growth_label": "What I learned", "start": "The start",
        "duo_alt": "Hachiman, an orange tabby, crouching in front, with Orei, a white cat, sitting beside him and looking up",
        "hug_alt": "Hachiman and Orei cuddling",
        "new_tab": " (opens in a new tab)", "motion_pause": "Pause the animation", "motion_play": "Play the animation",
        "sep": " · ",
    },
}

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
WARNINGS = []


def fail(msg):
    sys.exit("error: " + msg)


def load(name, default=None):
    f = ROOT / "content" / name
    if not f.exists() and default is not None:
        return default
    return json.loads(f.read_text(encoding="utf-8"))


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
    # line endings are normalised, so a Windows checkout and the GitHub Action agree on the hash
    return {a: hashlib.sha1((ROOT / a).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8] for a in ASSETS}


# ---------------------------------------------------------------- content

def load_games():
    """content/games.json without the hidden entries, checked."""
    games = [g for g in load("games.json") if not g.get("hidden")]
    seen = set()
    for g in games:
        gid = g.get("id", "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", gid) or gid in seen or gid == "index":
            fail(f"games.json: bad or duplicate id: {gid!r}")
        seen.add(gid)
        if g["stage"] not in STAGES:
            fail(f"games.json: {gid}: stage must be one of {', '.join(STAGES)}")
        if g["mode"] not in MODES:
            fail(f"games.json: {gid}: mode must be one of {', '.join(MODES)}")
        if g["stage"] != "dev" and not g.get("play"):
            fail(f"games.json: {gid}: a game that can be played needs a link in play")
        if g["stage"] == "dev" and g.get("play"):
            fail(f"games.json: {gid}: stage is dev (not playable yet) but there is a play link")
        for x in ("zh", "en"):
            if not (ROOT / "content/games" / f"{gid}.{x}.html").exists():
                WARNINGS.append(f"no introduction: content/games/{gid}.{x}.html (the page shows the description instead)")
        g["og_image"] = g.get("og_image") or g["cover"]
    return games


def file_hash(path):
    return hashlib.sha1((ROOT / path).read_bytes()).hexdigest()[:12]


def small_of(src, kind="-s", ext=None):
    """The small copy of a picture that tools/make_thumbs.py made (same name with -s, -t or -og), or "".
    A copy of an earlier picture is not used: content/thumbs.json records what each one was made from."""
    p = Path(src)
    copy = p.with_name(p.stem + kind + (ext or p.suffix)).as_posix()
    if not (ROOT / copy).is_file() or not (ROOT / src).is_file():
        return ""
    if load("thumbs.json", {}).get(copy) != file_hash(src):
        WARNINGS.append(f"{copy} was not made from the current {src}: run tools/make_thumbs.py (the full picture is used until then)")
        return ""
    return copy


def load_motion(games):
    """content/motion.json, made by tools/make_motion.py: {game id: what assets/js/alive.js needs to move its cover}.
    The map belongs to one exact picture, so a cover that was replaced stays still until its map is made again."""
    out = {}
    for g in games:
        m = load("motion.json", {}).get(g["id"])
        if not m or not (ROOT / g["cover"]).is_file():    # a missing cover is reported by check_pictures
            continue
        files = [m["map"]] + ([m["bits"]["src"]] if m.get("bits") else [])
        lost = [f for f in files if not (ROOT / f).is_file()]
        if lost:
            WARNINGS.append(f"motion.json: {g['id']}: no such picture: {', '.join(lost)} (the cover stays still)")
            continue
        if hashlib.sha1((ROOT / g["cover"]).read_bytes()).hexdigest()[:12] != m["cover"]:
            WARNINGS.append(f"motion.json: {g['id']}: the cover has changed, run tools/make_motion.py {g['id']} (the cover stays still until then)")
            continue
        stamp = lambda f: f"{f}?v={hashlib.sha1((ROOT / f).read_bytes()).hexdigest()[:8]}"
        m = {k: v for k, v in m.items() if k != "cover"}
        m["map"] = stamp(m["map"])
        if m.get("bits"):
            m["bits"] = {**m["bits"], "src": stamp(m["bits"]["src"])}
        out[g["id"]] = json.dumps(m, separators=(",", ":"))
    return out


def load_news(games):
    """content/news.json, newest first, checked. Entries of hidden games are left out."""
    hidden = {g["id"] for g in load("games.json") if g.get("hidden")}
    ids = {g["id"] for g in games}
    out, seen = [], set()
    for i, n in enumerate(load("news.json")):
        where = f"news.json: {n.get('id') or '#' + str(i + 1)}"
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", n.get("id", "")) or n["id"] in seen:
            fail(f"{where}: bad or duplicate id")
        seen.add(n["id"])
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", n.get("date", "")):
            fail(f"{where}: date must be YYYY-MM-DD")
        if n.get("type") not in NEWS_TYPES:
            fail(f"{where}: type must be one of {', '.join(NEWS_TYPES)}")
        if n.get("game") in hidden:
            continue
        if n.get("game") and n["game"] not in ids:
            fail(f"{where}: there is no game {n['game']!r} in games.json")
        if not (n.get("title") or {}).get("zh"):
            fail(f"{where}: no Chinese title")
        out.append(n)
    # newest first; entries of the same day keep the order of the file
    return sorted(out, key=lambda n: n["date"], reverse=True)


def load_articles(works):
    """content/articles.json, each with the languages that have a text file in content/articles/.
    The page of a work that is hidden, or no longer in works.json, is left out."""
    shown = {w["id"] for w in works if not w.get("hidden")}
    out = []
    for a in load("articles.json", []):
        if a.get("work") and a["work"] not in shown:
            WARNINGS.append(f"articles.json: {a['id']}: work {a['work']!r} is hidden or not in works.json, so its page is not published")
            continue
        a["langs"] = [x for x in ("zh", "en") if (ROOT / "content/articles" / f"{a['id']}.{x}.html").exists()]
        out.append(a)
    return out


def page_of(work_id, articles, lang):
    """Path of a work's own page from the language's root folder, or "" when it has none in this language."""
    return next((a["path"] for a in articles if a["work"] == work_id and lang in a["langs"]), "")


def has_source(w):
    return any("github.com" in link["href"] for link in w["links"])


# ---------------------------------------------------------------- content in one language, ready for the templates

def link_view(link, lang, where):
    return {"label": pick(link["label"], lang, where + " link"), "href": link["href"]}


def news_views(news, games, lang):
    names = {g["id"]: pick(g["short"], lang, f"game {g['id']} short") for g in games}
    ui, out = UI[lang], []
    for n in news:
        where = f"news {n['id']}"
        out.append({
            "id": n["id"], "date": n["date"], "day": n["date"].replace("-", "."), "game": n.get("game") or "",
            "game_label": names.get(n.get("game"), ui["studio_news"]),
            "type": n["type"], "type_label": ui["news_type"][n["type"]],
            "title": pick(n["title"], lang, where + " title"),
            "text": Markup(pick(n.get("text") or {}, lang, where + " text") or ""),
            "items": [Markup(x) for x in (pick(n.get("items") or {}, lang, where + " items") or [])],
            "link": link_view(n["link"], lang, where) if n.get("link") else None,
            "pinned": bool(n.get("pinned")),
        })
    return out


def by_month(news_l, lang):
    """The news views grouped by month, newest first."""
    out = []
    for n in news_l:
        y, m = n["date"][:4], int(n["date"][5:7])
        label = f"{y} 年 {m} 月" if lang == "zh" else f"{MONTHS[m - 1]} {y}"
        if not out or out[-1]["label"] != label:
            out.append({"label": label, "items": []})
        out[-1]["items"].append(n)
    return out


def wall_spans(n):
    """Widths on the home page's picture wall, in twelfths: the big card and two beside it, then full rows."""
    rest = n - 3
    if rest % 3 == 1 and rest >= 4:
        head = [3] * 4
    elif rest % 3 == 2:
        head = [3] * 8 if rest >= 8 else [6] * 2
    else:
        head = []
    return ([8, 4, 4] + head + [4] * max(rest - len(head), 0))[:n]


def game_views(games, news, lang):
    """The games for the library, the home page and the game pages; each carries its own news."""
    ui, out = UI[lang], []
    for g in games:
        where = f"game {g['id']}"
        mine = [n for n in news if n["game"] == g["id"]]
        # A renamed game can use short link labels on its own page.
        # The archive, news IDs, dates and original headlines stay intact.
        labels = g.get("log_titles", {})
        if labels:
            mine = [dict(n, title=pick(labels[n["id"]], lang, where + " log label"))
                    if n["id"] in labels else n for n in mine]
        text = {k: pick(g.get(k) or {}, lang, f"{where} {k}") or "" for k in
                ("title", "short", "tagline", "description", "genre", "players", "platforms", "languages", "price", "before_play")}
        updated = mine[0] if mine else None
        facts = [(ui["f_stage"], ui["stage"][g["stage"]]), (ui["f_mode"], ui["mode"][g["mode"]] + (f"（{text['players']}）" if text["players"] and lang == "zh" else f" ({text['players']})" if text["players"] else "")),
                 (ui["f_genre"], text["genre"]), (ui["f_platforms"], text["platforms"]),
                 (ui["f_languages"], text["languages"]), (ui["f_price"], text["price"])]
        facts += [(pick(f["k"], lang, where + " facts"), pick(f["v"], lang, where + " facts")) for f in g.get("facts", [])]
        out.append({
            **text, "id": g["id"], "path": f"games/{g['id']}.html", "date": g["date"],
            "stage": g["stage"], "stage_label": ui["stage"][g["stage"]], "mode": g["mode"], "mode_label": ui["mode"][g["mode"]],
            "featured": bool(g.get("featured")), "cover": g["cover"], "cover_s": small_of(g["cover"]), "og_image": g["og_image"],
            "cover_alt": pick(g.get("cover_alt") or {}, lang, where + " cover_alt") or text["title"],
            "focus": g.get("focus", "center"), "tone": g["tone"], "motion": g.get("motion", ""),
            "shots": [{"src": lang == "en" and s.get("src_en") or s["src"], "alt": pick(s["alt"], lang, where + " shots")} for s in g.get("shots", [])],
            "play": [link_view(x, lang, where) for x in g.get("play", [])],
            "links": [link_view(x, lang, where) for x in g.get("links", [])],
            "facts": [(k, v) for k, v in facts if v],
            "news": mine, "updated": updated["date"] if updated else "", "updated_day": updated["day"] if updated else "",
        })
    return out


def work_views(site, works, articles, lang):
    """The portfolio for the works page and the home page."""
    ui = UI[lang]
    cats = {c["key"]: pick(c["label"], lang, f"category {c['key']}") for c in site["categories"]}
    out = []
    for w in works:
        if w.get("hidden"):
            continue
        where = f"work {w['id']}"
        out.append({
            "id": w["id"], "date": w["date"], "year": w["year"], "category": w["category"], "category_label": cats.get(w["category"], ""),
            "access": w["access"], "access_label": ui["access"].get(w["access"], ""), "origin_label": ui["origin"][w["origin"]], "source": has_source(w), "featured": bool(w.get("featured")),
            "title": pick(w["title"], lang, where + " title"), "summary": pick(w["summary"], lang, where + " summary"),
            "headline": next((pick(a["card"], lang) for a in articles if a["work"] == w["id"]), ""),
            "growth": pick(w["growth"], lang, where + " growth") or "",
            "cover": w["cover"], "page": page_of(w["id"], articles, lang),
            # What the detail window shows, also written into works.html for works without a page of their own.
            # Not for tools made at work or the school-fair lottery: their details stay in the window only.
            "more": not page_of(w["id"], articles, lang) and w["origin"] != "workplace" and w["id"] != "lottery",
            "role": pick(w["role"], lang, where + " role"), "highlights": pick(w["highlights"], lang, where + " highlights"),
            "stack": w["stack"].get(lang) or w["stack"]["zh"], "note": pick(w.get("note") or {}, lang, where + " note") or "",
            "links": [link_view(link, lang, where) for link in w["links"]],
        })
    return out


def timeline_views(site, works, games, lang):
    """Works, games and milestones by year, newest first, for the growth page."""
    g = site["growth_page"]
    items = [{"kind": "work", "date": w["date"], "title": w["title"], "label": w["category_label"], "text": w["growth"] or w["summary"], "learned": bool(w["growth"]),
              "cover": w["cover"], "href": w["page"] or f"works.html#work-{w['id']}"} for w in works]
    items += [{"kind": "game", "date": x["date"], "title": x["title"], "label": UI[lang]["nav_games"], "text": x["tagline"], "learned": False,
               "cover": x["cover"], "href": x["path"]} for x in games]
    items += [{"kind": "milestone", "date": m["date"], "title": pick(m["title"], lang, "milestone"), "label": "", "text": pick(m["text"], lang, "milestone"),
               "learned": False, "cover": "", "href": ""} for m in g["milestones"]]
    items.sort(key=lambda x: x["date"], reverse=True)
    eras = {e["year"]: e for e in g["eras"]}
    years = []
    for it in items:
        y = it["date"][:4]
        if not years or years[-1]["year"] != y:
            e = eras.get(y, {"title": "", "text": ""})
            years.append({"year": y, "title": pick(e["title"], lang, f"era {y}"), "text": pick(e["text"], lang, f"era {y}"), "entries": []})
        it["month"] = it["date"].replace("-", ".")
        years[-1]["entries"].append(it)
    return years


def script_settings(site):
    """The settings assets/js/site.js reads."""
    return {k: site["settings"].get(k, "") for k in ("email", "goatcounter")}


def data_js(site, works, lang, articles=()):
    """The data behind the detail windows on the works page, and the settings the script needs."""
    out_works = []
    cats = {c["key"]: pick(c["label"], lang) for c in site["categories"]}
    statuses = {s["key"]: pick(s["label"], lang, f"status {s['key']}") for s in site["statuses"]}
    for w in works:
        if w.get("hidden"):
            continue
        where = f"work {w['id']}"
        o = {
            "id": w["id"], "year": w["year"], "category": cats.get(w["category"], ""), "access": UI[lang]["access"].get(w["access"], ""),
            "status": statuses.get(w["status"], w["status"]), "origin": UI[lang]["origin"][w["origin"]],
            "title": pick(w["title"], lang, where + " title"),
            "summary": pick(w["summary"], lang, where + " summary"),
            "role": pick(w["role"], lang, where + " role"),
            "highlights": pick(w["highlights"], lang, where + " highlights"),
            # tech names are usually the same in both languages: an empty English list reuses the Chinese one
            "stack": w["stack"].get(lang) or w["stack"]["zh"],
            "cover": w["cover"],
            "links": [link_view(link, lang, where) for link in w["links"]],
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
    data = {"site": script_settings(site), "works": out_works}
    return ("/* 此檔由 tools/build_site.py 從 content/works.json 與 content/site.json 產生，請勿直接修改。\n"
            "   Generated from content/*.json by tools/build_site.py; do not edit. */\n"
            "window.HS_DATA = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n")


# ---------------------------------------------------------------- schema.org

def organization(site, lang):
    s = site["settings"]
    return {"@type": "Organization", "@id": BASE + "#studio", "name": "HACHIMAN STUDIO", "alternateName": "八萬工作室", "url": BASE,
            "logo": BASE + "assets/img/brand/logo-512.png", "foundingDate": "2026-11",
            "founder": {"@type": "Person", "name": UI[lang]["person"]},
            "sameAs": [s[k] for k in ("github", "threads", "discord", "itch") if s.get(k)]}


def page_ld(site, lang, url, meta):
    nodes = [organization(site, lang),
             {"@type": "WebPage", "url": url, "name": strip_tags(pick(meta["title"], lang)), "description": strip_tags(pick(meta["description"], lang)),
              "inLanguage": "en" if lang == "en" else "zh-Hant", "publisher": {"@id": BASE + "#studio"}}]
    if url == BASE:     # search engines read the site's name from its front page
        nodes.append({"@type": "WebSite", "@id": BASE + "#website", "url": BASE, "name": "八萬工作室", "alternateName": "HACHIMAN STUDIO",
                      "publisher": {"@id": BASE + "#studio"}})
    return nodes


def breadcrumb_ld(lang, *trail):
    """The trail shown at the top of a page: (name, path from this language's root) for each step."""
    root = BASE + ("en/" if lang == "en" else "")
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": name, "item": root + path} for i, (name, path) in enumerate(trail, 1)]}


def game_ld(site, g, lang, url):
    d = {"@type": "VideoGame", "name": g["title"], "url": url, "description": strip_tags(g["description"]),
         "image": BASE + g["og_image"], "genre": g["genre"], "gamePlatform": g["platforms"], "applicationCategory": "Game",
         "playMode": "https://schema.org/" + ("SinglePlayer" if g["mode"] == "single" else "MultiPlayer"),
         "author": organization(site, lang)}
    if g["play"]:
        d["offers"] = {"@type": "Offer", "price": "0", "priceCurrency": "TWD", "url": g["play"][0]["href"]}
    return d


def article_ld(site, art, lang, ui, url, image):
    return {"@type": "Article", "headline": strip_tags(pick(art["title"], lang)), "url": url,
            "description": strip_tags(pick(art["description"], lang)), "image": BASE + image, "dateModified": art["updated"],
            "author": {"@type": "Person", "name": ui["person"]}, "publisher": organization(site, lang), "inLanguage": "en" if lang == "en" else "zh-Hant"}


# ---------------------------------------------------------------- pages

def environment():
    return Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True, undefined=StrictUndefined,
                       keep_trailing_newline=True, trim_blocks=True, lstrip_blocks=True)


SHELVES = ("guides", "wiki", "devlog")


def handbook(games_l, lang):
    available = {g["id"]: g for g in games_l}
    entries = []
    for item in load("handbook.json"):
        game = available.get(item["game"])
        if not game:
            continue
        category = item["section"]
        if category not in SHELVES or not re.fullmatch("[a-z0-9-]+", item["id"]):
            fail("Invalid handbook entry: " + item["id"])
        photo = item["photo"]
        picture = game["shots"][photo - 1] if photo and photo <= len(game["shots"]) else {"src": game["cover"], "alt": game["cover_alt"]}
        entry = {**item, **item[lang], "source_game": game, "picture": picture,
                 "path": f"{category}/{item['id']}.html", "category": UI[lang]["nav_" + category]}
        entries.append(entry)
    if len(set(e["id"] for e in entries)) != len(entries):
        fail("Duplicate handbook slug")
    return entries


def render_pages(site, works, games, news, articles, versions, adsense):
    """Render every page. Returns {file: html}; nothing is written yet."""
    env = environment()
    by_id = {w["id"]: w for w in works}
    out = {}
    for lang in ("zh", "en"):
        ui = UI[lang]
        news_l = news_views(news, games, lang)
        games_l = game_views(games, news_l, lang)
        library = handbook(games_l, lang)
        entries = {e["path"]: e for e in library}
        atlas = load("atlas.json")
        labels = load("atlas_labels.json")
        atlas.update({k: labels[k] for k in ("ingredients", "methods", "axes")})
        for group in ("weapons", "endings", "dishes", "crew", "crops"):
            for row, label in zip(atlas[group], labels[group], strict=True):
                row["en"] = label
        for row, how in zip(atlas["weapons"], labels["how"], strict=True):
            row["how"] = how
        for row, skill in zip(atlas["crew"], labels["skills"], strict=True):
            row["skill_en"] = skill
        for end in atlas["endings"]:
            end["hint"] = {"flash": "用時嚴格少於 40 秒", "door": "用時嚴格少於 18 秒", "zen": "最高存款沒有超過 87 元"}.get(end["id"], end["hint"])
        works_l = work_views(site, works, articles, lang)
        arts = [a for a in articles if lang in a["langs"]]
        stories = [{"id": a["id"], "path": a["path"], "cover": a["cover"], "name": pick(a["name"], lang), "lead": pick(a["card"], lang)} for a in arts]
        jobs = [(name, template, section, site["pages"][key], None, None) for name, template, section, key in PAGES]
        jobs += [(g["path"], "game.html", "games", None, g, None) for g in games_l]
        jobs += [(a["path"], "article.html", "works", None, None, a) for a in arts]
        for shelf in SHELVES:
            title = ui["nav_" + shelf]
            jobs.append((shelf + "/index.html", "shelf.html", shelf,
                         {"title": title + " · " + ui["studio"], "description": site["handbook"][shelf]}, None, None))
        for e in library:
            jobs.append((e["path"], "entry.html", e["section"],
                         {"title": e["title"] + " · " + e["source_game"]["short"] + " · " + ui["studio"],
                          "description": e["lead"]}, None, None))
        if lang == "zh":
            jobs.append(("404.html", "404.html", "", site["pages"]["notfound"], None, None))
        for name, template, section, meta, game, art in jobs:
            # r: back to the site root (assets, demos); p: back to this language's root (other pages)
            p = "../" * name.count("/")
            r = p + ("../" if lang == "en" else "")
            if name == "404.html":  # GitHub Pages shows it at any address, so it links from the root
                p = r = "/"
            path = name[:-len("index.html")] if name.endswith("index.html") else name
            both = art is None or len(art["langs"]) == 2
            url = BASE + ("en/" if lang == "en" else "") + path
            if game:
                # a Chinese game title says nothing about the kind of game, so the genre goes into the tab and search title
                meta = {"title": f"{game['title']}｜{game['genre']}｜八萬工作室" if lang == "zh" else f"{game['title']} | {ui['studio']}",
                        "description": game["description"]}
                og = {"title": game["title"], "description": game["description"], "image": game["og_image"], "type": "website", "alt": game["cover_alt"]}
                ld = [game_ld(site, game, lang, url), breadcrumb_ld(lang, (ui["nav_games"], "games/"), (game["short"], game["path"]))]
            elif art:
                meta = {"title": f"{pick(art['title'], lang)}{'｜' if lang == 'zh' else ' | '}{ui['studio']}", "description": pick(art["description"], lang)}
                og = {"title": strip_tags(pick(art["title"], lang)), "description": strip_tags(meta["description"]),
                      "image": small_of(art["og_image"], "-og", ".jpg") or art["og_image"], "type": "article", "alt": ui["shot_of"].format(pick(art["name"], lang))}
                ld = [article_ld(site, art, lang, ui, url, og["image"]),
                      breadcrumb_ld(lang, (ui["nav_works"], "works.html"), (pick(art["name"], lang), art["path"]))]
            else:
                og = {"title": strip_tags(pick(meta["title"], lang)), "description": strip_tags(pick(meta["description"], lang)),
                      "image": OG_IMAGE[lang], "type": "website", "alt": ui["og_alt"]}
                ld = page_ld(site, lang, url, meta)
                if name == "growth.html":
                    ld.append(breadcrumb_ld(lang, (ui["nav_about"], "about.html"), (ui["nav_growth"], "growth.html")))
            entry = entries.get(name)
            if entry:
                og.update(image=entry["picture"]["src"], alt=entry["picture"]["alt"], type="article")
                ld.append(breadcrumb_ld(lang, (entry["category"], section + "/"), (entry["title"], path)))
                ld.append({"@type": "Article", "headline": entry["title"], "image": BASE + og["image"],
                           "datePublished": entry["date"], "mainEntityOfPage": url,
                           "author": {"@id": BASE + "#studio"}, "publisher": {"@id": BASE + "#studio"}})
            og["card"] = og["image"].endswith("-og.jpg") or og["image"] in OG_IMAGE.values()    # these are all 1200x630
            ctx = {
                "lang": lang, "r": r, "p": p, "ui": ui, "site": site, "c": site, "settings": site["settings"], "base": BASE,
                "path": path, "url": url, "section": section, "both_langs": both, "meta": meta, "og": og,
                "games": games_l, "spans": wall_spans(len(games_l)), "news": news_l, "works": works_l, "game": game, "article": art,
                "work": by_id.get(art["work"]) if art else None,
                # on a stand-alone page the list starts after that page, so each page points to different ones
                "stories": stories, "adsense": adsense,
                # only the works page needs the works; elsewhere base.html writes the few settings into the page
                "data_js": ("assets/js/works.en.js" if lang == "en" else "assets/js/works.js") if name == "works.html" else "",
                "site_data": Markup(json.dumps({"site": script_settings(site)}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")),
                "thumb": lambda src, kind="-s": small_of(src, kind) or src,
                # page content may hold inline HTML (<strong>, <em>, <br>, <a>); it is written by the site owner
                "t": lambda v, _l=lang: Markup(pick(v, _l) or ""),
                "attr": lambda v, _l=lang: strip_tags(pick(v, _l)),
                "asset": lambda a, _r=r: _r + a + "?v=" + versions[a],
                "local": lambda href, _r=r: href if re.match(r"([a-z]+:|/|#)", href) else _r + href,
                "ld_json": Markup(json.dumps({"@context": "https://schema.org", "@graph": ld}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")),
                "months": by_month(news_l, lang) if name == "news/index.html" else [],
                "timeline": timeline_views(site, works_l, games_l, lang) if name == "growth.html" else [],
                "stage_counts": {k: sum(1 for g in games_l if g["stage"] == k) for k in STAGES},
                "mode_counts": {k: sum(1 for g in games_l if g["mode"] == k) for k in MODES},
                "categories": [(c["key"], pick(c["label"], lang), sum(1 for w in works_l if w["category"] == c["key"])) for c in site["categories"]],
                "entry": entry, "library": library, "atlas": atlas, "shelves": SHELVES,
                "body": "", "toc": [],
            }
            if game or art:
                src = ROOT / ("content/games" if game else "content/articles") / f"{game['id'] if game else art['id']}.{lang}.html"
                if src.exists():
                    text = '{% from "macros.html" import fig with context %}' + src.read_text(encoding="utf-8")
                    ctx["body"] = Markup(env.from_string(text).render(**ctx))
                else:
                    ctx["body"] = Markup("<p>{}</p>").format(game["description"])
                ctx["toc"] = [(i, Markup(label)) for i, label in re.findall(r'<h2 id="([\w-]+)">(.*?)</h2>', ctx["body"])]
            out[("en/" if lang == "en" else "") + name] = env.get_template(template).render(**ctx)
    return out


def write_sitemap(site, games, news, articles):
    """sitemap.xml: every page in both languages, dated where a real date is known: the newest news the page
    shows, or its "updated" date (site.json "pages", games.json), whichever is later."""
    newest = news[0]["date"] if news else ""
    last = {}
    for n in news:
        last.setdefault(n.get("game"), n["date"])
    rows = [(n[:-len("index.html")] if n.endswith("index.html") else n,
             max(site["pages"][key].get("updated", ""), newest if s in ("home", "news", "games") else ""))
            for n, _, s, key in PAGES]
    rows += [(f"games/{g['id']}.html", max(g.get("updated", ""), last.get(g["id"], ""))) for g in games]
    active = [e for e in load("handbook.json") if e["game"] in {g["id"] for g in games}]
    rows += [(e["section"] + "/" + e["id"] + ".html", e["date"]) for e in active]
    rows += [(s + "/", max((e["date"] for e in active if e["section"] == s), default="")) for s in SHELVES]
    rows = [(path, max(date, "2026-12-30") if path in ("", "games/", "news/") or path.startswith("games/") else date) for path, date in rows]
    urls = [(BASE + x + p, d) for x in ("", "en/") for p, d in rows]
    urls += [(BASE + ("en/" if x == "en" else "") + a["path"], a["updated"]) for a in articles for x in a["langs"]]
    body = "".join(f"  <url><loc>{u}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>\n" for u, d in urls)
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n")


def write_ads_txt(site):
    """ads.txt for AdSense: written when settings.adsense is a publisher ID, removed when it is not.
    Returns the publisher ID that was written, or ""."""
    pub = (site["settings"].get("adsense") or "").strip()
    if re.fullmatch(r"ca-pub-\d{16}", pub):
        write("ads.txt", f"google.com, {pub[3:]}, DIRECT, f08c47fec0942fa0\n")
        return pub
    if pub:
        WARNINGS.append(f"settings.adsense is not a publisher ID (ca-pub- and 16 digits), ads.txt not written: {pub}")
    if (ROOT / "ads.txt").exists():
        (ROOT / "ads.txt").unlink()
    return ""


def write(name, text):
    dest = ROOT / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- checks

class Links(HTMLParser):
    """Collects what a page links to, and the ids it offers."""
    def __init__(self):
        super().__init__()
        self.refs, self.ids, self.noalt = [], set(), []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        for k in ("href", "src"):
            if a.get(k):
                self.refs.append(a[k])
        if tag == "img" and "alt" not in a:
            self.noalt.append(a.get("src"))


def check_pages(pages):
    """Every link between pages, every picture and every #anchor must exist."""
    seen = {}
    for name, text in pages.items():
        seen[name] = Links()
        seen[name].feed(text)
    errors = []
    for name, found in seen.items():
        errors += [f"{name}: picture without alt: {x}" for x in found.noalt]
        for ref in found.refs:
            if re.match(r"([a-z]+:|//)", ref):
                continue
            target, _, anchor = ref.partition("#")
            target = unquote(target.split("?")[0])
            full = (Path("/") / Path(name).parent / target).as_posix() if target else "/" + name
            parts = []
            for part in full.split("/"):
                if part == "..":
                    if parts:
                        parts.pop()
                elif part not in ("", "."):
                    parts.append(part)
            file = "/".join(parts)
            if target.endswith("/") or target in (".", "./", "..") or not file:
                file = (file + "/" if file else "") + "index.html"
            if file not in pages and not (ROOT / file).is_file():
                errors.append(f"{name}: broken link: {ref}")
            elif anchor and file in seen and anchor not in seen[file].ids and not anchor.startswith("work-"):
                errors.append(f"{name}: no #{anchor} in {file}")
    return errors


def check_examples(site, works, games):
    """The examples of each service must be works or games that are shown on the site."""
    known = {w["id"] for w in works if not w.get("hidden")} | {g["id"] for g in games}
    return [f"site.json: services: {s['id']}: no such work or game: {x}" for s in site["services"]["items"] for x in s["examples"] if x not in known]


def check_pictures(games, works, articles):
    missing = []
    for where, src in ([(f"game {g['id']}", s) for g in games for s in [g["cover"], g["og_image"]] + [x[k] for x in g.get("shots", []) for k in ("src", "src_en") if x.get(k)]]
                       + [(f"work {w['id']}", s) for w in works if not w.get("hidden") for s in [w["cover"]] + (w.get("gallery") or [])]
                       + [(f"article {a['id']}", s) for a in articles for s in (a["cover"], a["og_image"])]):
        if not (ROOT / src).is_file():
            missing.append(f"{where}: no such picture: {src}")
    return missing


def main():
    site, works = load("site.json"), load("works.json")
    ids = [w["id"] for w in works]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        fail("duplicate work id: " + ", ".join(sorted(dup)))
    for w in works:
        if w.get("origin") not in ORIGINS:
            fail(f"works.json: {w['id']}: origin must be one of {', '.join(ORIGINS)}")
    games = load_games()
    motion = load_motion(games)
    for g in games:
        g["motion"] = motion.get(g["id"], "")
    news = load_news(games)
    articles = load_articles(works)
    errors = check_examples(site, works, games) + check_pictures(games, works, articles)
    if errors:
        fail("\n  ".join(["the content does not add up"] + errors))
    write("assets/js/works.js", data_js(site, works, "zh", articles))
    write("assets/js/works.en.js", data_js(site, works, "en", articles))
    versions = asset_versions()
    adsense = write_ads_txt(site)
    pages = render_pages(site, works, games, news, articles, versions, adsense)
    # the detail windows' links are also in works.js, which is not a page: check them as links from the root
    links = "".join(f'<a href="{html.escape(x["href"])}">' for w in works if not w.get("hidden") for x in w["links"])
    errors = check_pages({**pages, "works.json": links})
    if errors:
        fail("\n  ".join(["the pages were not written"] + errors))
    for name, text in pages.items():
        write(name, text)
    # games/ and projects/ hold nothing but built pages: the page of a game or work that was renamed, hidden or removed must not stay online
    for old in [f for d in ("games", "en/games", "projects", "en/projects", *SHELVES, *("en/" + s for s in SHELVES)) for f in (ROOT / d).glob("*.html")]:
        if old.relative_to(ROOT).as_posix() not in pages:
            old.unlink()
            print("removed old page:", old.relative_to(ROOT).as_posix())
    write_sitemap(site, games, news, articles)
    for w in dict.fromkeys(WARNINGS):
        print("warning:", w)
    print(f"{len(pages)} pages, {len(games)} games, {len(news)} news entries, {sum(1 for w in works if not w.get('hidden'))} works")
    print("asset versions:", ", ".join(f"{Path(a).name}={v}" for a, v in versions.items()))


if __name__ == "__main__":
    main()
