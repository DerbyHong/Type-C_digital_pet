from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text

from . import config
from .backup import backup_on_upgrade
from .db import Base, SessionLocal, engine
from .routers import admin, auth, staff, student
from .models import User
from .security import set_id_password
from .seed import seed
from .version import VERSION

STATIC = Path(__file__).parent / "static"



def migrate():
    """舊版資料庫補上新欄位（create_all 不會幫已存在的表加欄位）。"""
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        ucols = {row[1] for row in conn.execute(text("PRAGMA table_info(users)"))}
        if ucols and "seat_no" not in ucols:
            conn.execute(text("ALTER TABLE users ADD COLUMN seat_no INTEGER"))
        if ucols and "coins" not in ucols:
            conn.execute(text("ALTER TABLE users ADD COLUMN coins INTEGER NOT NULL DEFAULT 0"))
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(pets)"))}
        if "food" not in cols:
            conn.execute(text("ALTER TABLE pets ADD COLUMN food INTEGER NOT NULL DEFAULT 0"))
        if "color" not in cols:
            conn.execute(text("ALTER TABLE pets ADD COLUMN color VARCHAR(20) NOT NULL DEFAULT ''"))
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(pet_album)"))}
        if cols and "hatched" not in cols:
            conn.execute(text("ALTER TABLE pet_album ADD COLUMN hatched BOOLEAN NOT NULL DEFAULT 1"))
        if cols and "color" not in cols:
            conn.execute(text("ALTER TABLE pet_album ADD COLUMN color VARCHAR(20) NOT NULL DEFAULT ''"))


def reset_id_logins(db):
    """只做一次：從 v0.7.2 以前的版本更新時，把一到四年級的密碼統一改回學號。
    做過就在資料庫記下來（user_version = 1），之後重新啟動或更新，都不會動到學生自己改的密碼。"""
    if engine.dialect.name != "sqlite" or db.scalar(text("PRAGMA user_version")) >= 1:
        return
    for u in db.scalars(select(User).where(User.role == "student")):
        if u.id_login and (u.custom_password or u.hint_question_id is not None):
            set_id_password(u)
    db.flush()
    db.execute(text("PRAGMA user_version = 1"))
    db.commit()


@asynccontextmanager
async def lifespan(_app):
    backup_on_upgrade()
    Base.metadata.create_all(engine)
    migrate()
    with SessionLocal() as db:
        seed(db)
        reset_id_logins(db)
    yield


app = FastAPI(title="Type-C 打字寵物伺服器", version=VERSION, lifespan=lifespan)
app.include_router(auth.router)
app.include_router(student.router)
app.include_router(staff.router)
app.include_router(admin.router)


@app.get("/api/changelog")
def changelog():
    """更新日誌（新的在前面）。client=true 表示那一版學生端有改，要重新安裝學生端。"""
    import json
    return json.loads((Path(__file__).parent / "changelog.json").read_text(encoding="utf-8"))


@app.get("/api/health")
def health():
    return {"ok": True, "name": "Type-C", "version": app.version,
            "client_download_url": config.CLIENT_DOWNLOAD_URL.replace("{version}", VERSION)}


class NoCacheStatic(StaticFiles):
    """後台的 JS、CSS：瀏覽器每次都要先問伺服器有沒有新版，更新伺服器後不會一直用舊的。"""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


app.mount("/static", NoCacheStatic(directory=STATIC), name="static")


@app.get("/", response_class=HTMLResponse)
def index():
    # 檔名後面加上版本號（?v=0.6.2），換新版時瀏覽器一定會重新下載
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = html.replace("/static/app.js", f"/static/app.js?v={VERSION}").replace("/static/style.css", f"/static/style.css?v={VERSION}")
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})
