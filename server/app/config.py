"""伺服器設定：全部可以用環境變數覆寫（寫在 docker-compose.yml 裡）。"""
import os
import secrets
from pathlib import Path

DATA_DIR = Path(os.environ.get("TYPEC_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.environ.get("TYPEC_DATABASE_URL", f"sqlite:///{DATA_DIR / 'typec.db'}")

# 第一次啟動時建立的管理者帳號（之後登入會被要求改密碼）
ADMIN_USERNAME = os.environ.get("TYPEC_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("TYPEC_ADMIN_PASSWORD", "admin1234")

# 登入憑證有效天數（學生端斷線補傳也靠它，所以給長一點）
TOKEN_DAYS = int(os.environ.get("TYPEC_TOKEN_DAYS", "7"))

# 每個學生帳號保留最近幾次登入紀錄（IP、時間）
LOGIN_RECORDS_KEPT = 5

# 連續答錯提示問題幾次就鎖定
HINT_MAX_FAILS = 5


def _load_secret() -> str:
    env = os.environ.get("TYPEC_SECRET")
    if env:
        return env
    f = DATA_DIR / "secret.key"
    if f.exists():
        return f.read_text().strip()
    s = secrets.token_urlsafe(48)
    f.write_text(s)
    return s


SECRET_KEY = _load_secret()

# 教師後台上「下載學生端」的連結。預設是 GitHub 上和伺服器同一版的安裝檔；
# 如果學校想把安裝檔放在自己的網路芳鄰或 NAS 上，可以用環境變數改成別的網址（{version} 會換成版本號）。
CLIENT_DOWNLOAD_URL = os.environ.get(
    "TYPEC_CLIENT_DOWNLOAD_URL",
    "https://github.com/DerbyHong/Type-C_digital_pet/releases/download/v{version}/TypeC-Setup-{version}.exe",
)

# 學校所在時區與 UTC 的時差（台灣 +8），用來計算「本週」
UTC_OFFSET_HOURS = int(os.environ.get("TYPEC_UTC_OFFSET", "8"))
