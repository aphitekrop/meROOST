import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from sqlalchemy import select, func
from app.db import SessionLocal
from app.models import (
    User,
    RewardGrant,
    AchievementGrant,
    GameAchievementGrant,
    GameResult,
    GameLoadout,
    Notification,
    AdminTestSession,
)


def db_run(fn):
    async def run():
        async with SessionLocal() as db:
            return await fn(db)

    return asyncio.run(run())


def promote(name, role):
    async def run(db):
        u = await db.scalar(select(User).where(User.username == name))
        u.role = role
        await db.commit()

    db_run(run)


def snapshot(name):
    async def run(db):
        u = await db.scalar(select(User).where(User.username == name))
        load = await db.get(GameLoadout, u.id)
        counts = {
            t.__tablename__: await db.scalar(
                select(func.count()).select_from(t).where(t.user_id == u.id)
            )
            for t in (
                RewardGrant,
                AchievementGrant,
                GameAchievementGrant,
                GameResult,
                Notification,
            )
        }
        return (
            counts,
            u.cosmetics,
            u.achievement_showcase,
            u.appearance,
            load.choices if load else None,
        )

    return db_run(run)


def test_admin_only_private_earned_preview_never_publishes_or_grants(client, make_user):
    admin = make_user("sandbox_admin")
    peer = make_user("sandbox_peer")
    mod = make_user("sandbox_mod")
    promote("sandbox_admin", "admin")
    promote("sandbox_mod", "moderator")
    for headers in (peer, mod):
        assert client.post("/admin/test-mode", headers=headers).status_code == 403
        assert client.get("/admin/test-mode", headers=headers).status_code == 403
    assert client.post("/admin/test-mode").status_code == 401
    client.get("/achievements", headers=admin)
    client.get("/games/achievements", headers=admin)
    before = snapshot("sandbox_admin")
    start = client.post("/admin/test-mode", headers=admin)
    assert start.status_code == 200, start.text
    token = start.json()["token"]
    test = {**admin, "X-Roost-Test-Session": token}
    assert client.get("/admin/test-mode", headers=admin).json()["active"] is False
    assert client.get("/admin/test-mode", headers=test).json()["active"] is True
    for headers in (peer, mod):
        assert (
            client.get(
                "/games/achievements",
                headers={**headers, "X-Roost-Test-Session": token},
            ).status_code
            == 403
        )
    social = client.get("/achievements", headers=test).json()
    games = client.get("/games/achievements", headers=test).json()
    assert social["test_mode"] and all(i["unlocked"] for i in social["items"])
    assert all(not i.get("reward_pending") for i in social["items"])
    assert games["test_mode"] and all(i["unlocked"] for i in games["items"])
    assert all(
        i["owned"] for i in client.get("/games/rewards", headers=test).json()["items"]
    )
    assert all(
        i["unlocked"] for i in client.get("/rewards", headers=test).json()["items"]
    )
    assert client.get("/achievements/updates", headers=test).json()["items"] == []
    assert (
        client.put(
            "/games/rewards",
            headers=test,
            json={"slot": "effect", "code": "reward_game_try8"},
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/games/rewards",
            headers=test,
            json={"slot": "title", "code": "reward_game_snake_ten"},
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/rewards/selection",
            headers=test,
            json={"kind": "frame", "code": "beta_founder"},
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/rewards/selection",
            headers=test,
            json={"kind": "palette", "code": "palette_rose"},
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/achievements/showcase",
            headers=test,
            json={"codes": ["day_90", "game_hexa_expert"]},
        ).status_code
        == 200
    )
    assert (
        len(
            client.get("/achievements/profile/sandbox_admin", headers=test).json()[
                "items"
            ]
        )
        == 2
    )
    assert (
        client.get("/achievements/profile/sandbox_admin", headers=peer).json()["items"]
        == []
    )
    assert (
        client.get("/users/sandbox_admin", headers=test).json()["cosmetics"]["frame"]
        == "beta_founder"
    )
    assert (
        (client.get("/users/sandbox_admin", headers=peer).json()["cosmetics"] or {}).get("frame")
        != "beta_founder"
    )
    assert (
        client.get("/users/me", headers=test).json()["cosmetics"]["frame"]
        == "beta_founder"
    )
    assert (
        (client.get("/users/me", headers=admin).json()["cosmetics"] or {}).get("frame")
        != "beta_founder"
    )
    for _ in range(2):
        body = {
            "run_id": str(uuid4()),
            "game": "hexa",
            "outcome": "won",
            "moves": 10,
            "details": {"mode": "hexa_sprint"},
        }
        r = client.post("/games/results", headers=test, json=body)
        assert r.status_code == 200 and r.json()["test_mode"]
    assert (
        client.post(
            "/posts", headers=test, json={"text": "Should never publish"}
        ).status_code
        == 409
    )
    assert (
        client.put(
            "/games/visibility",
            headers=test,
            json={"audience": "global", "visible": True},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            "/settings", headers=test, json={"achievements_visibility": "everyone"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/rewards/admin/grant",
            headers=test,
            json={"username": "sandbox_peer", "code": "helper_3", "reason": "test"},
        ).status_code
        == 409
    )
    assert snapshot("sandbox_admin") == before
    assert client.delete("/admin/test-mode", headers=test).status_code == 200
    assert client.get("/games/rewards", headers=test).status_code == 403
    assert snapshot("sandbox_admin") == before
    assert (
        client.put(
            "/games/rewards",
            headers=admin,
            json={"slot": "effect", "code": "reward_game_try8"},
        ).status_code
        == 403
    )


def test_expiry_role_revocation_and_token_never_in_export(client, make_user):
    admin = make_user("sandbox_expiry")
    promote("sandbox_expiry", "admin")
    created = client.post("/admin/test-mode", headers=admin).json()
    test = {**admin, "X-Roost-Test-Session": created["token"]}
    data = client.get("/settings/export?scope=all", headers=admin).json()
    assert created["token"] not in str(data) and "token_hash" not in str(data)

    async def expire(db):
        row = await db.scalar(select(AdminTestSession))
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        await db.commit()

    db_run(expire)
    assert client.get("/achievements", headers=test).status_code == 403
    fresh = client.post("/admin/test-mode", headers=admin).json()
    test = {**admin, "X-Roost-Test-Session": fresh["token"]}
    promote("sandbox_expiry", "moderator")
    assert client.get("/games/achievements", headers=test).status_code == 403
