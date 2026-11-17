"""Скользящее окно для лимитов (без FastAPI — чтобы легко тестировать)."""
import hashlib
import secrets
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Limit:
    count: int  # сколько раз
    seconds: int  # за сколько секунд
    message: str = "Слишком много запросов"


# Все лимиты в одном месте — удобно подкручивать.
LIMITS = {
    # Регистрация и почта
    "username_check": Limit(60, 60, "Слишком много проверок никнейма. Попробуйте позже"),
    "register_ip": Limit(10, 3600, "Слишком много регистраций с этого адреса. Попробуйте через час"),
    "email_code": Limit(3, 600, "Слишком много писем на этот адрес. Попробуйте через 10 минут"),
    "email_code_ip": Limit(15, 3600, "Слишком много писем с этого адреса. Попробуйте позже"),
    "code_check_ip": Limit(30, 3600, "Слишком много попыток ввода кода. Попробуйте позже"),
    "signup_ip": Limit(10, 3600, "Слишком много регистраций с этого адреса. Попробуйте через час"),
    "recover_fail": Limit(5, 900, "Слишком много неверных кодов. Подождите"),  # имя + адрес
    "recover_fail_ip": Limit(20, 3600, "Слишком много неверных кодов с этого адреса. Подождите"),
    # Вход: неудачные попытки
    "login_fail": Limit(5, 900, "Слишком много неудачных попыток. Подождите"),  # аккаунт + адрес
    "login_fail_account": Limit(30, 3600, "Слишком много неудачных попыток. Подождите"),
    "login_fail_ip": Limit(30, 900, "Слишком много неудачных попыток с этого адреса. Подождите"),
    "google_ip": Limit(30, 600, "Слишком много попыток входа. Подождите"),
    # Действия (антиспам)
    "post": Limit(20, 600, "Вы публикуете слишком часто. Сделайте паузу"),
    "comment": Limit(60, 600, "Вы комментируете слишком часто. Сделайте паузу"),
    "message_burst": Limit(20, 10, "Слишком быстро! Подождите пару секунд"),
    "message": Limit(400, 3600, "Слишком много сообщений. Сделайте паузу"),
    "new_chat": Limit(40, 86400, "Сегодня вы начали слишком много новых диалогов"),
    "group": Limit(20, 86400, "Сегодня вы создали слишком много чатов"),
    "community": Limit(10, 86400, "Сегодня вы создали слишком много сообществ"),
    "sticker_upload": Limit(10, 3600, "Слишком много загрузок стикеров за час"),
    "follow": Limit(100, 3600, "Слишком много подписок за час"),
    "upload": Limit(150, 3600, "Слишком много загрузок за час"),
    "video": Limit(60, 3600, "Слишком много видео за час"),
    "secret_device": Limit(30, 86400, "Слишком много новых устройств за сутки"),
    "secret_chat": Limit(30, 3600, "Слишком много секретных чатов за час"),
    "message_edit": Limit(120, 3600, "Слишком много исправлений за час"),
    "voice": Limit(150, 3600, "Слишком много голосовых за час"),
    "restore": Limit(300, 3600, "Слишком часто достаёте файлы из архива"),
    "story": Limit(30, 86400, "Сегодня вы опубликовали слишком много историй"),
    "report": Limit(30, 3600, "Слишком много жалоб за час"),
    "export": Limit(6, 3600, "Выгрузка данных доступна несколько раз в час. Попробуйте позже"),
    "push_test": Limit(5, 600, "Слишком много проверок. Подождите"),
}


class RateLimiter:
    """Скользящее окно. Ключи (в них встречается IP-адрес) в памяти хранятся только в виде
    хэша с секретной солью, которая живёт в процессе и пропадает при его остановке:
    по дампу памяти нельзя узнать, с каких адресов приходили запросы, и тем более страну."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._calls = 0
        self._salt = secrets.token_bytes(16)

    def _k(self, key: str) -> str:
        return hashlib.blake2b(key.encode(), key=self._salt, digest_size=12).hexdigest()

    def _window(self, key: str, seconds: int) -> deque[float]:
        now = self._clock()
        q = self._hits.get(key)
        if q is None:
            q = self._hits[key] = deque()
        while q and q[0] <= now - seconds:
            q.popleft()
        return q

    def retry_after(self, key: str, limit: Limit) -> int | None:
        """Сколько секунд ждать, если лимит уже исчерпан; None — можно."""
        return self._retry_after(self._k(key), limit)

    def _retry_after(self, key: str, limit: Limit) -> int | None:
        q = self._window(key, limit.seconds)
        if len(q) < limit.count:
            return None
        return max(1, int(q[0] + limit.seconds - self._clock()) + 1)

    def hit(self, key: str, limit: Limit) -> int | None:
        """Засчитать попытку. None — разрешено; число — сколько секунд ждать."""
        self._calls += 1
        if self._calls % 1000 == 0:
            self._cleanup()
        key = self._k(key)
        wait = self._retry_after(key, limit)
        if wait is None:
            self._hits[key].append(self._clock())
        return wait

    def reset(self, key: str) -> None:
        self._hits.pop(self._k(key), None)

    def clear(self) -> None:
        self._hits.clear()

    def _cleanup(self) -> None:
        """Выбросить ключи без свежих попыток, чтобы память не росла."""
        horizon = self._clock() - max(lim.seconds for lim in LIMITS.values())
        for key in [k for k, q in self._hits.items() if not q or q[-1] <= horizon]:
            del self._hits[key]
