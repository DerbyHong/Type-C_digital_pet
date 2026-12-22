from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..db import get_db
from ..game import album_info, pet_info
from ..models import User
from .. import login_log, shop
from ..security import (HINT_QUESTIONS, check_secret, current_user, hash_secret, make_token,
                        normalize_answer)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
        "class_name": user.class_name,
        "teacher_classes": user.classes(),
        "must_change_password": user.needs_setup,
        "has_hint": user.hint_question_id is not None,
        "pet": pet_info(user.pet),
        "album": album_info(user),
        "coins": user.coins or 0,
        "owned": owned_items(user),
    }


def owned_items(user: User) -> list[str]:
    """商店買過的東西（學生端用來顯示可以用的背景）。"""
    from sqlalchemy.orm import object_session
    db = object_session(user)
    return shop.owned(db, user) if db else []


class LoginIn(BaseModel):
    username: str
    password: str
    # 學生端回報這台電腦的 IP 和名稱（NAS 的 Docker 有時候只看得到內部閘道的 IP）
    client_ip: str = ""
    computer: str = ""


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username.strip()))
    if not user or not user.active or not check_secret(body.password, user.password_hash):
        raise HTTPException(400, "帳號或密碼不對，請再試一次")
    if user.role == "student":
        login_log.record(db, user, request.client.host if request.client else "", body.client_ip, body.computer)
        db.commit()
    token = make_token(user)
    response.set_cookie("typec_token", token, httponly=True, samesite="lax",
                        max_age=config.TOKEN_DAYS * 86400)
    return {"token": token, "user": user_payload(user)}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("typec_token")
    return {"ok": True}


@router.get("/hint-questions")
def hint_questions():
    return [{"id": k, "text": v} for k, v in HINT_QUESTIONS.items()]


class SetupIn(BaseModel):
    new_password: str = Field(min_length=4, max_length=50)
    hint_question_id: int | None = None
    hint_answer: str | None = None


@router.post("/setup")
def setup(body: SetupIn, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """第一次登入或老師重設密碼後：設定新密碼（學生還要選提示問題）。"""
    if user.id_login:
        raise HTTPException(400, "一到四年級的密碼就是學號，不用另外設定")
    if body.hint_question_id is not None:
        if body.hint_question_id not in HINT_QUESTIONS or not (body.hint_answer or "").strip():
            raise HTTPException(400, "請選一個提示問題並填寫答案")
        user.hint_question_id = body.hint_question_id
        user.hint_answer_hash = hash_secret(normalize_answer(body.hint_answer))
    elif user.role == "student" and user.hint_question_id is None:
        raise HTTPException(400, "請選一個提示問題並填寫答案")
    if body.new_password == user.username:
        raise HTTPException(400, "密碼不能跟帳號一樣")
    user.password_hash = hash_secret(body.new_password)
    user.must_change_password = False
    user.token_version += 1
    db.commit()
    token = make_token(user)
    response.set_cookie("typec_token", token, httponly=True, samesite="lax",
                        max_age=config.TOKEN_DAYS * 86400)
    return {"token": token, "user": user_payload(user)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_payload(user)


@router.get("/hint")
def get_hint(username: str, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == username.strip()))
    if user and user.id_login:
        raise HTTPException(400, "一到四年級的密碼就是你的學號，回到登入畫面，帳號和密碼都輸入學號就可以了")
    if not user or user.hint_question_id is None:
        raise HTTPException(404, "這個帳號沒有設定提示問題，請找老師幫你重設密碼")
    if user.locked:
        raise HTTPException(423, "答錯太多次，帳號暫時鎖住了，請找老師幫忙")
    return {"question": HINT_QUESTIONS[user.hint_question_id]}


class HintResetIn(BaseModel):
    username: str
    answer: str
    new_password: str = Field(min_length=4, max_length=50)


@router.post("/reset-by-hint")
def reset_by_hint(body: HintResetIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username.strip()))
    if not user or user.hint_question_id is None:
        raise HTTPException(404, "這個帳號沒有設定提示問題，請找老師幫你重設密碼")
    if user.locked:
        raise HTTPException(423, "答錯太多次，帳號暫時鎖住了，請找老師幫忙")
    if not check_secret(normalize_answer(body.answer), user.hint_answer_hash):
        user.hint_fail_count += 1
        left = config.HINT_MAX_FAILS - user.hint_fail_count
        if left <= 0:
            user.locked = True
            db.commit()
            raise HTTPException(423, "答錯太多次，帳號暫時鎖住了，請找老師幫忙")
        db.commit()
        raise HTTPException(400, f"答案不對，還可以再試 {left} 次")
    if body.new_password == user.username:
        raise HTTPException(400, "密碼不能跟帳號一樣")
    user.password_hash = hash_secret(body.new_password)
    user.hint_fail_count = 0
    user.must_change_password = False
    user.token_version += 1
    db.commit()
    return {"ok": True}
