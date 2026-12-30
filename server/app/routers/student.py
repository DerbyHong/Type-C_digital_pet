from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..game import ADOPT_LEVEL, COLOR_LEVEL, HATCH_XP, RENAME_LEVEL, SPECIES, STARTER_SPECIES, album_info, VALID_MODES, completion_bonus, pet_info, score, text_units
from ..models import Pet, PetAlbum, PracticeSession, Text_, User, now, to_utc_naive
from .. import quests as Q
from .. import shop
from ..security import ready_user

router = APIRouter(prefix="/api", tags=["student"])


def text_payload(t: Text_) -> dict:
    return {
        "id": t.id, "title": t.title, "author": t.author, "language": t.language,
        "grade_min": t.grade_min, "grade_max": t.grade_max, "content": t.content,
        "zhuyin": t.zhuyin, "units": text_units(t.language, t.content),
        "zhuyin_units": text_units(t.language, t.content, "zhuyin") if t.language == "zh" else None,
    }


@router.get("/texts")
def list_texts(language: str | None = None, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    q = select(Text_).where(Text_.status == "published")
    if language:
        q = q.where(Text_.language == language)
    texts = list(db.scalars(q.order_by(Text_.sort_order, Text_.id)))
    # 這位學生用哪些模式完整打完過這篇（打過的字數＝整篇字數就算完成）
    done: dict[int, set[str]] = {}
    ids = [t.id for t in texts]
    if ids:
        rows = db.execute(select(PracticeSession.text_id, PracticeSession.mode, PracticeSession.correct_units,
                                 PracticeSession.wrong_units)
                          .where(PracticeSession.user_id == user.id, PracticeSession.text_id.in_(ids)))
        by_id = {t.id: t for t in texts}
        for tid, mode, c, w in rows:
            t = by_id[tid]
            if c + w >= text_units(t.language, t.content, mode):
                done.setdefault(tid, set()).add(mode)
    return [{**text_payload(t), "completed_modes": sorted(done.get(t.id, ()))} for t in texts]


class PetIn(BaseModel):
    species: str
    name: str = Field(default="", max_length=20)


@router.post("/pet")
def choose_pet(body: PetIn, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    if body.species not in STARTER_SPECIES:
        raise HTTPException(400, "請選小雞、小貓或小狗")
    if user.pet:
        raise HTTPException(400, "你已經有寵物了")
    user.pet = Pet(species=body.species, name=body.name.strip() or SPECIES[body.species])
    db.commit()
    return pet_info(user.pet)


class PetRename(BaseModel):
    name: str = Field(min_length=1, max_length=20)


@router.put("/pet/name")
def rename_pet(body: PetRename, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    if not user.pet:
        raise HTTPException(400, "你還沒有寵物")
    if not user.pet.hatched or pet_info(user.pet)["level"] < RENAME_LEVEL:
        raise HTTPException(400, f"寵物升到 Lv.{RENAME_LEVEL} 才可以取名喔")
    user.pet.name = body.name.strip()
    db.commit()
    return pet_info(user.pet)


class MinuteIn(BaseModel):
    correct: int = 0
    letters: int = 0
    keys: int = 0


class PracticeIn(BaseModel):
    client_id: str = Field(min_length=8, max_length=64)
    text_id: int
    mode: str
    started_at: datetime
    duration_sec: float = Field(ge=0, le=6 * 3600)
    correct_units: int = Field(ge=0)
    wrong_units: int = Field(ge=0)
    total_keys: int = Field(default=0, ge=0)
    minutes: list[MinuteIn] = Field(default_factory=list, max_length=600)
    mistakes: list[str] = Field(default_factory=list, max_length=500)
    paste_blocked: int = Field(default=0, ge=0)
    completed: bool = False  # 整篇打完


@router.post("/practice")
def submit_practice(body: PracticeIn, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    existing = db.scalar(select(PracticeSession).where(PracticeSession.client_id == body.client_id))
    if existing:  # 補傳時重複送出，直接回傳上次的結果
        if existing.user_id != user.id:
            raise HTTPException(409, "紀錄編號重複")
        return {"xp_awarded": existing.xp_awarded, "flagged": existing.flagged,
                "flag_reasons": existing.flag_reasons, "pet": pet_info(user.pet), "hatched_now": False,
                "coins_awarded": 0, "coins": user.coins or 0, "duplicate": True}
    text = db.get(Text_, body.text_id)
    if not text:
        raise HTTPException(404, "找不到這篇文章")
    if body.mode not in VALID_MODES[text.language]:
        raise HTTPException(400, "模式不正確")
    if not user.pet:
        raise HTTPException(400, "請先選一隻寵物")

    units = text_units(text.language, text.content, body.mode)
    xp, valid, flagged, reasons = score(text.language, body.mode, body.correct_units,
                                        [m.model_dump() for m in body.minutes], units)
    bonus = 0
    if body.completed and body.correct_units + body.wrong_units >= units and not flagged:
        bonus = completion_bonus(body.mode, units)
    xp += bonus
    if body.paste_blocked:
        reasons.append(f"擋下 {body.paste_blocked} 次貼上")

    session = PracticeSession(
        client_id=body.client_id, user_id=user.id, text_id=text.id, text_title=text.title,
        language=text.language, mode=body.mode, started_at=to_utc_naive(body.started_at),
        duration_sec=body.duration_sec, correct_units=min(body.correct_units, units),
        wrong_units=body.wrong_units, total_keys=body.total_keys, xp_awarded=xp, flagged=flagged,
        flag_reasons=reasons, mistakes=[m[:10] for m in body.mistakes], paste_blocked=body.paste_blocked,
    )
    db.add(session)
    before = pet_info(user.pet)
    hatched_now = False
    # 練習得到的是「飼料」，要學生自己餵給寵物才會變成經驗值。
    # 還是蛋的時候，先拿來孵蛋（蛋不會吃東西），孵化後多出來的變成飼料。
    pet = user.pet
    to_egg = 0
    if not pet.hatched:
        to_egg = min(xp, max(0, HATCH_XP - pet.xp))
        pet.xp += to_egg
        if pet.xp >= HATCH_XP:
            pet.hatched = True
            hatched_now = True
    food = xp - to_egg
    pet.food = (pet.food or 0) + food
    # 金幣：每打對 1 個單位 1 枚（被反作弊擋下的那幾分鐘不算），跟經驗值分開
    coins = valid * shop.COINS_PER_UNIT
    user.coins = (user.coins or 0) + coins
    quests_done = Q.on_practice(db, user, body.mode, text.language, valid,
                                min(body.correct_units, units), body.wrong_units, body.completed and not flagged)
    db.commit()
    after = pet_info(user.pet)
    return {
        "xp_awarded": xp, "bonus_xp": bonus, "valid_units": valid, "flagged": flagged, "flag_reasons": reasons,
        "egg_xp": to_egg, "food_awarded": food, "quests_done": quests_done,
        "coins_awarded": coins, "coins": user.coins,
        "pet": after, "hatched_now": hatched_now,
        "level_up": after["level"] > before["level"], "stage_up": after["stage"] != before["stage"],
        "duplicate": False,
    }


@router.post("/pet/adopt")
def adopt_pet(body: PetIn, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    """寵物滿 15 級：牠畢業放進寵物相簿，再領養一顆新的蛋。還沒餵完的飼料留給新寵物。"""
    pet = user.pet
    if not pet:
        raise HTTPException(400, "你還沒有寵物")
    if pet_info(pet)["level"] < ADOPT_LEVEL:
        raise HTTPException(400, f"寵物升到 Lv.{ADOPT_LEVEL} 才可以領養第二隻寵物喔")
    if body.species not in STARTER_SPECIES:  # 免費領養只能選小雞、小貓、小狗（企鵝、河豚在商店買）
        raise HTTPException(400, "請選小雞、小貓或小狗")
    user.album.append(PetAlbum(species=pet.species, name=pet.name, xp=pet.xp, hatched=pet.hatched, color=pet.color or ""))
    pet.color = ""
    pet.species = body.species
    pet.name = body.name.strip() or SPECIES[body.species]
    pet.xp = 0
    pet.hatched = False
    pet.created_at = now()
    db.commit()
    return {"pet": pet_info(pet), "album": album_info(user)}


class SwapIn(BaseModel):
    album_id: int


@router.post("/pet/swap")
def swap_pet(body: SwapIn, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    """把相簿裡的寵物叫出來，跟桌面上的寵物交換。桌面上一次只有一隻；飼料是學生自己的，留在桌面上給叫出來的寵物吃。"""
    pet = user.pet
    a = next((x for x in user.album if x.id == body.album_id), None)
    if not pet or not a:
        raise HTTPException(404, "找不到這隻寵物")
    pet.species, a.species = a.species, pet.species
    pet.name, a.name = a.name, pet.name
    pet.xp, a.xp = a.xp, pet.xp
    pet.hatched, a.hatched = a.hatched, pet.hatched
    pet.color, a.color = a.color or "", pet.color or ""
    a.graduated_at = now()
    db.commit()
    return {"pet": pet_info(pet), "album": album_info(user)}


class ColorIn(BaseModel):
    color: str = Field(default="", max_length=20, pattern=r"^[a-z]*$")


@router.put("/pet/color")
def set_pet_color(body: ColorIn, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    """換毛色（"" = 原色）。顏色清單在學生端 assets/pets/colors.js；沒有的顏色學生端會顯示原色。"""
    pet = user.pet
    if not pet:
        raise HTTPException(400, "你還沒有寵物")
    if not pet.hatched or pet_info(pet)["level"] < COLOR_LEVEL:
        raise HTTPException(400, f"寵物升到 Lv.{COLOR_LEVEL} 才可以換毛色喔")
    pet.color = body.color
    db.commit()
    return pet_info(pet)


class FeedIn(BaseModel):
    amount: int | None = Field(default=None, ge=1)  # 不填 = 全部餵完


@router.post("/pet/feed")
def feed_pet(body: FeedIn, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    """把飼料餵給寵物，飼料變成經驗值。"""
    pet = user.pet
    if not pet:
        raise HTTPException(400, "你還沒有寵物")
    if not pet.hatched:
        raise HTTPException(400, "蛋還不會吃東西，先打字讓牠孵出來吧！")
    have = pet.food or 0
    if have <= 0:
        raise HTTPException(400, "沒有飼料了，去打字賺飼料吧！")
    amount = have if body.amount is None else min(body.amount, have)
    before = pet_info(pet)
    pet.food = have - amount
    pet.xp += amount
    quests_done = Q.on_event(db, user, "feed")
    db.commit()
    after = pet_info(pet)
    return {"fed": amount, "pet": after, "quests_done": quests_done, "coins": user.coins or 0,
            "level_up": after["level"] > before["level"], "stage_up": after["stage"] != before["stage"]}


@router.get("/practice/recent")
def recent(user: User = Depends(ready_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(PracticeSession).where(PracticeSession.user_id == user.id)
                      .order_by(PracticeSession.started_at.desc()).limit(20))
    return [{"title": r.text_title, "mode": r.mode, "started_at": r.started_at.isoformat(),
             "correct": r.correct_units, "wrong": r.wrong_units, "xp": r.xp_awarded} for r in rows]


# ---------- 限時任務 ----------

@router.get("/quests")
def list_quests(user: User = Depends(ready_user), db: Session = Depends(get_db)):
    qs = Q.refresh(db, user)
    db.commit()
    return [Q.quest_info(q) for q in qs]


class QuestEvent(BaseModel):
    event: str = Field(pattern="^(pet|drag|menu|sleep|wake)$")


@router.post("/quests/event")
def quest_event(body: QuestEvent, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    done = Q.on_event(db, user, body.event)
    db.commit()
    return {"quests_done": done, "pet": pet_info(user.pet), "coins": user.coins or 0,
            "quests": [Q.quest_info(q) for q in Q.active_quests(db, user)]}


class QuestAnswer(BaseModel):
    choice: int = Field(ge=0, le=10)


@router.post("/quests/{quest_id}/answer")
def quest_answer(quest_id: int, body: QuestAnswer, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    correct, done = Q.answer(db, user, quest_id, body.choice)
    db.commit()
    return {"correct": correct, "quests_done": done, "pet": pet_info(user.pet), "coins": user.coins or 0,
            "quests": [Q.quest_info(q) for q in Q.active_quests(db, user)]}


# ---------- 金幣商店 ----------

@router.get("/shop")
def get_shop(user: User = Depends(ready_user), db: Session = Depends(get_db)):
    return shop.shop_info(db, user)


class BuyIn(BaseModel):
    item_id: str = Field(max_length=30)
    price: int | None = None  # 學生在畫面上看到的價格（特價剛結束時，不會用沒看過的價格扣錢）


@router.post("/shop/buy")
def shop_buy(body: BuyIn, user: User = Depends(ready_user), db: Session = Depends(get_db)):
    """用金幣買東西。寵物會以一顆蛋放進寵物相簿（馬上可以叫出來養），背景買了就能用。"""
    if not user.pet:
        raise HTTPException(400, "請先選一隻寵物")
    try:
        item = shop.buy(db, user, body.item_id, SPECIES, body.price)
    except shop.ShopError as e:
        raise HTTPException(400, str(e))
    db.commit()
    return {"bought": item, "coins": user.coins, "owned": shop.owned(db, user), "album": album_info(user),
            "shop": shop.shop_info(db, user)}
