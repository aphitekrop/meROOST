"""Шифрование личных данных в базе (сообщения, анкета).

Как в обычных (не секретных) чатах Telegram: данные лежат в базе
зашифрованными, а ключ — отдельно, в настройках сервера (DATA_KEYS).
Если кто-то унесёт файл базы или резервную копию — без ключа он увидит
только «enc1:gAAAAABl…».

Шифр — Fernet (AES-128-CBC + HMAC-SHA256, библиотека cryptography):
подделку или повреждение данных он замечает.

В коде моделей это одна строчка: колонка типа EncryptedText (app/db_types.py)
вместо Text. Шифрование и расшифровка происходят сами при записи и чтении.
"""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

PREFIX = "enc1:"
FAILED = "⚠ Не удалось расшифровать (неверный ключ DATA_KEYS)"

# Ключ для разработки. Он публичный (лежит в коде), поэтому на хостинге
# обязательно задайте свой DATA_KEYS. Данные, зашифрованные этим ключом,
# останутся читаемыми и после перехода на свой ключ.
_DEV_KEY = base64.urlsafe_b64encode(hashlib.sha256(b"socnet-dev-data-key").digest())


def _build(keys: str) -> MultiFernet:
    configured = [k.strip().encode() for k in keys.split(",") if k.strip()]
    return MultiFernet([Fernet(k) for k in (*configured, _DEV_KEY)])


_fernet: MultiFernet | None = None


def _get() -> MultiFernet:
    global _fernet
    if _fernet is None:
        from app.config import settings

        _fernet = _build(settings.data_keys)
    return _fernet


def configure(keys: str) -> None:
    """Задать ключи явно (для тестов)."""
    global _fernet
    _fernet = _build(keys)


def generate_key() -> str:
    return Fernet.generate_key().decode()


def encrypt(value: str) -> str:
    if not value:
        return value  # пустую строку не шифруем (сообщение из одних фото)
    return PREFIX + _get().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    if not value or not value.startswith(PREFIX):
        return value  # старые данные, записанные до включения шифрования
    try:
        return _get().decrypt(value[len(PREFIX) :].encode()).decode()
    except InvalidToken:
        return FAILED


def is_encrypted(value: str | None) -> bool:
    return bool(value) and value.startswith(PREFIX)


def rotate(value: str) -> str:
    """Перешифровать текущим (первым) ключом. Незашифрованное — зашифровать."""
    if not value:
        return value
    if not is_encrypted(value):
        return encrypt(value)
    return PREFIX + _get().rotate(value[len(PREFIX) :].encode()).decode()
