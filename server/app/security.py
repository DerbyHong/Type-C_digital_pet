import bcrypt
from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import User

_serializer = URLSafeTimedSerializer(config.SECRET_KEY, salt="typec-token")

HINT_QUESTIONS = {
    1: "你的第一隻寵物或玩偶叫什麼名字？",
    2: "你最喜歡的一本書是哪一本？",
    3: "你幼稚園老師姓什麼？",
    4: "你小時候最喜歡的玩具是什麼？",
    5: "你最難忘的一次旅行去了哪裡？",
    6: "你出生在哪一個城市？",
}


def hash_secret(raw: str) -> str:
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt()).decode()


def hash_id_password(username: str) -> str:
    """預設密碼（＝帳號）的雜湊。這種密碼本來就是公開的，用最快的設定，一次處理全校學生也不會卡住。"""
    return bcrypt.hashpw(username.encode("utf-8"), bcrypt.gensalt(rounds=4)).decode()


def set_id_password(user: User) -> None:
    """把密碼設回預設值（＝帳號）。一到四年級就一直用這個密碼，並且清掉提示問題；其他人下次登入要設定新密碼。"""
    user.password_hash = hash_id_password(user.username)
    user.must_change_password = True
    user.locked = False
    user.hint_fail_count = 0
    if user.id_login:
        user.hint_question_id = None
        user.hint_answer_hash = None


def sync_id_login(user: User) -> bool:
    """一到四年級的學生如果還留著自訂密碼或提示問題，改回學號。回傳有沒有改。"""
    if not user.id_login or (user.must_change_password and user.hint_question_id is None):
        return False
    set_id_password(user)
    return True


def check_secret(raw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(raw.encode("utf-8"), hashed.encode())
    except ValueError:
        return False


def normalize_answer(ans: str) -> str:
    """提示答案不分大小寫、不管空白，避免小朋友因為多打一個空格就答錯。"""
    return "".join(ans.split()).lower()


def make_token(user: User) -> str:
    return _serializer.dumps({"uid": user.id, "v": user.token_version})


def _user_from_token(token: str, db: Session) -> User:
    try:
        data = _serializer.loads(token, max_age=config.TOKEN_DAYS * 86400)
    except SignatureExpired:
        raise HTTPException(401, "登入已過期，請重新登入")
    except BadSignature:
        raise HTTPException(401, "請先登入")
    user = db.get(User, data.get("uid"))
    if not user or not user.active or user.token_version != data.get("v"):
        raise HTTPException(401, "請重新登入")
    return user


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else request.cookies.get("typec_token", "")
    if not token:
        raise HTTPException(401, "請先登入")
    return _user_from_token(token, db)


def ready_user(user: User = Depends(current_user)) -> User:
    """已經完成改密碼設定的使用者。"""
    if user.needs_setup:
        raise HTTPException(403, "請先設定新密碼")
    return user


def staff_user(user: User = Depends(ready_user)) -> User:
    if user.role not in ("teacher", "admin"):
        raise HTTPException(403, "只有老師可以使用")
    return user


def admin_user(user: User = Depends(ready_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "只有管理者可以使用")
    return user


def can_see_student(staff: User, student: User) -> bool:
    if staff.role == "admin":
        return True
    return student.role == "student" and student.class_name in staff.classes()
