"""第一次啟動時建立管理者帳號與第一批題庫（已上架）。"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .models import Text_, User
from .security import hash_secret
from .zhuyin import annotate

POEMS = [
    # (篇名, 作者, 內容, 年級下限, 年級上限, 破音字修正 {位置: 注音})
    ("靜夜思", "李白", "床前明月光，疑是地上霜。舉頭望明月，低頭思故鄉。", 3, 6, {}),
    ("春曉", "孟浩然", "春眠不覺曉，處處聞啼鳥。夜來風雨聲，花落知多少。", 3, 6, {}),
    ("憫農詩", "李紳", "鋤禾日當午，汗滴禾下土。誰知盤中飧，粒粒皆辛苦。", 3, 6, {}),
    ("登鸛雀樓", "王之渙", "白日依山盡，黃河入海流。欲窮千里目，更上一層樓。", 4, 6, {4: "ㄐㄧㄣˋ"}),
    ("遊子吟", "孟郊", "慈母手中線，遊子身上衣。臨行密密縫，意恐遲遲歸。誰言寸草心，報得三春暉。", 5, 6,
     {7: "ㄗˇ", 16: "ㄈㄥˊ"}),
]

ENGLISH = [
    ("Twinkle, Twinkle, Little Star", "Jane Taylor (1806)",
     "Twinkle, twinkle, little star, how I wonder what you are! Up above the world so high, like a diamond in the sky.",
     3, 6),
    ("The Lion and the Mouse", "Aesop (retold)",
     "A little mouse woke up a big lion. The lion let the mouse go. One day the lion was caught in a net. "
     "The little mouse came and cut the net. Little friends can be great friends.",
     4, 6),
]


def seed(db: Session) -> None:
    if not db.scalar(select(User).where(User.role == "admin")):
        db.add(User(
            username=config.ADMIN_USERNAME, display_name="管理者", role="admin",
            password_hash=hash_secret(config.ADMIN_PASSWORD), must_change_password=True,
        ))
    if not db.scalar(select(Text_).limit(1)):
        order = 0
        for title, author, content, gmin, gmax, fixes in POEMS:
            zy = annotate(content)
            for i, z in fixes.items():
                zy[i] = z
            order += 1
            db.add(Text_(title=title, author=author, content=content, zhuyin=zy, language="zh",
                         grade_min=gmin, grade_max=gmax, status="published", sort_order=order,
                         source="花蓮縣打字練習網（唐詩）", license_note="公版（作者過世已久）"))
        for title, author, content, gmin, gmax in ENGLISH:
            order += 1
            db.add(Text_(title=title, author=author, content=content, language="en",
                         grade_min=gmin, grade_max=gmax, status="published", sort_order=order,
                         source="公版文本（測試用）", license_note="公版"))
    db.commit()
