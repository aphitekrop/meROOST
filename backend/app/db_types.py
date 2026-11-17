"""Свои типы колонок для базы данных."""
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from app.crypto import decrypt, encrypt


class EncryptedText(TypeDecorator):
    """Текстовая колонка, которая хранится зашифрованной (см. app/crypto.py)."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else encrypt(value)

    def process_result_value(self, value, dialect):
        return None if value is None else decrypt(value)
