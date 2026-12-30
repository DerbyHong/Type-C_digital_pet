"""經驗值、等級、成長階段與反作弊規則。學生端只負責顯示，數字一律以伺服器計算為準。"""

# 每打對一個單位（中文 1 字／英文 1 單字）得到的經驗值
XP_PER_UNIT = {"text": 2, "zhuyin": 1, "letter": 1}  # 注音／字母模式每單位是文字模式的一半，整篇打完另有獎勵（completion_bonus）

VALID_MODES = {"zh": {"text", "zhuyin"}, "en": {"text", "letter"}}

# 反作弊：以 1 分鐘為一段，超過門檻的那一分鐘不算經驗值
CHEAT_LIMITS = {
    ("zh", "text"): ("correct", 100, "中文每分鐘超過 100 字"),
    ("en", "text"): ("letters", 400, "英文每分鐘超過 400 個字母"),
    ("zh", "zhuyin"): ("keys", 300, "每分鐘超過 300 個按鍵"),
    ("en", "letter"): ("keys", 300, "每分鐘超過 300 個按鍵"),
}

# 蛋要累積多少經驗值才會孵化（大約打完一首短詩）。快孵化時蛋殼會漸漸出現裂痕。
HATCH_XP = 20

# 最高等級（滿級之後經驗值照樣累積，但等級不再增加）
MAX_LEVEL = 15
COLOR_LEVEL = 5  # 換毛色在幾級解鎖（跟學生端 shared/unlocks.js 一樣）

# 成長階段：每 5 級進化一次。蛋孵化後是 Lv1 幼年期，Lv6 成長期，Lv11 成熟期，Lv15 滿級
STAGES = [("baby", 1), ("teen", 6), ("adult", 11)]
STAGE_NAMES = {"egg": "蛋", "baby": "幼年期", "teen": "成長期", "adult": "成熟期"}
# 伺服器要把關的解鎖（其他解鎖只影響學生端畫面，清單在 client/src/shared/unlocks.js）
RENAME_LEVEL = 2   # Lv2 可以幫寵物取名
ADOPT_LEVEL = 15   # Lv15 可以領養第二隻寵物
SPECIES = {"chick": "小雞", "cat": "小貓", "dog": "小狗", "penguin": "企鵝", "pufferfish": "河豚",
           "nian": "年獸", "reindeer": "聖誕麋鹿"}
# 一開始選寵物、Lv.15 免費領養第二隻時，只能選這三種（企鵝、河豚要用金幣在商店買）
STARTER_SPECIES = ("chick", "cat", "dog")


def xp_for_level(level: int) -> int:
    """升到某一級需要的累積經驗值。Lv2=100、Lv6=1500、Lv15=10500。"""
    return 50 * level * (level - 1)


def level_from_xp(xp: int) -> int:
    lv = 1
    while lv < MAX_LEVEL and xp >= xp_for_level(lv + 1):
        lv += 1
    return lv


def stage_for(level: int, hatched: bool) -> str:
    if not hatched:
        return "egg"
    stage = "baby"
    for name, min_level in STAGES:
        if level >= min_level:
            stage = name
    return stage


def album_info(user) -> list[dict]:
    out = []
    for a in user.album:
        level = level_from_xp(a.xp)
        stage = stage_for(level, a.hatched)
        out.append({"id": a.id, "species": a.species, "species_name": SPECIES.get(a.species, a.species), "name": a.name,
                    "xp": a.xp, "level": level, "hatched": a.hatched, "color": a.color or "", "stage": stage, "stage_name": STAGE_NAMES[stage],
                    "graduated_at": a.graduated_at.isoformat()})
    return out


def pet_info(pet) -> dict | None:
    if pet is None:
        return None
    level = level_from_xp(pet.xp)
    cur = xp_for_level(level)
    nxt = None if level >= MAX_LEVEL else xp_for_level(level + 1)  # 滿級時沒有下一級
    stage = stage_for(level, pet.hatched)
    return {
        "species": pet.species,
        "species_name": SPECIES.get(pet.species, pet.species),
        "name": pet.name,
        "xp": pet.xp,
        "level": level,
        "level_xp_start": cur,
        "level_xp_next": nxt,
        "stage": stage,
        "stage_name": STAGE_NAMES[stage],
        "hatched": pet.hatched,
        "hatch_xp": HATCH_XP,
        "max_level": MAX_LEVEL,
        "food": pet.food or 0,
        "color": pet.color or "",
    }


# 注音輸入模式也要練的標點（微軟新注音打法：Ctrl+符號鍵），要和學生端 PUNCT_KEYS 一致
ZHUYIN_PUNCT = "，。？！："


def text_units(language: str, content: str, mode: str = "text") -> int:
    """一篇文章總共有幾個「單位」：中文算字（不含標點與空白），英文算單字。
    注音輸入模式的標點也算（每打對一個也有經驗值）。"""
    if language == "en":
        return len(content.split())
    n = sum(1 for ch in content if is_cjk(ch))
    if mode == "zhuyin":
        n += sum(1 for ch in content if ch in ZHUYIN_PUNCT)
    return n


def completion_bonus(mode: str, total_units: int) -> int:
    """注音／字母輸入模式整篇打完，依文章長度給額外經驗值（約一半）。
    這樣英文兩種模式的得分比例就跟中文一樣（文字模式 2 點；注音／字母模式 1 點＋打完再加一半）。"""
    return -(-total_units // 2) if mode in ("zhuyin", "letter") else 0


def is_cjk(ch: str) -> bool:
    cp = ord(ch)
    return 0x3400 <= cp <= 0x9FFF or 0xF900 <= cp <= 0xFAFF or 0x20000 <= cp <= 0x2FFFF


def score(language: str, mode: str, correct_units: int, minutes: list[dict], max_units: int):
    """回傳 (經驗值, 有效字數, 是否觸發反作弊, 原因列表)。"""
    field, limit, reason = CHEAT_LIMITS[(language, mode)]
    correct_units = max(0, min(correct_units, max_units))
    flagged_minutes = [i for i, m in enumerate(minutes) if int(m.get(field, 0) or 0) > limit]
    lost = sum(max(0, int(minutes[i].get("correct", 0) or 0)) for i in flagged_minutes)
    valid = max(0, correct_units - lost)
    reasons = [f"第 {i + 1} 分鐘：{reason}" for i in flagged_minutes]
    return valid * XP_PER_UNIT[mode], valid, bool(flagged_minutes), reasons
