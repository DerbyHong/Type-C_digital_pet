"""伺服器換版本時，先自動備份一份資料庫，萬一更新出問題還能還原。"""
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from . import config
from .version import VERSION

log = logging.getLogger("typec")
KEEP = 10


def _db_file() -> Path | None:
    if not config.DATABASE_URL.startswith("sqlite:///"):
        return None
    f = Path(config.DATABASE_URL.removeprefix("sqlite:///"))
    return f if f.exists() else None


def make_backup(name: str) -> Path | None:
    """把資料庫複製一份到 backups/typec-<name>-<時間>.db（最多留 KEEP 份）。"""
    db_file = _db_file()
    if not db_file:
        return None
    folder = config.DATA_DIR / "backups"
    folder.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    made = folder / f"typec-{name}-{stamp}.db"
    src = sqlite3.connect(db_file)
    dst = sqlite3.connect(made)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    for extra in sorted(folder.glob("typec-*.db"), key=lambda p: p.stat().st_mtime)[:-KEEP]:
        extra.unlink()
    return made


def backup_on_upgrade() -> Path | None:
    if not config.DATABASE_URL.startswith("sqlite:///"):
        return None
    marker = config.DATA_DIR / "version.txt"
    old = marker.read_text().strip() if marker.exists() else ""
    made = None
    if _db_file() and old != VERSION:
        made = make_backup(f"v{old or 'unknown'}-before-v{VERSION}")
        log.warning("Type-C 版本 %s → %s，已備份資料庫到 %s", old or "?", VERSION, made)
    marker.write_text(VERSION)
    return made
