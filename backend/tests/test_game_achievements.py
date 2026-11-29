from uuid import uuid4
import asyncio
from sqlalchemy import select, func
from app.db import SessionLocal
from app.models import GameAchievementGrant
from tests.helpers import PASSWORD


def submit(client, user, game="mines", details=None, run=None):
    body = dict(run_id=run or str(uuid4()), game=game, outcome="won", moves=15)
    if details is not None:
        body["details"] = details
    r = client.post("/games/results", headers=user, json=body)
    assert r.status_code == 200, r.text
    return body


def test_game_awards_separate_mixed_showcase_notifications_privacy_and_delete(
    client, make_user
):
    a = make_user("awards_player")
    b = make_user("awards_observer")
    social = client.get("/achievements", headers=a).json()
    first = client.get("/games/achievements", headers=a).json()
    assert (
        first["main_total"] == 19
        and first["secret_total"] == 19
        and first["main_earned"] == 0
    )
    run = submit(client, a)
    game = client.get("/games/achievements", headers=a).json()
    assert game["main_earned"] == 2
    assert all(i["kind"] == "game" for i in game["items"])
    assert (
        client.get("/achievements", headers=a).json()["main_earned"]
        == social["main_earned"]
    )
    assert (
        client.put(
            "/achievements/showcase",
            headers=a,
            json={"codes": ["welcome", "game_mines_first"]},
        ).status_code
        == 200
    )
    public = client.get("/achievements/profile/awards_player", headers=b).json()[
        "items"
    ]
    assert [i["kind"] for i in public] == ["activity", "game"]
    assert (
        client.put(
            "/achievements/showcase", headers=b, json={"codes": ["game_mines_first"]}
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/achievements/showcase", headers=a, json={"codes": ["game_mines_expert"]}
        ).status_code
        == 403
    )
    notices = client.get("/notifications", headers=a).json()["items"]
    game_notices = [
        n
        for n in notices
        if n.get("achievement", {}) and n["achievement"].get("kind") == "game"
    ]
    assert len(game_notices) == 2
    assert client.post("/games/results", headers=a, json=run).status_code == 200
    client.get("/games/achievements", headers=a)
    assert (
        len(
            [
                n
                for n in client.get("/notifications", headers=a).json()["items"]
                if n.get("achievement") and n["achievement"].get("kind") == "game"
            ]
        )
        == 2
    )
    assert client.get("/games/achievements", headers=b).json()["main_earned"] == 0
    assert (
        client.patch(
            "/settings", headers=a, json={"profile_visibility": "nobody"}
        ).status_code
        == 200
    )
    assert (
        client.get("/achievements/profile/awards_player", headers=b).json()["items"]
        == []
    )
    exported = client.get("/settings/export?scope=all", headers=a).json()
    assert len(exported["game_achievements"]) == 2
    assert exported["achievements"]["showcase"] == ["welcome", "game_mines_first"]
    assert (
        "game_achievements"
        not in client.get("/settings/export?scope=public", headers=a).json()
    )
    assert (
        client.post(
            "/settings/delete-account", headers=a, json={"password": PASSWORD}
        ).status_code
        == 204
    )

    async def count():
        async with SessionLocal() as db:
            return await db.scalar(
                select(func.count()).select_from(GameAchievementGrant)
            )

    assert asyncio.run(count()) == 0


def test_variant_awards_require_metadata_and_cannot_upgrade_replayed_round(
    client, make_user
):
    user = make_user("awards_variant")
    old = submit(client, user, "sudoku")
    for _ in range(4):
        submit(client, user, "sudoku")
    assert all(
        i["code"] != "game_sudoku_expert"
        for i in client.get("/games/achievements", headers=user).json()["items"]
    )
    assert (
        client.post(
            "/games/results",
            headers=user,
            json={**old, "details": {"level": "hard", "hints": 0}},
        ).status_code
        == 200
    )
    for _ in range(5):
        submit(client, user, "sudoku", {"level": "hard", "hints": 2})
    assert all(
        i["code"] != "game_sudoku_expert"
        for i in client.get("/games/achievements", headers=user).json()["items"]
    )
    for _ in range(5):
        submit(client, user, "sudoku", {"level": "hard", "hints": 0})
    item = next(
        i
        for i in client.get("/games/achievements", headers=user).json()["items"]
        if i["code"] == "game_sudoku_expert"
    )
    assert item["unlocked"] and item["current"] == 5
    for game in ("mines", "solitaire", "snake", "2048", "water", "mahjong", "hexa"):
        submit(client, user, game)
    assert next(
        i
        for i in client.get("/games/achievements", headers=user).json()["items"]
        if i["code"] == "game_try8"
    )["unlocked"]
    assert client.get("/games/achievements").status_code == 401
