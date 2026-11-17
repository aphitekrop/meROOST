"""Код восстановления для аккаунтов без почты.

Без почты «Забыли пароль?» не сработает, поэтому при регистрации человек получает
одноразовый код. Сервер хранит только его хэш (как пароль) и показать код повторно
не может — только выпустить новый (старый при этом перестаёт работать).
"""
import secrets

from app.security import hash_password, verify_password

# Без похожих символов (0/O, 1/I), чтобы код можно было переписать от руки
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
GROUPS = 4
GROUP_LEN = 5  # 20 символов ≈ 100 бит — подобрать нельзя


def normalize(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def generate() -> str:
    """Новый код вида ABCDE-FGHJK-LMNPQ-RSTUV."""
    parts = ["".join(secrets.choice(_ALPHABET) for _ in range(GROUP_LEN)) for _ in range(GROUPS)]
    return "-".join(parts)


def hash_code(code: str) -> str:
    return hash_password(normalize(code))


def check_code(code: str, stored_hash: str) -> bool:
    return bool(stored_hash) and verify_password(normalize(code), stored_hash)
