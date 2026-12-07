"""產生開發用的佔位寵物圖（之後換成正式像素美術，只要照同樣檔名覆蓋即可）。

規格：每個動作一張 PNG，2×2 排列 4 格動畫（左上→右上→左下→右下），每格 32×32，透明背景，面向右邊。
路徑：assets/pets/<寵物>/<階段>/<動作>.png；蛋共用 assets/pets/egg/<動作>.png（蛋沒有 walk）。
執行：python tools/make_placeholder_sprites.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "assets" / "pets"
OUTLINE = (59, 42, 32, 255)
SIZES = {"baby": 16, "teen": 22, "adult": 28}
PALETTE = {
    "chick": {"body": (255, 224, 102, 255), "dark": (240, 190, 60, 255), "accent": (240, 138, 36, 255)},
    "cat": {"body": (184, 184, 192, 255), "dark": (130, 130, 142, 255), "accent": (63, 163, 77, 255)},
    "dog": {"body": (198, 138, 78, 255), "dark": (138, 90, 46, 255), "accent": (243, 221, 181, 255)},
}
FRAMES = {
    "idle": [(0, 0), (0, 0), (0, 1), (0, 1)],
    "walk": [(-1, 0), (0, -1), (1, 0), (0, -1)],
    "happy": [(0, 0), (0, -2), (0, -4), (0, -2)],
    "sleep": [(0, 0), (0, 0), (0, 1), (0, 1)],
}


# 蛋殼裂痕（相對蛋左上角的座標），crack1 → crack3 越來越多
CRACKS = [
    [(3, 9), (5, 7), (7, 9), (8, 8)],
    [(8, 8), (10, 10), (12, 8), (13, 9)],
    [(5, 7), (5, 4), (7, 3)],
]


def draw_frame(species, stage, action, f, crack=0):
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    dx, dy = FRAMES[action][f]
    if species == "egg":
        w, h = 16, 20
        x0, y0 = 16 - w // 2 + (dx if action != "walk" else 0), 30 - h + dy
        if action == "happy":
            x0 += [-1, 1, -1, 1][f]
            y0 = 30 - h
        d.ellipse([x0, y0, x0 + w - 1, y0 + h - 1], fill=(255, 244, 214, 255), outline=OUTLINE)
        for sx, sy in [(4, 6), (9, 4), (7, 11), (11, 13)]:
            d.rectangle([x0 + sx, y0 + sy, x0 + sx + 1, y0 + sy + 1], fill=(242, 196, 109, 255))
        for i in range(crack):
            pts = [(x0 + px, y0 + py) for px, py in CRACKS[i]]
            d.line(pts, fill=OUTLINE, width=1)
        if crack == 3 and action == "idle" and f in (1, 3):  # 快孵化時會抖動
            img = img.transform(img.size, Image.AFFINE, (1, 0, 1 if f == 1 else -1, 0, 1, 0))
        if action == "sleep" and f >= 2:
            ImageDraw.Draw(img).text((x0 + w, y0 - 6), "z", fill=OUTLINE)
        return img
    p = PALETTE[species]
    s = SIZES[stage]
    w, h = s, int(s * 0.85)
    x0 = 16 - w // 2 + dx
    y0 = 29 - h + dy
    # 腳
    if action != "sleep":
        lf = 1 if (action == "walk" and f % 2) else 0
        foot = p["accent"] if species == "chick" else p["dark"]
        d.rectangle([x0 + w // 4, y0 + h - 1, x0 + w // 4 + 1, y0 + h + 1 - lf], fill=foot)
        d.rectangle([x0 + 3 * w // 4 - 1, y0 + h - 1, x0 + 3 * w // 4, y0 + h + lf], fill=foot)
    # 耳朵（貓：尖耳；狗：垂耳）
    if species == "cat":
        e = max(3, s // 5)
        for ex in (x0 + w // 4, x0 + 3 * w // 4 - e):
            d.polygon([(ex, y0 + 2), (ex + e, y0 + 2), (ex + e // 2, y0 + 2 - e)], fill=p["body"], outline=OUTLINE)
    body_box = [x0, y0, x0 + w - 1, y0 + h - 1] if action != "sleep" else [x0 - 1, y0 + 2, x0 + w, y0 + h - 1]
    d.ellipse(body_box, fill=p["body"], outline=OUTLINE)
    if species == "dog":
        e = max(3, s // 5)
        d.ellipse([x0 + w // 2 - e, y0 + 1, x0 + w // 2, y0 + 2 + e * 2], fill=p["dark"], outline=OUTLINE)
        d.ellipse([x0 + w - 2 - e * 2, y0 + h // 3, x0 + w - 1, y0 + h // 3 + e + 1], fill=p["accent"])
    if species == "cat":
        for i in range(2):
            d.line([x0 + w // 3 + i * 3, y0 + 1, x0 + w // 3 + i * 3, y0 + 3], fill=p["dark"])
        d.rectangle([x0 + w // 4, y0 + h - 2, x0 + w // 4 + 2, y0 + h - 1], fill=(255, 255, 255, 255))
    if species == "chick":
        d.polygon([(x0 + w - 1, y0 + h // 3), (x0 + w + 2, y0 + h // 3 + 1), (x0 + w - 1, y0 + h // 3 + 3)],
                  fill=p["accent"], outline=OUTLINE)
        d.ellipse([x0 + w // 5, y0 + h // 2, x0 + w // 2, y0 + h - 3], fill=p["dark"])
        if stage == "adult":
            d.rectangle([x0 + w // 2 + 2, y0 - 2, x0 + w // 2 + 6, y0 + 1], fill=(217, 58, 58, 255))
    # 成熟期配件
    if stage == "adult" and species in ("cat", "dog"):
        color = (60, 110, 200, 255) if species == "cat" else (217, 58, 58, 255)
        d.rectangle([x0 + 3, y0 + h // 2, x0 + w - 4, y0 + h // 2 + 1], fill=color)
        if species == "cat":
            d.rectangle([x0 + w // 2, y0 + h // 2 + 2, x0 + w // 2 + 1, y0 + h // 2 + 3], fill=(255, 210, 60, 255))
    # 眼睛（面向右邊）
    ex, ey = x0 + int(w * 0.68), y0 + h // 3 - (0 if action != "sleep" else -2)
    eye = p["accent"] if species == "cat" else OUTLINE
    if action == "sleep" or (action == "idle" and f == 3):
        d.line([ex - 1, ey + 1, ex + 1, ey + 1], fill=OUTLINE)
    elif action == "happy":
        d.point([(ex - 1, ey + 1), (ex, ey), (ex + 1, ey + 1)], fill=OUTLINE)
    else:
        d.rectangle([ex, ey, ex + 1, ey + 1], fill=eye)
    # 臉頰
    d.point([(ex - 2, ey + 3)], fill=(240, 120, 120, 255))
    if action == "happy" and f in (1, 2):
        hx, hy = x0 + w - 2, y0 - 4
        d.point([(hx, hy), (hx + 2, hy), (hx - 1, hy + 1), (hx + 1, hy + 1), (hx + 3, hy + 1), (hx, hy + 2),
                 (hx + 1, hy + 2), (hx + 2, hy + 2), (hx + 1, hy + 3)], fill=(230, 70, 90, 255))
    if action == "sleep" and f >= 2:
        d.text((x0 + w - 2, max(0, y0 - 10)), "z", fill=OUTLINE)
    return img


def sheet(species, stage, action, crack=0):
    out = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for f in range(4):
        out.paste(draw_frame(species, stage, action, f, crack), ((f % 2) * 32, (f // 2) * 32))
    return out


def main():
    for action in ("idle", "happy", "sleep"):
        p = OUT / "egg" / f"{action}.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        sheet("egg", None, action).save(p)
        for crack in (1, 2, 3):
            cp = OUT / "egg" / f"crack{crack}" / f"{action}.png"
            cp.parent.mkdir(parents=True, exist_ok=True)
            sheet("egg", None, action, crack).save(cp)
    for species in PALETTE:
        for stage in SIZES:
            for action in FRAMES:
                p = OUT / species / stage / f"{action}.png"
                p.parent.mkdir(parents=True, exist_ok=True)
                sheet(species, stage, action).save(p)
    # 程式圖示
    icon = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    icon.paste(draw_frame("chick", "baby", "idle", 0).resize((256, 256), Image.NEAREST), (0, 0))
    icon.save(OUT.parent / "icon.png")
    print("done")


if __name__ == "__main__":
    main()
