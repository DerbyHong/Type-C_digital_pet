"""自動幫中文字標注音（台灣讀音），標點與英文為空字串。破音字由管理者在後台修正。"""
from pypinyin import Style, pinyin

from .game import is_cjk

# pypinyin 是以大陸讀音為主，這裡修正幾個台灣常見的不同讀音
TW_FIX = {
    "誰": "ㄕㄟˊ", "期": "ㄑㄧˊ", "微": "ㄨㄟ", "危": "ㄨㄟˊ", "企": "ㄑㄧˋ",
    "垃": "ㄌㄜˋ", "圾": "ㄙㄜˋ", "頸": "ㄐㄧㄥˇ", "暫": "ㄓㄢˋ", "研": "ㄧㄢˊ",
    "綜": "ㄗㄨㄥˋ", "擁": "ㄩㄥ", "法": "ㄈㄚˇ", "髮": "ㄈㄚˇ", "質": "ㄓˊ",
}


def annotate(content: str) -> list[str]:
    chars = list(content)
    py = pinyin(content, style=Style.BOPOMOFO, errors=lambda s: [""] * len(s))
    # pypinyin 對每個字元回傳一個結果（errors 對連續非中文字回傳多個空字串）
    flat = [p[0] if p else "" for p in py]
    if len(flat) != len(chars):  # 保險：長度對不上就逐字處理
        flat = [pinyin(c, style=Style.BOPOMOFO)[0][0] if is_cjk(c) else "" for c in chars]
    out = []
    for c, z in zip(chars, flat):
        if not is_cjk(c):
            out.append("")
        else:
            out.append(TW_FIX.get(c, z))
    return out
