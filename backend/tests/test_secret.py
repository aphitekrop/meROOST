"""Секретные чаты: сервер хранит только шифротекст и связывает ровно два устройства.
Плюс статистика для владельца."""
import base64

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def device_key() -> str:
    pub = ec.generate_private_key(ec.SECP256R1()).public_key()
    return base64.b64encode(pub.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)).decode()


def register_device(client, headers) -> int:
    r = client.post("/secret/devices", json={"public_key": device_key(), "label": "Chrome"}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_secret_chat_flow(client, make_user):
    a = make_user("sec_a")
    b = make_user("sec_b")
    c = make_user("sec_c")
    dev_a = register_device(client, a)
    dev_b1 = register_device(client, b)
    dev_b2 = register_device(client, b)
    assert client.post("/secret/devices", json={"public_key": "bm9wZQ=="}, headers=a).status_code == 400

    # Чужое устройство подставить нельзя
    assert client.post("/secret/chats", json={"username": "sec_b", "device_id": dev_b1}, headers=a).status_code == 409
    r = client.post("/secret/chats", json={"username": "sec_b", "device_id": dev_a}, headers=a)
    assert r.status_code == 201, r.text
    chat = r.json()
    cid = chat["id"]
    assert chat["kind"] == "secret" and chat["secret_device_id"] == dev_a and chat["secret_active"] is False
    assert chat["peer"]["username"] == "sec_b"

    secret = "MTIzNDU2Nzg5MDEy.c2VjcmV0LWNpcGhlcnRleHQ="
    # Пока собеседник не открыл — писать некуда
    assert client.post(f"/conversations/{cid}/messages", json={"secret": secret}, headers=a).status_code == 409
    assert client.get(f"/secret/chats/{cid}", headers=c).status_code == 404

    # b открывает на первом устройстве — чат привязывается к нему навсегда
    assert client.post(f"/secret/chats/{cid}/accept", json={"device_id": dev_a}, headers=b).status_code == 409
    r = client.post(f"/secret/chats/{cid}/accept", json={"device_id": dev_b1}, headers=b)
    assert r.status_code == 200 and r.json()["active"] and r.json()["peer_key"]
    assert client.post(f"/secret/chats/{cid}/accept", json={"device_id": dev_b2}, headers=b).status_code == 409
    assert client.post(f"/secret/chats/{cid}/accept", json={"device_id": dev_a}, headers=a).status_code == 400

    # Только шифротекст: открытый текст, фото и GIF в секретный чат не принимаются
    assert client.post(f"/conversations/{cid}/messages", json={"text": "привет"}, headers=a).status_code == 422
    assert client.post(f"/conversations/{cid}/messages", json={"secret": secret, "text": "x"}, headers=a).status_code == 422
    r = client.post(f"/conversations/{cid}/messages", json={"secret": secret}, headers=a)
    assert r.status_code == 201, r.text
    msg = r.json()
    assert msg["secret"] == secret and msg["text"] == ""
    got = client.get(f"/conversations/{cid}/messages", headers=b).json()["items"]
    assert got[-1]["secret"] == secret

    # В обычный чат шифротекст не отправить
    direct = client.post("/conversations/direct", json={"username": "sec_b"}, headers=a).json()["id"]
    assert client.post(f"/conversations/{direct}/messages", json={"secret": secret}, headers=a).status_code == 422

    # На секретное сообщение не пожаловаться (сервер его не видит)
    r = client.post("/reports", json={"target_type": "message", "target_id": msg["id"], "reason": "spam"}, headers=b)
    assert r.status_code == 400

    # Список чатов: у b устройство dev_b1
    convs = client.get("/conversations", headers=b).json()
    secret_conv = next(x for x in convs if x["id"] == cid)
    assert secret_conv["secret_device_id"] == dev_b1 and secret_conv["secret_active"]

    # Удаление — у обоих
    assert client.delete(f"/secret/chats/{cid}", headers=b).status_code == 204
    assert client.get(f"/conversations/{cid}/messages", headers=a).status_code == 404


def test_admin_stats(client, make_user):
    from io import BytesIO

    from PIL import Image

    from app.db import SessionLocal
    from app.models import User

    boss = make_user("stats_boss")
    user = make_user("stats_user")
    assert client.get("/admin/stats", headers=user).status_code == 403

    async def promote():
        async with SessionLocal() as db:
            u = await db.scalar(__import__("sqlalchemy").select(User).where(User.username == "stats_boss"))
            u.role = "admin"
            await db.commit()

    client.portal.call(promote)
    r = client.get("/admin/stats", headers=boss)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["users_total"] >= 2 and s["users_today"] >= 2
    assert s["active_today"] >= 1  # сам владелец только что заходил
    assert len(s["registrations"]) == 30 and s["registrations"][-1]["count"] >= 2
    assert s["disk_total_bytes"] > 0 and s["abandoned"] >= 0

    image = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    image.putpixel((8, 8), (255, 0, 0, 255))
    buffer = BytesIO()
    image.save(buffer, "PNG")
    pack = client.post(
        "/stickers", headers=user, data={"name": "Pack for stats"},
        files={"files": ("sticker.png", buffer.getvalue(), "image/png")},
    )
    assert pack.status_code == 201, pack.text
    pack_id = pack.json()["id"]
    assert client.put(f"/stickers/{pack_id}/collection", headers=boss).status_code == 200
    assert client.get("/admin/stats", headers=boss).json()["sticker_packs_total"] == s["sticker_packs_total"] + 1
