"""Web Push без сети: шифрование по RFC 8291, подпись VAPID, проверка адресов."""
import json

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.services import webpush as wp


def browser_subscription():
    """Ключи, которые создал бы браузер при подписке."""
    key = ec.generate_private_key(ec.SECP256R1())
    p256dh = wp.b64u(wp._public_bytes(key))
    auth = wp.b64u(b"0123456789abcdef")
    return key, p256dh, auth


def test_encrypt_decrypt_roundtrip():
    key, p256dh, auth = browser_subscription()
    payload = json.dumps({"title": "Маша", "body": "Привет! 🙂"}, ensure_ascii=False).encode()
    body = wp.encrypt(payload, p256dh, auth)
    assert payload not in body  # снаружи не видно текста
    assert body[16:20] == (4096).to_bytes(4, "big") and body[20] == 65  # заголовок RFC 8188
    assert wp.decrypt(body, key, auth) == payload


def test_each_message_encrypted_differently():
    _, p256dh, auth = browser_subscription()
    assert wp.encrypt(b"x", p256dh, auth) != wp.encrypt(b"x", p256dh, auth)


def test_wrong_key_cannot_decrypt():
    _, p256dh, auth = browser_subscription()
    stranger, _, _ = browser_subscription()
    body = wp.encrypt(b"secret", p256dh, auth)
    with pytest.raises(Exception):
        wp.decrypt(body, stranger, auth)


def test_rfc8291_example():
    """Пример из самого стандарта RFC 8291 (раздел 5): результат должен совпасть байт в байт."""
    ua_private = wp.load_private_key("q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94")
    as_private = wp.load_private_key("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw")
    auth = "BTBZMqHH6r4Tts7J_aSIgg"
    p256dh = (
        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
    )
    assert wp.b64u(wp._public_bytes(ua_private)) == p256dh
    body = wp.encrypt(
        b"When I grow up, I want to be a watermelon", p256dh, auth,
        salt=wp.b64u_decode("DGv6ra1nlYgDCS1FRnbzlw"), server_key=as_private,
    )
    expected = (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )
    assert wp.b64u(body) == expected
    assert wp.decrypt(body, ua_private, auth) == b"When I grow up, I want to be a watermelon"


def test_vapid_token_verifies_with_public_key():
    private_b64u, public_b64u = wp.generate_vapid_keys()
    key = wp.load_private_key(private_b64u)
    header = wp.vapid_authorization(
        "https://fcm.googleapis.com/fcm/send/abc", key, public_b64u, "mailto:admin@example.com"
    )
    token = header.split("t=")[1].split(",")[0]
    assert header.endswith(f"k={public_b64u}")
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), wp.b64u_decode(public_b64u))
    claims = jwt.decode(token, public, algorithms=["ES256"], audience="https://fcm.googleapis.com")
    assert claims["sub"] == "mailto:admin@example.com"


def test_only_real_push_services_allowed():
    ok = [
        "https://fcm.googleapis.com/fcm/send/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/xyz",
        "https://web.push.apple.com/QGx",
        "https://wns2-par02p.notify.windows.com/w/?token=1",
    ]
    bad = [
        "http://fcm.googleapis.com/x",  # без https
        "https://127.0.0.1/admin",
        "https://localhost:8000/settings",
        "https://evil.com/fcm.googleapis.com",
        "https://fcm.googleapis.com.evil.com/x",
        "https://169.254.169.254/latest/meta-data",
    ]
    assert all(wp.endpoint_allowed(u) for u in ok)
    assert not any(wp.endpoint_allowed(u) for u in bad)
