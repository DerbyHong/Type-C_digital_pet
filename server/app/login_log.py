"""學生登入紀錄：記下是哪一台電腦（IP、電腦名稱）、什麼時候登入，每個帳號只留最近幾次。"""
import ipaddress
import socket
import struct

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .models import LoginRecord, User


def docker_gateway() -> str:
    """容器的預設閘道。Synology 的 Docker 常常把所有連線都顯示成這個 IP，看不到真正的電腦。"""
    try:
        with open("/proc/net/route") as f:
            for line in f.readlines()[1:]:
                cols = line.split()
                if cols[1] == "00000000":
                    return socket.inet_ntoa(struct.pack("<L", int(cols[2], 16)))
    except (OSError, IndexError, ValueError):
        pass
    return ""


def clean_ip(raw: str) -> str:
    """整理成一般的 IP 寫法；看不懂的、本機（127.0.0.1）都當作沒有。"""
    try:
        ip = ipaddress.ip_address((raw or "").strip())
    except ValueError:
        return ""
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return "" if ip.is_loopback or ip.is_unspecified else str(ip)


def pick_ip(seen: str, reported: str) -> str:
    """學生端回報的 IP 最準；沒有回報（例如舊版學生端、用瀏覽器登入）才用伺服器看到的，但 Docker 閘道不算。"""
    ip = clean_ip(reported)
    if ip:
        return ip
    ip = clean_ip(seen)
    return "" if ip == docker_gateway() else ip


def record(db: Session, user: User, seen_ip: str, reported_ip: str, computer: str) -> None:
    db.add(LoginRecord(user_id=user.id, ip=pick_ip(seen_ip, reported_ip), computer=computer.strip()[:60]))
    db.flush()
    for old in db.scalars(_latest_first(user.id).offset(config.LOGIN_RECORDS_KEPT)):
        db.delete(old)


def recent(db: Session, user_id: int) -> list[LoginRecord]:
    return list(db.scalars(_latest_first(user_id).limit(config.LOGIN_RECORDS_KEPT)))


def _latest_first(user_id: int):
    return select(LoginRecord).where(LoginRecord.user_id == user_id).order_by(LoginRecord.id.desc())
