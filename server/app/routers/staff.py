"""老師端：看自己班上的學生練習狀況、重設密碼、解除鎖定。"""
from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config, login_log, shop
from ..db import get_db
from ..game import pet_info
from ..models import PracticeSession, User, now
from ..security import can_see_student, set_id_password, staff_user

router = APIRouter(prefix="/api/staff", tags=["staff"])

MODE_NAMES = {"text": "文字輸入", "zhuyin": "注音輸入", "letter": "字母輸入"}


def local_now():
    return now() + timedelta(hours=config.UTC_OFFSET_HOURS)


def week_start_utc():
    """本週一 00:00（學校時間）換算成 UTC。"""
    ln = local_now()
    monday = (ln - timedelta(days=ln.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return monday - timedelta(hours=config.UTC_OFFSET_HOURS)


def to_local_str(dt) -> str:
    return (dt + timedelta(hours=config.UTC_OFFSET_HOURS)).strftime("%Y-%m-%d %H:%M") if dt else ""


@router.get("/classes")
def classes(user: User = Depends(staff_user), db: Session = Depends(get_db)):
    if user.role == "admin":
        rows = db.scalars(select(User.class_name).where(User.role == "student", User.class_name != "")
                          .distinct().order_by(User.class_name))
        return list(rows)
    return sorted(user.classes())


def _get_student(student_id: int, staff: User, db: Session) -> User:
    st = db.get(User, student_id)
    if not st or st.role != "student" or not can_see_student(staff, st):
        raise HTTPException(404, "找不到這位學生")
    return st


@router.get("/students")
def students(class_name: str, user: User = Depends(staff_user), db: Session = Depends(get_db)):
    if user.role != "admin" and class_name not in user.classes():
        raise HTTPException(403, "你沒有這個班級的權限")
    studs = list(db.scalars(select(User).where(User.role == "student", User.class_name == class_name,
                                               User.active.is_(True))
                         .order_by(User.seat_no.is_(None), User.seat_no, User.username)))  # 依座號，沒座號的排最後
    ids = [s.id for s in studs]
    agg = {}
    if ids:
        for row in db.execute(
            select(PracticeSession.user_id, func.sum(PracticeSession.correct_units),
                   func.sum(PracticeSession.wrong_units), func.max(PracticeSession.started_at), func.count())
            .where(PracticeSession.user_id.in_(ids)).group_by(PracticeSession.user_id)
        ):
            agg[row[0]] = {"correct": row[1] or 0, "wrong": row[2] or 0, "last": row[3], "count": row[4]}
        flags = dict(db.execute(select(PracticeSession.user_id, func.count())
                                .where(PracticeSession.user_id.in_(ids), PracticeSession.flagged.is_(True))
                                .group_by(PracticeSession.user_id)).all())
        week = dict(db.execute(select(PracticeSession.user_id, func.sum(PracticeSession.duration_sec))
                               .where(PracticeSession.user_id.in_(ids),
                                      PracticeSession.started_at >= week_start_utc())
                               .group_by(PracticeSession.user_id)).all())
    else:
        flags, week = {}, {}
    out = []
    for s in studs:
        a = agg.get(s.id, {"correct": 0, "wrong": 0, "last": None, "count": 0})
        total = a["correct"] + a["wrong"]
        p = pet_info(s.pet)
        out.append({
            "id": s.id, "username": s.username, "display_name": s.display_name, "seat_no": s.seat_no,
            "level": p["level"] if p else 0, "stage_name": p["stage_name"] if p else "尚未領養",
            "species_name": p["species_name"] if p else "", "xp": p["xp"] if p else 0, "coins": s.coins or 0,
            "total_correct": a["correct"], "accuracy": round(a["correct"] * 100 / total, 1) if total else None,
            "week_minutes": round((week.get(s.id) or 0) / 60, 1), "last_practice": to_local_str(a["last"]),
            "sessions": a["count"], "flags": flags.get(s.id, 0), "locked": s.locked,
            "must_change_password": s.must_change_password and not s.id_login,
            "id_login": s.uses_default_password, "custom_password": s.custom_password,
        })
    return out


@router.get("/students/{student_id}")
def student_detail(student_id: int, user: User = Depends(staff_user), db: Session = Depends(get_db)):
    st = _get_student(student_id, user, db)
    sessions = list(db.scalars(select(PracticeSession).where(PracticeSession.user_id == st.id)
                               .order_by(PracticeSession.started_at.desc())))
    mistakes = Counter()
    for s in sessions[:200]:
        mistakes.update(s.mistakes or [])
    # 最近 8 週每週正確字數
    ws = week_start_utc()
    weekly = []
    for i in range(7, -1, -1):
        start, end = ws - timedelta(weeks=i), ws - timedelta(weeks=i - 1)
        total = sum(s.correct_units for s in sessions if start <= s.started_at < end)
        weekly.append({"week": (start + timedelta(hours=config.UTC_OFFSET_HOURS)).strftime("%m/%d"),
                       "correct": total})
    return {
        "id": st.id, "username": st.username, "display_name": st.display_name, "class_name": st.class_name,
        "seat_no": st.seat_no,
        "locked": st.locked, "must_change_password": st.must_change_password and not st.id_login,
        "id_login": st.uses_default_password, "custom_password": st.custom_password, "needs_hint": st.needs_hint_only, "pet": pet_info(st.pet),
        "coins": st.coins or 0, "owned": [shop.BY_ID[i]["name"] for i in shop.owned(db, st) if i in shop.BY_ID],
        "sessions": [{
            "started_at": to_local_str(s.started_at), "mode": MODE_NAMES.get(s.mode, s.mode),
            "language": "英文" if s.language == "en" else "中文", "title": s.text_title,
            "correct": s.correct_units, "wrong": s.wrong_units, "duration_sec": round(s.duration_sec),
            "xp": s.xp_awarded, "flagged": s.flagged, "flag_reasons": s.flag_reasons,
        } for s in sessions[:300]],
        "common_mistakes": [{"item": k, "count": v} for k, v in mistakes.most_common(15)],
        "weekly": weekly,
        "logins": [{"at": to_local_str(r.created_at), "ip": r.ip, "computer": r.computer}
                   for r in login_log.recent(db, st.id)],
    }


def reset_password(st: User) -> None:
    """重設成預設密碼（＝帳號），下次登入一定要改（一到四年級可以繼續用學號）。"""
    set_id_password(st)
    st.token_version += 1


@router.post("/students/{student_id}/reset-password")
def staff_reset_password(student_id: int, user: User = Depends(staff_user), db: Session = Depends(get_db)):
    st = _get_student(student_id, user, db)
    reset_password(st)
    db.commit()
    after = "密碼就是學號" if st.id_login else "學生登入後要設定新密碼"
    return {"ok": True, "message": f"已把 {st.username} 的密碼重設成帳號本身，{after}"}


@router.post("/students/{student_id}/unlock")
def unlock(student_id: int, user: User = Depends(staff_user), db: Session = Depends(get_db)):
    st = _get_student(student_id, user, db)
    st.locked = False
    st.hint_fail_count = 0
    db.commit()
    return {"ok": True}
