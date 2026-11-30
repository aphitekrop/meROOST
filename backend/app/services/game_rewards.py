"""Rewards are derived from earned game grants; choices cannot create ownership."""

from fastapi import HTTPException
from sqlalchemy import select
from app.models import GameAchievementGrant, GameLoadout

GENERAL = [
    ("title", "Новичок аркады", "rookie", "Ваш первый игровой титул."),
    ("sound", "Мягкий аккорд", "soft", "Спокойный звук победы."),
    ("effect", "Звёздный салют", "stars", "Звёзды при победе в любой игре."),
    (
        "share",
        "Аркадная карточка",
        "arcade",
        "Сохранение результата красивой картинкой.",
    ),
    ("sound", "Аркадный джингл", "arcade", "Короткий аркадный сигнал победы."),
    ("effect", "Радужная волна", "rainbow", "Радужный эффект победы."),
]
PARTS = {
    "chess": [("skin", "Лазурный гамбит", "azure"), ("title", "Шахматный стратег", "chess"), ("effect", "Королевский салют", "royal"), ("skin", "Огненный эндшпиль", "ember")],
    "mines": [
        ("skin", "Сигнальные флажки", "signal"),
        ("title", "Укротитель мин", "mines"),
        ("effect", "Сканер победы", "scan"),
        ("skin", "Полевой штаб", "headquarters"),
    ],
    "sudoku": [
        ("skin", "Черничные цифры", "blueberry"),
        ("title", "Логик", "logic"),
        ("effect", "Сетка света", "grid"),
        ("skin", "Бумажная тетрадь", "paper"),
    ],
    "solitaire": [
        ("skin", "Созвездия", "constellations"),
        ("title", "Карточный стратег", "cards"),
        ("skin", "Вишнёвая колода", "cherry"),
        ("share", "Королевская карточка", "royal"),
    ],
    "snake": [
        ("skin", "Мятная лента", "mint"),
        ("title", "Ловец яблок", "apples"),
        ("mode", "Сквозь края", "snake_wrap"),
        ("skin", "Космический след", "cosmos"),
    ],
    "2048": [
        ("skin", "Закатные плитки", "sunset"),
        ("title", "Мастер сложения", "numbers"),
        ("mode", "За пределом 2048", "2048_4096"),
        ("share", "Числовая мозаика", "numbers"),
    ],
    "water": [
        ("skin", "Леденцовые колбы", "candy"),
        ("title", "Алхимик цвета", "alchemist"),
        ("effect", "Фонтан искр", "fountain"),
        ("skin", "Лаборатория", "laboratory"),
    ],
    "mahjong": [
        ("skin", "Бамбук", "bamboo"),
        ("title", "Хранитель пар", "pairs"),
        ("mode", "Дракон", "mahjong_dragon"),
        ("skin", "Нефритовые плитки", "jade"),
    ],
    "hexa": [
        ("skin", "Фруктовый лёд", "fruit"),
        ("title", "Архитектор сот", "honeycomb"),
        ("mode", "Точный расчёт", "hexa_sprint"),
        ("effect", "Соты света", "honeycomb"),
    ],
}


def attach(catalog):
    general = iter(GENERAL)
    indices = {}
    for item in catalog:
        game = item["category"]
        if game == "general":
            kind, name, value, description = next(general)
        else:
            index = indices.get(game, 0)
            indices[game] = index + 1
            kind, name, value = PARTS[game][index]
            description = {
                "skin": "Игровые предметы и поле с новым видом.",
                "title": "Титул рядом с результатом в игровом рейтинге.",
                "effect": "Эффект при победе в этой игре.",
                "share": "Сохранение результата красивой картинкой.",
                "mode": {
                    "snake_wrap": "Змейка проходит сквозь края поля.",
                    "2048_4096": "Цель — плитка 4096.",
                    "mahjong_dragon": "Дополнительная форма поля маджонга.",
                    "hexa_sprint": "Соберите 100 плиток не более чем за 35 ходов.",
                }.get(value, "Дополнительный режим."),
            }[kind]
        item["reward"] = dict(
            code="reward_" + item["code"],
            kind=kind,
            name=name,
            value=value,
            game="all" if game == "general" else game,
            description=description,
        )


def slot(reward):
    kind = reward["kind"]
    return (
        kind
        if kind in ("title", "sound", "share") or reward["game"] == "all"
        else reward["game"] + "_" + kind
    )


async def owned(db, user):
    from app.services.game_achievements import BY_CODE

    from app.services.test_mode import active

    if active(user):
        return {i["reward"]["code"]: i["reward"] for i in BY_CODE.values()}
    codes = set(
        (
            await db.scalars(
                select(GameAchievementGrant.code).where(
                    GameAchievementGrant.user_id == user.id
                )
            )
        ).all()
    )
    return {
        i["reward"]["code"]: i["reward"] for code, i in BY_CODE.items() if code in codes
    }


async def collection(db, user):
    from app.services.game_achievements import CATALOG

    rewards = await owned(db, user)
    loadout = await db.get(GameLoadout, user.id)
    from app.services.test_mode import active

    choices = (
        active(user).state.get("game", {})
        if active(user)
        else loadout.choices
        if loadout
        else {}
    )
    equipped = {
        k: code
        for k, code in choices.items()
        if code in rewards and slot(rewards[code]) == k
    }
    return dict(
        items=[
            {
                **i["reward"],
                "owned": i["reward"]["code"] in rewards,
                "slot": slot(i["reward"]),
            }
            for i in CATALOG
            if i["reward"]["code"] in rewards or user.role == "admin"
        ],
        equipped=equipped,
    )


async def choose(db, user, choice_slot, code):
    rewards = await owned(db, user)
    if code is not None and (
        code not in rewards
        or slot(rewards[code]) != choice_slot
        or rewards[code]["kind"] == "mode"
    ):
        raise HTTPException(403, "Эта игровая награда недоступна")
    valid_slots = {
        "title",
        "sound",
        "share",
        "effect",
        *(game + "_" + kind for game in PARTS for kind in ("skin", "effect")),
    }
    if choice_slot not in valid_slots:
        raise HTTPException(422, "Неизвестная категория")
    from app.services.test_mode import active, set_value

    if active(user):
        choices = dict(active(user).state.get("game", {}))
        if code:
            choices[choice_slot] = code
        else:
            choices.pop(choice_slot, None)
        await set_value(db, user, "game", choices)
        return await collection(db, user)
    from app.services.achievements import insert_for
    from sqlalchemy import update

    await db.execute(
        insert_for(db, GameLoadout)
        .values(user_id=user.id, choices={})
        .on_conflict_do_nothing(index_elements=["user_id"])
    )
    await db.execute(
        update(GameLoadout)
        .where(GameLoadout.user_id == user.id)
        .values(user_id=user.id)
    )
    row = await db.get(GameLoadout, user.id, populate_existing=True)
    choices = dict(row.choices)
    if code:
        choices[choice_slot] = code
    else:
        choices.pop(choice_slot, None)
    row.choices = choices
    await db.commit()
    return await collection(db, user)


async def check_mode(db, user, game, mode):
    if mode in (None, "classic"):
        return
    rewards = await owned(db, user)
    if not any(
        r["kind"] == "mode" and r["game"] == game and r["value"] == mode
        for r in rewards.values()
    ):
        raise HTTPException(403, "Этот вариант игры недоступен")
