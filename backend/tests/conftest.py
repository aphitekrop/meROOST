import os
import tempfile

import pytest

# Отдельная временная БД для тестов. Задаём ДО импорта приложения.
_db_dir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_db_dir}/test.db"
os.environ["JWT_SECRET"] = "test-secret-for-isolated-tests-only-32-characters"
os.environ["MEDIA_DIR"] = f"{_db_dir}/media"
os.environ["RATE_LIMIT_ENABLED"] = "false"  # лимиты проверяются в test_security.py
os.environ["DEV_MODE"] = "true"  # коды из писем приходят прямо в ответе
os.environ["SMTP_HOST"] = ""
os.environ["GOOGLE_CLIENT_ID"] = "test-client.apps.googleusercontent.com"
os.environ["TURNSTILE_SECRET"] = ""
os.environ["DATA_KEYS"] = ""
os.environ["ALLOW_ANONYMOUS_SIGNUP"] = "true"  # тесты анонимной регистрации (в проде выключено)
os.environ["PUSH_ENABLED"] = "false"  # включается в test_push.py


from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from tests.helpers import PASSWORD, register  # noqa: E402


@pytest.fixture
def client():
    from pathlib import Path
    import asyncio
    from app.db import engine
    asyncio.run(engine.dispose())
    from app.services import activity, spam, ratelimit
    activity._seen.clear()
    spam._recent.clear()
    spam._new_limiter.clear()
    ratelimit.limiter.clear()
    # Это только созданная выше временная база тестов, не пользовательский .env.
    for suffix in ("", "-wal", "-shm"):
        Path(_db_dir, "test.db" + suffix).unlink(missing_ok=True)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_user(client):
    """Регистрирует пользователя и возвращает заголовки с его токеном."""

    def _make(username: str, password: str = PASSWORD) -> dict:
        register(client, username, password)
        r = client.post("/auth/login", data={"username": username, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _make
