"""伺服器換版本時，先自動備份一份資料庫，萬一更新出問題還能還原。"""
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from . import config
from .version import VERSION

log = logging.getLogger("typec")
KEEP = 10


def backup_on_upgrade() -> Path | None:
    if not config.DATABASE_URL.startswith("sqlite:///"):
        return None
    db_file = Path(config.DATABASE_URL.removeprefix("sqlite:///"))
    marker = config.DATA_DIR / "version.txt"
    old = marker.read_text().strip() if marker.exists() else ""
    made = None
    if db_file.exists() and old != VERSION:
        folder = config.DATA_DIR / "backups"
        folder.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        made = folder / f"typec-v{old or 'unknown'}-before-v{VERSION}-{stamp}.db"
        src = sqlite3.connect(db_file)
        dst = sqlite3.connect(made)
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
        for extra in sorted(folder.glob("typec-*.db"))[:-KEEP]:
            extra.unlink()
        log.warning("Type-C 版本 %s → %s，已備份資料庫到 %s", old or "?", VERSION, made)
    marker.write_text(VERSION)
    return made
