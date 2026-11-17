"""Общие помощники тестов (отдельно от conftest: его нельзя импортировать повторно)."""

PASSWORD = "Vy9!kQ-pLm-28"


def register(client, username: str, password: str = PASSWORD, email: str | None = None, public: bool = True) -> dict:
    """Регистрация как на сайте: данные → код на почту → код → аккаунт.
    Новые аккаунты приватные; public=True переводит тестового пользователя в публичный режим,
    чтобы остальные тесты могли с ним взаимодействовать."""
    data = {"age_confirmed": True, "accepted_terms": True, 
        "username": username,
        "email": email or f"{username}@example.com",
        "password": password,
        "display_name": username.title(),
    }
    r = client.post("/auth/register/start", json=data)
    assert r.status_code == 200, r.text
    code = r.json()["dev_code"]
    assert code and len(code) == 6
    r = client.post("/auth/register", json={**data, "code": code})
    assert r.status_code == 201, r.text
    body = r.json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    # Приветствие Roost реально существует; помечаем его прочитанным для сценариев переписки.
    for conversation in client.get("/conversations", headers=headers).json():
        if conversation["kind"] == "roost" and conversation.get("last_message"):
            client.post(f"/conversations/{conversation['id']}/read",
                        json={"message_id": conversation["last_message"]["id"]}, headers=headers)
    if public:
        client.post(
            "/settings/privacy/mode", json={"accepted_policy": True, "mode": "public"},
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
    return body
