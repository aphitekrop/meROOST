"""Independent casual-game collection; never grants social cosmetics or points."""

from sqlalchemy import select, func, and_
from app.models import GameAchievementGrant, GameResult, Notification
from app.services.achievements import insert_for, serialize

GAMES = {
    "mines": "Сапёр",
    "sudoku": "Судоку",
    "solitaire": "Косынка",
    "snake": "Змейка",
    "2048": "2048",
    "water": "Колбы",
    "mahjong": "Маджонг",
    "hexa": "Hexa",
    "chess": "Шахматы",
}
CATEGORIES = {"general": "Общие", **GAMES, "special": "Секретные"}
RARITIES = {"common": "Обычное", "rare": "Редкое", "epic": "Эпическое"}


def definition(code, name, category, description, metric, target, rarity="common"):
    return dict(
        code="game_" + code,
        name=name,
        category=category,
        description=description,
        metric=metric,
        target=target,
        rarity=rarity,
        rewards=[],
        secret=False,
        kind="game",
    )


CATALOG = [
    definition(
        "first",
        "Первый ход",
        "general",
        "Завершите первую партию любой игры.",
        "played",
        1,
    ),
    definition(
        "try3",
        "На пробу",
        "general",
        "Завершите партии в трёх разных играх.",
        "variety",
        3,
    ),
    definition(
        "try8",
        "Восемь миров",
        "general",
        "Завершите по партии в восьми разных играх.",
        "variety",
        8,
        "rare",
    ),
    definition(
        "wins10", "Десятка", "general", "Одержите 10 побед суммарно.", "wins", 10
    ),
    definition(
        "wins50",
        "В своей лиге",
        "general",
        "Одержите 50 побед суммарно.",
        "wins",
        50,
        "rare",
    ),
    definition(
        "wins100",
        "Коллекционер побед",
        "general",
        "Одержите 100 побед суммарно.",
        "wins",
        100,
        "epic",
    ),
]
NAMES = {
    "chess": ("Первая победа", "Шахматный стратег", "Охотник на королей"),
    "mines": ("Поле чистое", "Сапёр на службе", "Без права на взрыв"),
    "sudoku": ("Девять по девять", "Всё по местам", "Чистая логика"),
    "solitaire": ("Карты сошлись", "Счастливая колода", "Тройной расклад"),
    "snake": ("Яблочный день", "Длинная история", "Быстрая реакция"),
    "2048": ("Сложилось", "Дважды два", "Большие числа"),
    "water": ("По цветам", "Цветовой порядок", "Восемь оттенков"),
    "mahjong": ("Первая пара", "Тихий мастер", "Путь дракона"),
    "hexa": ("Всё соединяется", "Цветная цепочка", "Архитектор сот"),
}
EXPERT = {
    "chess": "Поставьте мат в 5 партиях с друзьями.",
    "mines": "Выиграйте 5 партий сапёра на сложном уровне.",
    "sudoku": "Решите 5 сложных судоку без подсказок.",
    "solitaire": "Выиграйте 5 партий косынки с раздачей по три карты.",
    "snake": "Выиграйте 5 партий змейки на быстрой скорости.",
    "2048": "Соберите 2048 в 25 партиях.",
    "water": "Выиграйте 5 партий с восемью цветами.",
    "mahjong": "Выиграйте 5 сложных маджонгов без перемешивания.",
    "hexa": "Выиграйте 5 партий Hexa без молотка и замены стопок.",
}
for game, names in NAMES.items():
    CATALOG.extend(
        [
            definition(
                game + "_first",
                names[0],
                game,
                f"Одержите первую победу: {GAMES[game]}.",
                game + "_wins",
                1,
            ),
            definition(
                game + "_ten",
                names[1],
                game,
                f"Одержите 10 побед: {GAMES[game]}.",
                game + "_wins",
                10,
                "rare",
            ),
            definition(
                game + "_expert",
                names[2],
                game,
                EXPERT[game],
                game + "_expert",
                25 if game == "2048" else 5,
                "epic",
            ),
        ]
    )
# Four achievements per game allow exactly two secrets in each game.
for game in GAMES:
    CATALOG.append(
        definition(
            game + "_veteran",
            {
                "mines": "Картограф мин",
                "sudoku": "Дзен цифр",
                "solitaire": "Королевский расклад",
                "snake": "Длиннее космоса",
                "2048": "Числовой горизонт",
                "water": "Хранитель спектра",
                "mahjong": "Нефритовый путь",
                "hexa": "Мастер сот",
                "chess": "Гроссмейстер Roost",
            }[game],
            game,
            f"Одержите {50 if game == '2048' else 25} побед: {GAMES[game]}.",
            game + "_wins",
            50 if game == "2048" else 25,
            "epic",
        )
    )
# Keep original achievement codes/grants while grouping each game's four tiers.
CATALOG[:] = [i for i in CATALOG if i["category"] == "general"] + [
    i for game in GAMES for i in CATALOG if i["category"] == game
]
for item in CATALOG:
    item["secret"] = item["code"] in (
        "game_try8",
        "game_wins50",
        "game_wins100",
    ) or item["code"].endswith(("_expert", "_veteran"))
from app.services.game_rewards import attach

attach(CATALOG)
BY_CODE = {i["code"]: i for i in CATALOG}


def item_out(item, grant=None, values=None, reveal=False):
    if item["secret"] and grant is None and not reveal:
        return dict(
            code="unknown_game_" + str(CATALOG.index(item)),
            name="???",
            description="Условие неизвестно",
            category="special",
            secret=True,
            unlocked=False,
            rarity=None,
            rewards=[],
            current=None,
            target=None,
            earned_at=None,
            kind="game",
        )
    result = {
        **serialize(item, grant, values),
        "kind": "game",
        "reward": item["reward"],
        "reward_text": item["reward"]["name"] + " — " + item["reward"]["description"],
    }
    if item["secret"] and grant is None and reveal:
        result["admin_visible"] = True
    return result


async def evaluate(db, user):
    won = GameResult.outcome == "won"
    details = GameResult.details
    clauses = {
        "mines": details["level"].as_string() == "hard",
        "sudoku": and_(
            details["level"].as_string() == "hard", details["hints"].as_integer() == 0
        ),
        "solitaire": details["draw"].as_integer() == 3,
        "snake": details["speed"].as_integer() == 115,
        "2048": True,
        "chess": details["level"].as_string() == "hard",
        "water": details["level"].as_string() == "hard",
        "mahjong": and_(
            details["level"].as_string() == "hard",
            details["shuffles"].as_integer() == 0,
        ),
        "hexa": and_(
            details["hammers"].as_integer() == 3, details["rerolls"].as_integer() == 3
        ),
    }
    aggregates = [
        func.count().label("played"),
        func.count().filter(won).label("wins"),
        func.count(func.distinct(GameResult.game)).label("variety"),
    ]
    for game in GAMES:
        aggregates.extend(
            [
                func.count().filter(won, GameResult.game == game).label(game + "_wins"),
                func.count()
                .filter(won, GameResult.game == game, clauses[game])
                .label(game + "_expert"),
            ]
        )
    values = dict(
        (await db.execute(select(*aggregates).where(GameResult.user_id == user.id)))
        .mappings()
        .one()
    )
    from app.services import test_mode

    if test_mode.active(user):
        return values, test_mode.grants(CATALOG, user)
    for item in CATALOG:
        if values.get(item["metric"], 0) >= item["target"]:
            await db.execute(
                insert_for(db, GameAchievementGrant)
                .values(user_id=user.id, code=item["code"])
                .on_conflict_do_nothing(index_elements=["user_id", "code"])
            )
    grants = {
        g.code: g
        for g in (
            await db.scalars(
                select(GameAchievementGrant).where(
                    GameAchievementGrant.user_id == user.id
                )
            )
        ).all()
    }
    notices = []
    for code, g in grants.items():
        notice = await db.execute(
            insert_for(db, Notification)
            .values(
                user_id=user.id,
                actor_id=user.id,
                type="achievement",
                achievement_code=code,
                created_at=g.earned_at,
            )
            .on_conflict_do_nothing(index_elements=["user_id", "achievement_code"])
            .returning(Notification.id)
        )
        notice_id = notice.scalar_one_or_none()
        if notice_id is not None:
            notices.append(notice_id)
    await db.commit()
    if notices:
        from app.services.notifications import (
            NOTIFICATION_LOAD,
            unread_count,
            serialize as serialize_notice,
        )
        from app.realtime import manager

        rows = (
            await db.scalars(
                select(Notification)
                .where(Notification.id.in_(notices))
                .options(*NOTIFICATION_LOAD)
            )
        ).all()
        unread = await unread_count(db, user.id)
        for notice in rows:
            await manager.send_to_user(
                user.id,
                {
                    "type": "notification",
                    "notification": serialize_notice(notice).model_dump(mode="json"),
                    "unread": unread,
                },
            )
    return values, grants


async def journal(db, user):
    from app.services import test_mode

    values, grants = await evaluate(db, user)
    return dict(
        test_mode=bool(test_mode.active(user)),
        items=[
            item_out(i, grants.get(i["code"]), values, reveal=user.role == "admin")
            for i in CATALOG
        ],
        categories=CATEGORIES,
        rarities=RARITIES,
        showcase=(
            test_mode.active(user).state.get("showcase", [])
            if test_mode.active(user)
            else user.achievement_showcase or []
        ),
        main_total=sum(not i["secret"] for i in CATALOG),
        main_earned=sum(not BY_CODE[c]["secret"] for c in grants if c in BY_CODE),
        secret_total=sum(i["secret"] for i in CATALOG),
        secret_earned=sum(BY_CODE[c]["secret"] for c in grants if c in BY_CODE),
    )
