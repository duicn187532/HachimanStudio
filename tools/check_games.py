"""遊戲有更新，官網跟上了嗎？  Has a game changed since the site last wrote about it?

    python3 tools/check_games.py              # 檢查所有已公開的遊戲
    python3 tools/check_games.py --seen ID    # 官網已經寫了這款遊戲的更新，記住它現在的線上版本

每款遊戲在 content/games.json 的 watch 是要看的網址（遊戲本身的網頁，不是商店頁）。遊戲每次重新部署，
網頁裡的檔名或 version.json 會變，所以把這兩個的內容算成一個短代碼，和上次記下的比對就知道有沒有更新。
記錄放在 tools/live_games.json，tools/add_news.py 寫完一則後會自動更新。

會檢查三件事：
1. 線上版本和上次記錄的一樣嗎？不一樣而且之後沒有新消息，就是「遊戲更新了，官網還沒寫」。
2. 「開始玩」的連結打得開嗎？
3. 最新一則消息已經發布到官網了嗎？

結束代碼：0 都跟上了，1 有東西要處理，2 有網址連不上（沒有檢查到）。
"""
import argparse
import datetime
import hashlib
import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "tools/live_games.json"
SITE = "https://hachimanstudio.com/"


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() or default is None else default


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def get(url):
    """(status, content type, body); status 0 when there was no answer."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (link check)", "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, "", b""
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, "", b""


def live_version(url):
    """A short code for what is live at this address now, or "" when it cannot be read."""
    status, _, page = get(url)
    if status != 200:
        return ""
    vstatus, kind, version = get(urljoin(url, "version.json"))
    return hashlib.sha1(page + (version if vstatus == 200 and "json" in kind else b"")).hexdigest()[:12]


def watched(games):
    return [g for g in games if g.get("watch") and g["stage"] != "dev" and not g.get("hidden")]


def mark_seen(game, today=None):
    """Remember the live version of one game. Returns the code, or "" when the page could not be read."""
    code = live_version(game["watch"]) if game.get("watch") else ""
    if code:
        record = read(RECORD, {})
        record[game["id"]] = {"version": code, "date": today or datetime.date.today().isoformat()}
        save(RECORD, dict(sorted(record.items())))
    return code


def main():
    ap = argparse.ArgumentParser(description="檢查遊戲的線上版本，官網有沒有跟上")
    ap.add_argument("--seen", metavar="ID", action="append", default=[], help="記住這款遊戲現在的線上版本（可以寫好幾次）")
    args = ap.parse_args()
    games, news, record = read(ROOT / "content/games.json"), read(ROOT / "content/news.json"), read(RECORD, {})
    by_id = {g["id"]: g for g in games}
    for i in args.seen:
        if i not in by_id:
            sys.exit(f"games.json 裡沒有 {i}")
        code = mark_seen(by_id[i])
        print(f"{i}：" + (f"已記住 {code}" if code else "讀不到線上版本，沒有記錄"))
    if args.seen:
        return 0

    todo, unknown = [], []
    shown = watched(games)
    latest = max(news, key=lambda n: n["date"]) if news else None
    links = sorted({p["href"] for g in games if not g.get("hidden") for p in g.get("play", [])})
    with ThreadPoolExecutor(8) as pool:
        versions = dict(zip([g["id"] for g in shown], pool.map(lambda g: live_version(g["watch"]), shown)))
        statuses = dict(zip(links, pool.map(lambda u: get(u)[0], links)))
        published = pool.submit(get, SITE + "news/").result()

    for g in shown:
        name, code, old = g["short"]["zh"], versions[g["id"]], record.get(g["id"], {})
        newest = max((n["date"] for n in news if n.get("game") == g["id"]), default="")
        if not code:
            unknown.append(f"{name}：讀不到 {g['watch']}")
        elif not old:
            todo.append(f"{name}：還沒有記錄。確認介紹和線上版本一致後，執行 python3 tools/check_games.py --seen {g['id']}")
        elif code == old["version"]:
            print(f"跟上了  {name}（{old['date']} 之後沒有變）")
        elif newest > old["date"]:
            print(f"跟上了  {name}（{newest} 已經寫過）")
            mark_seen(g)
        else:
            todo.append(f"{name}：線上版本變了，官網最新一則是 {newest or '（沒有）'}。用 tools/add_news.py 寫一則；"
                        f"玩家感覺不到的改動就執行 python3 tools/check_games.py --seen {g['id']}")
    for g in games:
        if g["stage"] != "dev" and not g.get("hidden") and not g.get("watch"):
            todo.append(f"{g['short']['zh']}：games.json 沒有 watch，不知道要看哪個網址")
    for url, status in statuses.items():
        if status in (0, 403, 429) or status >= 500:
            unknown.append(f"遊玩連結沒有回應（{status or '連不上'}）：{url}")
        elif status >= 400:
            todo.append(f"遊玩連結壞了（{status}）：{url}")
    if latest:
        if published[0] != 200:
            unknown.append(f"讀不到官網的消息頁（{published[0] or '連不上'}）")
        elif f'id="{latest["id"]}"' not in published[2].decode("utf-8", "replace"):
            todo.append(f"官網還沒發布最新一則：{latest['date']} {latest['title']['zh']}")

    for t in todo:
        print("要處理 ", t)
    for u in unknown:
        print("沒檢查到", u)
    return 1 if todo else 2 if unknown else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
