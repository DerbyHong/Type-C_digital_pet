"""金幣與商店。
- 金幣和經驗值（飼料）分開算：每打對 1 個單位（中文 1 字／英文 1 單字，注音模式的標點也算）得 1 枚金幣，
  被反作弊擋下來的那幾分鐘不算；完成限時任務另外有金幣。
- 用金幣可以買新寵物（企鵝、河豚）和練習背景。買到的寵物以一顆蛋放進寵物相簿，馬上可以「叫出來」養。
- 買到的背景不用等級就能用。
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import PetAlbum, Purchase, User

COINS_PER_UNIT = 1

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
]
BY_ID = {i["id"]: i for i in ITEMS}


def owned(db: Session, user: User) -> list[str]:
    return list(db.scalars(select(Purchase.item_id).where(Purchase.user_id == user.id).order_by(Purchase.id)))


def shop_info(db: Session, user: User) -> dict:
    have = set(owned(db, user))
    return {"coins": user.coins or 0,
            "items": [{**i, "owned": i["id"] in have} for i in ITEMS]}


class ShopError(Exception):
    pass


def buy(db: Session, user: User, item_id: str, species_names: dict) -> dict:
    item = BY_ID.get(item_id)
    if not item:
        raise ShopError("商店裡沒有這個東西")
    if item_id in owned(db, user):
        raise ShopError("你已經買過了")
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
