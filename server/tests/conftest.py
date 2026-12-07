import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["TYPEC_DATA_DIR"] = _tmp
os.environ["TYPEC_SECRET"] = "test-secret"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c


def login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()


@pytest.fixture()
def admin(client):
    h, _ = login(client, "admin", "admin1234")
    r = client.post("/api/auth/setup", json={"new_password": "secret99"}, headers=h)
    assert r.status_code == 200, r.text
    client.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['token']}"}


def make_student(client, admin, username="s001", class_name="301"):
    r = client.post("/api/admin/users", json={"username": username, "display_name": "小明",
                                               "class_name": class_name}, headers=admin)
    assert r.status_code == 200, r.text
    h, _ = login(client, username, username)
    r = client.post("/api/auth/setup", json={"new_password": "pw1234", "hint_question_id": 1,
                                             "hint_answer": "Lucky Dog"}, headers=h)
    assert r.status_code == 200, r.text
    client.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['token']}"}
