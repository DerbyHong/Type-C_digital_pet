"""管理者（資訊老師）：帳號管理、題庫新增與審核上架、批次匯入。"""
import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..game import text_units
from ..models import Text_, User
from ..security import admin_user, hash_secret
from ..zhuyin import annotate
from .staff import reset_password

router = APIRouter(prefix="/api/admin", tags=["admin"])

ROLE_ALIASES = {"學生": "student", "老師": "teacher", "導師": "teacher", "管理者": "admin",
                "student": "student", "teacher": "teacher", "admin": "admin", "": "student"}


def user_row(u: User) -> dict:
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "role": u.role,
            "class_name": u.class_name, "teacher_classes": u.teacher_classes, "active": u.active,
            "locked": u.locked, "must_change_password": u.must_change_password}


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
    teacher_classes: str = Field(default="", max_length=200)


def _apply_user(u: User, body: UserIn):
    if body.role not in ("student", "teacher", "admin"):
        raise HTTPException(400, "身分不正確")
    u.display_name = body.display_name.strip()
    u.role = body.role
    u.class_name = body.class_name.strip()
    u.teacher_classes = ",".join(c.strip() for c in body.teacher_classes.replace("、", ",").split(",") if c.strip())


@router.post("/users")
def create_user(body: UserIn, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    username = body.username.strip()
    if db.scalar(select(User).where(User.username == username)):
        raise HTTPException(400, f"帳號 {username} 已經存在")
    u = User(username=username, password_hash=hash_secret(username), must_change_password=True)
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
    if body.username.strip() != u.username:
        if db.scalar(select(User).where(User.username == body.username.strip())):
            raise HTTPException(400, "這個帳號已經存在")
        u.username = body.username.strip()
    _apply_user(u, body)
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


USER_COLS = {"學號": "username", "帳號": "username", "姓名": "display_name", "班級": "class_name",
             "身分": "role", "角色": "role", "負責班級": "teacher_classes"}


@router.post("/users/import")
def import_users(file: UploadFile = File(...), _: User = Depends(admin_user), db: Session = Depends(get_db)):
    """欄位：學號、姓名、班級（可選：身分、負責班級）。已存在的學號會更新姓名與班級（升年級時用）。"""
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
        if u is None:
            u = User(username=username, password_hash=hash_secret(username), must_change_password=True)
            db.add(u)
            created += 1
        else:
            updated += 1
        u.display_name = (it.get("display_name") or u.display_name or "").strip()
        u.class_name = (it.get("class_name") or "").strip().removesuffix(".0")
        u.role = role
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


TEXT_COLS = {"標題": "title", "篇名": "title", "作者": "author", "來源": "source", "授權說明": "license_note",
             "授權": "license_note", "語言": "language", "年級": "grades", "內容": "content"}


@router.post("/texts/import")
def import_texts(file: UploadFile = File(...), me: User = Depends(admin_user), db: Session = Depends(get_db)):
    """欄位：標題、作者、來源、授權說明、語言（中文/英文）、年級（例如 3-4）、內容。匯入後是「未上架」。"""
    items = _rows_as_dicts(read_table(file), TEXT_COLS)
    created, errors = 0, []
    for i, it in enumerate(items, start=2):
        if not it.get("title") or not it.get("content"):
            errors.append(f"第 {i} 列：缺少標題或內容")
            continue
        lang = "en" if (it.get("language") or "").strip().lower() in ("英文", "en", "english") else "zh"
        grades = (it.get("grades") or "3-6").replace("~", "-").replace("～", "-").split("-")
        try:
            gmin = int(float(grades[0]))
            gmax = int(float(grades[-1]))
        except ValueError:
            gmin, gmax = 3, 6
        t = Text_(created_by=me.id, status="draft", content="")
        _apply_text(t, TextIn(title=it["title"][:100], author=it.get("author", "")[:60],
                              source=it.get("source", "")[:200], license_note=it.get("license_note", "")[:200],
                              language=lang, grade_min=max(1, min(6, gmin)), grade_max=max(1, min(6, gmax)),
                              content=it["content"]))
        db.add(t)
        created += 1
    db.commit()
    return {"created": created, "errors": errors}
