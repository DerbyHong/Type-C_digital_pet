import unicodedata
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    """資料庫一律存 UTC 時間（不帶時區）。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True, index=True)  # 學生用學號
    display_name: Mapped[str] = mapped_column(String(40), default="")
    role: Mapped[str] = mapped_column(String(10), default="student")  # student / teacher / admin
    class_name: Mapped[str] = mapped_column(String(20), default="", index=True)  # 學生所屬班級
    seat_no: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 座號（可以空白）
    teacher_classes: Mapped[str] = mapped_column(String(200), default="")  # 老師負責的班級，逗號分隔
    password_hash: Mapped[str] = mapped_column(String(100))
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    hint_question_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hint_answer_hash: Mapped[str | None] = mapped_column(String(100), nullable=True)
    hint_fail_count: Mapped[int] = mapped_column(Integer, default=0)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    coins: Mapped[int] = mapped_column(Integer, default=0)  # 金幣（跟經驗值、飼料分開，用來在商店買東西）
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    pet: Mapped["Pet | None"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    album: Mapped[list["PetAlbum"]] = relationship(cascade="all, delete-orphan", order_by="PetAlbum.id")

    @property
    def id_login(self) -> bool:
        """一到四年級的學生（班級是 1～4 開頭，例如 301、403）：預設用學號當密碼，不會要求設定密碼和提示問題，
        想改的話可以自己在學生端「變更密碼」。
        班級空白的學生不算，一樣要設定密碼。"""
        first = unicodedata.normalize("NFKC", self.class_name or "").strip()[:1]
        return self.role == "student" and first in ("1", "2", "3", "4")

    @property
    def needs_setup(self) -> bool:
        """登入後要不要先設定。一到四年級不用；升上五年級（班級改成 5xx）後，下次登入就會要求：
        還在用學號的要設定新密碼和提示問題，已經自訂密碼的只要補設提示問題。"""
        return not self.id_login and (self.must_change_password or self.needs_hint_only)

    @property
    def needs_hint_only(self) -> bool:
        return (self.role == "student" and not self.id_login and not self.must_change_password
                and self.hint_question_id is None)

    @property
    def uses_default_password(self) -> bool:
        """一到四年級，而且還在用學號當密碼（沒有自己改過）。"""
        return self.id_login and self.must_change_password

    @property
    def custom_password(self) -> bool:
        """一到四年級，而且自己改過密碼。"""
        return self.id_login and not self.must_change_password

    def classes(self) -> list[str]:
        return [c.strip() for c in self.teacher_classes.split(",") if c.strip()]


class LoginRecord(Base):
    """學生的登入紀錄（每個帳號只留最近幾次），用來查是哪一台電腦登入的。"""
    __tablename__ = "login_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    ip: Mapped[str] = mapped_column(String(45), default="")  # 電腦的 IP（查不到就空白）
    computer: Mapped[str] = mapped_column(String(60), default="")  # 電腦名稱（學生端回報）
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Pet(Base):
    __tablename__ = "pets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    species: Mapped[str] = mapped_column(String(10))  # chick / cat / dog
    name: Mapped[str] = mapped_column(String(20), default="")
    xp: Mapped[int] = mapped_column(Integer, default=0)
    hatched: Mapped[bool] = mapped_column(Boolean, default=False)
    food: Mapped[int] = mapped_column(Integer, default=0)  # 還沒餵的飼料（1 顆 = 1 點經驗值）
    color: Mapped[str] = mapped_column(String(20), default="")  # 毛色（"" = 原色，其他見 client/assets/pets/colors.js）
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    user: Mapped[User] = relationship(back_populates="pet")


class PetAlbum(Base):
    """寵物相簿：滿 15 級領養新寵物時，原本的寵物放進來；也可以把相簿裡的寵物「叫出來」跟桌面上的交換。"""
    __tablename__ = "pet_album"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    species: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(20), default="")
    xp: Mapped[int] = mapped_column(Integer, default=0)
    hatched: Mapped[bool] = mapped_column(Boolean, default=True)  # 換回來的蛋也可以放進相簿
    color: Mapped[str] = mapped_column(String(20), default="")
    graduated_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Purchase(Base):
    """商店買過的東西（內容清單在 shop.py）。同一樣東西只能買一次。"""
    __tablename__ = "purchases"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[str] = mapped_column(String(30))
    price: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Quest(Base):
    """限時任務（內容清單在 quests.py）。"""
    __tablename__ = "quests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    template: Mapped[str] = mapped_column(String(30))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    target: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(10), default="active")  # active / done / expired
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Text_(Base):
    """題庫文章。status: draft（未上架）/ published（已上架）。"""

    __tablename__ = "texts"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    author: Mapped[str] = mapped_column(String(60), default="")
    source: Mapped[str] = mapped_column(String(200), default="")
    license_note: Mapped[str] = mapped_column(String(200), default="")
    language: Mapped[str] = mapped_column(String(2), default="zh")  # zh / en
    grade_min: Mapped[int] = mapped_column(Integer, default=3)
    grade_max: Mapped[int] = mapped_column(Integer, default=6)
    content: Mapped[str] = mapped_column(Text)
    zhuyin: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 每個字的注音（標點為 ""）
    status: Mapped[str] = mapped_column(String(10), default="draft")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class PracticeSession(Base):
    __tablename__ = "practice_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # 學生端產生，避免補傳時重複
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    text_id: Mapped[int | None] = mapped_column(ForeignKey("texts.id", ondelete="SET NULL"), nullable=True)
    text_title: Mapped[str] = mapped_column(String(100), default="")
    language: Mapped[str] = mapped_column(String(2))
    mode: Mapped[str] = mapped_column(String(10))  # text / zhuyin / letter
    started_at: Mapped[datetime] = mapped_column(DateTime)
    duration_sec: Mapped[float] = mapped_column(Float, default=0)
    correct_units: Mapped[int] = mapped_column(Integer, default=0)
    wrong_units: Mapped[int] = mapped_column(Integer, default=0)
    total_keys: Mapped[int] = mapped_column(Integer, default=0)
    xp_awarded: Mapped[int] = mapped_column(Integer, default=0)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    flag_reasons: Mapped[list] = mapped_column(JSON, default=list)
    mistakes: Mapped[list] = mapped_column(JSON, default=list)
    paste_blocked: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
