"""做「會動的主視覺」要用的控制圖。

    python -X utf8 tools/make_motion.py            全部重做
    python -X utf8 tools/make_motion.py jianghu    只做一款

需要 numpy、opencv-python、Pillow（只有做控制圖時用到，建置網站不用）。

每款遊戲在下面寫一個函式，座標都是主圖縮成 1280×720 之後的像素。產生的檔案：
    assets/img/motion/<代號>.webp      控制圖（三格並排，說明在 assets/js/alive.js）
    assets/img/motion/<代號>-bits.webp 飄落物，四格並排，從主圖本身剪下來
    content/motion.json               參數，以及控制圖對應的是哪一張主圖

換了主圖，座標就對不上了。建置時會比對主圖的雜湊值，不一樣就不動，並提醒重做。
"""
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets/img/motion"
CONF = ROOT / "content/motion.json"
W, H = 1280, 720
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


def soft(mask, r):
    return cv2.GaussianBlur(mask.astype(np.float32), (0, 0), r) if r > 0 else mask.astype(np.float32)


def poly(points, grow=0, blur=0):
    """多邊形遮罩（0～1）。grow 往外擴幾個像素，blur 柔邊。"""
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.round(np.array(points, float) * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    if grow:
        m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (grow * 2 + 1, grow * 2 + 1)))
    return soft(m / 255, blur)


def blob(x, y, rx, ry, power=1.0):
    """中間 1、往外漸漸變 0 的橢圓。"""
    d = np.sqrt(((XX - x) / rx) ** 2 + ((YY - y) / ry) ** 2)
    return np.clip(1 - d, 0, 1) ** power


class Motion:
    def __init__(self, name):
        self.name = name
        games = json.loads((ROOT / "content/games.json").read_text(encoding="utf-8"))
        self.cover = ROOT / next(g["cover"] for g in games if g["id"] == name)
        self.dx, self.dy, self.ph, self.glow, self.fog, self.fire, self.hide = (np.zeros((H, W), np.float32) for _ in range(7))

    def _lay(self, mask, dx, dy, ph):
        self.dx = self.dx * (1 - mask) + dx * mask
        self.dy = self.dy * (1 - mask) + dy * mask
        near = mask > 0.004
        self.ph[near] = np.broadcast_to(ph, (H, W))[near] % 1

    def ribbon(self, line, width, amp, phase=0.0, waves=0.6, power=1.3, edge=5):
        """長條的東西（尾巴、衣帶、流蘇）：line 從固定的一端畫到會擺的一端，往旁邊擺，越末端擺越大。"""
        p = np.array(line, float)
        w = np.interp(np.linspace(0, 1, 160), np.linspace(0, 1, len(np.atleast_1d(width))), np.atleast_1d(width))
        seg = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
        s = np.linspace(0, seg[-1], 160)
        q = np.stack([np.interp(s, seg, p[:, 0]), np.interp(s, seg, p[:, 1])], 1)
        for i in (0, 1):                                    # 轉角磨圓，擺起來才不會折
            q[:, i] = np.convolve(np.pad(q[:, i], 8, "edge"), np.ones(17) / 17, "valid")
        tan = np.gradient(q, axis=0)
        tan /= np.maximum(np.hypot(tan[:, 0], tan[:, 1]), 1e-6)[:, None]
        nor = np.stack([tan[:, 1], -tan[:, 0]], 1)
        pad = w.max() + edge * 3 + 4
        x0, y0 = np.maximum(np.floor(q.min(0) - pad), 0).astype(int)
        x1, y1 = np.minimum(np.ceil(q.max(0) + pad), [W, H]).astype(int)
        gx, gy = XX[y0:y1, x0:x1, None], YY[y0:y1, x0:x1, None]
        d = np.hypot(gx - q[:, 0].astype(np.float32), gy - q[:, 1].astype(np.float32))
        i = (d - w.astype(np.float32) * 0.15).argmin(2)
        dist = np.take_along_axis(d, i[..., None], 2)[..., 0]
        t = i / 159.0
        mask = np.zeros((H, W), np.float32)
        mask[y0:y1, x0:x1] = np.clip((w[i] + edge - dist) / (edge * 1.6), 0, 1)
        mask = soft(mask, 2.0)

        def full(part):
            whole = np.zeros((H, W), np.float32)
            whole[y0:y1, x0:x1] = part
            return whole

        a = amp * t ** power
        self._lay(mask, full(soft(a * nor[i, 0], 2)), full(soft(a * nor[i, 1], 2)), full(phase + t * waves))

    def fan(self, points, base, amp, way=(1, 0.25), phase=0.0, waves=0.45, power=1.2, grow=4, blur=5):
        """一叢東西（草、枝葉、下襬）：base 是固定的那一點或那一條線，離它越遠擺越大。"""
        m = poly(points, grow, blur)
        b = np.array(base, float).reshape(-1, 2)
        if len(b) == 1:
            d = np.hypot(XX - b[0, 0], YY - b[0, 1])
        else:
            v = b[1] - b[0]
            k = np.clip(((XX - b[0, 0]) * v[0] + (YY - b[0, 1]) * v[1]) / (v @ v), 0, 1)
            d = np.hypot(XX - b[0, 0] - k * v[0], YY - b[0, 1] - k * v[1])
        inside = poly(points) > 0.5
        t = np.clip(d / max(1.0, float(d[inside].max())), 0, 1)
        a = amp * t ** power
        u = np.array(way, float) / np.hypot(*way)
        self._lay(m, a * u[0], a * u[1], phase + t * waves)

    def drift(self, x, y, rx, ry, dx, dy, phase=0.0):
        """浮在空中的小東西（蝴蝶、花瓣）：整塊一起輕輕移動。周圍要是天空這類平順的底色。"""
        self._lay(np.clip(blob(x, y, rx, ry) * 2.2, 0, 1), dx, dy, phase)

    def plant(self, x, top, base, half, amp, phase):
        """一株菜苗：根不動，葉子擺。"""
        self.fan([(x - half * 0.3, base), (x - half, top + (base - top) * 0.45), (x - half * 0.7, top), (x + half * 0.7, top), (x + half, top + (base - top) * 0.45), (x + half * 0.3, base)],
                 (x, base), amp, (1, 0.12), phase, 0.35, 1.1, 2, 4)

    def pulse(self, x, y, r, amp, phase=0.0):
        """一脹一縮的圓（鼻涕泡泡）：r 是它的半徑，amp 是邊緣移動的像素。"""
        m = np.clip(blob(x, y, r * 1.9, r * 1.9) * 2.2, 0, 1)
        self._lay(m, -(XX - x) / r * amp, -(YY - y) / r * amp, phase)

    def flame(self, x, y, w, h, phase, glow=1.0):
        """燭火：火苗抖動，周圍的光跟著明暗。x、y 是火苗中心，w、h 是它的寬高。"""
        self.fire = np.maximum(self.fire, np.clip(blob(x, y, w * 0.85, h * 0.8) * 2, 0, 1))
        self.light(blob(x, y, w * 3.2, h * 2.4, 1.2), glow, phase)

    def letters(self, box, keep, grow=3):
        """標題字所在的地方：box 裡顏色符合 keep(rgb) 的部分，再往外擴一點（字的外框）。"""
        im = np.asarray(Image.open(self.cover).convert("RGB").resize((W, H), Image.LANCZOS)).astype(np.float32)
        x0, y0, x1, y1 = box
        m = np.zeros((H, W), np.uint8)
        c = im[y0:y1, x0:x1]
        m[y0:y1, x0:x1] = keep(c[..., 0], c[..., 1], c[..., 2])
        return soft(cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (grow * 2 + 1, grow * 2 + 1))), 1.2)

    def still(self, mask, margin=12):
        """這裡和它旁邊都不動（標題字）：旁邊也要停，不然會把字的邊緣拖出來。"""
        near = cv2.dilate((mask > 0.3).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (margin * 2 + 1, margin * 2 + 1)))
        k = 1 - np.clip(soft(near, margin / 2.5), 0, 1)
        self.dx, self.dy, self.fire = self.dx * k, self.dy * k, self.fire * k
        self.fog, self.glow = self.fog * (1 - np.clip(mask, 0, 1)), self.glow * (1 - np.clip(mask, 0, 1))

    def light(self, mask, amount=1.0, phase=None):
        self.glow = np.maximum(self.glow, mask * amount)
        if phase is not None:
            free = (mask > 0.05) & (np.hypot(self.dx, self.dy) < 0.02)
            self.ph[free] = phase

    def save(self, reach, bits=None, **params):
        """reach：控制圖裡最大的擺幅（像素）。"""
        OUT.mkdir(parents=True, exist_ok=True)
        sway = lambda a: np.clip(a / reach * 0.5 + 0.50196, 0, 1)
        cells = [np.dstack([sway(self.dx), sway(self.dy), self.ph]),
                 np.dstack([np.clip(self.glow, 0, 1), np.clip(self.fog, 0, 1), np.clip(self.fire, 0, 1)]),
                 np.dstack([np.clip(self.hide, 0, 1)] * 3)]
        small = [cv2.resize(c.astype(np.float32), (640, 360), interpolation=cv2.INTER_AREA) for c in cells]
        # 先後（藍色）不能在交界處取平均，會變成中間值；用最近的點縮小
        small[0][..., 2] = cv2.resize(self.ph, (640, 360), interpolation=cv2.INTER_NEAREST)
        # 每 4 階取一階再用無損存：檔案小，又不會像有損壓縮那樣把三個色版混在一起（邊緣會裂開）
        sheet = np.clip(np.round(np.hstack(small) * 255 / 4) * 4, 0, 255).astype(np.uint8)
        out = OUT / f"{self.name}.webp"
        Image.fromarray(sheet).save(out, lossless=True, quality=100, method=6)
        conf = json.loads(CONF.read_text(encoding="utf-8")) if CONF.exists() else {}
        entry = {"cover": hashlib.sha1(self.cover.read_bytes()).hexdigest()[:12], "map": f"assets/img/motion/{self.name}.webp", "reach": reach, **params}
        size = out.stat().st_size
        if bits:
            sprites, look = bits
            strip = Image.new("RGBA", (4 * 64, 64))
            for i in range(4):
                strip.paste(sprites[i % len(sprites)], (i * 64, 0))
            f = OUT / f"{self.name}-bits.webp"
            strip.save(f, quality=88, method=6)
            size += f.stat().st_size
            entry["bits"] = {"src": f"assets/img/motion/{self.name}-bits.webp", **look}
        conf[self.name] = entry
        CONF.write_text(json.dumps(dict(sorted(conf.items())), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"{self.name}: {size // 1024} KB")

    def cut(self, box, keep):
        """從主圖剪一小塊當飄落物。keep(rgb) 回傳要留下的地方。"""
        im = np.asarray(Image.open(self.cover).convert("RGB").resize((W, H), Image.LANCZOS)).astype(np.float32)
        x0, y0, x1, y1 = box
        c = im[y0:y1, x0:x1]
        m = (keep(c[..., 0], c[..., 1], c[..., 2])).astype(np.uint8)
        k, lab, st, _ = cv2.connectedComponentsWithStats(m)
        m = (lab == 1 + st[1:, 4].argmax()).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        ys, xs = np.where(m)
        a = soft(m, 0.6)
        fill = cv2.inpaint(np.clip(c, 0, 255).astype(np.uint8), 1 - cv2.erode(m, np.ones((2, 2), np.uint8)), 3, cv2.INPAINT_TELEA)
        rgba = Image.fromarray(np.dstack([fill, np.round(a * 255).astype(np.uint8)])).crop((xs.min() - 1, ys.min() - 1, xs.max() + 2, ys.max() + 2))
        s = 58 / max(rgba.size)
        rgba = rgba.resize((max(1, round(rgba.width * s)), max(1, round(rgba.height * s))), Image.LANCZOS)
        cell = Image.new("RGBA", (64, 64))
        cell.paste(rgba, ((64 - rgba.width) // 2, (64 - rgba.height) // 2))
        return cell


def dot(r, g, b, core=0.16, square=False):
    """會發光的小點（火星、光塵）；square 是像素風的方塊。"""
    y, x = np.mgrid[0:64, 0:64].astype(np.float32)
    if square:
        a = ((abs(x - 31.5) < 20) & (abs(y - 31.5) < 20)).astype(np.float32)
        rgb = np.dstack([np.full_like(a, c) for c in (r, g, b)])
    else:
        d = np.hypot(x - 31.5, y - 31.5) / 31.5
        a = np.clip(1 - d, 0, 1) ** 2 * 0.75 + np.clip(1 - d / core, 0, 1) * 0.5
        hot = np.clip(1 - d / (core * 1.6), 0, 1)[..., None]
        rgb = np.dstack([np.full_like(a, c) for c in (r, g, b)]) * (1 - hot) + 255 * hot
    return Image.fromarray(np.dstack([rgb, np.clip(a, 0, 1) * 255]).round().astype(np.uint8), "RGBA")


def jianghu():
    """霧在山谷裡走，衣帶、尾巴、竹葉和草被風吹，燈籠一明一暗，楓葉飄過去。"""
    m = Motion("jianghu")
    # 八萬
    m.ribbon([(838, 318), (822, 345), (800, 375), (765, 402), (735, 435), (688, 464)], (10, 15, 17, 18, 14, 7), 8.5, phase=0.0, waves=0.8)
    m.ribbon([(812, 326), (788, 344), (770, 362), (767, 384)], (10, 12, 9, 6), 4.5, phase=0.25, waves=0.5)
    m.ribbon([(742, 350), (741, 372), (738, 392), (733, 438)], (5, 7, 10, 15), 5.0, phase=0.45, waves=0.35)
    m.ribbon([(752, 462), (735, 482), (700, 498), (668, 511), (652, 530)], (17, 19, 19, 20, 18), 7.0, phase=0.6, waves=0.5)
    m.fan([(925, 420), (962, 494), (912, 521), (900, 470)], [(905, 440), (900, 520)], 3.2, (1, -0.3), 0.15, 0.4)
    m.fan([(800, 440), (740, 500), (757, 518), (790, 470), (850, 478), (862, 440)], [(800, 420), (870, 420)], 2.6, (1, 0.2), 0.35, 0.4)
    # 歐雷
    m.ribbon([(1163, 386), (1184, 390), (1201, 374), (1202, 352), (1192, 340)], (9, 10, 11, 10, 9), 4.0, phase=0.8, waves=0.5)
    m.ribbon([(1033, 206), (1032, 222), (1031, 240)], (8, 11, 12), 3.0, phase=0.3, waves=0.3)
    # 燈籠和它下面的穗子
    m.fan([(1190, 100), (1172, 130), (1172, 200), (1195, 240), (1218, 240), (1238, 200), (1238, 130), (1216, 100)], (1203, 88), 3.4, (1, 0.05), 0.1, 0.05, 1.0, 3, 3)
    # 竹葉
    m.fan([(596, 0), (596, 60), (640, 58), (668, 128), (722, 104), (760, 60), (812, 52), (800, 0)], [(640, -14), (820, -14)], 5.0, (1, 0.5), 0.0, 0.7, 1.1)
    m.fan([(822, 0), (822, 48), (880, 38), (905, 24), (960, 40), (1000, 30), (1050, 36), (1100, 34), (1100, 0)], [(822, -10), (1100, -10)], 3.2, (1, 0.4), 0.5, 0.7, 1.1)
    # 草
    m.fan([(402, 690), (352, 640), (262, 690), (262, 706), (400, 712)], (404, 706), 4.6, (0.5, 1), 0.2, 0.5)
    m.fan([(392, 690), (392, 634), (446, 630), (420, 690)], (404, 706), 3.4, (1, 0.2), 0.7, 0.4)
    m.fan([(462, 618), (520, 600), (560, 560), (592, 556), (640, 566), (600, 618), (560, 624)], [(520, 626), (600, 624)], 4.0, (1, 0.3), 0.4, 0.6)
    m.fan([(1112, 722), (1112, 690), (1158, 636), (1140, 630), (1072, 690), (1050, 640), (1018, 640), (985, 700), (985, 722)], [(1040, 724), (1110, 724)], 5.0, (1, 0.3), 0.1, 0.6)
    m.fan([(1196, 452), (1206, 430), (1262, 418), (1280, 420), (1280, 452)], [(1240, 456), (1280, 456)], 3.0, (1, 0.3), 0.55, 0.5)
    # 光
    m.light(np.clip(blob(1204, 166, 46, 56) * 2.4, 0, 1), 1.0, 0.1)
    m.light(blob(1204, 170, 210, 220, 1.4), 0.55)
    m.light(poly([(951, 232), (982, 225), (982, 286), (952, 293)], 2, 3), 0.6, 0.62)
    m.light(poly([(925, 243), (940, 240), (940, 300), (925, 304)], 2, 3), 0.3, 0.62)
    # 霧：先畫哪裡會起霧，再扣掉站在霧前面的東西
    fog = np.maximum.reduce([blob(560, 372, 330, 210, 0.7), blob(110, 650, 420, 170, 0.7) * 0.95, blob(330, 330, 270, 190, 0.8) * 0.75,
                             blob(700, 560, 220, 90, 0.8) * 0.5, blob(590, 118, 280, 74, 0.8) * 0.4, blob(60, 330, 260, 260, 1) * 0.4])
    front = np.maximum.reduce([
        poly([(738, 110), (802, 70), (858, 74), (910, 84), (953, 136), (905, 145), (888, 160), (905, 225), (946, 312), (966, 390), (950, 410), (932, 400), (962, 494),
              (912, 522), (884, 562), (866, 640), (890, 668), (832, 678), (826, 640), (792, 636), (796, 556), (757, 519), (738, 500), (760, 430), (764, 340), (795, 310),
              (735, 268), (712, 258), (758, 190), (822, 162), (800, 138)], 0, 1.5),
        poly([(735, 280), (700, 352), (688, 372), (700, 392), (735, 385), (775, 318)], 0, 1.5),
        poly([(676, 378), (708, 408), (700, 412), (522, 592), (515, 590), (680, 392)], 0, 1.2),
        poly([(764, 380), (716, 440), (684, 462), (690, 468), (740, 452), (800, 396), (846, 316), (820, 316)], 0, 1.5),
        poly([(722, 380), (720, 438), (742, 440), (748, 380), (746, 340), (738, 340)], 0, 1.5),
        poly([(762, 440), (736, 478), (700, 488), (662, 498), (646, 525), (656, 541), (690, 520), (742, 500), (764, 470)], 0, 1.5),
        poly([(392, 313), (432, 284), (492, 312), (470, 322), (472, 354), (456, 362), (450, 474), (426, 474), (432, 362), (418, 354), (424, 320)], 0, 1.2),
        poly([(340, 720), (346, 600), (366, 514), (424, 474), (500, 486), (560, 505), (616, 530), (640, 580), (690, 600), (720, 640), (720, 720)], 0, 3),
        poly([(262, 706), (352, 636), (440, 632), (440, 720), (262, 720)], 0, 8) * 0.8,
        np.clip((XX - 880) / 60, 0, 1) * np.clip((YY + 40 - (XX - 880) * -0.45 - 60) / 60, 0, 1),
        np.clip((XX - 940) / 40, 0, 1)])
    title = np.maximum(m.letters((49, 60, 298, 618), lambda r, g, b: (r > 165) & (r > b + 8), 1), poly([(52, 519), (101, 519), (101, 570), (52, 570)], 0, 1))
    m.fog = fog * (1 - np.clip(front, 0, 1)) * (1 - title)
    m.hide = np.clip(np.maximum(soft(cv2.dilate(title, np.ones((5, 5))), 1.5), np.maximum(blob(862, 150, 60, 44) * 3, blob(1100, 205, 34, 34) * 3)), 0, 1)
    red = m.cut((1126, 528, 1262, 604), lambda r, g, b: (r > 120) & (r - g > 62))
    small = m.cut((1238, 382, 1280, 418), lambda r, g, b: (r > 110) & (r - g > 55))
    green = m.cut((654, 130, 694, 162), lambda r, g, b: (g - b > 8) & (r + g + b > 230))
    m.save(9.0, ([red, green, small, green], {"n": 15, "from": [0.35, -0.12, 1.25, 0.55], "way": [-0.05, 0.052, 0.018, 0.012], "look": [9, 15, 11, 40], "show": 0.95}),
           pace=1.55, glow=0.24, fog=[150, 168, 188, 0.62])


def farm():
    """春天的風：尾巴、領巾、紅蘿蔔葉、櫻花樹和前景的花在擺，蝴蝶停在空中，花瓣飄過去。"""
    m = Motion("hachiman-farm")
    # 後面的先畫，前面的蓋上去
    m.fan([(712, 190), (740, 158), (800, 122), (838, 112), (872, 130), (905, 178), (900, 205), (868, 222), (862, 268), (840, 286), (800, 262), (790, 215), (742, 184)],
          (838, 330), 3.2, (1, 0.12), 0.1, 0.5, 1.2)
    m.fan([(368, 372), (380, 335), (428, 312), (470, 322), (512, 350), (508, 372)], [(380, 384), (505, 384)], 2.0, (1, 0.15), 0.6, 0.6)
    for x, top, base, half, ph in ((128, 528, 594, 30, .0), (181, 518, 584, 27, .2), (232, 518, 578, 30, .4), (304, 498, 564, 38, .1), (369, 510, 580, 36, .5), (438, 500, 568, 34, .3), (488, 488, 554, 26, .7)):
        m.plant(x, top, base, half, 3.0, ph)
    for x, top, base, half, ph in ((912, 452, 500, 22, .2), (962, 456, 502, 20, .6), (1000, 578, 606, 24, .4), (504, 598, 628, 26, .8), (412, 608, 626, 22, .5)):
        m.plant(x, top, base, half, 1.8, ph)
    # 八萬
    m.ribbon([(1166, 466), (1176, 448), (1190, 424), (1200, 396), (1206, 370), (1206, 354)], (15, 20, 29, 34, 33, 27), 8.5, phase=0.0, waves=0.35, power=1.5, edge=6)
    m.fan([(985, 226), (930, 196), (912, 178), (940, 156), (985, 140), (1040, 130), (1052, 156), (1100, 168), (1104, 190), (1080, 214), (1068, 236), (1030, 254), (1010, 232)],
          (982, 226), 5.0, (1, 0.35), 0.3, 0.55, 1.1, 3, 4)
    m.fan([(1006, 428), (990, 404), (972, 410), (980, 432), (966, 452), (984, 466), (1002, 446)], (1008, 428), 2.6, (0.6, 1), 0.5, 0.4, 1.1, 2, 3)
    # 歐雷的領巾
    m.ribbon([(752, 424), (734, 419), (714, 412), (697, 404)], (7, 14, 16, 9), 5.5, phase=0.15, waves=0.4, edge=4)
    m.ribbon([(748, 430), (736, 444), (726, 456), (716, 464)], (7, 13, 13, 8), 4.0, phase=0.4, waves=0.4, edge=4)
    # 前景的花
    m.fan([(0, 720), (0, 585), (40, 566), (84, 566), (92, 605), (144, 622), (150, 660), (120, 720)], [(0, 740), (110, 740)], 5.0, (1, 0.3), 0.7, 0.5)
    m.fan([(1112, 720), (1120, 662), (1138, 612), (1190, 606), (1206, 596), (1240, 562), (1280, 556), (1280, 720)], [(1140, 742), (1280, 742)], 5.0, (1, 0.3), 0.2, 0.5)
    # 停在空中的
    m.drift(941, 116, 58, 50, 2.5, 6.0, 0.35)
    for x, y, dx, dy, ph in ((1131, 135, 5, 6, .1), (1215, 182, 6, 4, .5), (1206, 276, 4, 6, .8), (930, 437, 5, 4, .3)):
        m.drift(x, y, 38, 30, dx, dy, ph)
    # 屋裡的燈
    for x, y, rx, ry, ph in ((560, 262, 40, 34, .1), (613, 244, 34, 40, .4), (622, 284, 42, 42, .4), (490, 308, 36, 36, .7), (666, 282, 26, 26, .2), (754, 282, 26, 26, .9)):
        m.light(blob(x, y, rx, ry, 0.8), 0.8, ph)
    m.hide = np.clip(np.maximum.reduce([poly([(40, 60), (120, 20), (360, 20), (590, 130), (580, 215), (505, 280), (380, 294), (200, 294), (110, 280), (36, 180)], 4, 6),
                                        blob(1090, 300, 110, 96) * 3, blob(815, 370, 92, 86) * 3]), 0, 1)
    pink = lambda r, g, b: (r > 205) & (r - g > 14) & (b > 150) & (r - b > 4)
    petals = [m.cut((1108, 112, 1156, 158), pink), m.cut((1192, 164, 1240, 200), pink), m.cut((1184, 258, 1226, 294), pink), m.cut((906, 418, 956, 456), pink)]
    m.save(9.0, (petals, {"n": 20, "from": [0.1, -0.1, 1.3, 0.6], "way": [-0.052, 0.058, 0.02, 0.012], "look": [9, 15, 11, 30], "show": 1}), pace=1.7, glow=0.16)


def gold(r, g, b):
    return (r > 120) & (r > b + 36) & (g > b + 6)


def dungeon():
    """魔法陣和水晶一亮一暗，斗篷、鈴鐺和尾巴輕輕擺，火星往上飄。"""
    m = Motion("haungeon-quest")
    m.ribbon([(430, 462), (352, 482), (292, 520), (250, 568), (230, 624)], (18, 30, 34, 26, 8), 6.0, phase=0.0, waves=0.7)
    m.ribbon([(925, 572), (960, 590), (988, 626), (1007, 688)], (16, 24, 20, 7), 5.5, phase=0.35, waves=0.5)
    m.fan([(172, 462), (140, 520), (120, 572), (148, 600), (196, 580), (206, 480)], [(200, 460), (214, 596)], 3.0, (1, 0.2), 0.6, 0.6)
    m.fan([(816, 418), (820, 372), (852, 344), (892, 350), (926, 388), (928, 436), (862, 450)], (930, 440), 3.4, (0.5, 1), 0.2, 0.4)
    m.fan([(882, 306), (876, 348), (904, 390), (924, 386), (942, 336), (924, 306)], (906, 300), 3.0, (1, 0.1), 0.45, 0.4)
    m.fan([(1152, 236), (1144, 330), (1164, 384), (1200, 384), (1246, 358), (1238, 240), (1200, 208)], (1196, 196), 5.0, (1, 0.05), 0.75, 0.25)
    for x, y, dx, dy, ph in ((859, 190, 4, 4, .1), (828, 278, 4, 5, .4), (843, 316, 5, 3, .7), (1240, 395, 4, 5, .2), (1205, 416, 5, 4, .6), (1254, 314, 4, 5, .9), (884, 145, 5, 3, .3), (1130, 125, 4, 4, .8)):
        m.drift(x, y, 30, 26, dx, dy, ph)
    m.light(np.clip(blob(92, 238, 128, 128) * 1.8, 0, 1), 1.0, 0.1)
    m.light(poly([(0, 590), (40, 556), (76, 590), (90, 640), (140, 640), (170, 700), (170, 720), (0, 720)], 0, 12), 0.95, 0.4)
    m.light(poly([(1226, 560), (1262, 512), (1280, 520), (1280, 590), (1240, 590)], 0, 10), 0.95, 0.75)
    m.light(poly([(1206, 720), (1230, 690), (1280, 664), (1280, 720)], 0, 10), 0.95, 0.55)
    for x, y, r, ph in ((214, 40, 84, .15), (8, 128, 70, .5), (1262, 64, 74, .85), (702, 96, 96, .3)):
        m.light(blob(x, y, r, r, 0.9), 1.0, ph)
    title = m.letters((336, 424, 946, 706), gold, 6)
    m.still(title)
    m.hide = np.clip(np.maximum.reduce([title, blob(690, 230, 130, 100) * 3, blob(330, 270, 90, 70) * 3, blob(1020, 250, 80, 80) * 3]), 0, 1)
    m.save(9.0, ([dot(255, 176, 84), dot(255, 150, 70), dot(190, 130, 255), dot(130, 190, 255)],
                 {"n": 34, "from": [0, 0.35, 1, 1.05], "way": [0.004, -0.05, 0.012, 0.01], "look": [6, 11, 5, 17], "show": 0.9, "light": 1}), pace=1.5, glow=0.42)


def havalon():
    """燭火在跳，旗子輕輕晃；歐雷在王座上睡著，肚子一起一伏，鼻涕泡泡一脹一縮，桌上的肉球印發著光。"""
    m = Motion("havalon")
    m.fan([(86, 0), (86, 146), (148, 208), (202, 150), (202, 0)], [(80, -6), (208, -6)], 3.6, (1, 0.1), 0.0, 0.7, 1.2)
    m.fan([(1084, 0), (1084, 140), (1150, 204), (1220, 146), (1220, 0)], [(1078, -6), (1226, -6)], 3.6, (1, 0.1), 0.5, 0.7, 1.2)
    m.fan([(0, 0), (0, 96), (40, 72), (84, 20), (92, 0)], [(-10, -4), (100, -4)], 2.4, (1, 0.2), 0.3, 0.5)
    m.fan([(1280, 0), (1280, 98), (1244, 64), (1206, 10), (1200, 0)], [(1190, -4), (1290, -4)], 2.4, (1, 0.2), 0.8, 0.5)
    m._lay(np.clip(blob(640, 262, 190, 128, 0.7) * 1.5, 0, 1), 0.0, 2.4, 0.0)      # 睡著的呼吸
    m.pulse(736, 173, 13, 3.4, 0.0)
    for x, y, rx, ry, ph in ((757, 147, 22, 20, .12), (780, 129, 24, 22, .24), (812, 117, 32, 26, .36)):
        m.drift(x, y, rx, ry, 1.5, 4.5, ph)
    m.ribbon([(1094, 606), (1112, 580), (1140, 556), (1172, 536)], (5, 13, 17, 8), 4.0, phase=0.6, waves=0.4)
    m._lay(np.clip(blob(1216, 246, 112, 88, 0.8) * 1.6, 0, 1), 0.0, 2.8, 0.7)       # 夢想著王座的泡泡
    for x, y, w, h, ph in ((229, 146, 16, 26, .1), (261, 124, 18, 30, .4), (297, 146, 16, 26, .7), (292, 239, 12, 18, .2), (310, 227, 13, 22, .55), (334, 239, 12, 18, .9),
                           (994, 146, 16, 26, .3), (1027, 122, 18, 30, .6), (1061, 145, 16, 26, .95), (936, 239, 12, 18, .45), (958, 227, 13, 22, .8), (978, 239, 12, 18, .05)):
        m.flame(x, y, w, h, ph)
    m.light(np.clip(blob(108, 612, 100, 120) * 1.6, 0, 1), 1.0, 0.35)
    m.light(np.clip(blob(635, 652, 215, 62) * 1.8, 0, 1), 0.95, 0.65)
    m.light(np.clip(blob(362, 330, 34, 38) * 2, 0, 1), 1.0, 0.15)
    m.light(np.clip(blob(917, 325, 34, 38) * 2, 0, 1), 1.0, 0.75)
    title = m.letters((424, 366, 864, 568), gold, 6)
    m.still(title, 8)
    m.hide = np.clip(np.maximum.reduce([title, blob(640, 175, 90, 60) * 3, blob(1010, 390, 110, 80) * 3, blob(150, 290, 90, 60) * 3, blob(290, 390, 90, 70) * 3, blob(170, 480, 90, 70) * 3, blob(40, 430, 80, 90) * 3]), 0, 1)
    m.save(9.0, ([dot(255, 206, 120), dot(255, 190, 96), dot(255, 226, 170), dot(255, 206, 120)],
                 {"n": 30, "from": [0, 0.2, 1, 1.0], "way": [0.003, -0.026, 0.014, 0.012], "look": [8, 14, 4, 13], "show": 0.75, "light": 1}), pace=1.35, glow=0.3, fire=4.5)


def guild():
    """壁爐和燭火在跳，八萬的尾巴慢慢擺，旗子和盆栽輕輕晃，火星從壁爐裡飄出來。"""
    m = Motion("guild")
    m.fan([(546, 66), (544, 150), (572, 186), (598, 152), (596, 66)], [(540, 60), (602, 60)], 2.4, (1, 0.1), 0.2, 0.5)
    m.fan([(898, 0), (896, 96), (940, 130), (984, 96), (982, 0)], [(892, -6), (988, -6)], 2.4, (1, 0.1), 0.6, 0.5)
    m.ribbon([(916, 430), (932, 406), (943, 382), (941, 360)], (12, 19, 21, 17), 5.0, phase=0.0, waves=0.35, power=1.4)
    m.fan([(1002, 596), (1040, 572), (1098, 590), (1092, 640), (1046, 690), (1014, 700), (992, 640)], (1092, 650), 3.0, (1, 0.4), 0.4, 0.6)
    m.fan([(0, 200), (40, 204), (46, 250), (40, 306), (0, 312)], (-6, 330), 2.2, (1, 0.3), 0.8, 0.6)
    m.fire = np.maximum(m.fire, poly([(662, 306), (668, 272), (696, 240), (724, 270), (732, 306)], 0, 5))
    m.light(np.clip(blob(696, 282, 170, 130) * 1.5, 0, 1), 1.0, 0.1)
    for x, y, w, h, ph in ((632, 34, 16, 26, .2), (663, 17, 16, 30, .5), (769, 27, 16, 26, .8), (807, 19, 16, 30, .05), (577, 236, 12, 22, .35), (596, 224, 13, 24, .65), (614, 236, 12, 22, .95),
                           (768, 156, 12, 20, .15), (784, 149, 12, 20, .45), (1042, 150, 14, 26, .75), (528, 381, 10, 16, .3), (543, 378, 10, 18, .6), (1262, 442, 18, 34, .9)):
        m.flame(x, y, w, h, ph)
    m.light(np.clip(blob(503, 200, 44, 44) * 1.8, 0, 1), 1.0, 0.25)
    title = np.maximum(m.letters((506, 490, 1000, 612), gold, 4), poly([(528, 630), (982, 630), (982, 704), (528, 704)], 0, 1))
    m.still(title)
    m.hide = np.clip(np.maximum.reduce([title, blob(833, 295, 90, 80) * 3, blob(712, 345, 50, 50) * 3]), 0, 1)
    m.save(9.0, ([dot(255, 186, 74, square=True), dot(255, 140, 50, square=True), dot(255, 214, 120, square=True), dot(255, 160, 60, square=True)],
                 {"n": 16, "from": [0.515, 0.3, 0.575, 0.42], "way": [0.004, -0.045, 0.016, 0.006], "look": [4, 8, 2.5, 4.5], "show": 0.9, "light": 1}), pace=1.4, glow=0.26, fire=5.0)


def valley():
    """風從山谷吹上來：兩條圍巾、草和花在擺，馱著小島的鯨魚慢慢浮沉，瀑布在流，晨霧在走。"""
    m = Motion("valley")
    m._lay(poly([(470, 118), (500, 84), (548, 46), (592, 60), (606, 98), (700, 90), (776, 108), (770, 142), (722, 192), (662, 224), (600, 224), (538, 206), (486, 196)], 4, 16), 1.0, 4.6, 0.3)
    m.fan([(588, 392), (540, 368), (486, 342), (438, 346), (402, 366), (362, 408), (396, 416), (418, 420), (394, 448), (392, 468), (432, 460), (474, 450), (530, 448), (586, 446)],
          (596, 418), 10.0, (0.12, 1), 0.0, 0.85, 1.2, 6, 5)                       # 兩條尾端靠得很近，要當成一整片，分開算會裂
    m.ribbon([(1006, 402), (1046, 412), (1086, 404), (1120, 372), (1160, 346), (1204, 346), (1246, 364)], (10, 21, 25, 27, 28, 31, 30), 10.0, phase=0.15, waves=0.9, edge=6)
    m.fan([(990, 722), (1000, 690), (1060, 660), (1100, 610), (1140, 560), (1172, 540), (1190, 590), (1280, 584), (1280, 722)], [(1010, 742), (1280, 742)], 5.5, (1, 0.3), 0.2, 0.7)
    m.fan([(940, 706), (946, 652), (990, 622), (1034, 626), (1036, 704)], [(944, 716), (1034, 716)], 3.6, (1, 0.2), 0.6, 0.4)
    m.fan([(120, 722), (124, 676), (180, 660), (250, 664), (300, 690), (300, 722)], [(120, 734), (300, 734)], 3.0, (1, 0.2), 0.5, 0.6)
    for pts in ([(154, 338), (178, 338), (186, 412), (160, 412)], [(238, 432), (262, 432), (268, 474), (242, 476)], [(456, 128), (468, 128), (464, 214), (452, 214)], [(480, 128), (490, 128), (488, 196), (478, 196)],
                [(604, 220), (622, 220), (622, 258), (604, 258)], [(1088, 110), (1100, 110), (1100, 196), (1088, 196)], [(1098, 254), (1112, 254), (1112, 306), (1098, 306)]):
        m.fire = np.maximum(m.fire, poly(pts, 1, 2.5))
        m.light(poly(pts, 2, 3), 0.5, 0.4)
    fog = np.maximum.reduce([blob(70, 480, 210, 74, 0.7), blob(60, 640, 190, 62, 0.7), blob(330, 372, 240, 56, 0.8) * 0.8, blob(300, 300, 200, 40, 0.8) * 0.5])
    front = np.maximum(poly([(560, 260), (760, 230), (780, 420), (740, 640), (500, 640), (560, 470)], 0, 4), poly([(300, 590), (480, 505), (560, 470), (520, 540), (300, 600)], 0, 2))
    scarf = np.clip(np.hypot(m.dx, m.dy) * 3, 0, 1) * (XX < 600) * (YY > 330)
    m.fog = fog * (1 - np.clip(front, 0, 1)) * (1 - soft(scarf, 2))
    title = m.letters((30, 20, 450, 194), lambda r, g, b: ((r > 150) & (r > b + 26)) | ((r < 70) & (g < 70) & (b < 90)), 2)
    m.still(title)
    m.hide = np.clip(np.maximum.reduce([title, blob(640, 330, 110, 90) * 3, blob(905, 320, 130, 100) * 3]), 0, 1)
    leaf = m.cut((90, 656, 130, 682), lambda r, g, b: (r > 170) & (r - b > 60))
    m.save(10.0, ([leaf] * 4, {"n": 14, "from": [-0.3, 0.1, 0.8, 0.95], "way": [0.075, 0.012, 0.014, 0.022], "look": [9, 14, 9, 24], "show": 1}), pace=2.0, glow=0.14, fire=-3.0, fog=[232, 239, 246, 0.55])


def space():
    """吸塵器艦隊飄在半空中，碎石和罐罐被吸得晃來晃去；披風和旗子在擺，刀和大鎚的光一亮一暗。"""
    m = Motion("space")
    for x, y, rx, ry, dy, ph in ((812, 180, 128, 84, 4.6, .0), (722, 92, 66, 84, 3.8, .3), (872, 62, 74, 80, 3.8, .6), (1046, 104, 116, 104, 4.2, .15)):
        m._lay(np.clip(blob(x, y, rx, ry, 0.8) * 1.6, 0, 1), 0.8, dy, ph)
    for x, y, dx, dy, ph in ((788, 52, 3, 5, .2), (946, 14, 4, 5, .5), (1130, 42, 4, 5, .8), (640, 128, 3, 4, .4), (964, 197, 3, 5, .7), (834, 284, 3, 4, .1), (1214, 163, 2, 5, .3), (1243, 146, 2, 6, .45)):
        m.drift(x, y, 26, 24, dx, dy, ph)
    m.fan([(640, 548), (560, 536), (470, 556), (400, 602), (370, 640), (424, 652), (424, 700), (520, 694), (590, 640)], (650, 560), 6.0, (0.25, 1), 0.0, 0.7, 1.2)
    m.fan([(484, 214), (528, 226), (556, 262), (500, 272)], [(480, 212), (494, 274)], 3.6, (0.2, 1), 0.4, 0.5)
    m.light(np.clip(blob(866, 246, 96, 44) * 1.6, 0, 1), 1.0, 0.2)
    m.light(np.clip(blob(916, 160, 60, 44) * 1.6, 0, 1), 1.0, 0.6)
    m.light(poly([(704, 624), (858, 570), (862, 584), (706, 640)], 1, 4), 1.0, 0.1)
    m.light(np.clip(blob(1068, 512, 40, 44) * 1.6, 0, 1), 1.0, 0.5)
    m.light(poly([(516, 128), (546, 128), (546, 176), (516, 176)], 2, 8), 0.9, 0.8)
    m.light(np.clip(blob(536, 402, 34, 34) * 1.6, 0, 1), 0.9, 0.35)
    title = poly([(170, 148), (354, 148), (362, 194), (466, 194), (500, 268), (500, 388), (60, 388), (38, 320), (48, 200), (168, 198)], 4, 1)
    m.still(title, 8)
    m.hide = np.clip(np.maximum.reduce([title, blob(700, 470, 150, 130) * 3, blob(960, 440, 130, 120) * 3]), 0, 1)
    m.save(9.0, ([dot(130, 236, 255), dot(255, 214, 130), dot(190, 240, 255), dot(130, 220, 255)],
                 {"n": 30, "from": [0.42, 0.25, 1, 0.95], "way": [0.0, -0.034, 0.012, 0.01], "look": [6, 11, 4, 12], "show": 0.85, "light": 1}), pace=1.5, glow=0.34)


GAMES = {"hachiman-farm": farm, "valley": valley, "haungeon-quest": dungeon, "space": space, "guild": guild, "havalon": havalon, "jianghu": jianghu}

if __name__ == "__main__":
    for name in sys.argv[1:] or GAMES:
        GAMES[name]()
