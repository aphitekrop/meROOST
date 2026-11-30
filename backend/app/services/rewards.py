"""Награды выдаёт сервер; оформление выбирает сам владелец аккаунта."""
from datetime import date
from sqlalchemy import func, select
from app.models import ActivityDay, Follow, RewardGrant, User

ACTIVITY_START = date(2026, 11, 22)
BETA_CODES = ("beta_founder", "beta_profile")

CATALOG = [
    dict(code="beta_founder", name="Первый свет", kind="frame", tier=4, manual=True, limited=True, description=""),
    dict(code="invite_badge", name="Своё окружение", kind="badge", tier=1, threshold=3, metric="score", description="3 очка приглашений. Маленькая звезда рядом с именем — за первое собранное окружение."),
]
for n, tier, name in [(10, 1, "Орбита"), (30, 2, "Звёздный венец"), (50, 3, "Затмение")]:
    CATALOG.append(dict(code=f"invite_{n}", name=name, kind="frame", tier=tier, threshold=n, metric="score", description=f"{n} очков приглашений: прямой участник +1, второй круг +0,5."))
CATALOG.append(dict(code="beta_profile", name="Первый свет", kind="profile", tier=4, manual=True, limited=True, description=""))
for n, tier, name in [(7, 1, "Лунный сад"), (30, 2, "Пикми"), (90, 3, "Полярное сияние")]:
    CATALOG.append(dict(code=f"active_{n}", name=name, kind="profile", tier=tier, threshold=n, metric="days", description=f"Активность в {n} разных днях. Считаются дни с 22.11.2026 (UTC); пропуски не обнуляют прогресс."))
CATALOG.extend([
    dict(code="helper_1", name="Неон", kind="name", tier=1, threshold=10, metric="followers", description="10 подписчиков. Электрический цвет имени с мягким сиянием."),
    dict(code="helper_2", name="Спектр", kind="name", tier=2, threshold=50, metric="followers", description="50 подписчиков. Переливающееся имя для тех, кто собирает своё окружение."),
    dict(code="helper_3", name="Архитектор света", kind="name", tier=4, manual=True, limited=True, description="Особое имя за подтверждённые полезные отчёты об ошибках. Выдаёт только администратор с указанием причины."),
])
from app.services.reward_extras import PALETTES, SETS, SYMBOLS
for palette in PALETTES:
    CATALOG.append(dict(**palette, kind='palette', tier=1, description=palette['features']+' · личная тема на ваших устройствах.'))
for set_id,set_name in SETS:
    for kind,label in [('frame','рамка'),('profile','фон профиля'),('name','цвет имени')]:
        CATALOG.append(dict(code=f'{set_id}_{kind}',name=set_name,kind=kind,tier=2 if set_id in ('sakura','atlantis') else 3,
                            set_id=set_id,set_name=set_name,description=f'Часть набора «{set_name}». Открывается отдельно от остальных предметов.'))
for code,name,symbol in SYMBOLS:
    CATALOG.append(dict(code=code,name=name,symbol=symbol,kind='badge',tier=2,description='Декоративный символ рядом с именем. Не даёт служебных прав.'))
CATALOG.append(dict(code='lunar_name',name='Лунные чернила',kind='name',tier=2,description='14 разных дней активности с 22.11.2026 (UTC).'))
BASE_SETS = {
    'first_light': ('limited', ('beta_founder','beta_profile','helper_3')),
    'lunar': ('Лунный сад', ('invite_10','active_7','lunar_name')),
    'pickmi': ('Пикми', ('invite_50','active_30','helper_2')),
    'aurora': ('Полярное сияние', ('invite_30','active_90','helper_1')),
}
for set_id,(set_name,codes) in BASE_SETS.items():
    for item in CATALOG:
        if item['code'] in codes:
            item.update(set_id=set_id,set_name=set_name)
from app.services.reward_extras import MANUAL_CODES, ARTIST_CODES
CATALOG.append(dict(code='starter_frame',name='Базовая рамка',kind='frame',tier=0,description='Простая рамка за регистрацию.'))
for item in CATALOG:
    if item['code'] in ARTIST_CODES:
        item.update(manual=True,admin_only=True,name='Художник',tier=4,description='Подарок авторам артов Roost. Выдаётся администратором.')
    if item['code'] in MANUAL_CODES:
        item.update(name='limited',description='',manual=True,limited=True,tier=4)
        for field in ('threshold','metric','features'):
            item.pop(field,None)
    elif item['code'] == 'helper_1':
        item['description']='Цвет имени для комбинации «Полярное сияние».'
    elif item['code'] == 'helper_2':
        item['description']='Сложная награда за 300 подписчиков.'
        item.update(threshold=300,tier=3)
    elif item['code'] == 'lunar_name':
        item['description']='Цвет имени для комбинации «Лунный сад».'
    elif item['code'] in ('active_7','active_30','active_90'):
        item['description']='Оформление профиля из коллекции.'
    item.pop('metric',None);item.pop('threshold',None)
    if item.get('set_id') == 'first_light': item['set_name']='limited'
CATALOG.sort(key=lambda i: (i["kind"], 0 if i["code"] in ("beta_founder", "beta_profile", "helper_3") else 1))
BADGE_COLORS = ("gold", "rose", "sky", "mint", "violet", "ruby")
from app.services.reward_extras import FULL_SET_EXTRAS
for item in CATALOG:
    if item.get('set_id'):
        item['set_parts']=[p['code'] for p in CATALOG if p.get('set_id')==item['set_id']]+list(FULL_SET_EXTRAS[item['set_id']])
BY_CODE = {item["code"]: item for item in CATALOG}


async def bind_inviter(db, user, code):
    if not code:
        return
    inviter = await db.scalar(select(User).where(User.invite_code == code))
    if inviter is not None and not inviter.is_banned:
        user.inviter_id = inviter.id


async def progress(db, user):
    # Регистрация фиксирует единственного пригласившего. Третий круг не участвует.
    direct_ids = select(User.id).where(User.inviter_id == user.id)
    direct = await db.scalar(select(func.count()).select_from(User).where(User.inviter_id == user.id))
    second = await db.scalar(select(func.count()).select_from(User).where(User.inviter_id.in_(direct_ids)))
    days = await db.scalar(select(func.count()).select_from(ActivityDay).where(ActivityDay.user_id == user.id, ActivityDay.day >= ACTIVITY_START))
    followers = await db.scalar(select(func.count()).select_from(Follow).where(Follow.followee_id == user.id))
    return dict(direct=direct, second=second, score=direct + second / 2, days=days, followers=followers)


async def inventory(db, user, force=False):
    # The wardrobe is an adapter; the achievement engine is the single issuer.
    from app.services.achievements import evaluate
    numbers, _ = await evaluate(db, user, force=force)
    grants = (await db.scalars(select(RewardGrant).where(RewardGrant.user_id == user.id))).all()
    owned = {g.code: g for g in grants}
    from app.services.test_mode import active
    if active(user):owned={item["code"]:type("TestReward",(),{"reason":"Тестовый режим"})() for item in CATALOG}
    visible = {key: numbers[key] for key in ("direct", "second", "score", "days", "followers")}
    return visible, [{**item, "unlocked": item["code"] in owned,
                     "can_preview": user.role == "admin",
                     "preview_allowed": item["code"] in owned or user.role == "admin",
                     "reason": owned[item["code"]].reason if item["code"] in owned and not item.get("limited") else ""} for item in CATALOG]
