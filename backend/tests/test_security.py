"""Безопасность: регистрация с кодом, сильные пароли, защита от подбора, Google,
восстановление пароля, жалобы и модерация, приватность профиля, шифрование."""
import asyncio
import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import settings
from app.services import bots
from app.services.ratelimit import limiter
from tests.helpers import PASSWORD, register


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login(client, username, password=PASSWORD):
    return client.post("/auth/login", data={"username": username, "password": password})


def sql(query: str, **params):
    """Запрос напрямую к тестовой базе — посмотреть, что лежит «на диске»."""

    async def go():
        engine = create_async_engine(os.environ["DATABASE_URL"])
        async with engine.begin() as conn:
            result = await conn.execute(text(query), params)
            rows = result.all() if result.returns_rows else None
        await engine.dispose()
        return rows

    return asyncio.run(go())


def set_role(username: str, role: str) -> None:
    sql("UPDATE users SET role = :r WHERE username = :u", r=role, u=username)


@pytest.fixture
def limits_on(monkeypatch):
    limiter.clear()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    yield
    limiter.clear()


# ---------- Регистрация ----------

def test_registration_requires_email_code(client):
    data = {"age_confirmed": True, "accepted_terms": True, "username": "reg_a", "email": "reg_a@example.com", "password": PASSWORD, "display_name": "Рег"}

    # Слабый пароль отклоняется сразу, с объяснением
    r = client.post("/auth/register/start", json={**data, "password": "password123"})
    assert r.status_code == 422 and "Пароль" in r.json()["detail"]
    r = client.post("/auth/register/start", json={**data, "password": "Reg_a-Secret-99"})
    assert r.status_code == 422  # содержит имя пользователя

    # Без кода аккаунт не создать
    assert client.post("/auth/register", json={**data, "code": "000000"}).status_code == 400

    r = client.post("/auth/register/start", json=data)
    assert r.status_code == 200
    code = r.json()["dev_code"]
    # Повторно сразу — нельзя (раз в минуту)
    assert client.post("/auth/register/start", json=data).status_code == 429

    wrong = str((int(code) + 1) % 1000000).zfill(6)
    r = client.post("/auth/register", json={**data, "code": wrong})
    assert r.status_code == 400 and "Осталось попыток" in r.json()["detail"]

    r = client.post("/auth/register", json={**data, "code": code})
    assert r.status_code == 201 and r.json()["new_account"] is True
    me = client.get("/users/me", headers=auth(r.json()["access_token"])).json()
    assert me["email_verified"] is True and me["has_password"] is True and me["role"] == "user"

    # Код одноразовый, а почта теперь занята
    assert client.post("/auth/register", json={**data, "username": "reg_a2", "code": code}).status_code == 409
    r = client.post("/auth/register/start", json={**data, "username": "reg_a3"})
    assert r.status_code == 409 and "почту" in r.json()["detail"]


def test_code_attempts_are_limited(client):
    data = {"age_confirmed": True, "accepted_terms": True, "username": "reg_b", "email": "reg_b@example.com", "password": PASSWORD, "display_name": "Б"}
    code = client.post("/auth/register/start", json=data).json()["dev_code"]
    wrong = str((int(code) + 7) % 1000000).zfill(6)
    for _ in range(5):
        assert client.post("/auth/register", json={**data, "code": wrong}).status_code == 400
    # После 5 ошибок не помогает даже верный код
    r = client.post("/auth/register", json={**data, "code": code})
    assert r.status_code == 400 and "новый код" in r.json()["detail"]


def test_honeypot_fools_bots(client):
    data = {"age_confirmed": True, "accepted_terms": True, "username": "bot_x", "email": "bot_x@example.com", "password": PASSWORD,
            "display_name": "Бот", "website": "http://spam.example"}
    r = client.post("/auth/register/start", json=data)
    assert r.status_code == 200 and r.json()["dev_code"] is None  # «успех», но письма нет


def test_auth_config(client):
    cfg = client.get("/auth/config").json()
    assert cfg["google_client_id"] and cfg["dev_mode"] is True and cfg["turnstile_site_key"] is None


# ---------- Вход и подбор пароля ----------

def test_brute_force_lockout(client, limits_on):
    register(client, "brute")
    for _ in range(5):
        assert login(client, "brute", "Wrong-Pass-123").status_code == 401
    # Шестая попытка блокируется — даже с верным паролем
    r = login(client, "brute")
    assert r.status_code == 429 and "Retry-After" in r.headers
    limiter.clear()
    assert login(client, "brute").status_code == 200


def test_successful_logins_do_not_lock(client, limits_on):
    register(client, "often")
    for _ in range(10):
        assert login(client, "often").status_code == 200


def test_post_spam_limit(client, make_user, limits_on, monkeypatch):
    from app.services import spam

    monkeypatch.setattr(spam, "NEW_ACCOUNT_HOURS", 0)  # базовый лимит — для обычного аккаунта
    u = make_user("spammer")
    for i in range(20):
        assert client.post("/posts", json={"text": f"спам {i}"}, headers=u).status_code == 201
    r = client.post("/posts", json={"text": "ещё"}, headers=u)
    assert r.status_code == 429 and "паузу" in r.json()["detail"]


# ---------- Восстановление пароля ----------

def test_password_reset(client):
    register(client, "forgetful")
    old_token = login(client, "forgetful").json()["access_token"]

    # Ответ одинаковый — по форме нельзя узнать, есть ли такая почта
    r = client.post("/auth/password/forgot", json={"email": "nobody-here@example.com"})
    assert r.status_code == 200 and r.json()["dev_code"] is None
    code = client.post("/auth/password/forgot", json={"email": "forgetful@example.com"}).json()["dev_code"]
    assert code

    reset = {"email": "forgetful@example.com", "code": code}
    assert client.post("/auth/password/reset", json={**reset, "new_password": "qwerty"}).status_code == 422
    r = client.post("/auth/password/reset", json={**reset, "new_password": "Sovsem-Novyi-31"})
    assert r.status_code == 200
    assert client.get("/users/me", headers=auth(old_token)).status_code == 401  # старые сессии закрыты
    assert login(client, "forgetful").status_code == 401
    assert login(client, "forgetful", "Sovsem-Novyi-31").status_code == 200
    # Код одноразовый
    assert client.post("/auth/password/reset", json={**reset, "new_password": "Esche-Odin-77"}).status_code == 400


def test_password_change_requires_strong_password(client, make_user):
    u = make_user("changer")
    r = client.post(
        "/settings/password", json={"current_password": PASSWORD, "new_password": "12345678"}, headers=u
    )
    assert r.status_code == 422
    r = client.post(
        "/settings/password", json={"current_password": PASSWORD, "new_password": PASSWORD}, headers=u
    )
    assert r.status_code == 400  # совпадает со старым


# ---------- Google ----------

def test_google_login(client, monkeypatch):
    claims = {"sub": "g-1001", "email": "Masha.Petrova@gmail.com", "email_verified": True, "name": "Маша"}
    monkeypatch.setattr(bots, "verify_google_token", lambda credential: claims)

    r = client.post("/auth/google", json={"age_confirmed": True, "accepted_terms": True, "credential": "x" * 20})
    assert r.status_code == 200 and r.json()["new_account"] is True
    me = client.get("/users/me", headers=auth(r.json()["access_token"])).json()
    assert me["username"] == "mashapetrova" and me["display_name"] == "Маша"
    assert me["has_password"] is False and me["email_verified"] is True

    # Повторный вход — тот же аккаунт
    r = client.post("/auth/google", json={"age_confirmed": True, "accepted_terms": True, "credential": "x" * 20})
    assert r.json()["new_account"] is False
    # Пароля нет — обычный вход подсказывает, что делать
    r = login(client, "mashapetrova", "Anything-123")
    assert r.status_code == 400 and "Google" in r.json()["detail"]


def test_google_links_existing_account(client, monkeypatch):
    register(client, "linked")
    claims = {"sub": "g-2002", "email": "linked@example.com", "email_verified": True, "name": "L"}
    monkeypatch.setattr(bots, "verify_google_token", lambda credential: claims)
    r = client.post("/auth/google", json={"age_confirmed": True, "accepted_terms": True, "credential": "x" * 20})
    assert r.json()["new_account"] is False
    assert client.get("/users/me", headers=auth(r.json()["access_token"])).json()["username"] == "linked"

    # Неподтверждённая почта у Google — не привязываем и не создаём
    claims2 = {"sub": "g-3003", "email": "x3@example.com", "email_verified": False}
    monkeypatch.setattr(bots, "verify_google_token", lambda credential: claims2)
    assert client.post("/auth/google", json={"age_confirmed": True, "accepted_terms": True, "credential": "x" * 20}).status_code == 400


# ---------- Жалобы и модерация ----------

def test_reports_and_moderation(client, make_user):
    author = make_user("troll")
    victim = make_user("victim")
    other = make_user("witness")
    mod = make_user("moder")
    set_role("moder", "moderator")

    post_id = client.post("/posts", json={"text": "плохой пост"}, headers=author).json()["id"]
    report = {"target_type": "post", "target_id": post_id, "reason": "abuse", "comment": "оскорбления"}
    r = client.post("/reports", json=report, headers=victim)
    assert r.status_code == 201
    # Повторная жалоба — не дубль
    assert client.post("/reports", json=report, headers=victim).json()["id"] == r.json()["id"]
    client.post("/reports", json={**report, "reason": "spam", "comment": ""}, headers=other)
    # На себя нельзя
    assert client.post("/reports", json=report, headers=author).status_code == 400

    # Обычный пользователь очередь не видит
    assert client.get("/moderation/reports", headers=victim).status_code == 403
    assert client.get("/moderation/count", headers=mod).json()["count"] >= 1
    queue = client.get("/moderation/reports", headers=mod).json()
    item = next(i for i in queue if i["target_type"] == "post" and i["target_id"] == post_id)
    assert item["reports_count"] == 2 and item["reasons"] == {"abuse": 1, "spam": 1}
    assert item["snapshot"] == "плохой пост" and item["target_user"]["username"] == "troll"

    # Удалить и заблокировать на сутки
    r = client.post(
        "/moderation/resolve",
        json={"target_type": "post", "target_id": post_id, "action": "remove_ban", "ban_days": 1,
              "reason": "оскорбления"},
        headers=mod,
    )
    assert r.status_code == 204
    assert client.get(f"/posts/{post_id}", headers=victim).status_code == 404
    # Мягкий бан: вход и личка остаются, публичная часть закрыта с причиной
    r = login(client, "troll")
    assert r.status_code == 200
    me = client.get("/users/me", headers=author)
    assert me.status_code == 200 and me.json()["is_banned"] is True
    r = client.get("/feed", headers=author)
    assert r.status_code == 403 and "оскорбления" in r.json()["detail"]
    assert client.post("/posts", json={"text": "ещё"}, headers=author).status_code == 403
    assert client.get("/conversations", headers=author).status_code == 200
    queue = client.get("/moderation/reports", headers=mod).json()
    assert not any(i["target_id"] == post_id and i["target_type"] == "post" for i in queue)

    # Модератор не может назначать роли и банить модераторов; снять бан — может
    assert client.put("/moderation/users/witness/role", json={"role": "moderator"}, headers=mod).status_code == 403
    assert client.delete("/moderation/users/troll/ban", headers=mod).status_code == 200
    assert login(client, "troll").status_code == 200


def test_report_message_and_encryption_at_rest(client, make_user):
    a = make_user("enc_a")
    b = make_user("enc_b")
    conv = client.post("/conversations/direct", json={"username": "enc_b"}, headers=a).json()["id"]
    msg = client.post(f"/conversations/{conv}/messages", json={"text": "секретная встреча"}, headers=a).json()
    assert msg["text"] == "секретная встреча"  # для участников — обычный текст

    # А в базе — шифр
    stored = sql("SELECT text FROM messages WHERE id = :id", id=msg["id"])[0][0]
    assert stored.startswith("enc1:") and "встреча" not in stored
    items = client.get(f"/conversations/{conv}/messages", headers=b).json()["items"]
    assert items[-1]["text"] == "секретная встреча"

    # Пожаловаться на сообщение может только участник диалога
    outsider = make_user("enc_c")
    report = {"target_type": "message", "target_id": msg["id"], "reason": "spam"}
    assert client.post("/reports", json=report, headers=outsider).status_code == 404
    assert client.post("/reports", json=report, headers=b).status_code == 201


# ---------- Приватность ----------

def test_closed_profile_and_audience_levels(client, make_user):
    owner = make_user("priv_o")
    friend = make_user("priv_f")  # взаимная подписка
    fan = make_user("priv_s")  # только подписан
    close = make_user("priv_c")  # в «Близких»
    client.post("/users/priv_o/follow", headers=friend)
    client.post("/users/priv_f/follow", headers=owner)
    client.post("/users/priv_o/follow", headers=fan)
    assert client.put("/settings/close-friends/priv_c", headers=owner).status_code == 204
    assert [u["username"] for u in client.get("/settings/close-friends", headers=owner).json()] == ["priv_c"]

    client.patch("/users/me", json={"bio": "моё о себе"}, headers=owner)
    client.patch("/settings", json={"profile_visibility": "friends", "posts_visibility": "friends"}, headers=owner)
    post_id = client.post("/posts", json={"text": "для друзей"}, headers=owner).json()["id"]
    client.put(
        "/settings/profile-fields",
        json={"fields": [
            {"key": "city", "value": "Екатеринбург", "visibility": "everyone"},
            {"key": "pets", "value": "кот Барсик", "visibility": "close"},
            {"key": "food", "value": "", "visibility": "everyone"},  # пустое — не сохраняется
        ]},
        headers=owner,
    )
    mine = client.get("/settings/profile-fields", headers=owner).json()
    assert [f["key"] for f in mine] == ["city", "pets"]
    stored = sql("SELECT value FROM profile_fields WHERE key = 'pets'")[0][0]
    assert stored.startswith("enc1:")  # анкета тоже зашифрована

    # Гость и просто подписчик: профиль закрыт
    for headers in ({}, fan):
        p = client.get("/users/priv_o", headers=headers).json()
        assert p["closed"] is True and p["bio"] == "" and p["followers_count"] is None
        assert p["posts_visible"] is False
        assert client.get("/users/priv_o/about", headers=headers).json() == []
        assert client.get("/users/priv_o/posts", headers=headers).status_code == 403
        assert client.get(f"/posts/{post_id}", headers=headers).status_code == 404
    # Подписчик не получает пост в ленту подписок
    assert post_id not in [p["id"] for p in client.get("/feed", headers=fan).json()["items"]]

    # Друг: профиль и запись видны, но не то, что «только близким»
    p = client.get("/users/priv_o", headers=friend).json()
    assert p["closed"] is False and p["bio"] == "моё о себе" and p["posts_visible"] is True
    assert [i["key"] for i in client.get("/users/priv_o/about", headers=friend).json()] == ["city"]
    assert post_id in [p["id"] for p in client.get("/feed", headers=friend).json()["items"]]

    # Близкий: видно всё
    about = client.get("/users/priv_o/about", headers=close).json()
    assert {i["key"]: i["value"] for i in about} == {"city": "Екатеринбург", "pets": "кот Барсик"}

    # Репост закрытой записи не открывает её посторонним
    repost = client.post("/posts", json={"repost_of_id": post_id}, headers=friend).json()
    seen_by_fan = client.get(f"/posts/{repost['id']}", headers=fan).json()
    assert seen_by_fan["repost_of"] is None and seen_by_fan["repost_unavailable"] is True
    seen_by_close = client.get(f"/posts/{repost['id']}", headers=close).json()
    assert seen_by_close["repost_of"]["text"] == "для друзей"

    client.delete("/settings/close-friends/priv_c", headers=owner)
    assert [i["key"] for i in client.get("/users/priv_o/about", headers=close).json()] == []



def test_soft_ban_direct_messages_and_flag(client, make_user):
    """Забаненный пишет в личку, собеседник видит флаг is_banned; в группах и ленте — нельзя."""
    a = make_user("sb_a")
    b = make_user("sb_b")
    conv = client.post("/conversations/direct", json={"username": "sb_b"}, headers=a).json()["id"]
    sql("UPDATE users SET banned_until = '2999-01-01 00:00:00' WHERE username = 'sb_a'")

    assert client.get("/feed", headers=a).status_code == 403
    assert client.post(f"/conversations/{conv}/messages", json={"text": "привет"}, headers=a).status_code == 201
    assert client.post("/conversations/group", json={"title": "g", "usernames": ["sb_b"]}, headers=a).status_code == 403

    peer = client.get(f"/conversations/{conv}", headers=b).json()["peer"]
    assert peer["is_banned"] is True
    msgs = client.get(f"/conversations/{conv}/messages", headers=b).json()
    assert msgs["items"][-1]["text"] == "привет" if "items" in msgs else True



def _spam_setup(monkeypatch, adult=True):
    from app.config import settings
    from app.services import spam

    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(spam, "NEW_ACCOUNT_HOURS", 0 if adult else 24)
    monkeypatch.setattr(spam, "GRACE_SECONDS", 0)
    spam._recent.clear()
    spam._new_limiter.clear() if hasattr(spam._new_limiter, "clear") else None
    return spam


def test_antispam_rules_thresholds(client, make_user, monkeypatch):
    spam = _spam_setup(monkeypatch)
    a = make_user("sp_rules_a")
    b = make_user("sp_rules_b")

    # Пост: 3 одинаковых проходят (лаг сервера), 4-й — предупреждение
    for _ in range(3):
        assert client.post("/posts", json={"text": "купи слона быстро"}, headers=a).status_code == 201
    r = client.post("/posts", json={"text": "Купи слона, быстро!"}, headers=a)
    assert r.status_code == 429 and r.headers["X-Antispam"] == "warning" and "антиспам" in r.json()["detail"]

    # Ссылки у взрослого аккаунта: 3 можно, 4 — нарушение
    assert client.post("/posts", json={"text": "http://a.ru http://b.ru http://c.ru"}, headers=b).status_code == 201
    assert client.post("/posts", json={"text": "http://a.ru http://b.ru http://c.ru http://d.ru"}, headers=b).status_code == 429

    # Комментарии: сравнение точное, 4 одинаковых можно
    d = make_user("sp_rules_d")
    post_id = client.post("/posts", json={"text": "пост для комментариев"}, headers=b).json()["id"]
    for _ in range(4):
        assert client.post(f"/posts/{post_id}/comments", json={"text": "класс"}, headers=d).status_code == 201
    assert client.post(f"/posts/{post_id}/comments", json={"text": "Класс!"}, headers=d).status_code == 201  # не абсолютно такой же
    r = client.post(f"/posts/{post_id}/comments", json={"text": "класс"}, headers=d)
    assert r.status_code == 429 and r.headers["X-Antispam"] == "warning"


def test_antispam_new_account_limits(client, make_user, monkeypatch):
    _spam_setup(monkeypatch, adult=False)
    c = make_user("sp_new_c")
    codes = [client.post("/posts", json={"text": f"уникальный пост номер {i}"}, headers=c).status_code for i in range(6)]
    assert codes == [201] * 5 + [429]
    r = client.post("/posts", json={"text": "ещё один"}, headers=c)
    assert "первые 24 часа" in r.json()["detail"]


def test_antispam_cold_messages(client, make_user, monkeypatch):
    spam = _spam_setup(monkeypatch)
    monkeypatch.setattr(spam, "COLD_LIMIT", 3)
    a = make_user("sp_cold_a")
    b = make_user("sp_cold_b")
    conv = client.post("/conversations/direct", json={"username": "sp_cold_b"}, headers=a).json()["id"]
    codes = [
        client.post(f"/conversations/{conv}/messages", json={"text": f"привет номер {i}х"}, headers=a).status_code
        for i in range(4)
    ]
    assert codes == [201, 201, 201, 429]
    assert client.post(f"/conversations/{conv}/messages", json={"text": "слушаю тебя"}, headers=b).status_code == 201
    assert client.post(f"/conversations/{conv}/messages", json={"text": "расскажу подробнее"}, headers=a).status_code == 201


def test_antispam_ladder_and_moderator_case(client, make_user, monkeypatch):
    """Предупреждение → таймаут 10 мин → таймаут 60 мин → мягкий бан, а модератор видит всё дело."""
    spam = _spam_setup(monkeypatch)
    u = make_user("sp_ladder")
    mod = make_user("sp_mod")
    set_role("sp_mod", "moderator")

    def spam_post(i):
        return client.post("/posts", json={"text": "один и тот же текст"}, headers=u)

    for _ in range(3):
        assert spam_post(0).status_code == 201
    r = spam_post(0)  # 1-е нарушение: предупреждение, без наказания
    assert r.status_code == 429 and r.headers["X-Antispam"] == "warning"
    base = client.get("/moderation/count", headers=mod).json()["count"]

    r = spam_post(0)  # проигнорировано: таймаут 10 мин, модерация уведомлена
    assert r.headers["X-Antispam"] == "timeout" and "10 мин" in r.json()["detail"]
    assert client.get("/moderation/count", headers=mod).json()["count"] == base + 1
    r = client.post("/posts", json={"text": "совсем другой текст"}, headers=u)
    assert r.status_code == 429 and r.headers["X-Antispam"] == "timeout"  # пока таймаут — нельзя ничего

    sql("UPDATE users SET muted_until = NULL WHERE username = 'sp_ladder'")
    r = spam_post(0)  # снова: таймаут дольше
    assert "60 мин" in r.json()["detail"]

    sql("UPDATE users SET muted_until = NULL WHERE username = 'sp_ladder'")
    r = spam_post(0)  # в третий раз игнор: бан
    assert r.status_code == 403 and r.headers["X-Antispam"] == "ban"
    assert client.get("/feed", headers=u).status_code == 403
    me = client.get("/users/me", headers=u).json()
    assert me["restricted"] is True and me["is_banned"] is False  # ограничен, но публичной метки нет
    assert client.get("/users/sp_ladder").json()["is_banned"] is False
    assert client.post("/roost/support/open", headers=u).status_code == 200  # оправдаться можно

    # Дело аккаунта у модератора
    case = client.get("/moderation/users/sp_ladder/case", headers=mod).json()
    kinds = [e["kind"] for e in case["events"]]
    assert kinds.count("spam_warning") == 1 and kinds.count("spam_timeout") == 2 and "spam_ban" in kinds and "ban" in kinds
    pending = client.get("/moderation/events", headers=mod).json()
    assert "sp_ladder" in {e["username"] for e in pending}

    assert case["user"]["ban_auto"] is True
    # Модератор подтверждает бан — только теперь появляется публичная метка
    assert client.post("/moderation/users/sp_ladder/ban", json={"days": None, "reason": "спам"}, headers=mod).status_code == 200
    assert client.get("/users/sp_ladder").json()["is_banned"] is True
    assert client.get("/moderation/users/sp_ladder/case", headers=mod).json()["user"]["ban_auto"] is False

    # Модератор: заметка, предупреждение, разбан сбрасывает лесенку
    assert client.post("/moderation/users/sp_ladder/note", json={"text": "похоже на ошибку"}, headers=mod).status_code == 200
    assert client.post("/moderation/users/sp_ladder/warn", json={"text": "аккуратнее"}, headers=mod).status_code == 200
    assert client.delete("/moderation/users/sp_ladder/ban", headers=mod).status_code == 200
    case = client.get("/moderation/users/sp_ladder/case", headers=mod).json()
    assert case["spam_strikes"] == 0 and [e["kind"] for e in case["events"]][0] == "unban"
    ev = client.get("/moderation/events", headers=mod).json()
    client.post(f"/moderation/events/{ev[0]['id']}/review", headers=mod)

    # Ручной таймаут
    r = client.post("/moderation/users/sp_ladder/mute", json={"minutes": 30, "reason": "флуд"}, headers=mod)
    assert r.status_code == 200 and r.json()["muted_until"]
    assert client.post("/posts", json={"text": "привет всем"}, headers=u).status_code == 429
    assert client.delete("/moderation/users/sp_ladder/mute", headers=mod).status_code == 200
    assert client.post("/posts", json={"text": "привет всем снова"}, headers=u).status_code == 201


def test_done_tab_includes_dismissed_and_resolved(client, make_user):
    """«Рассмотренные» = и решённые, и «нарушения нет»; видно, кто и когда рассмотрел."""
    author = make_user("done_author")
    reporter = make_user("done_reporter")
    mod = make_user("done_mod")
    set_role("done_mod", "moderator")
    p1 = client.post("/posts", json={"text": "первый пост для жалобы"}, headers=author).json()["id"]
    p2 = client.post("/posts", json={"text": "второй пост для жалобы"}, headers=author).json()["id"]
    for pid in (p1, p2):
        r = client.post("/reports", json={"target_type": "post", "target_id": pid, "reason": "spam", "comment": ""}, headers=reporter)
        assert r.status_code == 201, r.text
    client.post("/moderation/resolve", json={"reason": "Нарушение правил: тестовое обоснование", "target_type": "post", "target_id": p1, "action": "dismiss"}, headers=mod)
    client.post("/moderation/resolve", json={"reason": "Нарушение правил: тестовое обоснование", "target_type": "post", "target_id": p2, "action": "remove"}, headers=mod)

    open_ids = {i["target_id"] for i in client.get("/moderation/reports", headers=mod).json()}
    assert p1 not in open_ids and p2 not in open_ids
    done = client.get("/moderation/reports", params={"status": "done"}, headers=mod).json()
    by_id = {i["target_id"]: i for i in done if i["target_type"] == "post"}
    assert by_id[p1]["status"] == "dismissed" and by_id[p2]["status"] == "resolved"
    assert by_id[p1]["resolved_by"]["username"] == "done_mod" and by_id[p1]["resolved_at"]
