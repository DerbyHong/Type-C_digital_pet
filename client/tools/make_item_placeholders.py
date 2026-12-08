"""產生道具與背景的佔位圖（正式圖之後用 AI 美術替換，檔名和尺寸照這裡）。

道具：assets/items/<名稱>.png，32×32 透明背景像素圖，程式會放大 2 倍顯示。
  food 飼料碗、cookie 小餅乾、cake 蛋糕、ball 球：物品本體置中。
  hat 帽子：帽子的「下緣」貼齊圖片最下面一列，左右置中（程式會把下緣放在寵物頭頂）。
  scarf 圍巾：圍巾置中（程式會放在寵物脖子附近）。
背景：assets/backgrounds/<名稱>.png，480×300 像素圖（程式放大鋪滿練習畫面）。
  grass 草原、stars 星空。
"""
import random
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent / "assets"
OUT = "#3B2A20"


def item(name, draw_fn):
    im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(im))
    im.save(ROOT / "items" / f"{name}.png")


def food(d):
    d.ellipse([6, 10, 26, 18], fill="#C98B4B", outline=OUT)  # 飼料堆
    for x, y in [(10, 12), (15, 11), (20, 12), (13, 14), (18, 14)]:
        d.rectangle([x, y, x + 1, y + 1], fill="#7A4A1E")
    d.polygon([(4, 16), (28, 16), (24, 26), (8, 26)], fill="#E64A5A", outline=OUT)  # 碗


def cookie(d):
    d.ellipse([7, 7, 25, 25], fill="#E0A458", outline=OUT)
    for x, y in [(12, 12), (18, 11), (14, 18), (20, 17)]:
        d.rectangle([x, y, x + 2, y + 2], fill="#5A3416")


def cake(d):
    d.rectangle([7, 14, 25, 26], fill="#F6D8A8", outline=OUT)
    d.rectangle([7, 14, 25, 17], fill="#FFB6C8", outline=OUT)
    d.rectangle([15, 7, 16, 13], fill="#FFFFFF", outline=OUT)  # 蠟燭
    d.rectangle([15, 4, 16, 6], fill="#FFC83D")
    d.rectangle([11, 20, 12, 21], fill="#E64A5A"); d.rectangle([20, 20, 21, 21], fill="#E64A5A")


def hat(d):
    d.rectangle([4, 27, 27, 31], fill="#3E6FD8", outline=OUT)  # 帽沿（貼齊最下面）
    d.rectangle([9, 14, 22, 27], fill="#3E6FD8", outline=OUT)
    d.rectangle([9, 23, 22, 25], fill="#FFC83D")


def scarf(d):
    d.rectangle([5, 12, 26, 18], fill="#E64A5A", outline=OUT)
    d.rectangle([18, 18, 23, 27], fill="#E64A5A", outline=OUT)
    for x in range(7, 26, 4):
        d.line([x, 13, x, 17], fill="#FFFFFF")


def ball(d):
    d.ellipse([6, 6, 26, 26], fill="#FFFFFF", outline=OUT)
    d.chord([6, 6, 26, 26], 200, 340, fill="#E64A5A", outline=OUT)
    d.chord([6, 6, 26, 26], 20, 160, fill="#3E6FD8", outline=OUT)


def background(name, top, bottom, extra):
    im = Image.new("RGB", (480, 300))
    d = ImageDraw.Draw(im)
    for y in range(300):
        t = y / 299
        d.line([0, y, 479, y], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    extra(d)
    im.save(ROOT / "backgrounds" / f"{name}.png")


def grass(d):
    d.rectangle([0, 210, 479, 299], fill="#7CC36B")
    rnd = random.Random(1)
    for _ in range(160):
        x, y = rnd.randrange(480), rnd.randrange(215, 300)
        d.line([x, y, x, y - 4], fill="#5AA34B")
    for cx in (60, 300):
        d.ellipse([cx, 40, cx + 70, 70], fill="#FFFFFF"); d.ellipse([cx + 30, 28, cx + 100, 64], fill="#FFFFFF")


def stars(d):
    rnd = random.Random(2)
    for _ in range(120):
        x, y = rnd.randrange(480), rnd.randrange(300)
        d.point([x, y], fill="#FFFFFF" if rnd.random() < 0.7 else "#FFE58A")
    d.ellipse([380, 30, 420, 70], fill="#FFF4C2")
    d.ellipse([392, 26, 432, 66], fill=(24, 28, 70))


if __name__ == "__main__":
    for n, f in [("food", food), ("cookie", cookie), ("cake", cake), ("hat", hat), ("scarf", scarf), ("ball", ball)]:
        item(n, f)
    background("grass", (150, 210, 255), (220, 240, 255), grass)
    background("stars", (12, 14, 40), (40, 44, 100), stars)
