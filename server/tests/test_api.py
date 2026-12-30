import io

from conftest import login, make_student


def test_first_login_requires_setup(client):
    h, data = login(client, "admin", "admin1234")
    assert data["user"]["must_change_password"]
    client.cookies.clear()
    assert client.get("/api/staff/classes", headers=h).status_code == 403


def test_student_flow(client, admin):
    s = make_student(client, admin)
    texts = client.get("/api/texts?language=zh", headers=s).json()
    assert [t["title"] for t in texts][:2] == ["靜夜思", "春曉"]
    poem = texts[0]
    assert len(poem["zhuyin"]) == len(poem["content"])
    assert poem["zhuyin"][0] == "ㄔㄨㄤˊ"

    assert client.post("/api/pet", json={"species": "chick", "name": "嗶嗶"}, headers=s).json()["stage"] == "egg"
    body = {"client_id": "abc12345", "text_id": poem["id"], "mode": "text",
            "started_at": "2026-12-07T09:00:00+08:00", "duration_sec": 90, "correct_units": 18,
            "wrong_units": 2, "minutes": [{"correct": 12}, {"correct": 6}], "mistakes": ["霜", "鄉"]}
    r = client.post("/api/practice", json=body, headers=s).json()
    # 36 點：20 點拿去孵蛋，剩下 16 顆變成飼料
    assert r["xp_awarded"] == 36 and r["hatched_now"] and r["pet"]["stage"] == "baby"
    assert (r["egg_xp"], r["food_awarded"], r["pet"]["xp"], r["pet"]["food"]) == (20, 16, 20, 16)
    # 補傳重複送出不會重複加分
    r2 = client.post("/api/practice", json=body, headers=s).json()
    assert r2["duplicate"] and r2["pet"]["food"] == 16
    # 自己餵飼料才會變成經驗值
    f = client.post("/api/pet/feed", json={"amount": 10}, headers=s).json()
    assert (f["fed"], f["pet"]["xp"], f["pet"]["food"]) == (10, 30, 6)
    f = client.post("/api/pet/feed", json={}, headers=s).json()  # 全部餵完
    assert (f["fed"], f["pet"]["xp"], f["pet"]["food"]) == (6, 36, 0)
    assert client.post("/api/pet/feed", json={}, headers=s).status_code == 400  # 沒飼料了

    # 打太少還不會孵化
    s2 = make_student(client, admin, "s009")
    client.post("/api/pet", json={"species": "cat"}, headers=s2)
    few = dict(body, client_id="few00001", mode="zhuyin", correct_units=5, minutes=[{"correct": 5, "keys": 20}])
    r = client.post("/api/practice", json=few, headers=s2).json()
    assert not r["hatched_now"] and r["pet"]["stage"] == "egg" and r["pet"]["xp"] == 5
    more = dict(few, client_id="few00002", correct_units=15, minutes=[{"correct": 15, "keys": 60}])
    assert client.post("/api/practice", json=more, headers=s2).json()["hatched_now"]
    egg = make_student(client, admin, "s010")
    client.post("/api/pet", json={"species": "dog"}, headers=egg)
    assert client.post("/api/pet/feed", json={}, headers=egg).status_code == 400  # 蛋不會吃東西

    body2 = dict(body, client_id="zhuyin001", mode="zhuyin", minutes=[{"correct": 18, "keys": 60}])
    assert client.post("/api/practice", json=body2, headers=s).json()["xp_awarded"] == 18
    # 注音模式整篇打完（靜夜思 20 字＋4 個標點＝24），加長度獎勵 12
    done = dict(body, client_id="zhuyin002", mode="zhuyin", correct_units=22, wrong_units=2, completed=True,
                minutes=[{"correct": 22, "keys": 80}])
    r = client.post("/api/practice", json=done, headers=s).json()
    assert (r["xp_awarded"], r["bonus_xp"]) == (34, 12)
    assert r["pet"]["food"] == 18 + 34 and r["pet"]["xp"] == 36  # 沒餵之前經驗值不變

    bad = dict(body, client_id="bad00001", mode="letter")
    assert client.post("/api/practice", json=bad, headers=s).status_code == 400


def test_hint_reset_and_lock(client, admin):
    make_student(client, admin, "s002")
    assert "寵物" in client.get("/api/auth/hint?username=s002").json()["question"]
    ok = client.post("/api/auth/reset-by-hint", json={"username": "s002", "answer": " lucky  dog ",
                                                      "new_password": "newpw1"})
    assert ok.status_code == 200
    login(client, "s002", "newpw1")
    for i in range(4):
        r = client.post("/api/auth/reset-by-hint", json={"username": "s002", "answer": "x", "new_password": "zzzz"})
        assert r.status_code == 400
    r = client.post("/api/auth/reset-by-hint", json={"username": "s002", "answer": "x", "new_password": "zzzz"})
    assert r.status_code == 423
    assert client.get("/api/auth/hint?username=s002").status_code == 423


def test_teacher_sees_only_own_class(client, admin):
    s1 = make_student(client, admin, "s101", "501")
    make_student(client, admin, "s201", "601")
    client.post("/api/admin/users", json={"username": "t501", "role": "teacher", "teacher_classes": "501"},
                headers=admin)
    h, _ = login(client, "t501", "t501")
    t = {"Authorization": f"Bearer {client.post('/api/auth/setup', json={'new_password': 'teach1'}, headers=h).json()['token']}"}
    client.cookies.clear()
    assert client.get("/api/staff/classes", headers=t).json() == ["501"]
    assert client.get("/api/staff/students?class_name=601", headers=t).status_code == 403
    rows = client.get("/api/staff/students?class_name=501", headers=t).json()
    assert [r["username"] for r in rows] == ["s101"]
    sid = rows[0]["id"]
    other = client.get("/api/staff/students?class_name=601", headers=admin).json()[0]["id"]
    assert client.get(f"/api/staff/students/{other}", headers=t).status_code == 404

    client.post("/api/pet", json={"species": "cat"}, headers=s1)
    detail = client.get(f"/api/staff/students/{sid}", headers=t).json()
    assert detail["pet"]["species_name"] == "小貓" and len(detail["weekly"]) == 8

    assert client.post(f"/api/staff/students/{sid}/reset-password", headers=t).status_code == 200
    assert client.get("/api/texts", headers=s1).status_code == 401  # 舊的登入失效
    _, data = login(client, "s101", "s101")
    assert data["user"]["must_change_password"]


def test_admin_text_review_and_import(client, admin):
    s = make_student(client, admin)
    t = client.post("/api/admin/texts", json={"title": "測試", "content": "長大了。", "language": "zh"},
                    headers=admin).json()
    assert t["status"] == "draft" and t["zhuyin"][0]
    assert "測試" not in [x["title"] for x in client.get("/api/texts", headers=s).json()]
    fixed = list(t["zhuyin"])
    fixed[0] = "ㄓㄤˇ"
    client.put(f"/api/admin/texts/{t['id']}", json={"title": "測試", "content": "長大了。", "zhuyin": fixed},
               headers=admin)
    client.post(f"/api/admin/texts/{t['id']}/status", json={"status": "published"}, headers=admin)
    got = [x for x in client.get("/api/texts", headers=s).json() if x["title"] == "測試"][0]
    assert got["zhuyin"][0] == "ㄓㄤˇ"

    csv_text = "標題,作者,語言,年級,內容\n小星星,童謠,英文,3-4,Twinkle twinkle\n".encode("cp950")
    r = client.post("/api/admin/texts/import", files={"file": ("a.csv", io.BytesIO(csv_text), "text/csv")},
                    headers=admin).json()
    assert r["created"] == 1


def test_user_import(client, admin):
    data = "學號,姓名,班級\n110001,王小明,301\n110002,李小華,301\n".encode("utf-8-sig")
    r = client.post("/api/admin/users/import", files={"file": ("u.csv", io.BytesIO(data), "text/csv")},
                    headers=admin).json()
    assert r == {"created": 2, "updated": 0, "errors": []}
    data = "學號,姓名,班級\n110001,王小明,401\n".encode("utf-8")
    r = client.post("/api/admin/users/import", files={"file": ("u.csv", io.BytesIO(data), "text/csv")},
                    headers=admin).json()
    assert r["updated"] == 1
    _, d = login(client, "110001", "110001")
    assert d["user"]["class_name"] == "401"


def test_health_version(client):
    from app.version import VERSION
    h = client.get("/api/health").json()
    assert h["version"] == VERSION
    assert h["client_download_url"].endswith(f"/v{VERSION}/TypeC-Setup-{VERSION}.exe")


def test_backup_on_upgrade(client, admin):
    from app import backup, config
    (config.DATA_DIR / "version.txt").write_text("0.0.1")
    made = backup.backup_on_upgrade()
    assert made and made.exists() and "v0.0.1-before" in made.name
    assert backup.backup_on_upgrade() is None  # 同一版本不會重複備份


def test_excel_templates_round_trip(client, admin):
    r = client.get("/api/admin/texts/template", headers=admin)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    res = client.post("/api/admin/texts/import", headers=admin,
                      files={"file": ("t.xlsx", io.BytesIO(r.content), "application/octet-stream")}).json()
    assert (res["created"], res["updated"], res["errors"]) == (2, 0, [])
    r = client.get("/api/admin/users/template", headers=admin)
    res = client.post("/api/admin/users/import", headers=admin,
                      files={"file": ("u.xlsx", io.BytesIO(r.content), "application/octet-stream")}).json()
    assert res["created"] == 3 and not res["errors"]
    _, d = login(client, "t301", "t301")
    assert d["user"]["teacher_classes"] == ["301", "302"]


def test_rename_and_adopt_unlocks(client, admin):
    from app.db import SessionLocal
    from app.models import User

    s = make_student(client, admin, "s020")
    client.post("/api/pet", json={"species": "chick"}, headers=s)
    assert client.put("/api/pet/name", json={"name": "阿黃"}, headers=s).status_code == 400  # Lv2 才能取名
    assert client.post("/api/pet/adopt", json={"species": "cat"}, headers=s).status_code == 400
    with SessionLocal() as db:
        u = db.query(User).filter_by(username="s020").one()
        u.pet.hatched, u.pet.xp, u.pet.food = True, 100, 5
        db.commit()
    assert client.put("/api/pet/name", json={"name": "阿黃"}, headers=s).json()["name"] == "阿黃"
    assert client.post("/api/pet/adopt", json={"species": "cat"}, headers=s).status_code == 400  # 還沒 15 級
    with SessionLocal() as db:
        u = db.query(User).filter_by(username="s020").one()
        u.pet.xp = 10500
        db.commit()
    r = client.post("/api/pet/adopt", json={"species": "cat", "name": "咪咪"}, headers=s).json()
    assert r["pet"]["stage"] == "egg" and r["pet"]["name"] == "咪咪" and r["pet"]["food"] == 5
    assert [(a["name"], a["xp"]) for a in r["album"]] == [("阿黃", 10500)]
    assert client.get("/api/auth/me", headers=s).json()["album"][0]["species"] == "chick"
    # 叫出相簿裡的阿黃：跟桌面上的蛋（咪咪）交換，飼料留在桌面
    aid = r["album"][0]["id"]
    r = client.post("/api/pet/swap", json={"album_id": aid}, headers=s).json()
    assert (r["pet"]["name"], r["pet"]["level"], r["pet"]["food"]) == ("阿黃", 15, 5)
    assert [(a["name"], a["hatched"], a["stage"]) for a in r["album"]] == [("咪咪", False, "egg")]
    # 滿級還是可以餵飼料，經驗值繼續累積
    f = client.post("/api/pet/feed", json={}, headers=s).json()
    assert (f["pet"]["xp"], f["pet"]["level"], f["pet"]["level_xp_next"]) == (10505, 15, None)
    # 再換回來
    r = client.post("/api/pet/swap", json={"album_id": aid}, headers=s).json()
    assert r["pet"]["name"] == "咪咪" and r["pet"]["stage"] == "egg" and r["album"][0]["xp"] == 10505
    assert client.post("/api/pet/swap", json={"album_id": 99999}, headers=s).status_code == 404


def test_admin_pet_test_tools(client, admin):
    s = make_student(client, admin, "s030")
    client.post("/api/pet", json={"species": "dog"}, headers=s)
    uid = client.get("/api/auth/me", headers=s).json()["id"]
    assert client.post(f"/api/admin/users/{uid}/pet-test", json={"level": 7}, headers=s).status_code == 403
    p = client.post(f"/api/admin/users/{uid}/pet-test", json={"level": 7, "add_food": 50}, headers=admin).json()
    assert (p["level"], p["stage"], p["food"]) == (7, "teen", 50)
    p = client.post(f"/api/admin/users/{uid}/pet-test", json={"level": 0}, headers=admin).json()
    assert p["stage"] == "egg" and p["xp"] == 0
    assert client.delete(f"/api/admin/users/{uid}/pet", headers=admin).json()["ok"]
    assert client.get("/api/auth/me", headers=s).json()["pet"] is None
    assert client.post("/api/pet", json={"species": "cat"}, headers=s).json()["stage"] == "egg"


def test_quests(client, admin):
    from datetime import timedelta

    from app.db import SessionLocal
    from app.models import Quest

    s = make_student(client, admin, "s040")
    client.post("/api/pet", json={"species": "chick"}, headers=s)
    qs = client.get("/api/quests", headers=s).json()
    assert len(qs) == 1 and qs[0]["template"] == "type100" and qs[0]["days_left"] in (13, 14)
    assert len(client.get("/api/quests", headers=s).json()) == 1  # 一天最多出一個
    # 讓上一個任務變成 1 天前出現的 → 再出一個，而且不重複
    with SessionLocal() as db:
        for q in db.query(Quest).all():
            q.created_at -= timedelta(days=1)
        db.commit()
    qs = client.get("/api/quests", headers=s).json()
    assert [q["template"] for q in qs] == ["type100", "zhuyin_full"]
    # 打字進度：打對 18 字（文字模式），還沒滿 100
    poem = client.get("/api/texts?language=zh", headers=s).json()[0]
    body = {"client_id": "quest0001", "text_id": poem["id"], "mode": "text", "started_at": "2026-12-08T09:00:00+08:00",
            "duration_sec": 90, "correct_units": 18, "wrong_units": 2, "minutes": [{"correct": 18}]}
    r = client.post("/api/practice", json=body, headers=s).json()
    assert r["quests_done"] == []
    assert client.get("/api/quests", headers=s).json()[0]["progress"] == 18
    # 注音模式整篇打完 → 完成指法挑戰，得到飼料
    done = dict(body, client_id="quest0002", mode="zhuyin", correct_units=24, wrong_units=0, completed=True,
                minutes=[{"correct": 24, "keys": 90}])
    r = client.post("/api/practice", json=done, headers=s).json()
    assert [d["title"] for d in r["quests_done"]] == ["指法挑戰：注音模式打完一篇"]
    # 管理者測試工具：直接加任務，最多 3 個
    uid = client.get("/api/auth/me", headers=s).json()["id"]
    qs = client.post(f"/api/admin/users/{uid}/quest-test", json={"action": "add"}, headers=admin).json()
    qs = client.post(f"/api/admin/users/{uid}/quest-test", json={"action": "add"}, headers=admin).json()
    assert len(qs) == 3
    assert client.post(f"/api/admin/users/{uid}/quest-test", json={"action": "add"}, headers=admin).status_code == 400
    # 滑鼠任務、鍵盤知識
    tpl = [q["template"] for q in qs]
    assert "text_full" in tpl and "letter_full" in tpl and "zhuyin_full" not in tpl  # 完成過的不重複
    # 過期
    with SessionLocal() as db:
        for q in db.query(Quest).filter_by(status="active").all():
            q.expires_at -= timedelta(days=15)
        db.commit()
    got = client.get("/api/quests", headers=s).json()
    assert got == []  # 舊的都過期了（今天已經出過新任務，所以明天才會再出）
    client.post(f"/api/admin/users/{uid}/quest-test", json={"action": "clear"}, headers=admin)
    with SessionLocal() as db:
        from app import quests as Q
        from app.models import User
        u = db.query(User).filter_by(username="s040").one()
        for tid in ("mouse_rub", "kb_space"):
            db.add(Quest(user_id=u.id, template=tid, target=Q.BY_ID[tid].get("target", 1), status="active",
                         expires_at=Q.now() + timedelta(days=14)))
        db.commit()
    for _ in range(3):
        r = client.post("/api/quests/event", json={"event": "pet"}, headers=s).json()
    assert r["quests_done"][0]["reward"] == 15
    kb = [q for q in r["quests"] if q["template"] == "kb_space"][0]
    assert not client.post(f"/api/quests/{kb['id']}/answer", json={"choice": 1}, headers=s).json()["correct"]
    r = client.post(f"/api/quests/{kb['id']}/answer", json={"choice": 0}, headers=s).json()
    assert r["correct"] and r["quests"] == []


def test_bulk_publish(client, admin):
    r = client.post("/api/admin/texts/import", files={"file": ("t.csv", "標題,作者,語言,年級,內容\n甲,某,中文,3-4,一二三。\n乙,某,中文,3-4,四五六。\n".encode(), "text/csv")}, headers=admin).json()
    assert r["created"] == 2
    drafts = [t["id"] for t in client.get("/api/admin/texts", headers=admin).json() if t["status"] == "draft"]
    assert client.post("/api/admin/texts/status-bulk", json={"ids": drafts, "status": "published"}, headers=admin).json()["changed"] == len(drafts)
    assert all(t["status"] == "published" for t in client.get("/api/admin/texts", headers=admin).json())
    assert client.post("/api/admin/texts/status-bulk", json={"ids": drafts, "status": "nope"}, headers=admin).status_code == 400


def test_completed_modes(client, admin):
    s = make_student(client, admin, "s050")
    client.post("/api/pet", json={"species": "dog"}, headers=s)
    poem = client.get("/api/texts?language=zh", headers=s).json()[0]
    assert poem["completed_modes"] == []
    body = {"client_id": "cm000001", "text_id": poem["id"], "mode": "text", "started_at": "2026-12-08T09:00:00+08:00",
            "duration_sec": 90, "correct_units": 10, "wrong_units": 0, "minutes": [{"correct": 10}]}
    client.post("/api/practice", json=body, headers=s)
    assert client.get("/api/texts?language=zh", headers=s).json()[0]["completed_modes"] == []  # 只打一半
    client.post("/api/practice", json=dict(body, client_id="cm000002", correct_units=18, wrong_units=2,
                                           minutes=[{"correct": 18}], completed=True), headers=s)
    assert client.get("/api/texts?language=zh", headers=s).json()[0]["completed_modes"] == ["text"]


def test_panel_cache_busting(client):
    from app.version import VERSION
    r = client.get("/")
    assert f"/static/app.js?v={VERSION}" in r.text and r.headers["cache-control"] == "no-cache"
    assert client.get(f"/static/app.js?v={VERSION}").headers["cache-control"] == "no-cache"


def test_text_export_and_reimport(client, admin):
    from openpyxl import Workbook, load_workbook
    r = client.get("/api/admin/texts/export", headers=admin)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    assert rows[0][:3] == ["編號", "順序", "標題"]
    first, second = rows[1], rows[2]
    tid1, tid2 = int(first[0]), int(second[0])
    before = {t["id"]: t for t in client.get("/api/admin/texts", headers=admin).json()}
    client.post(f"/api/admin/texts/{tid1}/status", json={"status": "published"}, headers=admin)
    # 改順序（內容不變）、改第二篇內容、加一篇新的、一列錯的編號
    first[1] = 99
    second[8] = "白日依山盡，黃河入海流。"
    wb = Workbook(); w = wb.active
    w.append(rows[0])
    w.append(first); w.append(second)
    w.append(["", 5, "新文章", "某", "", "", "中文", "3-4", "春眠不覺曉。", ""])
    w.append([99999, 1, "不存在", "", "", "", "中文", "3", "一二三。", ""])
    buf = io.BytesIO(); wb.save(buf)
    r = client.post("/api/admin/texts/import", files={"file": ("t.xlsx", buf.getvalue(), "application/octet-stream")}, headers=admin)
    j = r.json()
    assert (j["created"], j["updated"], len(j["errors"])) == (1, 2, 1)
    assert j["rezhuyin"] == [second[2]]
    after = {t["id"]: t for t in client.get("/api/admin/texts", headers=admin).json()}
    assert after[tid1]["sort_order"] == 99 and after[tid1]["status"] == "published"
    assert after[tid1]["zhuyin"] == before[tid1]["zhuyin"]
    assert after[tid2]["content"] == "白日依山盡，黃河入海流。"
    assert len(after) == len(before) + 1
    new = [t for t in after.values() if t["title"] == "新文章"][0]
    assert new["sort_order"] == 5 and new["status"] == "draft"


def test_delete_users_bulk(client, admin):
    from app.db import SessionLocal
    from app.models import PracticeSession, User
    s1, s2 = make_student(client, admin, "d001"), make_student(client, admin, "d002")
    assert client.post("/api/pet", json={"species": "dog"}, headers=s1).status_code == 200
    users = {u["username"]: u["id"] for u in client.get("/api/admin/users", headers=admin).json()}
    me = users["admin"]
    r = client.post("/api/admin/users/delete-bulk", json={"ids": [users["d001"], users["d002"], me]}, headers=admin).json()
    assert r["deleted"] == 2 and r["skipped_self"] and r["backup"]
    left = {u["username"] for u in client.get("/api/admin/users", headers=admin).json()}
    assert "d001" not in left and "d002" not in left and "admin" in left
    with SessionLocal() as db:
        assert db.get(User, users["d001"]) is None
        from app.models import Pet
        assert db.query(Pet).filter(Pet.user_id == users["d001"]).count() == 0


def test_pet_color(client, admin):
    from app.db import SessionLocal
    from app.models import User
    s = make_student(client, admin, "c001")
    client.post("/api/pet", json={"species": "cat"}, headers=s)
    assert client.put("/api/pet/color", json={"color": "orange"}, headers=s).status_code == 400  # 蛋
    with SessionLocal() as db:
        u = db.query(User).filter_by(username="c001").one()
        u.pet.hatched, u.pet.xp = True, 600  # Lv.4
        db.commit()
    assert client.put("/api/pet/color", json={"color": "orange"}, headers=s).status_code == 400  # 還沒 Lv.5
    with SessionLocal() as db:
        u = db.query(User).filter_by(username="c001").one()
        u.pet.xp = 10500
        db.commit()
    assert client.put("/api/pet/color", json={"color": "Bad/../x"}, headers=s).status_code == 422
    assert client.put("/api/pet/color", json={"color": "orange"}, headers=s).json()["color"] == "orange"
    assert client.get("/api/auth/me", headers=s).json()["pet"]["color"] == "orange"
    # 領養新寵物：橘貓帶著顏色進相簿，新蛋是原色；交換時顏色跟著走
    r = client.post("/api/pet/adopt", json={"species": "dog"}, headers=s).json()
    assert r["pet"]["color"] == "" and r["album"][0]["color"] == "orange"
    r = client.post("/api/pet/swap", json={"album_id": r["album"][0]["id"]}, headers=s).json()
    assert r["pet"]["color"] == "orange" and r["album"][0]["color"] == ""
    assert client.put("/api/pet/color", json={"color": ""}, headers=s).json()["color"] == ""


def test_seat_no_and_user_export(client, admin):
    from openpyxl import Workbook, load_workbook
    client.post("/api/admin/users", json={"username": "e002", "display_name": "乙", "class_name": "501", "seat_no": "2"}, headers=admin)
    client.post("/api/admin/users", json={"username": "e001", "display_name": "甲", "class_name": "501", "seat_no": 1}, headers=admin)
    client.post("/api/admin/users", json={"username": "e009", "display_name": "丙", "class_name": "501", "seat_no": ""}, headers=admin)
    client.post("/api/admin/users", json={"username": "t501", "display_name": "老師", "role": "teacher", "teacher_classes": "501"}, headers=admin)
    rows = client.get("/api/staff/students?class_name=501", headers=admin).json()
    assert [(r["username"], r["seat_no"]) for r in rows] == [("e001", 1), ("e002", 2), ("e009", None)]
    # 只匯出學生（501 班）：老師不會出現
    r = client.get("/api/admin/users/export?role=student&classes=501", headers=admin)
    ws = load_workbook(io.BytesIO(r.content)).active
    data = [[c.value for c in row] for row in ws.iter_rows()]
    assert data[0] == ["學號", "姓名", "班級", "座號", "身分", "負責班級"]
    assert [d[0] for d in data[1:]] == ["e001", "e002", "e009"]
    teachers = load_workbook(io.BytesIO(client.get("/api/admin/users/export?role=teacher", headers=admin).content)).active
    assert "t501" in [row[0].value for row in teachers.iter_rows(min_row=2)]
    # 改座號再匯入：依學號更新
    data[3][3] = "3"; data[1][1] = "甲甲"
    wb = Workbook(); w = wb.active
    for d in data:
        w.append(d)
    buf = io.BytesIO(); wb.save(buf)
    j = client.post("/api/admin/users/import", files={"file": ("u.xlsx", buf.getvalue(), "application/octet-stream")}, headers=admin).json()
    assert (j["created"], j["updated"], j["errors"]) == (0, 3, [])
    users = {u["username"]: u for u in client.get("/api/admin/users", headers=admin).json()}
    assert users["e009"]["seat_no"] == 3 and users["e001"]["display_name"] == "甲甲" and users["t501"]["role"] == "teacher"


def test_changelog_lists_current_version_first(client):
    from app.version import VERSION
    log = client.get("/api/changelog").json()
    assert log[0]["version"] == VERSION  # 發新版時記得在 changelog.json 最上面加一筆
    for v in log:
        assert v["date"] and v["items"] and isinstance(v["client"], bool)


def test_coins_and_shop(client, admin):
    s = make_student(client, admin, "s060")
    assert client.post("/api/pet", json={"species": "penguin"}, headers=s).status_code == 400  # 企鵝要用買的
    client.post("/api/pet", json={"species": "chick"}, headers=s)
    me = client.get("/api/auth/me", headers=s).json()
    assert (me["coins"], me["owned"]) == (0, [])
    poem = client.get("/api/texts?language=zh", headers=s).json()[0]
    body = {"client_id": "coin0001", "text_id": poem["id"], "mode": "text", "started_at": "2026-12-11T09:00:00+08:00",
            "duration_sec": 90, "correct_units": 18, "wrong_units": 2, "minutes": [{"correct": 12}, {"correct": 6}]}
    r = client.post("/api/practice", json=body, headers=s).json()
    assert (r["coins_awarded"], r["coins"]) == (18, 18)  # 打對 1 字 1 枚，文字模式也一樣
    r = client.post("/api/practice", json=body, headers=s).json()
    assert r["duplicate"] and r["coins"] == 18  # 補傳不會重複給金幣
    # 反作弊擋下的那一分鐘不給金幣
    fast = dict(body, client_id="coin0002", correct_units=20, wrong_units=0, minutes=[{"correct": 120}])
    assert client.post("/api/practice", json=fast, headers=s).json()["coins_awarded"] == 0
    # 限時任務也有金幣
    qs = client.get("/api/quests", headers=s).json()
    assert all("coins" in q for q in qs)

    shop = client.get("/api/shop", headers=s).json()
    assert shop["coins"] == 18 and {i["id"] for i in shop["items"]} >= {"pet-penguin", "pet-pufferfish", "bg-snow"}
    assert client.post("/api/shop/buy", json={"item_id": "bg-snow"}, headers=s).status_code == 400  # 金幣不夠
    uid = me["id"]
    assert client.post(f"/api/admin/users/{uid}/coins", json={"add": 2500}, headers=s).status_code == 403
    assert client.post(f"/api/admin/users/{uid}/coins", json={"add": 2500}, headers=admin).json()["coins"] == 2518
    r = client.post("/api/shop/buy", json={"item_id": "pet-pufferfish"}, headers=s).json()
    assert r["coins"] == 518 and r["owned"] == ["pet-pufferfish"]
    assert [(a["species"], a["name"], a["stage"]) for a in r["album"]] == [("pufferfish", "河豚", "egg")]
    assert client.post("/api/shop/buy", json={"item_id": "pet-pufferfish"}, headers=s).status_code == 400  # 買過了
    assert client.post("/api/shop/buy", json={"item_id": "nope"}, headers=s).status_code == 400
    assert client.post("/api/shop/buy", json={"item_id": "bg-beach"}, headers=s).json()["coins"] == 218
    me = client.get("/api/auth/me", headers=s).json()
    assert (me["coins"], me["owned"]) == (218, ["pet-pufferfish", "bg-beach"])
    # 買到馬上可以叫出來養，練習的經驗值會拿去孵牠
    r = client.post("/api/pet/swap", json={"album_id": me["album"][0]["id"]}, headers=s).json()
    assert r["pet"]["species"] == "pufferfish" and r["pet"]["stage"] == "egg"
    r = client.post("/api/practice", json=dict(body, client_id="coin0003"), headers=s).json()
    assert r["hatched_now"] and r["pet"]["species"] == "pufferfish"
    # 老師看得到金幣
    rows = client.get("/api/staff/students?class_name=501", headers=admin).json()
    assert next(x for x in rows if x["username"] == "s060")["coins"] == 236
    d = client.get(f"/api/staff/students/{uid}", headers=admin).json()
    assert d["coins"] == 236 and d["owned"] == ["河豚", "海邊"]
    # Lv.15 免費領養只能選小雞、小貓、小狗
    client.post(f"/api/admin/users/{uid}/pet-test", json={"level": 15}, headers=admin)
    assert client.post("/api/pet/adopt", json={"species": "penguin"}, headers=s).status_code == 400
    assert client.post("/api/pet/adopt", json={"species": "dog"}, headers=s).status_code == 200
    # 刪除寵物：買的寵物紀錄也拿掉（可以再買），背景保留
    client.delete(f"/api/admin/users/{uid}/pet", headers=admin)
    assert client.get("/api/auth/me", headers=s).json()["owned"] == ["bg-beach"]


def _set_class(client, admin, username, class_name, new_username=None):
    u = next(x for x in client.get("/api/admin/users", headers=admin).json() if x["username"] == username)
    r = client.put(f"/api/admin/users/{u['id']}", headers=admin,
                   json={"username": new_username or username, "display_name": "x", "class_name": class_name})
    assert r.status_code == 200, r.text
    return r.json()


def test_middle_grades_use_id_as_password(client, admin):
    for name, cls in [("m1", "101"), ("m3", "301"), ("m4", "４０３")]:
        client.post("/api/admin/users", json={"username": name, "class_name": cls}, headers=admin)
        h, d = login(client, name, name)
        assert not d["user"]["must_change_password"]
        assert client.post("/api/pet", json={"species": "cat"}, headers=h).status_code == 200
        assert client.post("/api/auth/setup", headers=h, json={"new_password": "abcd1", "hint_question_id": 1,
                                                                "hint_answer": "a"}).status_code == 400
        r = client.get(f"/api/auth/hint?username={name}")
        assert r.status_code == 400 and "學號" in r.json()["detail"]
    # 班級空白、五六年級、老師都要設定密碼
    for name, cls, role in [("b0", "", "student"), ("b5", "501", "student"), ("b6", "601", "student"), ("tt", "301", "teacher")]:
        client.post("/api/admin/users", json={"username": name, "class_name": cls, "role": role}, headers=admin)
        h, d = login(client, name, name)
        assert d["user"]["must_change_password"]
        client.cookies.clear()
        assert client.get("/api/quests", headers=h).status_code == 403


def test_promotion_and_class_correction(client, admin):
    client.post("/api/admin/users", json={"username": "p1", "class_name": "401"}, headers=admin)
    h, _ = login(client, "p1", "p1")
    client.post("/api/pet", json={"species": "dog"}, headers=h)
    data = "學號,姓名,班級\np1,小明,501\n".encode()
    client.post("/api/admin/users/import", files={"file": ("u.csv", io.BytesIO(data), "text/csv")}, headers=admin)
    h, d = login(client, "p1", "p1")
    assert d["user"]["must_change_password"] and not d["user"]["has_hint"] and d["user"]["pet"]["species"] == "dog"
    r = client.post("/api/auth/setup", headers=h, json={"new_password": "mine12", "hint_question_id": 1, "hint_answer": "a"})
    assert r.status_code == 200 and not r.json()["user"]["must_change_password"]
    # 升六年級不受影響
    _set_class(client, admin, "p1", "601")
    assert not login(client, "p1", "mine12")[1]["user"]["must_change_password"]
    # 班級改回中年級：自訂的密碼保留；老師重設後變回學號，這時改學號密碼會跟著改
    assert _set_class(client, admin, "p1", "302")["custom_password"]
    login(client, "p1", "mine12")
    uid = next(x["id"] for x in client.get("/api/admin/users", headers=admin).json() if x["username"] == "p1")
    client.post(f"/api/admin/users/{uid}/reset-password", headers=admin)
    login(client, "p1", "p1")
    _set_class(client, admin, "p1", "302", "p2")
    login(client, "p2", "p2")


def test_change_password_all_grades(client, admin):
    def change(h, old, new):
        r = client.post("/api/auth/change-password", json={"old_password": old, "new_password": new}, headers=h)
        client.cookies.clear()
        return r

    client.post("/api/admin/users", json={"username": "c3", "class_name": "401"}, headers=admin)
    h, d = login(client, "c3", "c3")
    client.cookies.clear()
    assert d["user"]["uses_default_password"]
    assert "舊密碼不對" in change(h, "nope", "sunny1").json()["detail"]
    assert change(h, "c3", "c3c3").status_code == 200
    h = {"Authorization": f"Bearer {login(client, 'c3', 'c3c3')[1]['token']}"}
    client.cookies.clear()
    assert "舊密碼一樣" in change(h, "c3c3", "c3c3").json()["detail"]
    r = change(h, "c3c3", "sunny1")
    assert r.status_code == 200 and not r.json()["user"]["must_change_password"]
    assert client.get("/api/quests", headers=h).status_code == 401  # 舊的登入失效
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/auth/me", headers=h).json()["id_login"]
    assert client.get("/api/auth/hint?username=c3").status_code == 404  # 忘記密碼：請老師重設
    row = client.get("/api/staff/students?class_name=401", headers=admin).json()[0]
    assert row["custom_password"] and not row["id_login"] and not row["must_change_password"]
    # 重新匯入（還是四年級）不會動到自訂密碼
    data = "學號,姓名,班級\nc3,小明,402\n".encode()
    client.post("/api/admin/users/import", files={"file": ("u.csv", io.BytesIO(data), "text/csv")}, headers=admin)
    login(client, "c3", "sunny1")
    # 升五年級：密碼保留，只補設提示問題
    _set_class(client, admin, "c3", "501")
    h, d = login(client, "c3", "sunny1")
    client.cookies.clear()
    assert d["user"]["must_change_password"] and d["user"]["needs_hint_only"]
    assert client.get("/api/quests", headers=h).status_code == 403
    assert client.post("/api/auth/setup", json={}, headers=h).status_code == 400
    r = client.post("/api/auth/setup", json={"hint_question_id": 1, "hint_answer": "a"}, headers=h)
    client.cookies.clear()
    assert r.status_code == 200 and not r.json()["user"]["must_change_password"]
    assert client.post("/api/auth/setup", json={"new_password": "hack99"}, headers=h).status_code == 400
    login(client, "c3", "sunny1")
    # 五年級也可以變更；還沒設定完的要先設定
    s = make_student(client, admin, "c5")
    assert change(s, "pw1234", "newer1").status_code == 200
    login(client, "c5", "newer1")
    client.post("/api/admin/users", json={"username": "c6", "class_name": "601"}, headers=admin)
    h, _ = login(client, "c6", "c6")
    client.cookies.clear()
    assert change(h, "c6", "newer1").status_code == 403


def test_startup_resets_middle_grade_passwords(client, admin):
    from app.db import SessionLocal
    from fastapi.testclient import TestClient
    from sqlalchemy import text

    from app.main import app, reset_id_logins
    from app.models import User
    make_student(client, admin, "k3")
    make_student(client, admin, "k5")
    with SessionLocal() as db:  # 模擬舊版資料：三年級學生自己改過密碼
        db.query(User).filter_by(username="k3").one().class_name = "301"
        db.execute(text("PRAGMA user_version = 0"))
        db.commit()
        reset_id_logins(db)
    h, d = login(client, "k3", "k3")
    client.cookies.clear()
    assert not d["user"]["has_hint"]
    # 之後自己改的密碼，伺服器再啟動幾次都不會被改回學號
    assert client.post("/api/auth/change-password", headers=h,
                       json={"old_password": "k3", "new_password": "sunny1"}).status_code == 200
    with TestClient(app):
        pass
    login(client, "k3", "sunny1")
    assert login(client, "k5", "pw1234")[1]["user"]["has_hint"]


def test_login_records(client, admin, monkeypatch):
    from app import login_log
    client.post("/api/admin/users", json={"username": "r1", "class_name": "301"}, headers=admin)
    for i in range(7):
        client.post("/api/auth/login", json={"username": "r1", "password": "r1", "client_ip": f"192.168.5.{i}",
                                             "computer": f"PC{i}"})
    client.post("/api/auth/login", json={"username": "r1", "password": "wrong"})
    client.cookies.clear()
    sid = client.get("/api/staff/students?class_name=301", headers=admin).json()[0]["id"]
    logins = client.get(f"/api/staff/students/{sid}", headers=admin).json()["logins"]
    assert [(x["ip"], x["computer"]) for x in logins] == [(f"192.168.5.{i}", f"PC{i}") for i in (6, 5, 4, 3, 2)]
    assert logins[0]["at"]
    monkeypatch.setattr(login_log, "docker_gateway", lambda: "172.18.0.1")
    assert login_log.pick_ip("172.18.0.1", "192.168.5.9") == "192.168.5.9"
    assert login_log.pick_ip("172.18.0.1", "") == ""  # 只看得到 Docker 閘道：不要顯示假的 IP
    assert login_log.pick_ip("::ffff:192.168.5.8", "亂寫") == "192.168.5.8"
    uid = client.post("/api/admin/users/delete-bulk", json={"ids": [sid]}, headers=admin)
    assert uid.json()["deleted"] == 1


def test_seasonal_prices(client, admin, monkeypatch):
    from datetime import date
    from app import shop
    s = make_student(client, admin, "s061")
    client.post("/api/pet", json={"species": "chick"}, headers=s)
    uid = client.get("/api/auth/me", headers=s).json()["id"]
    client.post(f"/api/admin/users/{uid}/coins", json={"add": 5000}, headers=admin)
    item = lambda i: next(x for x in client.get("/api/shop", headers=s).json()["items"] if x["id"] == i)

    for day, on_sale, until in [(date(2026, 11, 30), False, None), (date(2026, 12, 1), True, "2027-02-28"),
                                (date(2028, 2, 29), True, "2028-02-29"), (date(2027, 3, 1), False, None)]:
        monkeypatch.setattr(shop, "today", lambda d=day: d)
        nian = item("pet-nian")
        assert (nian["on_sale"], nian["price"], nian.get("sale_until")) == (on_sale, 1200 if on_sale else 2000, until)
        assert item("pet-penguin")["price"] == 2000 and not item("pet-penguin")["on_sale"]  # 一般商品不打折

    # 端午節背景有自己的特價月份
    monkeypatch.setattr(shop, "today", lambda: date(2027, 5, 1))
    boat = item("bg-dragonboat")
    assert (boat["price"], boat["sale_until"], boat["sale_label"]) == (200, "2027-06-30", "5 月到 6 月")
    assert item("bg-lantern")["price"] == 300 and item("bg-lantern")["sale_label"] == "12 月到 2 月"

    # 畫面上還是特價、伺服器已經恢復原價：不扣錢，請學生重看
    r = client.post("/api/shop/buy", json={"item_id": "pet-nian", "price": 1200}, headers=s)
    assert r.status_code == 400 and "2000" in r.json()["detail"]
    r = client.post("/api/shop/buy", json={"item_id": "pet-nian", "price": 2000}, headers=s).json()
    assert r["coins"] == 3000 and r["album"][0]["species_name"] == "年獸"
    monkeypatch.setattr(shop, "today", lambda: date(2027, 1, 15))
    r = client.post("/api/shop/buy", json={"item_id": "bg-newyear", "price": 200}, headers=s).json()
    assert r["coins"] == 2800
