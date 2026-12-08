from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import config
from .backup import backup_on_upgrade
from .db import Base, SessionLocal, engine
from .routers import admin, auth, staff, student
from .seed import seed
from .version import VERSION

STATIC = Path(__file__).parent / "static"



def migrate():
    """舊版資料庫補上新欄位（create_all 不會幫已存在的表加欄位）。"""
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(pets)"))}
        if "food" not in cols:
            conn.execute(text("ALTER TABLE pets ADD COLUMN food INTEGER NOT NULL DEFAULT 0"))


@asynccontextmanager
async def lifespan(_app):
    backup_on_upgrade()
    Base.metadata.create_all(engine)
    migrate()
    with SessionLocal() as db:
        seed(db)
    yield


app = FastAPI(title="Type-C 打字寵物伺服器", version=VERSION, lifespan=lifespan)
app.include_router(auth.router)
app.include_router(student.router)
app.include_router(staff.router)
app.include_router(admin.router)


@app.get("/api/health")
def health():
    return {"ok": True, "name": "Type-C", "version": app.version,
            "client_download_url": config.CLIENT_DOWNLOAD_URL.replace("{version}", VERSION)}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
