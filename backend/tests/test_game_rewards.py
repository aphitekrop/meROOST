import asyncio
from uuid import uuid4
from sqlalchemy import select
from app.db import SessionLocal
from app.models import User, GameAchievementGrant
from app.services.game_achievements import CATALOG
from tests.test_game_achievements import submit


def edit_user(username, **values):
    async def run():
        async with SessionLocal() as db:
            user = await db.scalar(select(User).where(User.username == username))
            for key, value in values.items():
                setattr(user, key, value)
            await db.commit()

    asyncio.run(run())


def grant(username, code):
    async def run():
        async with SessionLocal() as db:
            user = await db.scalar(select(User).where(User.username == username))
            db.add(GameAchievementGrant(user_id=user.id, code=code))
            await db.commit()

    asyncio.run(run())


def test_half_secret_per_game_and_admin_only_unearned_visibility(client, make_user):
    user = make_user("secret_game_user")
    admin = make_user("secret_game_admin")
    mod = make_user("secret_game_mod")
    edit_user("secret_game_admin", role="admin")
    edit_user("secret_game_mod", role="moderator")
    assert len(CATALOG) == 42 and sum(i["secret"] for i in CATALOG) == 21
    for game in (
        "mines",
        "sudoku",
        "solitaire",
        "snake",
        "2048",
        "water",
        "mahjong",
        "hexa",
    ):
        items = [i for i in CATALOG if i["category"] == game]
        assert len(items) == 4 and sum(i["secret"] for i in items) == 2
    for headers in (user, mod):
        data = client.get("/games/achievements", headers=headers).json()
        hidden = [i for i in data["items"] if i["name"] == "???"]
        assert len(hidden) == 21
        for item in hidden:
            assert (
                item["current"] is None
                and item["target"] is None
                and item["rarity"] is None
                and item["rewards"] == []
            )
            assert (
                "reward" not in item
                and "reward_text" not in item
                and not item.get("admin_visible")
            )
        assert client.get("/games/rewards", headers=headers).json()["items"] == []
    visible = client.get("/games/achievements", headers=admin).json()
    assert (
        len(visible["items"]) == 42
        and sum(i.get("admin_visible", False) for i in visible["items"]) == 21
    )
    assert all(i["name"] != "???" and i.get("reward") for i in visible["items"])
    assert all(
        not i["owned"]
        for i in client.get("/games/rewards", headers=admin).json()["items"]
    )
    grant("secret_game_user", "game_snake_expert")
    item = next(
        i
        for i in client.get("/games/achievements", headers=user).json()["items"]
        if i["code"] == "game_snake_expert"
    )
    assert item["unlocked"] and item["reward"]["value"] == "snake_wrap"


def test_earned_rewards_only_equip_modes_title_and_export(client, make_user):
    user = make_user("reward_game_player")
    other = make_user("reward_game_other")
    assert (
        client.put(
            "/games/rewards",
            headers=user,
            json={"slot": "title", "code": "reward_game_first"},
        ).status_code
        == 403
    )
    submit(client, user)
    owned = client.get("/games/rewards", headers=user).json()
    assert {r["code"] for r in owned["items"]} == {
        "reward_game_first",
        "reward_game_mines_first",
    }
    assert (
        client.put(
            "/games/rewards",
            headers=user,
            json={"slot": "title", "code": "reward_game_mines_first"},
        ).status_code
        == 403
    )
    r = client.put(
        "/games/rewards",
        headers=user,
        json={"slot": "title", "code": "reward_game_first"},
    )
    assert r.status_code == 200 and r.json()["equipped"]["title"] == "reward_game_first"
    assert (
        client.put(
            "/games/rewards",
            headers=user,
            json={"slot": "mines_skin", "code": "reward_game_mines_first"},
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/games/rewards",
            headers=other,
            json={"slot": "mines_skin", "code": "reward_game_mines_first"},
        ).status_code
        == 403
    )
    client.put(
        "/games/visibility", headers=user, json={"audience": "global", "visible": True}
    )
    row = client.get("/games/leaderboard", headers=other).json()["items"][0]
    assert row["user"]["game_title"] == "Новичок аркады"
    body = dict(
        run_id=str(uuid4()),
        game="snake",
        outcome="won",
        moves=10,
        details={"mode": "snake_wrap"},
    )
    assert client.post("/games/results", headers=user, json=body).status_code == 403
    grant("reward_game_player", "game_snake_expert")
    assert client.post("/games/results", headers=user, json=body).status_code == 200
    assert (
        client.post(
            "/games/results",
            headers=user,
            json={**body, "run_id": str(uuid4()), "game": "hexa"},
        ).status_code
        == 403
    )
    data = client.get("/settings/export?scope=all", headers=user).json()
    assert data["game_loadout"]["title"] == "reward_game_first"
    assert (
        client.put("/games/rewards", headers=user, json={"slot": "title", "code": None})
        .json()["equipped"]
        .get("title")
        is None
    )


def test_achievement_audience_is_independent_of_wall_and_includes_both_categories(
    client, make_user
):
    owner = make_user("audience_owner")
    friend = make_user("audience_friend")
    stranger = make_user("audience_stranger")
    submit(client, owner)
    client.get("/achievements", headers=owner)
    assert (
        client.put(
            "/achievements/showcase",
            headers=owner,
            json={"codes": ["welcome", "game_first"]},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            "/settings",
            headers=owner,
            json={
                "profile_visibility": "everyone",
                "posts_visibility": "everyone",
                "achievements_visibility": "nobody",
            },
        ).status_code
        == 200
    )
    hidden = client.get("/achievements/profile/audience_owner", headers=stranger).json()
    assert hidden["items"] == [] and hidden["hidden"]
    assert (
        len(
            client.get("/achievements/profile/audience_owner", headers=owner).json()[
                "items"
            ]
        )
        == 2
    )
    assert (
        client.get("/settings", headers=owner).json()["posts_visibility"] == "everyone"
    )
    client.post("/users/audience_owner/follow", headers=friend)
    client.post("/users/audience_friend/follow", headers=owner)
    client.patch(
        "/settings", headers=owner, json={"achievements_visibility": "friends"}
    )
    assert (
        len(
            client.get("/achievements/profile/audience_owner", headers=friend).json()[
                "items"
            ]
        )
        == 2
    )
    assert (
        client.get("/achievements/profile/audience_owner", headers=stranger).json()[
            "items"
        ]
        == []
    )
    assert client.get("/achievements/profile/audience_owner").json()["items"] == []
    client.patch(
        "/settings", headers=owner, json={"achievements_visibility": "everyone"}
    )
    assert len(client.get("/achievements/profile/audience_owner").json()["items"]) == 2
    client.post("/users/audience_friend/block", headers=owner)
    assert (
        client.get("/achievements/profile/audience_owner", headers=friend).json()[
            "items"
        ]
        == []
    )
    assert (
        client.patch(
            "/settings", headers=owner, json={"achievements_visibility": "invalid"}
        ).status_code
        == 422
    )
