import json
from pathlib import Path

import bcrypt

SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "seed" / "admin_users.json"


def test_admin_users_seed_is_valid_and_covers_all_roles() -> None:
    payload = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    users = payload["users"]

    assert len(users) == 3
    assert {u["role"] for u in users} == {"admin", "teacher", "sales"}
    assert len({u["user_id"] for u in users}) == 3
    assert len({u["username"] for u in users}) == 3

    for user in users:
        password_hash = user["password_hash"]
        assert password_hash.startswith("$2b$")
        assert len(password_hash) == 60
        assert bcrypt.checkpw(b"definitely-wrong-password", password_hash.encode("utf-8")) is False
