from app.game import completion_bonus, level_from_xp, score, stage_for, text_units, xp_for_level


def test_levels():
    assert level_from_xp(0) == 1
    assert level_from_xp(99) == 1
    assert level_from_xp(100) == 2
    assert level_from_xp(xp_for_level(15)) == 15
    assert level_from_xp(10**7) == 15  # 最高 15 級
    assert stage_for(1, False) == "egg"
    assert stage_for(1, True) == "baby"
    assert stage_for(5, True) == "baby"
    assert stage_for(6, True) == "teen"
    assert stage_for(10, True) == "teen"
    assert stage_for(11, True) == "adult"
    assert stage_for(15, True) == "adult"


def test_units():
    assert text_units("zh", "床前明月光，疑是地上霜。") == 10
    assert text_units("en", "Twinkle, twinkle, little star") == 4


def test_score_modes_and_cheat():
    assert score("zh", "text", 10, [{"correct": 10}], 24)[0] == 20
    assert score("zh", "zhuyin", 10, [{"correct": 10, "keys": 40}], 24)[0] == 10
    # 第二分鐘太快：那一分鐘的字不算
    xp, valid, flagged, reasons = score("zh", "text", 150, [{"correct": 40}, {"correct": 110}], 500)
    assert (xp, valid, flagged) == (80, 40, True)
    assert "第 2 分鐘" in reasons[0]
    # 回報的字數不能超過文章字數
    assert score("zh", "text", 999, [{"correct": 20}], 20)[1] == 20


def test_completion_bonus_same_ratio_for_zh_and_en():
    # 注音／字母模式整篇打完都加「總數的一半」，英文兩種模式的比例跟中文一樣
    assert completion_bonus("zhuyin", 24) == 12
    assert completion_bonus("letter", 25) == 13
    assert completion_bonus("text", 24) == 0
