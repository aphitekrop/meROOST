"""Требования к паролю. Те же правила повторены на сайте (frontend/src/passwordRules.js),
чтобы подсказывать прямо при вводе, но решает всегда сервер.

Идея как у современных рекомендаций (NIST 800-63B): длина важнее «сложности»,
а главное — не пускать пароли, которые подбираются за секунды:
популярные, последовательности, имя пользователя внутри.
"""
import hashlib
import logging
import re

log = logging.getLogger("uvicorn.error")

MIN_LENGTH = 10
PASSPHRASE_LENGTH = 16  # длинной фразе хватает двух видов символов
MAX_LENGTH = 128

# Самые частые пароли и их «основы» (после удаления цифр и знаков по краям).
COMMON = {
    "password", "passw0rd", "qwerty", "qwertyuiop", "qwerty123", "asdfgh", "asdfghjkl",
    "zxcvbn", "zxcvbnm", "iloveyou", "admin", "administrator", "welcome", "letmein",
    "monkey", "dragon", "football", "baseball", "master", "sunshine", "princess",
    "starwars", "superman", "batman", "pokemon", "shadow", "michael", "jennifer",
    "trustno1", "abc", "abcdef", "abcdefgh", "login", "user", "test", "secret",
    "changeme", "default", "freedom", "whatever", "hello", "loveme", "killer",
    "parol", "parol123", "privet", "lyubov", "natasha", "nastya", "maksim", "dima",
    "samsung", "nokia", "google", "yandex", "vkontakte", "telegram", "socnet",
    "пароль", "привет", "любовь", "йцукен", "йцукенгшщз", "фывапр", "солнышко",
    "котик", "зайка", "москва", "россия", "наташа", "настя",
}

KEYBOARD_ROWS = (
    "1234567890",
    "qwertyuiop",
    "asdfghjkl",
    "zxcvbnm",
    "йцукенгшщзхъ",
    "фывапролджэ",
    "ячсмитьбю",
    "abcdefghijklmnopqrstuvwxyz",
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
)
SEQUENCE_LENGTH = 5  # «12345», «qwert», «абвгд» — уже слишком просто


def _classes(password: str) -> int:
    lower = any(c.islower() for c in password)
    upper = any(c.isupper() for c in password)
    digit = any(c.isdigit() for c in password)
    other = any(not c.isalnum() for c in password)
    return lower + upper + digit + other


def _has_sequence(password: str) -> bool:
    p = password.lower()
    for row in KEYBOARD_ROWS:
        for line in (row, row[::-1]):
            for i in range(len(line) - SEQUENCE_LENGTH + 1):
                if line[i : i + SEQUENCE_LENGTH] in p:
                    return True
    return False


def _base(password: str) -> str:
    """«Qwerty123!» → «qwerty»: убираем цифры и знаки по краям."""
    return re.sub(r"^[\W\d_]+|[\W\d_]+$", "", password.lower())


def password_problems(
    password: str, *, username: str = "", email: str = "", display_name: str = ""
) -> list[str]:
    """Что не так с паролем. Пустой список — пароль подходит."""
    problems: list[str] = []
    if len(password) < MIN_LENGTH:
        problems.append(f"Не короче {MIN_LENGTH} символов")
    if len(password) > MAX_LENGTH:
        problems.append(f"Не длиннее {MAX_LENGTH} символов")

    need = 2 if len(password) >= PASSPHRASE_LENGTH else 3
    if _classes(password) < need:
        problems.append(
            "Смешайте хотя бы три вида символов: строчные и заглавные буквы, цифры, знаки"
            f" (или придумайте фразу от {PASSPHRASE_LENGTH} символов)"
        )

    lowered = password.lower()
    if lowered in COMMON or _base(password) in COMMON or len(set(lowered)) <= 3:
        problems.append("Этот пароль слишком популярный — его подбирают первым")
    if re.search(r"(.)\1{3,}", password) or _has_sequence(password):
        problems.append("Без простых последовательностей вроде 12345, qwerty или aaaa")

    personal = {username.lower(), email.lower().split("@")[0], display_name.lower()}
    for word in personal:
        if len(word) >= 3 and word in lowered:
            problems.append("Пароль не должен содержать ваше имя, имя пользователя или почту")
            break
    return problems


def strength(password: str) -> int:
    """0–4 — для полоски «надёжность» (сервер её не использует, только для справки)."""
    if not password:
        return 0
    score = min(len(password) // 4, 3) + (_classes(password) >= 3)
    if password_problems(password):
        score = min(score, 1)
    return min(score, 4)


async def is_pwned(password: str) -> bool:
    """Есть ли пароль в утёкших базах (haveibeenpwned.com, k-анонимность).
    Отправляем только первые 5 символов SHA-1. При сетевой ошибке — False."""
    try:
        import httpx
    except ImportError:
        return False
    digest = hashlib.sha1(password.encode()).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(
                f"https://api.pwnedpasswords.com/range/{prefix}", headers={"Add-Padding": "true"}
            )
        r.raise_for_status()
    except Exception as e:  # сеть недоступна — не мешаем регистрации
        log.warning("Проверка пароля по утечкам не удалась: %s", e)
        return False
    for line in r.text.splitlines():
        tail, _, count = line.partition(":")
        if tail == suffix and count.strip() != "0":
            return True
    return False


async def ensure_strong(password: str, *, username: str, email: str, display_name: str) -> None:
    """422 с понятным текстом, если пароль не подходит."""
    from fastapi import HTTPException, status

    from app.config import settings

    problems = password_problems(
        password, username=username, email=email, display_name=display_name
    )
    if not problems and settings.check_pwned_passwords and await is_pwned(password):
        problems.append("Этот пароль уже утекал в сеть — злоумышленники знают его. Придумайте другой")
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Пароль: " + "; ".join(problems))
