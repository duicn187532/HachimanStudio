"""做圖片的小尺寸副本：列表裡的小圖，和作品文章的分享圖。換圖或加圖之後跑一次。

    python -X utf8 tools/make_thumbs.py

需要 Pillow（只有做副本時用到，建置網站不用）。只處理頁面會縮小顯示的圖，原圖不動：

    <名稱>-s.<副檔名>   遊戲圖寬 640、作品圖寬 800
    <名稱>-t.<副檔名>   寬 400，封面的小格縮圖（成長時間線、接案服務的例子）
    <名稱>-og.jpg       1200×630 的分享圖：作品文章的畫面完整放在奶油色底上，不裁切

content/thumbs.json 記著每個副本是用哪一版原圖做的。原圖換過而副本沒重做時，
tools/build_site.py 不用那個副本（改用原圖）並提醒。
"""
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "content/thumbs.json"
CARD = (1200, 630)


def load(name, default=None):
    f = ROOT / "content" / name
    return default if default is not None and not f.exists() else json.loads(f.read_text(encoding="utf-8"))


def wanted():
    """{(picture, kind): width}. Games come first: the home page expects their -s copy to be 640 wide."""
    out = {}
    for g in load("games.json"):
        if g.get("hidden"):
            continue
        out[g["cover"], "-s"], out[g["cover"], "-t"] = 640, 400
        for shot in g.get("shots", []):
            for src in (shot.get("src"), shot.get("src_en")):
                if src:
                    out[src, "-s"] = 640
    works = [w for w in load("works.json") if not w.get("hidden")]
    for w in works:
        if w["cover"]:
            out.setdefault((w["cover"], "-s"), 800)
            out.setdefault((w["cover"], "-t"), 400)
    for a in load("articles.json", []):
        if a.get("work") and a["work"] not in {w["id"] for w in works}:
            continue
        out.setdefault((a["cover"], "-s"), 800)
        out[a["og_image"], "-og"] = CARD[0]
    return out


def opened(path):
    """The picture as RGB; see-through parts get the colour of the cards it sits on."""
    im = Image.open(path).convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", im.size, "#fdfdfc"), im).convert("RGB")


def rounded(size, radius):
    big = Image.new("L", (size[0] * 4, size[1] * 4), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, big.width - 1, big.height - 1), radius * 4, fill=255)
    return big.resize(size, Image.LANCZOS)


def card(im):
    """1200x630: the whole screenshot, not cropped, on cream with a thin frame."""
    scale = min(1120 / im.width, 560 / im.height)
    shot = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    x, y = (CARD[0] - shot.width) // 2, (CARD[1] - shot.height) // 2
    out = Image.new("RGB", CARD, "#f6e7d6")
    frame = (shot.width + 4, shot.height + 4)
    out.paste(Image.new("RGB", frame, "#e2cbb2"), (x - 2, y - 2), rounded(frame, 18))
    out.paste(shot, (x, y), rounded(shot.size, 16))
    return out


def looks_like(im, path):
    """Is the file at path this picture already? (A copy made by hand or by another tool is kept, not rewritten.)"""
    old = opened(path)
    return old.size == im.size and sum(ImageStat.Stat(ImageChops.difference(old, im)).mean) / 3 < 10


def save(im, path):
    if path.suffix == ".webp":
        im.save(path, "WEBP", quality=82, method=6)
    elif path.suffix in (".jpg", ".jpeg"):
        im.save(path, "JPEG", quality=88, optimize=True)
    else:
        im.save(path)


def main():
    old, record, made = load("thumbs.json", {}), {}, []
    for (src, kind), width in wanted().items():
        source = ROOT / src
        if source.suffix.lower() not in (".webp", ".png", ".jpg", ".jpeg") or not source.is_file():
            continue    # drawings (.svg) are small already; a missing picture stops the build
        if kind == "-og" and source.name.endswith("-og.jpg"):
            continue    # already a share card
        p = Path(src)
        copy = p.with_name(p.stem + kind + (".jpg" if kind == "-og" else p.suffix)).as_posix()
        stamp = hashlib.sha1(source.read_bytes()).hexdigest()[:12]
        if old.get(copy) != stamp or not (ROOT / copy).is_file():
            im = opened(source)
            if kind == "-og":
                new = card(im)
            elif im.width > width:
                new = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
            else:
                continue    # the original is small enough
            # an unrecorded file may be right already; once recorded, a changed original always gets a new copy
            if not (copy not in old and (ROOT / copy).is_file() and looks_like(new, ROOT / copy)):
                save(new, ROOT / copy)
                made.append(copy)
        record[copy] = stamp
    RECORD.write_text(json.dumps(dict(sorted(record.items())), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(made))
    print(f"{len(made)} made, {len(record)} recorded in content/thumbs.json")


if __name__ == "__main__":
    main()
