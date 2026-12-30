"""金幣與商店。
- 金幣和經驗值（飼料）分開算：每打對 1 個單位（中文 1 字／英文 1 單字，注音模式的標點也算）得 1 枚金幣，
  被反作弊擋下來的那幾分鐘不算；完成限時任務另外有金幣。
- 用金幣可以買新寵物（企鵝、河豚）和練習背景。買到的寵物以一顆蛋放進寵物相簿，馬上可以「叫出來」養。
- 買到的背景不用等級就能用。
- 節慶商品（有 sale_price）每年在 sale_months 那幾個月特價，其他月份還是買得到，用原價 price。
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import PetAlbum, Purchase, User

COINS_PER_UNIT = 1

WINTER, DRAGON_BOAT = (12, 1, 2), (5, 6)  # 特價月份：聖誕節～元宵節、端午節
TAIWAN = timezone(timedelta(hours=8))  # 台灣沒有日光節約時間；不靠 NAS 容器的時區設定

# kind：pet 寵物（species 是寵物種類）、bg 練習背景（學生端 assets/backgrounds/<id>.png）
ITEMS = [
    {"id": "pet-penguin", "kind": "pet", "species": "penguin", "name": "企鵝", "price": 2000,
     "desc": "搖搖擺擺走路的企鵝，會從一顆蛋開始長大。"},
    {"id": "pet-pufferfish", "kind": "pet", "species": "pufferfish", "name": "河豚", "price": 2000,
     "desc": "在原地漂浮、吐泡泡，開心時會鼓成一顆球。"},
    {"id": "bg-nightmarket", "kind": "bg", "bg": "nightmarket", "name": "夜市", "price": 300, "desc": "熱鬧的夜市燈籠和小吃攤。"},
    {"id": "bg-hotspring", "kind": "bg", "bg": "hotspring", "name": "北投溫泉", "price": 300, "desc": "冒著白煙的溫泉。"},
    {"id": "bg-snow", "kind": "bg", "bg": "snow", "name": "雪地", "price": 300, "desc": "白白的雪地和雪花。"},
    {"id": "bg-beach", "kind": "bg", "bg": "beach", "name": "海邊", "price": 300, "desc": "藍藍的海和沙灘。"},
    {"id": "pet-nian", "kind": "pet", "species": "nian", "name": "年獸", "price": 2000, "sale_price": 1200,
     "desc": "傳說中過年才會出現的小怪獸，其實很怕鞭炮。"},
    {"id": "pet-reindeer", "kind": "pet", "species": "reindeer", "name": "聖誕麋鹿", "price": 2000, "sale_price": 1200,
     "desc": "紅鼻子的小麋鹿，長大會長出漂亮的鹿角。"},
    {"id": "bg-christmas", "kind": "bg", "bg": "christmas", "name": "聖誕節", "price": 300, "sale_price": 200, "desc": "亮晶晶的聖誕樹和下雪的小屋。"},
    {"id": "bg-newyear", "kind": "bg", "bg": "newyear", "name": "農曆新年", "price": 300, "sale_price": 200, "desc": "紅燈籠、鞭炮和梅花，過年囉！"},
    {"id": "bg-lantern", "kind": "bg", "bg": "lantern", "name": "元宵節", "price": 300, "sale_price": 200, "desc": "月亮下的湖邊燈會。"},
    {"id": "bg-dragonboat", "kind": "bg", "bg": "dragonboat", "name": "端午節", "price": 300, "sale_price": 200, "sale_months": DRAGON_BOAT,
     "desc": "河邊的龍舟，還有香香的粽子。"},
]
BY_ID = {i["id"]: i for i in ITEMS}


def today():
    return datetime.now(TAIWAN).date()


def priced(item: dict) -> dict:
    """學生現在看到的價格。特價中：price 是特價、regular_price 是原價、sale_until 是特價最後一天。"""
    out = {k: v for k, v in item.items() if k not in ("sale_price", "sale_months")}
    day = today()
    out["seasonal"] = "sale_price" in item
    months = item.get("sale_months", WINTER)
    out["on_sale"] = out["seasonal"] and day.month in months
    if out["seasonal"]:
        out["sale_label"] = f"{months[0]} 月到 {months[-1]} 月"
    if out["on_sale"]:
        year = day.year + (day.month > months[-1])  # 12 月開始的特價到隔年才結束
        out["regular_price"], out["price"] = item["price"], item["sale_price"]
        out["sale_until"] = (datetime(year, months[-1] + 1, 1) - timedelta(days=1)).date().isoformat()
    return out


def owned(db: Session, user: User) -> list[str]:
    return list(db.scalars(select(Purchase.item_id).where(Purchase.user_id == user.id).order_by(Purchase.id)))


def shop_info(db: Session, user: User) -> dict:
    have = set(owned(db, user))
    return {"coins": user.coins or 0,
            "items": [{**priced(i), "owned": i["id"] in have} for i in ITEMS]}


class ShopError(Exception):
    pass


def buy(db: Session, user: User, item_id: str, species_names: dict, expect_price: int | None = None) -> dict:
    item = BY_ID.get(item_id)
    if not item:
        raise ShopError("商店裡沒有這個東西")
    if item_id in owned(db, user):
        raise ShopError("你已經買過了")
    item = priced(item)
    if expect_price is not None and expect_price != item["price"]:  # 畫面開著的時候特價剛好開始或結束
        raise ShopError(f"價格剛剛變成 {item['price']} 枚了，請重新打開商店再看一次")
    if (user.coins or 0) < item["price"]:
        raise ShopError(f"金幣不夠喔，還差 {item['price'] - (user.coins or 0)} 枚")
    user.coins = (user.coins or 0) - item["price"]
    db.add(Purchase(user_id=user.id, item_id=item_id, price=item["price"]))
    if item["kind"] == "pet":
        # 買到的寵物是一顆蛋，放進寵物相簿；按「叫出來」就能換到桌面上養
        user.album.append(PetAlbum(species=item["species"], name=species_names.get(item["species"], item["name"]),
                                   xp=0, hatched=False, color=""))
    db.flush()
    return item
