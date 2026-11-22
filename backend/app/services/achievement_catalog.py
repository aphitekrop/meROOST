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
    entry("post_days", "Постоянный автор", "create", "post_days", 30, "Публикуйте собственные записи в 30 разных дней. Много постов за один день не ускоряют прогресс.", "uncommon"),
    entry("post_image", "В кадре", "create", "image_posts", 1, "Прикрепите изображение к своей записи."),
    entry("repost", "Хочу поделиться", "create", "reposts", 1, "Сделайте репост записи другого автора."),
    entry("comment_first", "Первое слово", "social", "comments", 1, "Оставьте комментарий под записью другого автора."),
    entry("comment_threads", "Собеседник", "social", "comment_threads", 10, "Поучаствуйте в обсуждении 10 разных записей других авторов.", "uncommon"),
    entry("follow_first", "Интересный автор", "social", "following", 1, "Подпишитесь на одного пользователя."),
    entry("friend_first", "Взаимность", "social", "friends", 1, "Подпишитесь друг на друга с одним пользователем."),
    entry("friend_5", "Свой круг", "social", "friends", 5, "Соберите 5 взаимных подписок.", "rare"),
    entry("followers_1", "Меня читают", "audience", "followers", 1, "Получите первого подписчика."),
    entry("followers_10", "Читательский круг", "audience", "followers", 25, "Соберите 25 подписчиков.", "uncommon", ["helper_1"]),
    entry("followers_50", "Спектр", "audience", "followers", 300, "Соберите 300 подписчиков.", "legendary", ["helper_2"]),
    entry("invite_3", "Своё окружение", "invite", "score", 3, "Наберите 3 очка приглашений: прямой участник +1, второй круг +0,5.", "uncommon", ["invite_badge"]),
    entry("invite_10", "Орбита", "invite", "score", 10, "Наберите 10 очков приглашений.", "rare", ["invite_10"]),
    entry("invite_30", "Звёздный венец", "invite", "score", 30, "Наберите 30 очков приглашений.", "epic", ["invite_30"]),
    entry("invite_50", "Затмение", "invite", "score", 50, "Наберите 50 очков приглашений.", "legendary", ["invite_50"]),
    entry("group_join", "Нашёл своих", "groups", "groups_joined", 1, "Вступите в группу другого владельца."),
    entry("group_owner", "Точка притяжения", "groups", "group_size", 50, "Соберите 50 участников в своей группе.", "uncommon"),
    entry("sticker_create", "Мастер наборов", "stickers", "sticker_packs", 5, "Создайте 5 стикерпаков, в каждом хотя бы один стикер.", "uncommon"),
    entry("sticker_collect", "Коллекционер", "stickers", "sticker_collection", 25, "Добавьте в коллекцию 25 наборов других авторов."),
    entry("secret_beta", "За кулисами", "special", "beta", 1, "Участие в beta подтверждено администратором.", "mythic", ["beta_profile"], True),
    entry("secret_helper", "Архитектор света", "special", "helper", 1, "Подтверждённая полезная помощь развитию Roost.", "mythic", secret=True),
    entry("secret_bridge", "Два берега", "special", "connected_days", 90, "Накопите 90 разных дней активности и хотя бы один день использования APK и веба вместе.", "rare", secret=True),
    entry("secret_creator", "Мастерская", "special", "creator", 1, "Публикуйте записи в 30 разных дней, создайте 5 непустых стикерпаков и соберите 50 участников в своей группе.", "epic", secret=True),
    entry("secret_collection", "Созвездие открытий", "special", "collected", 20, "Получите 20 основных достижений.", "legendary", secret=True),
    entry('secret_night','Полуночник',"special",'night_posts',1,'Опубликуйте собственный пост с 04:00 до 04:59 по часовому поясу профиля.',"rare",['badge_night'],True),
    entry('secret_dawn','Навстречу рассвету',"special",'dawn_posts',1,'Опубликуйте собственный пост с 05:00 до 06:59 по часовому поясу профиля.',"rare",['badge_dawn'],True),
    entry('secret_tea','Чайная пауза',"special",'tea_posts',1,'Опубликуйте собственный пост с 15:00 до 16:59 по часовому поясу профиля.',"rare",['badge_tea'],True),
    entry('secret_weekend','Выходной автор',"special",'weekend_posts',1,'Опубликуйте собственный пост в субботу или воскресенье по часовому поясу профиля.',"rare",['badge_weekend'],True),
    entry('secret_hundred','Сотая страница',"special",'posts',100,'Опубликуйте 100 собственных записей.',"rare",['badge_hundred'],True),
    entry('secret_circle','Большой круг',"special",'friends',25,'Соберите 25 взаимных подписок.',"rare",['badge_circle'],True),
    entry('secret_dialogue','Длинный разговор',"special",'comment_threads',25,'Поучаствуйте в обсуждении 25 разных записей других авторов.',"rare",['badge_dialogue'],True),
    entry('secret_focus','В фокусе',"special",'image_posts',10,'Опубликуйте 10 собственных записей с изображениями.',"rare",['badge_focus'],True),
    entry('secret_gallery','Своя галерея',"special",'sticker_packs',10,'Создайте 10 непустых стикерпаков.',"rare",['badge_gallery'],True),
    entry('secret_return','Знакомая дверь',"special",'days',50,'Посетите Roost в 50 разных дней. Серия не обязательна.',"rare",['badge_return'],True),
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
