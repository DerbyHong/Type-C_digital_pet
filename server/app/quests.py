"""限時任務：不會突然跳出來打斷上課，學生打開練習視窗時才在首頁看到。
- 每天最多出現 1 個新任務，每人最多同時累積 3 個。
- 任務出現後 14 天沒完成就過期消失。
- 同一個任務不會重複出現（全部都出現過以後，才從最久以前出現過的開始重來）。
- 完成後得到飼料和金幣（金幣數量 coins，沒寫就是 COINS_DEFAULT）。
"""
import math
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Quest, User, now

MAX_ACTIVE = 3
EXPIRE_DAYS = 14
NEW_EVERY = timedelta(days=1)
COINS_DEFAULT = 10

# kind：typing 打字、finger 指法挑戰、mouse 滑鼠任務、keyboard 鍵盤知識、care 關心寵物
# event：學生端回報的動作（pet 摸摸、drag 拖曳、menu 右鍵選單、sleep 哄睡、wake 叫醒）；feed 是伺服器自己算
# needs_pet：要孵化後才能做
CATALOG = [
    {"id": "type100", "kind": "typing", "title": "打對 100 個字", "desc": "用任何模式練習，累積打對 100 個字（英文算單字）。", "target": 100, "reward": 30, "coins": 20},
    {"id": "zhuyin_full", "kind": "finger", "title": "指法挑戰：注音模式打完一篇", "desc": "用注音輸入模式把一篇中文完整打完。", "reward": 30, "coins": 20},
    {"id": "text_full", "kind": "finger", "title": "指法挑戰：文字模式打完一篇", "desc": "用文字輸入模式（微軟注音）把一篇中文完整打完。", "reward": 30, "coins": 20},
    {"id": "letter_full", "kind": "finger", "title": "指法挑戰：字母模式打完一篇", "desc": "用字母輸入模式把一篇英文完整打完。", "reward": 30, "coins": 20},
    {"id": "accuracy95", "kind": "finger", "title": "指法挑戰：準確率 95%", "desc": "完成一次至少 20 個字的練習，準確率達到 95% 以上。", "reward": 30, "coins": 20},
    {"id": "mouse_rub", "kind": "mouse", "title": "滑鼠任務：摸摸寵物 3 次", "desc": "滑鼠移到寵物身上，左右來回移動就是摸摸牠。", "target": 3, "event": "pet", "reward": 15},
    {"id": "mouse_drag", "kind": "mouse", "title": "滑鼠任務：幫寵物搬家", "desc": "按住滑鼠左鍵，把桌面上的寵物拖到新的位置再放開。", "event": "drag", "reward": 15},
    {"id": "mouse_menu", "kind": "mouse", "title": "滑鼠任務：打開寵物選單", "desc": "在寵物身上按一下滑鼠右鍵。", "event": "menu", "reward": 15},
    {"id": "care_feed", "kind": "care", "title": "關心寵物：餵牠吃飼料", "desc": "練習打字得到飼料，再餵寵物吃一次。", "event": "feed", "reward": 15, "needs_pet": True},
    {"id": "care_sleep", "kind": "care", "title": "關心寵物：哄牠睡覺", "desc": "在寵物身上按右鍵，選「讓牠睡一下」。", "event": "sleep", "reward": 15, "needs_pet": True},
    {"id": "care_wake", "kind": "care", "title": "關心寵物：叫牠起床", "desc": "寵物睡著時，點一下牠或用右鍵選「叫醒牠」。", "event": "wake", "reward": 15, "needs_pet": True},
    # 鍵盤知識：選對答案就完成（答錯可以再試）
    {"id": "kb_bumps", "kind": "keyboard", "title": "鍵盤知識：F 和 J 的小凸點", "reward": 20,
     "question": "鍵盤上 F 和 J 鍵有小小的凸點，它們是做什麼用的？",
     "options": ["裝飾，讓鍵盤比較好看", "讓手指不用看鍵盤，也能摸到基本位置", "防止按鍵卡住"], "answer": 1},
    {"id": "kb_left_index", "kind": "keyboard", "title": "鍵盤知識：左手食指", "reward": 20,
     "question": "打字的基本位置，左手食指要放在哪一個鍵上？", "options": ["D", "J", "F", "A"], "answer": 2},
    {"id": "kb_space", "kind": "keyboard", "title": "鍵盤知識：空白鍵", "reward": 20,
     "question": "空白鍵應該用哪一根手指按？", "options": ["大拇指", "小指", "食指"], "answer": 0},
    {"id": "kb_comma", "kind": "keyboard", "title": "鍵盤知識：全形逗號", "reward": 20,
     "question": "用微軟新注音打出全形逗號「，」，要按哪一組按鍵？", "options": ["Shift ＋ ,", "Alt ＋ ,", "Ctrl ＋ ,"], "answer": 2},
    {"id": "kb_switch", "kind": "keyboard", "title": "鍵盤知識：中英切換", "reward": 20,
     "question": "使用微軟注音時，按哪一個鍵可以切換中文和英文？", "options": ["Shift", "Enter", "Tab", "Esc"], "answer": 0},
    {"id": "kb_backspace", "kind": "keyboard", "title": "鍵盤知識：Backspace", "reward": 20,
     "question": "Backspace（倒退鍵）可以做什麼？", "options": ["換到下一行", "刪除游標前面的一個字", "把英文變大寫"], "answer": 1},
    {"id": "kb_upper", "kind": "keyboard", "title": "鍵盤知識：大寫字母", "reward": 20,
     "question": "要打出一個大寫英文字母，可以按住哪個鍵再按字母？", "options": ["Ctrl", "Alt", "Shift"], "answer": 2},
    {"id": "kb_right_index", "kind": "keyboard", "title": "鍵盤知識：右手食指", "reward": 20,
     "question": "打字的基本位置，右手食指要放在哪一個鍵上？", "options": ["J", "K", "H", "L"], "answer": 0},
]
BY_ID = {q["id"]: q for q in CATALOG}
KIND_NAMES = {"typing": "打字", "finger": "指法挑戰", "mouse": "滑鼠任務", "keyboard": "鍵盤知識", "care": "關心寵物"}


def quest_info(q: Quest) -> dict:
    t = BY_ID.get(q.template, {})
    days_left = max(0, math.ceil((q.expires_at - now()).total_seconds() / 86400))
    out = {"id": q.id, "template": q.template, "kind": t.get("kind"), "kind_name": KIND_NAMES.get(t.get("kind"), ""),
           "title": t.get("title", q.template), "desc": t.get("desc", ""), "progress": q.progress, "target": q.target,
           "reward": t.get("reward", 0), "coins": t.get("coins", COINS_DEFAULT), "event": t.get("event"), "status": q.status, "expires_at": q.expires_at.isoformat(), "days_left": days_left}
    if "question" in t:
        out["question"] = t["question"]
        out["options"] = t["options"]
    return out


def _expire(db: Session, user: User):
    t = now()
    for q in db.scalars(select(Quest).where(Quest.user_id == user.id, Quest.status == "active")):
        if q.expires_at <= t:
            q.status = "expired"
    db.flush()  # 這個專案的資料庫連線沒有自動 flush，先寫進去後面查詢才看得到


def active_quests(db: Session, user: User) -> list[Quest]:
    return list(db.scalars(select(Quest).where(Quest.user_id == user.id, Quest.status == "active").order_by(Quest.id)))


def _pick_template(db: Session, user: User, exclude: set[str]) -> str | None:
    hatched = bool(user.pet and user.pet.hatched)
    ok = [t for t in CATALOG if t["id"] not in exclude and (hatched or not t.get("needs_pet"))]
    if not ok:
        return None
    given = {}
    for q in db.scalars(select(Quest).where(Quest.user_id == user.id)):
        given[q.template] = max(given.get(q.template, q.created_at), q.created_at)
    never = [t for t in ok if t["id"] not in given]
    if never:
        return never[0]["id"]  # 依清單順序，先出還沒出過的
    return min(ok, key=lambda t: given[t["id"]])["id"]  # 全部出過了：從最久以前出過的開始


def add_quest(db: Session, user: User) -> Quest | None:
    act = active_quests(db, user)
    if len(act) >= MAX_ACTIVE:
        return None
    tid = _pick_template(db, user, {q.template for q in act})
    if not tid:
        return None
    t = now()
    q = Quest(user_id=user.id, template=tid, target=BY_ID[tid].get("target", 1), progress=0, status="active",
              created_at=t, expires_at=t + timedelta(days=EXPIRE_DAYS))
    db.add(q)
    db.flush()
    return q


def refresh(db: Session, user: User) -> list[Quest]:
    """過期的拿掉；任務不滿 3 個、而且距離上一個新任務超過 1 天，就出一個新的。"""
    _expire(db, user)
    act = active_quests(db, user)
    if len(act) < MAX_ACTIVE:
        last = db.scalar(select(Quest.created_at).where(Quest.user_id == user.id).order_by(Quest.created_at.desc()))
        if last is None or now() - last >= NEW_EVERY:
            add_quest(db, user)
    return active_quests(db, user)


def _complete(q: Quest, user: User) -> dict:
    q.status = "done"
    q.progress = q.target
    q.done_at = now()
    t = BY_ID.get(q.template, {})
    reward = t.get("reward", 0)
    coins = t.get("coins", COINS_DEFAULT)
    if user.pet:
        user.pet.food = (user.pet.food or 0) + reward
    user.coins = (user.coins or 0) + coins
    return {"title": t.get("title", q.template), "reward": reward, "coins": coins}


def advance(db: Session, user: User, match, amount: int = 1) -> list[dict]:
    """match(template_dict) 為真的進行中任務加進度；回傳這次完成的任務。"""
    _expire(db, user)
    done = []
    for q in active_quests(db, user):
        t = BY_ID.get(q.template)
        if not t or not match(t):
            continue
        q.progress = min(q.target, q.progress + amount)
        if q.progress >= q.target:
            done.append(_complete(q, user))
    db.flush()
    return done


def on_practice(db: Session, user: User, mode: str, language: str, valid_units: int, correct: int, wrong: int,
                completed: bool) -> list[dict]:
    done = advance(db, user, lambda t: t["id"] == "type100", valid_units) if valid_units else []
    acc_ok = correct + wrong >= 20 and correct * 100 >= 95 * (correct + wrong)
    checks = {
        "zhuyin_full": completed and mode == "zhuyin",
        "text_full": completed and mode == "text" and language == "zh",
        "letter_full": completed and mode == "letter",
        "accuracy95": acc_ok,
    }
    done += advance(db, user, lambda t: checks.get(t["id"], False))
    return done


def on_event(db: Session, user: User, event: str) -> list[dict]:
    return advance(db, user, lambda t: t.get("event") == event)


def answer(db: Session, user: User, quest_id: int, choice: int) -> tuple[bool, list[dict]]:
    _expire(db, user)
    q = db.get(Quest, quest_id)
    if not q or q.user_id != user.id or q.status != "active" or "question" not in BY_ID.get(q.template, {}):
        return False, []
    if choice != BY_ID[q.template]["answer"]:
        return False, []
    done = [_complete(q, user)]
    db.flush()
    return True, done
