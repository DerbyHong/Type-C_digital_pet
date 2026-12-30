"""商店商品的開發用佔位圖：企鵝、河豚、年獸、麋鹿（三個階段 × 四個動作）和四張練習背景。
正式美術做好後，用 tools/process_ai_sprites.py 照同樣檔名覆蓋就好，不用改程式。

- 寵物：assets/pets/<penguin|pufferfish>/<baby|teen|adult>/<idle|walk|happy|sleep>.png，2×2 排列，每格 64×64（先畫 32×32 再放大 2 倍）
  河豚不會走路：walk 是原地游動；happy 鼓成一顆有刺的球；sleep 縮小一點、閉眼。
- 背景：assets/backgrounds/<nightmarket|hotspring|snow|beach>.png，480×300
執行：python tools/make_shop_placeholders.py            （已經有正式圖的檔案不會覆蓋，要重畫加 --force）
"""
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent / "assets"
OUTLINE = (59, 42, 32, 255)
SIZES = {"baby": 15, "teen": 22, "adult": 28}
BOB = {"idle": [0, 0, 1, 1], "walk": [0, -1, 0, -1], "happy": [0, -2, -3, -2], "sleep": [0, 0, 1, 1]}


def penguin(d, s, action, f):
    w, h = int(s * 0.8), s
    dx = [-1, 0, 1, 0][f] if action == "walk" else 0
    x0, y0 = 16 - w // 2 + dx, 30 - h + BOB[action][f]
    if action == "sleep":
        y0 += 2
        h -= 2
    # 腳（橘色）
    if action != "sleep":
        lf = f % 2 if action == "walk" else 0
        d.rectangle([x0 + w // 4 - 1, y0 + h - 1 - lf, x0 + w // 4 + 1, y0 + h], fill=(240, 150, 40, 255))
        d.rectangle([x0 + 3 * w // 4 - 1, y0 + h - 1 - (1 - lf if action == "walk" else 0), x0 + 3 * w // 4 + 1, y0 + h], fill=(240, 150, 40, 255))
    d.ellipse([x0, y0, x0 + w - 1, y0 + h - 1], fill=(40, 48, 72, 255), outline=OUTLINE)
    d.ellipse([x0 + w // 4, y0 + h // 4, x0 + w - 2, y0 + h - 2], fill=(250, 250, 245, 255))
    # 翅膀：開心時揮動
    wy = y0 + h // 2 - (2 if action == "happy" and f % 2 else 0)
    d.ellipse([x0 - 1, wy, x0 + 2, wy + h // 3], fill=(30, 36, 56, 255), outline=OUTLINE)
    # 嘴巴、眼睛（面向右邊）
    ey = y0 + h // 4 + 1
    d.polygon([(x0 + w - 2, ey + 2), (x0 + w + 2, ey + 3), (x0 + w - 2, ey + 4)], fill=(240, 150, 40, 255), outline=OUTLINE)
    ex = x0 + int(w * 0.62)
    if action == "sleep" or (action == "idle" and f == 3):
        d.line([ex - 1, ey + 1, ex + 1, ey + 1], fill=OUTLINE)
    elif action == "happy":
        d.point([(ex - 1, ey + 1), (ex, ey), (ex + 1, ey + 1)], fill=OUTLINE)
    else:
        d.rectangle([ex, ey, ex + 1, ey + 1], fill=OUTLINE)
    d.point([(ex - 1, ey + 3)], fill=(240, 120, 120, 255))
    if action == "sleep" and f >= 2:
        d.text((x0 + w - 2, max(0, y0 - 10)), "z", fill=OUTLINE)


def pufferfish(d, s, action, f):
    body, spot = (250, 214, 110, 255), (214, 160, 60, 255)
    puffed = action == "happy"
    r = min(12, s // 2 + 3) if puffed else s // 2 - (2 if action == "sleep" else 0)
    cx = 15 + ([0, 1, 0, -1][f] if action == "walk" else 0)
    cy = (30 - r - 1 if puffed else 30 - s // 2 - 2 + (2 if action == "sleep" else 0)) + BOB[action][f]
    # 尾巴（左邊）、魚鰭
    tail = [(cx - r - 3, cy - 3 - (f % 2)), (cx - r + 1, cy), (cx - r - 3, cy + 3 + (f % 2))]
    d.polygon(tail, fill=spot, outline=OUTLINE)
    if puffed:  # 鼓成一顆有刺的球
        for i in range(12):
            a = i * math.pi / 6 + (f % 2) * 0.2
            d.line([cx + (r - 1) * math.cos(a), cy + (r - 1) * math.sin(a), cx + (r + 2) * math.cos(a), cy + (r + 2) * math.sin(a)], fill=OUTLINE)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=body, outline=OUTLINE)
    else:
        d.ellipse([cx - r, cy - int(r * 0.8), cx + r, cy + int(r * 0.8)], fill=body, outline=OUTLINE)
    d.ellipse([cx - r // 2, cy + 1, cx + r // 2, cy + int(r * 0.7)], fill=(255, 248, 226, 255))
    for sx, sy in [(-r // 2, -r // 3), (0, -r // 2), (-r // 4, -1)]:
        d.point([(cx + sx, cy + sy)], fill=spot)
    fy = cy + (1 if f % 2 else 0)
    d.polygon([(cx - 1, fy), (cx + 2, fy + 2), (cx - 1, fy + 3)], fill=spot, outline=OUTLINE)
    ex, ey = cx + r // 2, cy - r // 3
    if action == "sleep" or (action == "idle" and f == 3):
        d.line([ex - 1, ey + 1, ex + 1, ey + 1], fill=OUTLINE)
    elif puffed:
        d.point([(ex - 1, ey + 1), (ex, ey), (ex + 1, ey + 1)], fill=OUTLINE)
    else:
        d.rectangle([ex, ey, ex + 1, ey + 1], fill=OUTLINE)
    d.point([(cx + r - 1, cy + 1)], fill=OUTLINE)  # 嘴
    if action in ("idle", "walk") and f in (2, 3):  # 吐泡泡
        bx, by = cx + r + 2, cy - 2 - (f - 2) * 3
        d.ellipse([bx, by, bx + 2, by + 2], outline=(90, 160, 220, 255))
    if action == "sleep" and f >= 2:
        d.text((cx + r - 2, max(0, cy - r - 10)), "z", fill=OUTLINE)


def beast(d, s, action, f, body, mane, horn):
    """年獸、麋鹿共用的四腳獸暫代圖。"""
    w, h = int(s * 0.9), int(s * 0.8)
    x0, y0 = 16 - w // 2, 30 - h + BOB[action][f]
    if action != "sleep":
        for i, lx in enumerate((x0 + 2, x0 + w - 5)):
            lift = 1 if action == "walk" and (f + i) % 2 else 0
            d.rectangle([lx, 26 + min(0, BOB[action][f]), lx + 2, 30 - lift + min(0, BOB[action][f])], fill=body, outline=OUTLINE)
    d.ellipse([x0, y0 + h // 3, x0 + w - 3, y0 + h - 1], fill=body, outline=OUTLINE)
    hx = x0 + w // 3
    horn(d, hx + w // 3, y0, s)
    if mane:
        d.ellipse([hx - 2, y0 - 1, x0 + w, y0 + int(h * 0.75)], fill=mane, outline=OUTLINE)
    d.ellipse([hx, y0 + 1, x0 + w, y0 + int(h * 0.7)], fill=body, outline=OUTLINE)
    ex, ey = hx + w // 3, y0 + h // 3
    if action in ("sleep", "happy") or (action == "idle" and f == 2):
        d.line([ex - 1, ey, ex + 1, ey], fill=OUTLINE)
    else:
        d.rectangle([ex, ey - 1, ex + 1, ey], fill=OUTLINE)
    return x0 + w, ey + 2


def nian(d, s, action, f):
    horn = lambda d, x, y, s: d.polygon([(x - 2, y + 2), (x, y - s // 7), (x + 2, y + 2)], fill=(242, 193, 78, 255), outline=OUTLINE)
    beast(d, s, action, f, (78, 168, 170, 255), (242, 154, 62, 255), horn)


def reindeer(d, s, action, f):
    def horn(d, x, y, s):
        if s > SIZES["baby"]:
            for k in (-3, 3):
                d.line([x, y + 2, x + k, y - s // 7], fill=OUTLINE)
                d.point([(x + k + (1 if k > 0 else -1), y - 1)], fill=OUTLINE)
    nx, ny = beast(d, s, action, f, (160, 110, 72, 255), None, horn)
    d.rectangle([nx - 2, ny - 1, nx, ny + 1], fill=(224, 72, 62, 255))


DRAW = {"penguin": penguin, "pufferfish": pufferfish, "nian": nian, "reindeer": reindeer}


def sheet(species, stage, action):
    out = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for f in range(4):
        img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        DRAW[species](ImageDraw.Draw(img), SIZES[stage], action, f)
        out.paste(img, ((f % 2) * 32, (f // 2) * 32))
    return out.resize((128, 128), Image.NEAREST)


def gradient(d, top, bottom, h0, h1, w=480):
    for y in range(h0, h1):
        t = (y - h0) / max(1, h1 - h0 - 1)
        d.line([0, y, w, y], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))


def bg_nightmarket(d, rnd):
    gradient(d, (20, 24, 60), (70, 40, 90), 0, 300)
    for _ in range(40):
        x, y = rnd.randrange(480), rnd.randrange(120)
        d.point([(x, y)], fill=(255, 255, 220))
    d.rectangle([0, 220, 480, 300], fill=(60, 50, 50))
    colors = [(220, 60, 50), (240, 170, 40), (60, 140, 200), (90, 170, 90)]
    for i, x in enumerate(range(10, 480, 95)):
        d.rectangle([x, 160, x + 80, 230], fill=(120, 80, 60), outline=(40, 25, 20))
        d.polygon([(x - 6, 160), (x + 86, 160), (x + 76, 140), (x + 4, 140)], fill=colors[i % 4], outline=(40, 25, 20))
        d.rectangle([x + 8, 190, x + 72, 200], fill=(250, 230, 180))
    d.line([0, 70, 480, 90], fill=(40, 30, 30), width=2)
    for x in range(20, 480, 40):
        y = 70 + x * 20 // 480 + 4
        d.ellipse([x - 9, y, x + 9, y + 22], fill=(230, 50, 40), outline=(120, 20, 20))
        d.rectangle([x - 4, y - 2, x + 4, y], fill=(250, 200, 60))


def bg_hotspring(d, rnd):
    gradient(d, (170, 210, 230), (220, 235, 240), 0, 160)
    d.polygon([(0, 160), (90, 70), (200, 150), (300, 60), (480, 150), (480, 170), (0, 170)], fill=(70, 130, 90))
    d.rectangle([0, 165, 480, 300], fill=(120, 110, 100))
    d.ellipse([40, 185, 440, 290], fill=(150, 200, 190), outline=(90, 80, 70), width=4)
    for x, y in [(30, 180), (420, 190), (200, 270), (300, 175)]:
        d.ellipse([x, y, x + 50, y + 26], fill=(140, 130, 120), outline=(80, 70, 60))
    for _ in range(14):
        x, y = rnd.randrange(80, 400), rnd.randrange(120, 210)
        d.ellipse([x, y, x + 30, y + 16], fill=(245, 245, 245))


def bg_snow(d, rnd):
    gradient(d, (160, 195, 230), (225, 238, 250), 0, 200)
    d.polygon([(0, 200), (120, 110), (230, 190), (350, 100), (480, 190), (480, 210), (0, 210)], fill=(235, 240, 250), outline=(190, 205, 225))
    d.rectangle([0, 205, 480, 300], fill=(248, 250, 255))
    for x in (60, 400):
        for i in range(3):
            d.polygon([(x, 150 + i * 20), (x - 26 + i * 4, 195 + i * 12), (x + 26 - i * 4, 195 + i * 12)], fill=(60, 120, 80))
        d.rectangle([x - 4, 228, x + 4, 240], fill=(110, 80, 50))
    for _ in range(90):
        x, y = rnd.randrange(480), rnd.randrange(300)
        d.ellipse([x, y, x + 3, y + 3], fill=(255, 255, 255))


def bg_beach(d, rnd):
    gradient(d, (110, 190, 240), (200, 235, 250), 0, 140)
    d.ellipse([380, 25, 430, 75], fill=(255, 220, 90))
    gradient(d, (40, 130, 200), (90, 190, 220), 140, 210)
    for y in range(150, 210, 14):
        for x in range(rnd.randrange(20), 480, 60):
            d.line([x, y, x + 20, y], fill=(220, 240, 250))
    d.rectangle([0, 210, 480, 300], fill=(240, 215, 160))
    d.polygon([(0, 215), (120, 205), (260, 214), (400, 204), (480, 212), (480, 222), (0, 222)], fill=(250, 250, 245))
    for x, y in [(60, 260), (300, 280), (420, 250)]:
        d.ellipse([x, y, x + 10, y + 6], fill=(245, 170, 150))


def bg_christmas(d, rnd):
    bg_snow(d, rnd)
    d.polygon([(70, 60), (10, 250), (130, 250)], fill=(50, 120, 80), outline=OUTLINE)
    for x, y in [(70, 100), (55, 150), (85, 170), (40, 215), (75, 225), (105, 220)]:
        d.ellipse([x, y, x + 8, y + 8], fill=rnd.choice([(224, 72, 62), (242, 193, 78), (74, 144, 217)]))


def bg_newyear(d, rnd):
    gradient(d, (250, 214, 170), (255, 240, 214), 0, 300)
    d.rectangle([0, 250, 480, 300], fill=(190, 70, 60))
    for x in (40, 100, 380, 440):
        d.line([x, 0, x, 40], fill=OUTLINE)
        d.ellipse([x - 22, 40, x + 22, 80], fill=(224, 72, 62), outline=OUTLINE)
        d.rectangle([x - 8, 36, x + 8, 41], fill=(242, 193, 78))


BACKGROUNDS = {"christmas": bg_christmas, "newyear": bg_newyear, "nightmarket": bg_nightmarket, "hotspring": bg_hotspring, "snow": bg_snow, "beach": bg_beach}


def save(img, path, force):
    if path.exists() and not force:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return True


def main():
    force = "--force" in sys.argv
    n = 0
    for species in DRAW:
        for stage in SIZES:
            for action in BOB:
                n += save(sheet(species, stage, action), ROOT / "pets" / species / stage / f"{action}.png", force)
    for name, fn in BACKGROUNDS.items():
        img = Image.new("RGBA", (480, 300), (255, 255, 255, 255))
        fn(ImageDraw.Draw(img), random.Random(name))
        n += save(img, ROOT / "backgrounds" / f"{name}.png", force)
    print(f"wrote {n} files")


if __name__ == "__main__":
    main()
