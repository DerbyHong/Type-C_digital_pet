"""管理者（資訊老師）：帳號管理、題庫新增與審核上架、批次匯入。"""
import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..backup import make_backup
from ..db import get_db
from ..game import HATCH_XP, MAX_LEVEL, pet_info, text_units, xp_for_level
from .. import quests as Q
from ..models import Purchase, Quest, Text_, User
from ..security import admin_user, hash_id_password, set_id_password
from ..zhuyin import annotate
from .staff import reset_password

router = APIRouter(prefix="/api/admin", tags=["admin"])

ROLE_ALIASES = {"學生": "student", "老師": "teacher", "導師": "teacher", "管理者": "admin",
                "student": "student", "teacher": "teacher", "admin": "admin", "": "student"}


def user_row(u: User) -> dict:
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "role": u.role,
            "class_name": u.class_name, "seat_no": u.seat_no, "teacher_classes": u.teacher_classes, "active": u.active,
            "locked": u.locked, "must_change_password": u.must_change_password and not u.id_login,
            "id_login": u.uses_default_password, "custom_password": u.custom_password}


# ---------- 帳號 ----------

@router.get("/users")
def list_users(role: str | None = None, class_name: str | None = None,
               _: User = Depends(admin_user), db: Session = Depends(get_db)):
    q = select(User)
    if role:
        q = q.where(User.role == role)
    if class_name:
        q = q.where(User.class_name == class_name)
    return [user_row(u) for u in db.scalars(q.order_by(User.role, User.class_name, User.username))]


class UserIn(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    display_name: str = Field(default="", max_length=40)
    role: str = "student"
    class_name: str = Field(default="", max_length=20)
    seat_no: int | str | None = None  # 表單送來可能是空字串
    teacher_classes: str = Field(default="", max_length=200)


def _seat(v) -> int | None:
    """座號：空白 → None；Excel 的 5.0 → 5；看不懂的也當空白。"""
    try:
        n = int(float(str(v).strip()))
    except (TypeError, ValueError):
        return None
    return n if 0 < n < 1000 else None


def _apply_user(u: User, body: UserIn):
    if body.role not in ("student", "teacher", "admin"):
        raise HTTPException(400, "身分不正確")
    u.display_name = body.display_name.strip()
    u.role = body.role
    u.class_name = body.class_name.strip()
    u.seat_no = _seat(body.seat_no)
    u.teacher_classes = ",".join(c.strip() for c in body.teacher_classes.replace("、", ",").split(",") if c.strip())


@router.post("/users")
def create_user(body: UserIn, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    username = body.username.strip()
    if db.scalar(select(User).where(User.username == username)):
        raise HTTPException(400, f"帳號 {username} 已經存在")
    u = User(username=username, password_hash=hash_id_password(username), must_change_password=True)
    _apply_user(u, body)
    db.add(u)
    db.commit()
    return user_row(u)


class UserUpdate(UserIn):
    active: bool = True


@router.put("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "找不到這個帳號")
    if u.id == me.id and (body.role != "admin" or not body.active):
        raise HTTPException(400, "不能停用或降級自己的管理者帳號")
    renamed = False
    if body.username.strip() != u.username:
        if db.scalar(select(User).where(User.username == body.username.strip())):
            raise HTTPException(400, "這個帳號已經存在")
        u.username = body.username.strip()
        renamed = True
    _apply_user(u, body)
    if renamed and u.must_change_password:
        set_id_password(u)  # 還在用預設密碼（＝帳號）：帳號改了，密碼也要跟著改
    u.active = body.active
    if not body.active:
        u.token_version += 1
    db.commit()
    return user_row(u)


@router.post("/users/{user_id}/reset-password")
def admin_reset_password(user_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "找不到這個帳號")
    reset_password(u)
    db.commit()
    return {"ok": True}


# ---------- 測試工具（只有管理者能用，方便老師測試各等級的功能） ----------

class PetTestIn(BaseModel):
    level: int | None = Field(default=None, ge=0, le=MAX_LEVEL)  # 0 = 變回蛋
    xp: int | None = Field(default=None, ge=0, le=1_000_000)
    add_food: int | None = Field(default=None, ge=-1_000_000, le=1_000_000)


class IdsIn(BaseModel):
    ids: list[int]


@router.post("/users/delete-bulk")
def delete_users_bulk(body: IdsIn, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    """一次刪除很多帳號（連同寵物、練習紀錄、限時任務）。刪除前會先備份資料庫；不能刪除自己。"""
    ids = {i for i in body.ids if i != me.id}
    users = list(db.scalars(select(User).where(User.id.in_(ids)))) if ids else []
    backup = make_backup("before-delete-users") if users else None
    for u in users:
        db.delete(u)
    db.commit()
    return {"deleted": len(users), "skipped_self": me.id in body.ids, "backup": backup.name if backup else None}


@router.post("/users/{user_id}/pet-test")
def pet_test(user_id: int, body: PetTestIn, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u or not u.pet:
        raise HTTPException(404, "這個帳號還沒有寵物")
    pet = u.pet
    if body.level is not None:
        if body.level == 0:
            pet.xp, pet.hatched = 0, False
        else:
            pet.xp, pet.hatched = max(HATCH_XP, xp_for_level(body.level)), True
    if body.xp is not None:
        pet.xp = body.xp
        pet.hatched = pet.xp >= HATCH_XP
    if body.add_food:
        pet.food = max(0, (pet.food or 0) + body.add_food)
    db.commit()
    return pet_info(pet)


@router.delete("/users/{user_id}/pet")
def delete_pet(user_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    """刪除寵物（連寵物相簿一起），學生下次打開程式會重新選寵物。練習紀錄會保留。"""
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "找不到這個帳號")
    if u.pet:
        db.delete(u.pet)
    u.album.clear()
    # 商店買的寵物也在相簿裡一起刪掉了，購買紀錄也拿掉（金幣不退，背景保留）
    for p in db.scalars(select(Purchase).where(Purchase.user_id == u.id, Purchase.item_id.like("pet-%"))):
        db.delete(p)
    db.commit()
    return {"ok": True}


class CoinsIn(BaseModel):
    add: int = Field(ge=-1_000_000, le=1_000_000)


@router.post("/users/{user_id}/coins")
def coins_test(user_id: int, body: CoinsIn, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    """測試工具：增加（負數是減少）金幣，最少減到 0。"""
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "找不到這個帳號")
    u.coins = max(0, (u.coins or 0) + body.add)
    db.commit()
    return {"coins": u.coins}


@router.post("/users/{user_id}/quest-test")
def quest_test(user_id: int, body: dict, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    """測試用：add 新增一個限時任務（不用等一天）、clear 清除這位學生所有限時任務紀錄。"""
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "找不到這個帳號")
    if body.get("action") == "clear":
        for q in db.scalars(select(Quest).where(Quest.user_id == u.id)):
            db.delete(q)
    else:
        if not Q.add_quest(db, u):
            raise HTTPException(400, f"已經有 {Q.MAX_ACTIVE} 個限時任務了")
    db.commit()
    return [Q.quest_info(q) for q in Q.active_quests(db, u)]


def read_table(upload: UploadFile) -> list[list[str]]:
    """讀 Excel（.xlsx）或 CSV（UTF-8 或 Big5 都可以）。"""
    raw = upload.file.read()
    name = (upload.filename or "").lower()
    if name.endswith(".xlsx"):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        ws = wb.active
        return [["" if c is None else str(c).strip() for c in row] for row in ws.iter_rows(values_only=True)]
    for enc in ("utf-8-sig", "cp950"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise HTTPException(400, "讀不懂這個檔案的編碼，請另存成 UTF-8 的 CSV 或 Excel 檔")
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text))]


def _rows_as_dicts(rows: list[list[str]], aliases: dict[str, str]) -> list[dict]:
    rows = [r for r in rows if any(c for c in r)]
    if not rows:
        return []
    header = [aliases.get(h.strip(), h.strip()) for h in rows[0]]
    return [dict(zip(header, r + [""] * (len(header) - len(r)))) for r in rows[1:]]


USER_COLS = {"學號": "username", "帳號": "username", "姓名": "display_name", "班級": "class_name", "座號": "seat_no",
             "身分": "role", "角色": "role", "負責班級": "teacher_classes"}


@router.post("/users/import")
def import_users(file: UploadFile = File(...), me: User = Depends(admin_user), db: Session = Depends(get_db)):
    """欄位：學號、姓名、班級（可選：座號、身分、負責班級）。已存在的學號會更新姓名、班級、座號（升年級時用）。"""
    items = _rows_as_dicts(read_table(file), USER_COLS)
    if items and "username" not in items[0]:
        raise HTTPException(400, "第一列要有「學號」欄位")
    created, updated, errors = 0, 0, []
    for i, it in enumerate(items, start=2):
        username = (it.get("username") or "").strip()
        if username.endswith(".0"):  # Excel 把數字學號讀成小數
            username = username[:-2]
        if not username:
            continue
        role = ROLE_ALIASES.get((it.get("role") or "").strip())
        if not role:
            errors.append(f"第 {i} 列：身分「{it.get('role')}」看不懂")
            continue
        u = db.scalar(select(User).where(User.username == username))
        if u is not None and u.id == me.id and role != "admin":
            errors.append(f"第 {i} 列：不能把自己的管理者帳號改成其他身分，已略過")
            continue
        if u is None:
            u = User(username=username, password_hash=hash_id_password(username), must_change_password=True)
            db.add(u)
            created += 1
        else:
            updated += 1
        u.display_name = (it.get("display_name") or u.display_name or "").strip()
        u.class_name = (it.get("class_name") or "").strip().removesuffix(".0")
        u.role = role
        if "seat_no" in it:  # 有「座號」欄才更新（空白 = 清除座號）
            u.seat_no = _seat(it["seat_no"])
        if it.get("teacher_classes"):
            u.teacher_classes = ",".join(c.strip() for c in it["teacher_classes"].replace("、", ",").split(",") if c.strip())
    db.commit()
    return {"created": created, "updated": updated, "errors": errors}


# ---------- 題庫 ----------

def text_row(t: Text_) -> dict:
    return {"id": t.id, "title": t.title, "author": t.author, "source": t.source,
            "license_note": t.license_note, "language": t.language, "grade_min": t.grade_min,
            "grade_max": t.grade_max, "content": t.content, "zhuyin": t.zhuyin, "status": t.status,
            "sort_order": t.sort_order, "units": text_units(t.language, t.content),
            "updated_at": t.updated_at.isoformat() if t.updated_at else None}


@router.get("/texts")
def list_all_texts(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    return [text_row(t) for t in db.scalars(select(Text_).order_by(Text_.sort_order, Text_.id))]


class ZhuyinIn(BaseModel):
    content: str


@router.post("/zhuyin")
def zhuyin_preview(body: ZhuyinIn, _: User = Depends(admin_user)):
    return {"zhuyin": annotate(body.content)}


class TextIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    author: str = Field(default="", max_length=60)
    source: str = Field(default="", max_length=200)
    license_note: str = Field(default="", max_length=200)
    language: str = "zh"
    grade_min: int = Field(default=3, ge=1, le=6)
    grade_max: int = Field(default=6, ge=1, le=6)
    content: str = Field(min_length=1, max_length=5000)
    zhuyin: list[str] | None = None
    sort_order: int = 0


def _apply_text(t: Text_, body: TextIn):
    if body.language not in ("zh", "en"):
        raise HTTPException(400, "語言只能是中文或英文")
    content = body.content.strip().replace("\r\n", "\n")
    t.title, t.author, t.source, t.license_note = body.title.strip(), body.author, body.source, body.license_note
    t.language, t.grade_min, t.grade_max = body.language, min(body.grade_min, body.grade_max), max(body.grade_min, body.grade_max)
    t.sort_order = body.sort_order
    if body.language == "zh":
        if body.zhuyin is not None and len(body.zhuyin) == len(content):
            t.zhuyin = [z.strip() for z in body.zhuyin]
        elif t.content != content or not t.zhuyin:
            t.zhuyin = annotate(content)
    else:
        t.zhuyin = None
    t.content = content


@router.post("/texts")
def create_text(body: TextIn, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    t = Text_(created_by=me.id, status="draft", content="")
    _apply_text(t, body)
    db.add(t)
    db.commit()
    return text_row(t)


@router.put("/texts/{text_id}")
def update_text(text_id: int, body: TextIn, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    t = db.get(Text_, text_id)
    if not t:
        raise HTTPException(404, "找不到這篇文章")
    _apply_text(t, body)
    db.commit()
    return text_row(t)


class StatusIn(BaseModel):
    status: str


@router.post("/texts/{text_id}/status")
def set_status(text_id: int, body: StatusIn, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    t = db.get(Text_, text_id)
    if not t:
        raise HTTPException(404, "找不到這篇文章")
    if body.status not in ("draft", "published"):
        raise HTTPException(400, "狀態不正確")
    t.status = body.status
    db.commit()
    return text_row(t)


class BulkStatusIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=1000)
    status: str


@router.post("/texts/status-bulk")
def set_status_bulk(body: BulkStatusIn, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    """勾選多篇文章，一次上架或下架。"""
    if body.status not in ("draft", "published"):
        raise HTTPException(400, "狀態不正確")
    texts = list(db.scalars(select(Text_).where(Text_.id.in_(body.ids))))
    for t in texts:
        t.status = body.status
    db.commit()
    return {"changed": len(texts)}


@router.delete("/texts/{text_id}")
def delete_text(text_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    t = db.get(Text_, text_id)
    if not t:
        raise HTTPException(404, "找不到這篇文章")
    if t.status == "published":
        raise HTTPException(400, "已上架的文章要先下架才能刪除")
    db.delete(t)
    db.commit()
    return {"ok": True}


TEXT_COLS = {"編號": "id", "順序": "sort_order", "排列順序": "sort_order", "標題": "title", "篇名": "title",
             "作者": "author", "來源": "source", "授權說明": "license_note", "授權": "license_note",
             "語言": "language", "年級": "grades", "內容": "content", "狀態": "status"}
TEXT_HEADER = ["編號", "順序", "標題", "作者", "來源", "授權說明", "語言", "年級", "內容"]
TEXT_WIDTHS = [7, 7, 24, 14, 16, 14, 8, 8, 70]


def _int(v: str | None) -> int | None:
    try:
        return int(float(str(v).strip()))
    except (TypeError, ValueError):
        return None


@router.post("/texts/import")
def import_texts(file: UploadFile = File(...), me: User = Depends(admin_user), db: Session = Depends(get_db)):
    """欄位：編號、順序、標題、作者、來源、授權說明、語言（中文/英文）、年級（例如 3-4）、內容。
    「編號」空白 → 新增一篇（未上架）；有編號 → 更新那一篇（上架狀態不變，內容沒改的話注音也保留）。"""
    items = _rows_as_dicts(read_table(file), TEXT_COLS)
    created, updated, errors, rezhuyin = 0, 0, [], []
    for i, it in enumerate(items, start=2):
        if not it.get("title") or not it.get("content"):
            errors.append(f"第 {i} 列：缺少標題或內容")
            continue
        tid = _int(it.get("id"))
        t = None
        if (it.get("id") or "").strip():
            t = db.get(Text_, tid) if tid is not None else None
            if not t:
                errors.append(f"第 {i} 列：找不到編號 {it['id']} 的文章（要新增文章，編號請留空白）")
                continue
        lang = "en" if (it.get("language") or "").strip().lower() in ("英文", "en", "english") else "zh"
        grades = (it.get("grades") or "3-6").replace("~", "-").replace("～", "-").split("-")
        gmin, gmax = _int(grades[0]), _int(grades[-1])
        if gmin is None or gmax is None:
            gmin, gmax = 3, 6
        order = _int(it.get("sort_order"))
        if order is None:
            order = t.sort_order if t else 0
        body = TextIn(title=it["title"][:100], author=it.get("author", "")[:60],
                      source=it.get("source", "")[:200], license_note=it.get("license_note", "")[:200],
                      language=lang, grade_min=max(1, min(6, gmin)), grade_max=max(1, min(6, gmax)),
                      content=it["content"], sort_order=order)
        if t:
            old = t.content
            _apply_text(t, body)
            if lang == "zh" and t.content != old:
                rezhuyin.append(t.title)
            updated += 1
        else:
            t = Text_(created_by=me.id, status="draft", content="")
            _apply_text(t, body)
            db.add(t)
            created += 1
    db.commit()
    return {"created": created, "updated": updated, "errors": errors, "rezhuyin": rezhuyin}


def _grades(t: Text_) -> str:
    return str(t.grade_min) if t.grade_min == t.grade_max else f"{t.grade_min}-{t.grade_max}"


@router.get("/texts/export")
def export_texts(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    """下載所有題庫（跟匯入同樣的格式），改好再匯入就能一次更新很多篇。"""
    texts = db.scalars(select(Text_).order_by(Text_.sort_order, Text_.id)).all()
    rows = [[t.id, t.sort_order, t.title, t.author, t.source, t.license_note,
             "英文" if t.language == "en" else "中文", _grades(t), t.content,
             "已上架" if t.status == "published" else "未上架"] for t in texts]
    return _xlsx(
        "Type-C題庫.xlsx", TEXT_HEADER + ["狀態"], rows,
        ["題庫大量修改說明",
         "1. 這是目前所有的文章，一列一篇。可以直接修改順序、標題、作者、年級、內容等欄位，改好存檔後回到「題庫管理」按「匯入」。",
         "2. 「編號」是用來對應原本那一篇文章的，請不要修改。編號留空白的列會新增成一篇新文章（未上架）。",
         "3. 順序：數字小的排在學生清單前面。可以用 10、20、30 這樣跳著編，之後要插入新文章比較方便。",
         "4. 「狀態」欄只是讓你看的，匯入時不會改變上架狀態；要上架或下架請在「題庫管理」勾選後一鍵上架／下架。",
         "5. 中文內容有修改的文章，注音會重新自動標注（之前手動改過的破音字要再檢查一次）；內容沒改的，注音會保留。",
         "6. 要刪除文章，請在「題庫管理」裡刪；從檔案刪掉某一列，匯入時不會刪除那篇文章。"],
        TEXT_WIDTHS + [8],
    )


# ---------- Excel 範本 ----------

def _xlsx(filename: str, header: list[str], examples: list[list], notes: list[str], widths: list[int]) -> Response:
    from urllib.parse import quote

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "填這裡"
    ws.append(header)
    for row in examples:
        ws.append(row)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="FFE9A8")
    for i, w in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.number_format = "@"  # 用文字格式，學號開頭的 0 才不會不見
    ws.freeze_panes = "A2"
    help_ws = wb.create_sheet("說明")
    help_ws.column_dimensions["A"].width = 100
    for line in notes:
        help_ws.append([line])
    help_ws["A1"].font = Font(bold=True, size=14)
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})


@router.get("/texts/template")
def text_template(_: User = Depends(admin_user)):
    return _xlsx(
        "Type-C文章匯入範本.xlsx",
        TEXT_HEADER,
        [["", 10, "靜夜思", "李白", "唐詩", "公版", "中文", "3-6", "床前明月光，疑是地上霜。舉頭望明月，低頭思故鄉。"],
         ["", 20, "Twinkle, Twinkle, Little Star", "Jane Taylor", "英文童謠", "公版", "英文", "3-6",
          "Twinkle, twinkle, little star, how I wonder what you are!"]],
        ["文章匯入說明",
         "1. 在「填這裡」工作表，一列填一篇文章。第一列的欄位名稱不要改。範例的兩列可以刪掉，或直接改成你的文章。",
         "2. 語言：填「中文」或「英文」。",
         "3. 年級：適用年級的範圍，例如 3-4；只有一個年級就填 5。",
         "4. 內容：中文請用全形標點（，。？！：），英文請用半形標點。",
         "5. 來源、授權說明可以空白，但建議寫清楚，方便日後確認版權。",
         "6. 匯入後文章是「未上架」。中文文章會自動標注音，請到「題庫管理」打開文章，檢查破音字後再按「上架」。",
         "7. 存檔時選 Excel 活頁簿（.xlsx）就可以直接上傳。",
         "8. 編號：新文章請留空白。（從「下載所有題庫」下載的檔案會有編號，用來更新原本的文章。）",
         "9. 順序：數字小的排在學生清單前面，可以空白（空白就是 0，會排在最前面）。建議用 10、20、30 跳著編，之後插入比較方便。"],
        TEXT_WIDTHS,
    )


ROLE_NAMES = {"student": "學生", "teacher": "老師", "admin": "管理者"}
USER_HEADER = ["學號", "姓名", "班級", "座號", "身分", "負責班級"]
USER_WIDTHS = [14, 12, 10, 8, 10, 16]


@router.get("/users/export")
def export_users(role: str = "student", classes: str = "", _: User = Depends(admin_user), db: Session = Depends(get_db)):
    """依身分（可再加班級，逗號分開）匯出帳號，格式跟匯入一樣，改好再匯入就能大量更新。不含密碼。"""
    q = select(User)
    if role in ROLE_NAMES:
        q = q.where(User.role == role)
    users = list(db.scalars(q.order_by(User.class_name, User.seat_no.is_(None), User.seat_no, User.username)))
    want = {c.strip() for c in classes.split(",") if c.strip()}
    if want:
        users = [u for u in users if u.class_name in want or want & set(u.classes())]
    rows = [[u.username, u.display_name, u.class_name, "" if u.seat_no is None else str(u.seat_no),
             ROLE_NAMES.get(u.role, u.role), u.teacher_classes] for u in users]
    label = ROLE_NAMES.get(role, "全部")
    return _xlsx(
        f"Type-C帳號-{label}.xlsx", USER_HEADER, rows,
        [f"帳號匯出（{label}，共 {len(rows)} 個）",
         "1. 可以直接修改姓名、班級、座號、負責班級，改好存檔後回到「帳號管理」按「匯入」，會依學號更新原本的帳號。",
         "2. 學號是用來對應帳號的，請不要修改。新增的列會變成新帳號（預設密碼是學號）。",
         "3. 「身分」也會照檔案更新，請不要隨便改。只想改學生，匯出時選「學生」就不會動到老師和管理者。",
         "4. 從檔案刪掉某一列，不會刪除那個帳號；要刪除請在「帳號管理」勾選後刪除。",
         "5. 密碼不會匯出，匯入也不會改到密碼。"],
        USER_WIDTHS,
    )


@router.get("/users/template")
def user_template(_: User = Depends(admin_user)):
    return _xlsx(
        "Type-C帳號匯入範本.xlsx",
        USER_HEADER,
        [["110001", "王小明", "301", "1", "學生", ""], ["110002", "李小華", "301", "2", "學生", ""],
         ["t301", "陳老師", "", "", "老師", "301,302"]],
        ["帳號匯入說明",
         "1. 在「填這裡」工作表，一列一個帳號。第一列的欄位名稱不要改。範例的三列可以刪掉，或直接改成你的資料。",
         "2. 學號：學生的帳號。老師的帳號可以自己取，例如 t301。",
         "3. 班級：學生所在的班級，例如 301。座號：學生的座號，可以空白（老師的「班級練習狀況」可以依座號排序）。",
         "4. 身分：學生、老師或管理者。空白就當作學生。",
         "5. 負責班級：只有老師要填，多個班級用逗號分開，例如 301,302。老師只看得到這些班級。",
         "6. 新帳號的預設密碼就是學號（老師就是帳號），第一次登入會要求改密碼。",
         "7. 已經存在的學號會更新姓名、班級和座號，升年級時重新匯入即可，寵物和紀錄都會保留。",
         "8. 想大量修改現有帳號：在「帳號管理」選身分後按「匯出 Excel」，改好再匯入。"],
        USER_WIDTHS,
    )
