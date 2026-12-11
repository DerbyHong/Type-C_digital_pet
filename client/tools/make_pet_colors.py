"""產生寵物的「換毛色」圖：只改身體的毛色，眼睛、輪廓線、腮紅以外的配件顏色（項圈、雞冠、嘴巴、腳）盡量不動。

用法（在 client 資料夾）：
    python tools/make_pet_colors.py                       # 產生 assets/pets/<寵物>/colors/<顏色>/<階段>/<動作>.png 和 assets/pets/colors.js
    python tools/make_pet_colors.py --preview out_dir     # 另外每種寵物畫一張預覽圖（每列一個階段、每欄一種顏色）

換了寵物原圖後重跑一次就好。想調顏色就改下面的 COLORS。
做法：先挑出「毛」的像素（每種寵物各自用色相／亮度／飽和度判斷），再依照原本的明暗，換成新顏色的深淺。
"""
import argparse
import colorsys
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PETS = ROOT / "assets" / "pets"
STAGES = ["baby", "teen", "adult"]
ACTIONS = ["idle", "walk", "happy", "sleep"]


def is_fur(sp, h, l, s):
    """這個顏色算不算毛（h: 0～360 度，l、s: 0～1）。"""
    if sp == "dog":   # 焦糖色的毛和比較深的耳朵；不含深色輪廓、奶油色的臉和肚子、紅項圈
        return 12 <= h <= 42 and 0.30 <= l <= 0.76 and s >= 0.35
    if sp == "cat":   # 灰色虎斑（幾乎沒有彩度）；不含白腳、粉紅耳朵、綠眼睛、深色輪廓
        return s <= 0.22 and 0.30 <= l <= 0.86
    if sp == "chick":  # 黃色羽毛；不含橘色的嘴巴和腳、紅雞冠
        return 37 <= h <= 60 and 0.45 <= l <= 0.86 and s >= 0.45
    if sp == "penguin":  # 灰藍色的絨毛（幼年）和深藍色的背、頭、翅膀；不含白肚子、橘色嘴巴和腳、深咖啡輪廓
        return 200 <= h <= 290 and s <= 0.35 and 0.22 <= l <= 0.88
    if sp == "pufferfish":  # 黃色的身體；不含奶油色肚子、橘色的鰭、咖啡色斑點、深色輪廓
        return 36 <= h <= 52 and 0.58 <= l <= 0.86 and s >= 0.6
    return False


# 每種寵物原本毛色的平均亮度（換色時以它為中心，保留原本的明暗變化）
SOURCE_L = {"dog": 0.60, "cat": 0.66, "chick": 0.62,
            # 企鵝幼年是淺灰絨毛、長大變深藍，每個階段各自保留深淺；下面 COLORS 的亮度以成熟期為準
            "penguin": {"baby": 0.66, "teen": 0.32, "adult": 0.31}, "pufferfish": 0.72}

# 顏色：(id, 名稱, 色相, 飽和度, 亮度中心, 明暗對比倍數)
COLORS = {
    "dog": [
        ("chocolate", "巧克力", 22, 0.45, 0.40, 1.0),
        ("cream", "奶油", 40, 0.60, 0.80, 0.6),
        ("silver", "銀灰", 215, 0.10, 0.64, 1.0),
        ("pink", "草莓粉", 345, 0.65, 0.74, 0.8),
        ("sky", "天空藍", 205, 0.55, 0.66, 0.9),
    ],
    "cat": [
        ("orange", "橘子", 28, 0.80, 0.62, 1.0),
        ("milktea", "奶茶", 30, 0.38, 0.72, 0.9),
        ("black", "黑貓", 235, 0.10, 0.34, 0.8),
        ("lavender", "薰衣草", 270, 0.38, 0.72, 0.9),
        ("pink", "草莓粉", 345, 0.55, 0.76, 0.9),
    ],
    "chick": [
        ("white", "雪白", 45, 0.30, 0.90, 0.5),
        ("pink", "櫻花粉", 345, 0.70, 0.76, 0.9),
        ("sky", "天空藍", 200, 0.65, 0.70, 0.9),
        ("mint", "薄荷綠", 150, 0.45, 0.68, 0.9),
        ("brown", "可可", 28, 0.55, 0.46, 1.0),
    ],
    "penguin": [
        ("sky", "天空藍", 205, 0.50, 0.45, 1.0),
        ("pink", "草莓粉", 340, 0.50, 0.50, 1.0),
        ("lavender", "薰衣草", 270, 0.35, 0.45, 1.0),
        ("mint", "薄荷綠", 165, 0.40, 0.42, 1.0),
        ("chocolate", "巧克力", 25, 0.40, 0.34, 1.0),
    ],
    "pufferfish": [
        ("pink", "草莓粉", 345, 0.75, 0.78, 1.0),
        ("sky", "天空藍", 200, 0.70, 0.72, 1.0),
        ("mint", "薄荷綠", 155, 0.50, 0.70, 1.0),
        ("lavender", "薰衣草", 270, 0.50, 0.76, 1.0),
        ("white", "雪白", 45, 0.35, 0.90, 0.6),
    ],
}


def chick_tail(h, l, s):
    """成熟期雞的尾巴羽毛有比較深的橘色，顏色跟嘴巴、腳一樣，只能用位置分辨（見 recolor）。"""
    return 24 <= h < 37 and 0.38 <= l <= 0.70 and s >= 0.5


def recolor(img, sp, color, stage=None):
    _, _, hue, sat, lc, contrast = color
    src = img.convert("RGBA")
    px = src.load()
    out = src.copy()
    op = out.load()
    fw = src.width // 2
    hls = {}

    src_l = SOURCE_L[sp]
    if isinstance(src_l, dict):
        lc = lc + src_l[stage] - src_l["adult"]
        src_l = src_l[stage]

    def new_color(l):
        nl = min(0.95, max(0.12, lc + (l - src_l) * contrast))
        nr, ng, nb = colorsys.hls_to_rgb(hue / 360, nl, sat)
        return (round(nr * 255), round(ng * 255), round(nb * 255))

    for fy in range(2):
        for fx in range(2):
            x0, y0 = fx * fw, fy * fw
            # 這一格寵物的範圍（給小雞尾巴用：身體左半邊、腳以上的深橘色算羽毛；嘴巴在右邊、腳在最下面）
            xs, ys = [], []
            for y in range(y0, y0 + fw):
                for x in range(x0, x0 + fw):
                    if px[x, y][3] > 128:
                        xs.append(x); ys.append(y)
            if not xs:
                continue
            left, right, bottom, top = min(xs), max(xs), max(ys), min(ys)
            for y in range(y0, y0 + fw):
                for x in range(x0, x0 + fw):
                    r, g, b, a = px[x, y]
                    if a < 10:
                        continue
                    key = (r, g, b)
                    if key not in hls:
                        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
                        hls[key] = (h * 360, l, s)
                    h, l, s = hls[key]
                    fur = is_fur(sp, h, l, s)
                    if not fur and sp == "chick" and chick_tail(h, l, s):
                        fur = x < left + (right - left) * 0.5 and y < bottom - (bottom - top) * 0.2
                    if fur:
                        op[x, y] = (*new_color(l), a)
    return out


def swatch(color):
    _, _, hue, sat, lc, _ = color
    r, g, b = colorsys.hls_to_rgb(hue / 360, lc, sat)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def build(preview_dir=None):
    manifest = {}
    for sp, colors in COLORS.items():
        manifest[sp] = [{"id": c[0], "name": c[1], "swatch": swatch(c)} for c in colors]
        for c in colors:
            for st in STAGES:
                for ac in ACTIONS:
                    srcf = PETS / sp / st / f"{ac}.png"
                    if not srcf.exists():
                        continue
                    dst = PETS / sp / "colors" / c[0] / st / f"{ac}.png"
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    recolor(Image.open(srcf), sp, c, st).save(dst, optimize=True)
        if preview_dir:
            preview(sp, colors, Path(preview_dir))
    (PETS / "colors.js").write_text(
        "// 由 tools/make_pet_colors.py 產生，不要手改。寵物可以換的毛色（原色不在清單裡，id 用 \"\"）\n"
        "window.PET_COLORS = " + json.dumps(manifest, ensure_ascii=False) + ";\n", encoding="utf-8")


def preview(sp, colors, out_dir, scale=3):
    out_dir.mkdir(parents=True, exist_ok=True)
    F = 64 * scale
    cols = [None] + list(colors)
    sheet = Image.new("RGBA", (len(cols) * F, len(STAGES) * F), (250, 244, 232, 255))
    for j, st in enumerate(STAGES):
        for i, c in enumerate(cols):
            f = PETS / sp / st / "idle.png" if c is None else PETS / sp / "colors" / c[0] / st / "idle.png"
            im = Image.open(f).convert("RGBA")
            fw = im.width // 2
            fr = im.crop((0, 0, fw, fw)).resize((F, F), Image.NEAREST)
            sheet.alpha_composite(fr, (i * F, j * F))
    sheet.save(out_dir / f"colors-{sp}.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview")
    a = ap.parse_args()
    build(a.preview)
    print("完成")
