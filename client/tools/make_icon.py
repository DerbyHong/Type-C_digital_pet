"""用小雞幼年期待機圖的第一格，產生程式和安裝檔的圖示（assets/icon.png、assets/icon.ico）。
換了小雞的圖之後重新執行一次：python tools/make_icon.py
"""
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parent.parent / "assets"


def main():
    sheet = Image.open(ASSETS / "pets" / "chick" / "baby" / "idle.png").convert("RGBA")
    fw, fh = sheet.width // 2, sheet.height // 2
    frame = sheet.crop((0, 0, fw, fh))
    l, t, r, b = frame.getbbox()
    side = max(r - l, b - t) + 4  # 四周留一點空白
    cx, cy = (l + r) // 2, (t + b) // 2
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(frame.crop((cx - side // 2, cy - side // 2, cx - side // 2 + side, cy - side // 2 + side)), (0, 0))
    scale = max(1, 256 // side)
    big = square.resize((side * scale, side * scale), Image.NEAREST)
    icon = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    icon.paste(big, ((256 - big.width) // 2, (256 - big.height) // 2))
    icon.save(ASSETS / "icon.png")
    icon.save(ASSETS / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icon.png / icon.ico 已更新")


if __name__ == "__main__":
    main()
