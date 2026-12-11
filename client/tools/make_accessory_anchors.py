"""產生配件（帽子、圍巾）在每隻寵物、每個階段、每個動作、每一格動畫上的位置。

用法（在 client 資料夾）：
    python tools/make_accessory_anchors.py            # 寫出 assets/pets/accessories.js
    python tools/make_accessory_anchors.py --preview out.png   # 另外畫一張全部戴上配件的檢查圖

下面的 BASE 是人工對著第 1 格量的位置（64×64 格子的像素）：
    hat:   (帽子正中間的 x, 帽子底部壓在頭上的 y, 帽子要多寬)
    scarf: (圍巾正中間的 x, 圍巾上緣（下巴）的 y, 圍巾要多寬)
其他 3 格會自動比對頭的位置往哪裡移（跳起來、走路晃動），算出每一格自己的位置。
換了寵物圖，只要改這張表再跑一次就好。
"""
import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PETS = ROOT / "assets" / "pets"
ITEMS = ROOT / "assets" / "items"
F = 64  # 一格的大小

BASE = {
    "dog": {
        "baby": {"idle": ((33, 39, 22), (34, 49, 16)), "walk": ((34, 39, 22), (35, 49, 16)),
                 "happy": ((33, 42, 22), (34, 51, 16)), "sleep": ((40, 47, 18), (41, 55, 14))},
        "teen": {"idle": ((39, 24, 26), (38, 42, 18)), "walk": ((41, 24, 26), (40, 42, 18)),
                 "happy": ((37, 29, 26), (37, 47, 18)), "sleep": ((44, 33, 24), (45, 51, 16))},
        "adult": {"idle": ((40, 13, 30), (39, 32, 22)), "walk": ((42, 13, 30), (42, 32, 22)),
                  "happy": ((41, 14, 30), (41, 33, 22)), "sleep": ((43, 29, 28), (45, 47, 20))},
    },
    "cat": {
        "baby": {"idle": ((35, 41, 20), (35, 51, 14)), "walk": ((37, 41, 20), (37, 51, 14)),
                 "happy": ((36, 44, 20), (36, 53, 14)), "sleep": ((38, 46, 18), (39, 56, 12))},
        "teen": {"idle": ((39, 26, 26), (40, 43, 18)), "walk": ((40, 26, 26), (40, 43, 18)),
                 "happy": ((39, 31, 26), (40, 48, 18)), "sleep": ((41, 35, 26), (45, 53, 16))},
        "adult": {"idle": ((41, 18, 30), (42, 38, 22)), "walk": ((43, 18, 30), (43, 39, 22)),
                  "happy": ((40, 21, 28), (41, 40, 22)), "sleep": ((45, 30, 30), (49, 52, 18))},
    },
    "chick": {
        "baby": {"idle": ((34, 41, 18), (35, 48, 18)), "walk": ((34, 41, 18), (35, 48, 18)),
                 "happy": ((34, 43, 18), (35, 50, 18)), "sleep": ((36, 47, 16), (39, 55, 16))},
        "teen": {"idle": ((36, 29, 24), (38, 42, 22)), "walk": ((35, 29, 24), (37, 42, 22)),
                 "happy": ((34, 32, 24), (36, 46, 22)), "sleep": ((42, 34, 20), (45, 50, 20))},
        "adult": {"idle": ((40, 19, 28), (43, 42, 24)), "walk": ((44, 19, 28), (46, 42, 24)),
                  "happy": ((42, 22, 26), (44, 45, 22)), "sleep": ((48, 29, 24), (52, 52, 20))},
    },
    "penguin": {
        "baby": {"idle": ((29, 41, 17), (31, 49, 23)), "walk": ((28, 40, 18), (30, 48, 22)), "happy": ((29, 39, 19), (30, 51, 22)), "sleep": ((37, 48, 16), (40, 57, 14))},
        "teen": {"idle": ((28, 30, 23), (32, 43, 26)), "walk": ((28, 30, 24), (30, 42, 28)), "happy": ((29, 28, 26), (31, 46, 29)), "sleep": ((28, 31, 24), (31, 45, 27))},
        "adult": {"idle": ((28, 20, 28), (32, 38, 30)), "walk": ((28, 21, 29), (32, 39, 30)), "happy": ((27, 20, 28), (31, 38, 29)), "sleep": ((27, 21, 28), (32, 39, 30))},
    },
    "pufferfish": {
        "baby": {"idle": ((34, 41, 11), (41, 53, 10)), "walk": ((34, 41, 10), (40, 52, 9)), "happy": ((34, 40, 11), (41, 52, 10)), "sleep": ((34, 45, 11), (39, 53, 10))},
        "teen": {"idle": ((35, 35, 14), (43, 51, 12)), "walk": ((36, 35, 12), (42, 48, 10)), "happy": ((34, 34, 14), (43, 50, 12)), "sleep": ((34, 39, 14), (40, 51, 12))},
        "adult": {"idle": ((36, 33, 15), (45, 49, 13)), "walk": ((36, 31, 14), (44, 46, 12)), "happy": ((36, 33, 15), (45, 48, 13)), "sleep": ((36, 38, 15), (45, 49, 13))},
    },
}

# 有些寵物用自己的配件圖（掛點跟原本的圖一樣）：企鵝用扁的「圍在身上」圍巾（tools/make_wrap_scarf.py）；河豚戴水手帽、打領結（生圖 I7、I8）
IMAGES = {"penguin": {"scarf": "scarf-wrap.png"}, "pufferfish": {"hat": "hat-fish.png", "scarf": "scarf-fish.png"}}


def frames(img):
    fw = img.width // 2
    out = []
    for i in range(4):
        fr = img.crop(((i % 2) * fw, (i // 2) * fw, (i % 2) * fw + fw, (i // 2) * fw + fw))
        out.append(fr.resize((F, F), Image.NEAREST) if fw != F else fr)
    return out


def alpha(fr):
    a = fr.split()[3].load()
    return [[a[x, y] > 20 for x in range(F)] for y in range(F)]


def shift(ref, cur, box, r=8):
    """找出 box 範圍（頭）在 cur 這一格往哪裡移了 (dx, dy)：比較哪個位移最像。"""
    x0, y0, x1, y1 = box
    best, bd = None, (0, 0)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            diff = 0
            for y in range(y0, y1):
                yy = y + dy
                for x in range(x0, x1):
                    xx = x + dx
                    c = cur[yy][xx] if 0 <= yy < F and 0 <= xx < F else False
                    diff += ref[y][x] != c
            score = diff + 0.05 * (abs(dx) + abs(dy))  # 一樣像時選移最少的
            if best is None or score < best:
                best, bd = score, (dx, dy)
    return bd


def build():
    data = {}
    for sp, stages in BASE.items():
        for st, actions in stages.items():
            for ac, (hat, scarf) in actions.items():
                img = Image.open(PETS / sp / st / f"{ac}.png").convert("RGBA")
                frs = [alpha(f) for f in frames(img)]
                hx, hy, hw = hat
                # 頭的範圍：帽子位置附近（寬一點、高一點）
                box = (max(0, hx - hw // 2 - 2), max(0, hy - 14), min(F, hx + hw // 2 + 2), min(F, scarf[1] + 2))
                per = {"hat": [], "scarf": []}
                for fi in range(4):
                    dx, dy = (0, 0) if fi == 0 else shift(frs[0], frs[fi], box)
                    per["hat"].append([round((hx + dx) / F, 4), round((hy + dy) / F, 4), round(hw / F, 4)])
                    sx, sy, sw = scarf
                    per["scarf"].append([round((sx + dx) / F, 4), round((sy + dy) / F, 4), round(sw / F, 4)])
                data.setdefault(sp, {}).setdefault(st, {})[ac] = per
    return data


# 配件圖本身的「掛點」（32×32 圖裡）：帽子 = 帽子圓頂的中間、最底下；圍巾 = 圈圈的中間、最上緣
ITEM_ANCHOR = {"hat": (13, 30, 23), "scarf": (16, 2, 30)}  # (x, y, 內容寬)


def place(item_img, anchor, kind, scale):
    """回傳 (貼上的圖, 左上角座標)：跟 pet.js 用同一套算法。"""
    ax, ay, aw = ITEM_ANCHOR[kind]
    x, y, w = anchor
    size = w * F * scale * 32 / aw
    im = item_img.resize((max(1, round(size)), max(1, round(size))), Image.NEAREST)
    k = size / 32
    return im, (round(x * F * scale - ax * k), round(y * F * scale - ay * k))


def preview(data, out):
    S = 2
    def item(sp, kind):
        return Image.open(ITEMS / IMAGES.get(sp, {}).get(kind, kind + ".png")).convert("RGBA")
    rows = [(sp, st, ac) for sp in data for st in data[sp] for ac in data[sp][st]]
    sheet = Image.new("RGBA", (4 * (4 * F * S + 10), (len(rows) + 3) // 4 * (F + 16) * S), (60, 90, 200, 255))
    for i, (sp, st, ac) in enumerate(rows):
        img = Image.open(PETS / sp / st / f"{ac}.png").convert("RGBA")
        for fi, fr in enumerate(frames(img)):
            M = 16 * S  # 上面留空間給帽子
            cell = Image.new("RGBA", (F * S, F * S + M), (0, 0, 0, 0))
            cell.alpha_composite(fr.resize((F * S, F * S), Image.NEAREST), (0, M))
            for kind in ("scarf", "hat"):
                it = item(sp, kind)
                im, (px, py) = place(it, data[sp][st][ac][kind][fi], kind, S)
                layer = Image.new("RGBA", cell.size, (0, 0, 0, 0))
                layer.paste(im, (px, py + M))
                cell.alpha_composite(layer)
            col, row = i % 4, i // 4
            sheet.alpha_composite(cell, (col * (4 * F * S + 10) + fi * F * S, row * (F + 16) * S))
    sheet.save(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview")
    a = ap.parse_args()
    d = build()
    out = PETS / "accessories.js"
    out.write_text("// 由 tools/make_accessory_anchors.py 產生，不要手改。每格：[x, y, 寬]（0～1，以一格的大小為單位）\n"
                   "window.PET_ACCESSORIES = " + json.dumps(d, separators=(",", ":")) + ";\n"
                   "window.PET_ACCESSORY_IMAGES = " + json.dumps(IMAGES, separators=(",", ":")) + ";\n", encoding="utf-8")
    print("寫好了", out)
    if a.preview:
        preview(d, a.preview)
