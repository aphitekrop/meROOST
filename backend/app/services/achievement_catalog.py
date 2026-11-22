"""Условия хранятся только на сервере. Секретные записи до открытия не сериализуем."""

def entry(code, name, category, metric, target, description, rarity="common", rewards=(), secret=False):
    return dict(code=code, name=name, category=category, metric=metric, target=target,
                description=description, rarity=rarity, rewards=list(rewards), secret=secret)


CATALOG = [
    entry("welcome", "Добро пожаловать", "start", "account", 1, "Создайте аккаунт Roost."),
    entry("avatar", "Свой образ", "start", "avatar", 1, "Установите аватар. Можно использовать рисунок вместо фотографии."),
    entry("bio", "Пара слов", "start", "bio", 1, "Добавьте описание профиля. Личные данные указывать не обязательно."),
    entry("cover", "На своей волне", "start", "cover", 1, "Установите обложку профиля."),
    entry("day_1", "Первый день", "rhythm", "days", 1, "Посетите Roost в один день начиная с 22.11.2026, UTC."),
    entry("day_3", "Осваиваюсь", "rhythm", "days", 3, "Посетите Roost в 3 разных дня. Серия не обязательна."),
    entry("day_7", "Обживаюсь", "rhythm", "days", 7, "Посетите Roost в 7 разных дней.", "uncommon", ["active_7"]),
    entry("day_14", "Знакомое место", "rhythm", "days", 14, "Посетите Roost в 14 разных дней.", "uncommon"),
    entry("day_30", "Завсегдатай", "rhythm", "days", 30, "Посетите Roost в 30 разных дней.", "rare", ["active_30"]),
    entry("day_90", "Часть Roost", "rhythm", "days", 90, "Посетите Roost в 90 разных дней.", "epic", ["active_90"]),
    entry("post_first", "Первая мысль", "create", "posts", 1, "Опубликуйте собственную запись, не репост."),
    entry("post_days", "Продолжение следует", "create", "post_days", 3, "Публикуйте собственные записи в 3 разных дня. Много постов за один день не ускоряют прогресс.", "uncommon"),
    entry("post_image", "В кадре", "create", "image_posts", 1, "Прикрепите изображение к своей записи."),
    entry("repost", "Хочу поделиться", "create", "reposts", 1, "Сделайте репост записи другого автора."),
    entry("comment_first", "Первое слово", "social", "comments", 1, "Оставьте комментарий под записью другого автора."),
    entry("comment_threads", "Собеседник", "social", "comment_threads", 3, "Поучаствуйте в обсуждении 3 разных записей других авторов.", "uncommon"),
    entry("follow_first", "Интересный автор", "social", "following", 1, "Подпишитесь на одного пользователя."),
    entry("friend_first", "Взаимность", "social", "friends", 1, "Подпишитесь друг на друга с одним пользователем."),
    entry("friend_5", "Свой круг", "social", "friends", 5, "Соберите 5 взаимных подписок.", "rare"),
    entry("followers_1", "Меня читают", "audience", "followers", 1, "Получите первого подписчика."),
    entry("followers_10", "Неон", "audience", "followers", 10, "Соберите 10 подписчиков.", "uncommon", ["helper_1"]),
    entry("followers_50", "Спектр", "audience", "followers", 50, "Соберите 50 подписчиков.", "rare", ["helper_2"]),
    entry("invite_3", "Своё окружение", "invite", "score", 3, "Наберите 3 очка приглашений: прямой участник +1, второй круг +0,5.", "uncommon", ["invite_badge"]),
    entry("invite_10", "Орбита", "invite", "score", 10, "Наберите 10 очков приглашений.", "rare", ["invite_10"]),
    entry("invite_30", "Звёздный венец", "invite", "score", 30, "Наберите 30 очков приглашений.", "epic", ["invite_30"]),
    entry("invite_50", "Затмение", "invite", "score", 50, "Наберите 50 очков приглашений.", "legendary", ["invite_50"]),
    entry("group_join", "Нашёл своих", "groups", "groups_joined", 1, "Вступите в группу другого владельца."),
    entry("group_owner", "Основатель", "groups", "groups_owned", 1, "Создайте свою группу.", "uncommon"),
    entry("sticker_create", "Первый набор", "stickers", "sticker_packs", 1, "Создайте стикерпак хотя бы с одним стикером.", "uncommon"),
    entry("sticker_collect", "Коллекционер", "stickers", "sticker_collection", 3, "Добавьте в коллекцию 3 набора других авторов."),
    entry("secret_beta", "За кулисами", "special", "beta", 1, "Участие в beta подтверждено администратором.", "mythic", ["beta_profile"], True),
    entry("secret_helper", "Архитектор света", "special", "helper", 1, "Подтверждённая полезная помощь развитию Roost.", "mythic", secret=True),
    entry("secret_bridge", "Два берега", "special", "both_clients", 1, "Откройте свой аккаунт в APK и вебе в один день.", "rare", secret=True),
    entry("secret_creator", "Мастерская", "special", "creator", 1, "Создайте собственную запись, группу и стикерпак.", "epic", secret=True),
    entry("secret_collection", "Созвездие открытий", "special", "collected", 20, "Получите 20 основных достижений.", "legendary", secret=True),
]
from app.services.reward_extras import EXTRA_REWARDS
for achievement in CATALOG:
    if achievement['code'] in EXTRA_REWARDS:
        achievement['rewards'] = EXTRA_REWARDS[achievement['code']]
assert all(a['rewards'] for a in CATALOG)
BY_CODE = {a["code"]: a for a in CATALOG}
CATEGORIES = dict(start="Знакомство", rhythm="Ритм", create="Творчество", social="Общение",
                  audience="Аудитория", invite="Приглашения", groups="Группы", stickers="Стикеры", special="Особые")
RARITIES = dict(common="Обычное", uncommon="Необычное", rare="Редкое", epic="Эпическое", legendary="Легендарное", mythic="Мифическое")
assert len([a for a in CATALOG if not a["secret"]]) == 30
