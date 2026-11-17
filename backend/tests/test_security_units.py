"""Чистые части безопасности (без сервера и базы): пароли, лимиты, шифрование, уровни доступа."""
from app import crypto
from app.services.audience import Relation
from app.services.limits import Limit, RateLimiter
from app.services.passwords import password_problems


# ---------- Пароли ----------

def test_weak_passwords_rejected():
    for weak in ["password123", "Qwerty123!", "12345678Aa!", "aaaaBBBB1111", "short1A!", "Пароль2024!"]:
        assert password_problems(weak), weak


def test_good_passwords_accepted():
    for good in ["Kot-Na-Kryshe-7", "Vy9!kQ-pLm-28", "korova i luna nad morem", "Мой-Кот-Барсик-9"]:
        assert password_problems(good) == [], good


def test_password_must_not_contain_username_or_email():
    assert password_problems("ivanov_Pass9!", username="ivanov")
    assert password_problems("Zz-ivan.petrov-9", email="ivan.petrov@mail.ru")
    assert password_problems("Zz-ivan.petrov-9", username="masha") == []


# ---------- Лимиты ----------

class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_limiter_blocks_and_recovers():
    clock = FakeClock()
    rl = RateLimiter(clock)
    lim = Limit(3, 60)
    assert [rl.hit("k", lim) for _ in range(3)] == [None, None, None]
    wait = rl.hit("k", lim)
    assert wait is not None and 1 <= wait <= 61
    clock.t += 30
    assert rl.hit("k", lim) is not None  # ещё не прошло окно
    clock.t += 31
    assert rl.hit("k", lim) is None  # первые попытки «выпали» из окна


def test_limiter_keys_are_independent_and_resettable():
    rl = RateLimiter(FakeClock())
    lim = Limit(1, 60)
    assert rl.hit("a", lim) is None
    assert rl.hit("a", lim) is not None
    assert rl.hit("b", lim) is None  # другой пользователь не страдает
    rl.reset("a")
    assert rl.hit("a", lim) is None


def test_retry_after_does_not_count():
    rl = RateLimiter(FakeClock())
    lim = Limit(2, 60)
    for _ in range(10):
        assert rl.retry_after("x", lim) is None  # только проверка — не засчитывается
    rl.hit("x", lim)
    rl.hit("x", lim)
    assert rl.retry_after("x", lim) is not None


# ---------- Шифрование ----------

def test_encrypt_roundtrip_and_hides_text():
    crypto.configure(crypto.generate_key())
    secret = "Встречаемся в 7 у фонтана 🙂"
    stored = crypto.encrypt(secret)
    assert stored.startswith(crypto.PREFIX) and "фонтан" not in stored
    assert crypto.decrypt(stored) == secret
    assert crypto.encrypt("") == ""  # пустое не шифруем
    assert crypto.decrypt("старый текст без шифра") == "старый текст без шифра"


def test_key_rotation_keeps_old_data_readable():
    old_key, new_key = crypto.generate_key(), crypto.generate_key()
    crypto.configure(old_key)
    stored = crypto.encrypt("привет")
    crypto.configure(f"{new_key},{old_key}")  # новый ключ первым, старый — для чтения
    assert crypto.decrypt(stored) == "привет"
    rotated = crypto.rotate(stored)
    crypto.configure(new_key)  # старый ключ убрали
    assert crypto.decrypt(rotated) == "привет"
    assert crypto.decrypt(stored) == crypto.FAILED  # без старого ключа старое не читается


def test_dev_key_data_survives_switch_to_real_key():
    crypto.configure("")  # ключа нет — шифруем ключом разработки
    stored = crypto.encrypt("из разработки")
    crypto.configure(crypto.generate_key())
    assert crypto.decrypt(stored) == "из разработки"
    crypto.configure("")


# ---------- Уровни доступа ----------

def test_audience_levels():
    guest, follower = Relation(), Relation(follower=True)
    friend = Relation(follower=True, followed_back=True)
    close, me = Relation(close=True), Relation(is_self=True)
    blocked = Relation(follower=True, followed_back=True, close=True, blocked=True)

    table = {
        "everyone": (guest, follower, friend, close, me),
        "followers": (follower, friend, close, me),
        "friends": (friend, close, me),
        "close": (close, me),
        "nobody": (me,),
    }
    everyone = [guest, follower, friend, close, me, blocked]
    for level, allowed in table.items():
        for rel in everyone:
            assert rel.allows(level) == (rel in allowed), (level, rel)
    # «он подписан на меня, а я на него нет» — ещё не друг
    assert not Relation(followed_back=True).allows("friends")
