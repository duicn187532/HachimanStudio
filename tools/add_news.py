"""在官網寫一則消息，並重新產生網站。  Add one entry to the news and rebuild the site.

    python3 tools/add_news.py --game hachiman-farm --type update \
        --title "修好佈告欄" --title-en "Noticeboard fixed" \
        --item "字條再多也關得掉" --item-en "It closes again, however many notes there are"

寫一次，就會同時出現在最新消息頁、首頁、那款遊戲的介紹頁，中英文都有。--item 和 --item-en 可以寫很多次，
順序要一樣。工作室自己的消息（不屬於某款遊戲）就不寫 --game。

    --type update   更新（預設）    release 上線、上架    notice 公告
    --stage         同時改這款遊戲的狀態：dev 試做、demo 試玩、full 正式
    --play          同時設定「開始玩」的網址（從試做變成可以玩的時候）

網站內容不對時會停下來，並把檔案還原。寫完只是改了這個資料夾，還沒有公開：提交並推到 main 才會上線。
"""
import argparse
import datetime
import json
import re
import subprocess
import sys

from check_games import ROOT, mark_seen, read, save

NEWS, GAMES = ROOT / "content/news.json", ROOT / "content/games.json"


def main():
    ap = argparse.ArgumentParser(description="在官網寫一則消息")
    ap.add_argument("--game", default="", help="遊戲代號（content/games.json 的 id）；工作室的消息不寫")
    ap.add_argument("--type", choices=("update", "release", "notice"), default="update")
    ap.add_argument("--date", default=datetime.date.today().isoformat(), help="YYYY-MM-DD，預設今天")
    ap.add_argument("--title", required=True)
    ap.add_argument("--title-en", required=True)
    ap.add_argument("--item", action="append", default=[], help="更新項目，可以寫很多次")
    ap.add_argument("--item-en", action="append", default=[])
    ap.add_argument("--text", default="", help="一段內文")
    ap.add_argument("--text-en", default="")
    ap.add_argument("--link", default="", help="網址")
    ap.add_argument("--link-label", default="")
    ap.add_argument("--link-label-en", default="")
    ap.add_argument("--stage", choices=("dev", "demo", "full"))
    ap.add_argument("--play", default="")
    a = ap.parse_args()

    news, games = read(NEWS), read(GAMES)
    before = NEWS.read_bytes(), GAMES.read_bytes()
    game = next((g for g in games if g["id"] == a.game), None)
    if a.game and not game:
        sys.exit(f"沒有 {a.game} 這款遊戲。games.json 裡有：" + "、".join(g["id"] for g in games))
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.date):
        sys.exit("--date 要寫成 YYYY-MM-DD")
    if len(a.item) != len(a.item_en):
        sys.exit(f"更新項目的中英文數量不同：中文 {len(a.item)} 項，英文 {len(a.item_en)} 項")
    if bool(a.text) != bool(a.text_en):
        sys.exit("內文要中英文都寫")
    if not a.item and not a.text:
        sys.exit("至少要有一個 --item 或一段 --text，讓人知道改了什麼")
    if a.link and not (a.link_label and a.link_label_en):
        sys.exit("連結要有 --link-label 和 --link-label-en")
    if (a.stage or a.play) and not game:
        sys.exit("--stage 和 --play 要和 --game 一起用")

    base = f"{a.game or 'studio'}-{a.date.replace('-', '')}"
    taken, nid, i = {n["id"] for n in news}, base, 2
    while nid in taken:
        nid, i = f"{base}-{i}", i + 1
    entry = {"id": nid, "date": a.date, **({"game": a.game} if a.game else {}), "type": a.type, "title": {"zh": a.title, "en": a.title_en}}
    if a.text:
        entry["text"] = {"zh": a.text, "en": a.text_en}
    if a.item:
        entry["items"] = {"zh": a.item, "en": a.item_en}
    if a.link:
        entry["link"] = {"label": {"zh": a.link_label, "en": a.link_label_en}, "href": a.link}
    save(NEWS, [entry] + news)
    if a.stage or a.play:
        if a.stage:
            game["stage"] = a.stage
        if a.play:
            game["play"] = [{"label": {"zh": "開始玩", "en": "Play"}, "href": a.play}] + game.get("play", [])[1:]
            game["watch"] = game.get("watch") or a.play
        save(GAMES, games)

    done = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "tools/build_site.py")], cwd=ROOT)
    if done.returncode:
        NEWS.write_bytes(before[0])
        GAMES.write_bytes(before[1])
        sys.exit("網站沒有產生成功，已把 news.json 和 games.json 還原")
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    if game and game["stage"] != "dev":
        code = mark_seen(game, a.date)
        print("已記住這款遊戲現在的線上版本" if code else "讀不到線上版本：遊戲上線後執行 python3 tools/check_games.py --seen " + game["id"])
    print("寫好了，還沒有公開。先預覽，再提交；推到 main 會直接上線，推之前要先得到同意。")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
