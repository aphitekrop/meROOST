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
CATALOG.sort(key=lambda i: (i["kind"], 0 if i["code"] in ("beta_founder", "beta_profile", "helper_3") else 1))
BADGE_COLORS = ("gold", "rose", "sky", "mint", "violet", "ruby")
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


async def inventory(db, user):
    numbers = await progress(db, user)
    grants = (await db.scalars(select(RewardGrant).where(RewardGrant.user_id == user.id))).all()
    owned = {g.code: g for g in grants}
    for item in CATALOG:
        eligible = item.get("metric") and numbers[item["metric"]] >= item["threshold"]
        # The golden profile belongs to the same beta collection as the frame.
        if item["code"] == "beta_profile" and "beta_founder" in owned:
            eligible = True
        if eligible and item["code"] not in owned:
            # ON CONFLICT makes simultaneous tabs safe, including on PostgreSQL.
            from sqlalchemy.dialects.sqlite import insert as sqlite_insert
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            insert = sqlite_insert if db.bind.dialect.name == "sqlite" else pg_insert
            await db.execute(insert(RewardGrant).values(user_id=user.id, code=item["code"], reason="", granted_by=None).on_conflict_do_nothing(index_elements=["user_id", "code"]))
    await db.commit()
    grants = (await db.scalars(select(RewardGrant).where(RewardGrant.user_id == user.id))).all()
    owned = {g.code: g for g in grants}
    return numbers, [{**item, "unlocked": item["code"] in owned,
                     "can_preview": user.role == "admin",
                     "reason": owned[item["code"]].reason if item["code"] in owned else ""} for item in CATALOG]
