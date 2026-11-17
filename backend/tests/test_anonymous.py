"""Аккаунты без почты: регистрация, приватность по умолчанию, код восстановления."""
from tests.helpers import PASSWORD


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def signup(client, username: str, **extra):
    return client.post("/auth/signup", json={"age_confirmed": True, "accepted_terms": True, "username": username, "password": PASSWORD, **extra})


def test_signup_without_email_is_private_and_anonymous(client):
    r = signup(client, "anon_a")
    assert r.status_code == 201, r.text
    data = r.json()
    assert len(data["recovery_code"].replace("-", "")) == 20
    h = auth(data["access_token"])

    me = client.get("/users/me", headers=h).json()
    assert me["email"] is None and me["display_name"] == "anon_a"
    assert me["privacy_chosen"] is False  # стартовая анкета ещё не пройдена

    s = client.get("/settings", headers=h).json()
    assert s["email"] is None
    assert (s["profile_visibility"], s["posts_visibility"], s["messages_from"]) == ("nobody", "nobody", "following")
    assert s["searchable"] is False and s["show_online"] is False

    summary = client.get("/settings/privacy/summary", headers=h).json()
    assert summary["mode"] == "private" and summary["anonymous"] is True and summary["provided"] == []

    # Можно войти по имени и паролю
    assert client.post("/auth/login", data={"username": "anon_a", "password": PASSWORD}).status_code == 200


def test_signup_validation(client):
    assert signup(client, "anon_dup").status_code == 201
    assert signup(client, "ANON_DUP").status_code == 409  # имя занято (без учёта регистра)
    assert signup(client, "admin").status_code == 409  # зарезервировано
    r = client.post("/auth/signup", json={"age_confirmed": True, "accepted_terms": True, "username": "anon_weak", "password": "12345678"})
    assert r.status_code == 422


def test_recovery_code_resets_password_once(client):
    data = signup(client, "anon_rec").json()
    code = data["recovery_code"]
    new_password = "Zq7!mWk-41-pLx"

    bad = client.post("/auth/password/recover", json={
        "username": "anon_rec", "recovery_code": "AAAAA-AAAAA-AAAAA-AAAAA", "new_password": new_password})
    assert bad.status_code == 400
    unknown = client.post("/auth/password/recover", json={
        "username": "no_such_user", "recovery_code": code, "new_password": new_password})
    assert unknown.status_code == 400 and unknown.json() == bad.json()  # не выдаём, есть ли аккаунт

    ok = client.post("/auth/password/recover", json={
        "username": "anon_rec", "recovery_code": code.lower().replace("-", " "), "new_password": new_password})
    assert ok.status_code == 200, ok.text
    new_code = ok.json()["recovery_code"]
    assert new_code != code
    assert client.get("/users/me", headers=auth(data["access_token"])).status_code == 401  # старые сессии закрыты
    assert client.post("/auth/login", data={"username": "anon_rec", "password": new_password}).status_code == 200
    assert client.post("/auth/login", data={"username": "anon_rec", "password": PASSWORD}).status_code == 401
    # Старый код больше не работает
    again = client.post("/auth/password/recover", json={
        "username": "anon_rec", "recovery_code": code, "new_password": "Pw9!kLm-203-xz"})
    assert again.status_code == 400


def test_privacy_mode_and_email_added_voluntarily(client):
    data = signup(client, "anon_mode").json()
    h = auth(data["access_token"])

    # Человек сам добавляет почту — она появляется в «что вы указали»
    r = client.post("/settings/email/start", json={"email": "me@example.com", "password": PASSWORD}, headers=h)
    assert r.status_code == 200, r.text
    r = client.post("/settings/email", json={"email": "me@example.com", "code": r.json()["dev_code"]}, headers=h)
    assert r.status_code == 200 and r.json()["email"] == "me@example.com"
    summary = client.get("/settings/privacy/summary", headers=h).json()
    assert summary["anonymous"] is False and any("Почта" in p for p in summary["provided"])
    assert not any("Почта" in p for p in summary["public"])  # почту никто не видит

    # Публичный режим + имя и «о себе»
    refused = client.post("/settings/privacy/mode", json={"mode": "public"}, headers=h)
    assert refused.status_code == 422
    assert client.get("/users/me", headers=h).json()["privacy_chosen"] is False
    r = client.post("/settings/privacy/mode", json={"accepted_policy": True, "mode": "public", "display_name": "Аня", "bio": "привет"}, headers=h)
    assert r.status_code == 200 and r.json()["profile_visibility"] == "everyone"
    me = client.get("/users/me", headers=h).json()
    assert me["privacy_chosen"] is True and me["display_name"] == "Аня"
    summary = client.get("/settings/privacy/summary", headers=h).json()
    assert summary["mode"] == "public" and any("Профиль целиком" in p for p in summary["public"])

    # Обратно в приватный
    client.post("/settings/privacy/mode", json={"accepted_policy": True, "mode": "private"}, headers=h)
    assert client.get("/settings/privacy/summary", headers=h).json()["mode"] == "private"

    # Убрать почту: нужен пароль
    assert client.request("DELETE", "/settings/email", json={"password": "wrong-Pass1!"}, headers=h).status_code in (400, 403)
    r = client.request("DELETE", "/settings/email", json={"password": PASSWORD}, headers=h)
    assert r.status_code == 200 and r.json()["email"] is None

    # Новый код восстановления
    r = client.post("/settings/recovery-code", json={"password": PASSWORD}, headers=h)
    assert r.status_code == 200 and len(r.json()["recovery_code"]) == 23


def test_export_my_data(client):
    data = signup(client, "anon_export").json()
    h = auth(data["access_token"])
    client.post("/settings/privacy/mode", json={"accepted_policy": True, "mode": "public", "bio": "о себе"}, headers=h)
    client.put("/settings/profile-fields", json={"fields": [
        {"key": "city", "value": "Рига", "visibility": "everyone"},
        {"key": "pets", "value": "кот", "visibility": "nobody"}]}, headers=h)
    client.post("/posts", json={"text": "открытая запись"}, headers=h)
    client.post("/posts", json={"text": "для своих", "audience": "followers"}, headers=h)

    full = client.get("/settings/export", headers=h)
    assert full.status_code == 200 and "attachment" in full.headers["content-disposition"]
    d = full.json()
    assert d["scope"] == "all" and d["account"]["username"] == "anon_export" and d["account"]["email"] is None
    assert {p["text"] for p in d["posts"]} == {"открытая запись", "для своих"}
    assert {f["key"] for f in d["profile_fields"]} == {"city", "pets"}
    assert "password_hash" not in str(d) and "recovery_hash" not in str(d)

    pub = client.get("/settings/export", params={"scope": "public"}, headers=h).json()
    assert [p["text"] for p in pub["posts"]] == ["открытая запись"]  # запись «для своих» не открыта
    assert pub["profile"]["fields"] == {"Город": "Рига"}  # закрытое поле не попало

    # В приватном режиме открытой части нет
    client.post("/settings/privacy/mode", json={"accepted_policy": True, "mode": "private"}, headers=h)
    pub = client.get("/settings/export", params={"scope": "public"}, headers=h).json()
    assert pub["posts"] == [] and pub["profile"]["fields"] == {} and pub["profile"]["bio"] is None
    assert client.get("/settings/export").status_code == 401  # без входа нельзя


def test_rate_limiter_does_not_keep_raw_ip():
    from app.services.limits import Limit, RateLimiter

    limiter = RateLimiter()
    limit = Limit(2, 60, "много")
    assert limiter.hit("login:alice|203.0.113.7", limit) is None
    assert limiter.hit("login:alice|203.0.113.7", limit) is None
    assert limiter.hit("login:alice|203.0.113.7", limit) is not None  # лимит работает
    assert limiter.hit("login:alice|203.0.113.8", limit) is None  # другой адрес — отдельный счётчик
    assert not any("203.0.113" in key or "alice" in key for key in limiter._hits)  # в памяти только хэши
    limiter.reset("login:alice|203.0.113.7")
    assert limiter.hit("login:alice|203.0.113.7", limit) is None


def test_timezone_is_opt_in_and_deletable(client):
    h = auth(signup(client, "anon_tz").json()["access_token"])
    assert client.get("/roost/timezone", headers=h).json() == {"utc_offset_minutes": None}  # по умолчанию не хранится
    assert client.put("/roost/timezone", json={"utc_offset_minutes": 180}, headers=h).status_code == 204
    assert client.get("/roost/timezone", headers=h).json() == {"utc_offset_minutes": 180}
    assert client.delete("/roost/timezone", headers=h).status_code == 204
    assert client.get("/roost/timezone", headers=h).json() == {"utc_offset_minutes": None}


def test_email_signup_is_private_and_mailbox_unique(client):
    """Обычная регистрация с почтой: аккаунт приватный, один ящик — один аккаунт."""
    from tests.helpers import register

    data = register(client, "mail_a", email="Owner.Name+shop@gmail.com", public=False)
    h = auth(data["access_token"])
    me = client.get("/users/me", headers=h).json()
    assert me["email"] == "owner.name+shop@gmail.com" and me["privacy_chosen"] is False
    s = client.get("/settings", headers=h).json()
    assert s["profile_visibility"] == "nobody" and s["searchable"] is False

    # Тот же ящик без тега и точек — второй аккаунт не создать
    r = client.post("/auth/register/start", json={"age_confirmed": True, "accepted_terms": True, 
        "username": "mail_b", "email": "ownername@gmail.com", "password": PASSWORD, "display_name": "B"})
    assert r.status_code == 409
    # Одноразовая почта — не принимается
    r = client.post("/auth/register/start", json={"age_confirmed": True, "accepted_terms": True, 
        "username": "mail_c", "email": "x@mailinator.com", "password": PASSWORD, "display_name": "C"})
    assert r.status_code == 422


def test_email_can_be_removed_only_with_recovery_code(client):
    data = signup(client, "anon_rm").json()  # у анонимного аккаунта есть код восстановления
    h = auth(data["access_token"])
    r = client.post("/settings/email/start", json={"email": "rm@example.com", "password": PASSWORD}, headers=h)
    code = r.json()["dev_code"]
    assert client.post("/settings/email", json={"email": "rm@example.com", "code": code}, headers=h).status_code == 200
    assert client.request("DELETE", "/settings/email", json={"password": PASSWORD}, headers=h).status_code == 200
    # Аккаунт с почтой без кода восстановления: почту убрать нельзя
    data2 = register_user(client, "mail_keep", "keep@example.com")
    h2 = auth(data2["access_token"])
    r = client.request("DELETE", "/settings/email", json={"password": PASSWORD}, headers=h2)
    assert r.status_code == 400 and "код восстановления" in r.json()["detail"]


def register_user(client, username, email):
    from tests.helpers import register

    return register(client, username, email=email, public=False)


def test_username_availability_and_conflict_messages(client, make_user):
    holder = make_user("nickname_holder")
    other = make_user("nickname_other")
    path = "/auth/username-availability"

    assert client.get(path, params={"username": "NICKNAME_HOLDER"}).json() == {"available": False, "reason": "taken"}
    assert client.get(path, params={"username": "NICKNAME_HOLDER"}, headers=holder).json()["available"]
    assert client.get(path, params={"username": "admin"}).json()["reason"] == "reserved"
    assert client.get(path, params={"username": "nickname_free"}).json()["available"]

    result = client.post("/settings/username", headers=other, json={"username": "NICKNAME_HOLDER"})
    assert result.status_code == 409
    assert result.json()["detail"] == "Этот никнейм занят"
    result = signup(client, "NICKNAME_HOLDER")
    assert result.status_code == 409
    assert result.json()["detail"] == "Этот никнейм занят"
    result = client.post("/auth/register/start", json={"age_confirmed": True, "accepted_terms": True, 
        "username": "NICKNAME_HOLDER", "email": "nickname_unique@example.com",
        "display_name": "Nickname test", "password": "Vy9!kQ-pLm-28",
    })
    assert result.status_code == 409
    assert result.json()["detail"] == "Этот никнейм занят"
