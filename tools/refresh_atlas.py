"""Local authoring only. Read public gameplay values, never import game code into the site."""
import json
import shutil
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT.parent


def farm(file):
    # Match the shipped demo, not the unreleased game on the development branch.
    return subprocess.check_output(
        ["git", "show", f"cfd9ad850:godot/code/data/{file}.gd"],
        cwd=GAMES / "HachimanFarm", encoding="utf8")


def read(path):
    return (GAMES / path).read_text(encoding="utf8")


def rows(text, key):
    block = text.split(f"const {key} := {{", 1)[1].split("\n}", 1)[0]
    return {k: json.loads(raw) for k, raw in re.findall(r'^\s*"(\w+)": (\{.*\}),', block, re.M)}


def farm_art(name):
    if not re.fullmatch(r"\w+", name):
        raise ValueError(name)
    target = ROOT / "assets/img/handbook" / (name + ".png")
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(subprocess.check_output(
        ["git", "show", "cfd9ad850:godot/assets/img/" + target.name], cwd=GAMES / "HachimanFarm"))
    return target.relative_to(ROOT).as_posix()


def collect():
    allowed = json.loads(re.search(r"const DISHES := (\[.*?\])", farm("demo"))[1])
    food = farm("food")
    recipes = rows(food, "RECIPES")
    dishes = [dict(id=k, image=farm_art(recipes[k]["art"]), **{field: recipes[k][field] for field in ("name", "needs", "price", "kind")})
              for k in allowed]
    crops = [dict(image=farm_art(v["item"]), **{f: v[f] for f in ("name", "days", "seed", "sell")}) for v in rows(food, "CROPS").values()]
    weapons = []
    valley = subprocess.check_output(["git", "show", "776bd77:src/data.js"], cwd=GAMES / "hachiman-tower", encoding="utf8")
    icons = subprocess.check_output(["git", "show", "776bd77:src/icons.js"], cwd=GAMES / "hachiman-tower", encoding="utf8")
    for line in valley.split("export const WTYPE = {")[1].split("\n};")[0].splitlines():
        if "stars:" in line:
            key = re.search(r"icon: '(\w+)'", line)[1]
            icon = next(v for v in icons.splitlines() if v.startswith("  " + key + ": P("))
            paths = re.findall(r'<path d="([A-Za-z0-9 .,-]+)"', icon)
            if len(paths) != 2:
                raise ValueError(key)
            weapons.append(dict(paths=paths, name=re.search("name: '([^']+)'", line)[1],
                                stars=json.loads(re.search(r'stars: (\[.*?\])', line)[1]),
                                tip=re.search("desc: '([^']+)'", line)[1]))
    crew = []
    for entry in read("hachiman-space/dist/data.js").split("export const CHARS = {")[1].split("\n};")[0].split("\n  },"):
        if "role:" in entry:
            row = {k: re.search(k + ": '([^']+)'", entry)[1] for k in ("name", "role", "cat", "tile")}
            row.update({k: int(re.search(r'\b' + k + r': (\d+)', entry)[1]) for k in ("cost", "block", "hp")})
            row["air"] = "air: true" in entry
            row["skill"] = re.search(r"skill: \{.*?name: '([^']+)'", entry)[1]
            card = re.search(r"card: '(card_\w+\.png)'", entry)[1]
            row["image"] = "assets/img/crew/" + card
            dest = ROOT / row["image"]
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(GAMES / "hachiman-space/dist/assets/ui" / card, dest)
            crew.append(row)
    endings = [dict(id=i, win=win == "true", name=n, hint=h) for i, win, n, h in re.findall(
        r"\['(\w+)', (true|false), '([^']+)', '([^']+)'", read("xmas-orbs/wish/rules.js"))]
    sizes = [json.loads(s) for s in re.findall(r"\d+:(\[.*?\])", read("havalon/lib/game.mjs").splitlines()[0])]
    result = dict(crops=crops, dishes=dishes, weapons=weapons, crew=crew, endings=endings, sizes=sizes)
    if [len(v) for v in result.values()] != [5, 12, 9, 20, 12, 6]:
        raise ValueError("Game schema changed, review all tables and translations before publishing")
    return result


if __name__ == "__main__":
    (ROOT / "content/atlas.json").write_text(json.dumps(collect(), ensure_ascii=False, indent=2) + "\n", encoding="utf8")
