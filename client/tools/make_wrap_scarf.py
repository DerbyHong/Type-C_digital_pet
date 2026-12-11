"""畫一條「圍在身上」的扁圍巾（給企鵝、河豚這種沒有脖子、身體圓圓的寵物）。

原本的 items/scarf.png 是一個立體的圈圈，疊在圓滾滾的身體上看起來像貼上去的。
這條是正面看過去的扁帶子：中間往下彎（貼著圓身體繞過去），右前方垂下一截。
掛點跟 scarf.png 一樣（帶子正中間 x=16、最上緣 y=2、寬 30），所以 accessories.js 的位置算法不用改。

用法（在 client 資料夾）：python tools/make_wrap_scarf.py
"""
from pathlib import Path
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "assets" / "items" / "scarf-wrap.png"
LINE = (78, 43, 31, 255)
RED, RED_D, WHITE, WHITE_D = (240, 79, 72, 255), (195, 50, 52, 255), (253, 233, 211, 255), (246, 198, 174, 255)

def draw():
    im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    px = im.load()
    fill = set()
    # 帶子：x 1～30，上緣從兩邊的 y=2 彎到中間 y=5，厚 5
    for x in range(1, 31):
        t = (x - 15.5) / 14.5
        top = 2 + round(3 * (1 - t * t))
        for y in range(top, top + 5):
            if x in (1, 30) and y in (top, top + 4):
                continue   # 兩端圓一點
            fill.add((x, y))
    # 打結的地方鼓起來一點
    for x in range(18, 25):
        for y in range(5, 11):
            if (x - 21) ** 2 / 12 + (y - 7.5) ** 2 / 7 <= 1:
                fill.add((x, y))
    # 垂下來的一截：從帶子右前方（x 19～23）往下到 y=19，稍微往右斜
    for y in range(9, 20):
        dx = (y - 6) // 6
        for x in range(19 + dx, 24 + dx):
            fill.add((x, y))
    for (x, y) in fill:
        stripe = ((x + y) // 3) % 2 == 0 if y < 9 else ((y // 3) % 2 == 0)
        shade = y >= 9 and x >= 22 or (y < 9 and y - (2 + round(3 * (1 - ((x - 15.5) / 14.5) ** 2))) >= 3)
        px[x, y] = (RED_D if shade else RED) if stripe else (WHITE_D if shade else WHITE)
    # 流蘇
    for x in range(20, 26, 2):
        px[x + (19 - 6) // 6 - 1, 20] = WHITE_D
    # 外框
    for (x, y) in list(fill):
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in fill and 0 <= nx < 32 and 0 <= ny < 32 and px[nx, ny][3] == 0:
                px[nx, ny] = LINE
    return im

if __name__ == "__main__":
    draw().save(OUT)
    print("寫好了", OUT)
