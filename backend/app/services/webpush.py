"""Web Push — уведомления на телефон и компьютер, даже когда сайт закрыт.

Как это устроено:
1. Браузер выдаёт «подписку»: адрес на сервере push-сервиса (Google, Apple,
   Mozilla…) и два ключа. Сайт сохраняет её у нас в базе.
2. Чтобы прислать уведомление, мы ШИФРУЕМ его ключами подписки (RFC 8291)
   и отправляем на этот адрес, подписав своим ключом VAPID (RFC 8292).
3. Push-сервис доставляет зашифрованный пакет на устройство. Прочитать текст
   он не может — расшифровывает только браузер получателя.

Здесь только «математика» (без базы и сети), поэтому её легко проверить тестами.
"""
import base64
import os
import time
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

RECORD_SIZE = 4096
MAX_PAYLOAD = 3000  # с запасом до лимита push-сервисов (~4 КБ после шифрования)


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64u_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _public_bytes(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


# ---------- Ключи VAPID: «подпись» нашего сервера ----------


def generate_vapid_keys() -> tuple[str, str]:
    """(закрытый, открытый) в base64url. Открытый отдаётся браузеру."""
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_numbers().private_value.to_bytes(32, "big")
    return b64u(private), b64u(_public_bytes(key))


def load_private_key(private_b64u: str) -> ec.EllipticCurvePrivateKey:
    value = int.from_bytes(b64u_decode(private_b64u), "big")
    return ec.derive_private_key(value, ec.SECP256R1())


def vapid_authorization(
    endpoint: str, private_key: ec.EllipticCurvePrivateKey, public_b64u: str, subject: str
) -> str:
    """Заголовок Authorization: подписанный токен «это сервер такой-то»."""
    parts = urlsplit(endpoint)
    claims = {
        "aud": f"{parts.scheme}://{parts.netloc}",
        "exp": int(time.time()) + 12 * 3600,
        "sub": subject,
    }
    token = jwt.encode(claims, private_key, algorithm="ES256")
    return f"vapid t={token}, k={public_b64u}"


# ---------- Шифрование содержимого (aes128gcm, RFC 8291) ----------


def encrypt(payload: bytes, p256dh: str, auth: str, *, salt: bytes | None = None,
            server_key: ec.EllipticCurvePrivateKey | None = None) -> bytes:
    """Зашифровать payload для конкретной подписки браузера."""
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("Слишком длинное уведомление")
    ua_public = b64u_decode(p256dh)
    auth_secret = b64u_decode(auth)
    server_key = server_key or ec.generate_private_key(ec.SECP256R1())  # новый на каждое письмо
    server_public = _public_bytes(server_key)
    shared = server_key.exchange(
        ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)
    )

    ikm = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=auth_secret,
        info=b"WebPush: info\x00" + ua_public + server_public,
    ).derive(shared)
    salt = salt or os.urandom(16)
    cek = HKDF(
        algorithm=hashes.SHA256(), length=16, salt=salt, info=b"Content-Encoding: aes128gcm\x00"
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(), length=12, salt=salt, info=b"Content-Encoding: nonce\x00"
    ).derive(ikm)

    ciphertext = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)  # \x02 — последняя запись
    header = salt + RECORD_SIZE.to_bytes(4, "big") + bytes([len(server_public)]) + server_public
    return header + ciphertext


def decrypt(body: bytes, ua_private: ec.EllipticCurvePrivateKey, auth: str) -> bytes:
    """Обратная операция — так делает браузер. Нужна для тестов."""
    salt, key_len = body[:16], body[20]
    server_public = body[21 : 21 + key_len]
    ciphertext = body[21 + key_len :]
    ua_public = _public_bytes(ua_private)
    shared = ua_private.exchange(
        ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), server_public)
    )
    ikm = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=b64u_decode(auth),
        info=b"WebPush: info\x00" + ua_public + server_public,
    ).derive(shared)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    record = AESGCM(cek).decrypt(nonce, ciphertext, None)
    return record.rstrip(b"\x00")[:-1]  # убираем выравнивание и разделитель \x02


# ---------- Куда можно отправлять ----------

# Отправляем только на настоящие push-сервисы браузеров. Иначе кто угодно мог бы
# подсунуть «подписку» с адресом внутри нашей сети и заставить сервер туда стучаться.
ALLOWED_PUSH_HOSTS = (
    "fcm.googleapis.com",  # Chrome, Edge, Яндекс Браузер, Android
    "updates.push.services.mozilla.com",  # Firefox
    "push.services.mozilla.com",
    "web.push.apple.com",  # Safari, iPhone
    "notify.windows.com",  # старый Edge
    "push.apple.com",
)


def endpoint_allowed(endpoint: str) -> bool:
    parts = urlsplit(endpoint)
    if parts.scheme != "https" or not parts.hostname:
        return False
    host = parts.hostname.lower()
    return any(host == h or host.endswith("." + h) for h in ALLOWED_PUSH_HOSTS)
