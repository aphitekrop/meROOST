from uuid import uuid4


def test_personal_rating_is_idempotent_and_private(client, make_user):
    user = make_user("player_one")
    peer = make_user("player_two")
    body = dict(
        run_id=str(uuid4()), game="mines", outcome="won", moves=12, points=999999
    )
    r = client.post("/games/results", headers=user, json=body)
    assert r.status_code == 200, r.text
    assert r.json() == dict(score=100, played=1, wins=1, points_per_win=100)
    assert client.post("/games/results", headers=user, json=body).json()["score"] == 100
    assert (
        client.post(
            "/games/results", headers=user, json={**body, "outcome": "lost"}
        ).status_code
        == 409
    )
    assert client.get("/games/rating", headers=peer).json()["score"] == 0
    assert client.get("/games/rating").status_code == 401
    for game in ("sudoku", "solitaire", "snake", "2048", "water"):
        assert (
            client.post(
                "/games/results",
                headers=user,
                json={**body, "run_id": str(uuid4()), "game": game},
            ).status_code
            == 200
        )
    client.post(
        "/games/results",
        headers=user,
        json={**body, "run_id": str(uuid4()), "outcome": "lost"},
    )
    assert client.get("/games/rating", headers=user).json() == dict(
        score=600, played=7, wins=6, points_per_win=100
    )
    assert (
        client.post(
            "/games/results", headers=user, json={**body, "game": "unknown"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/games/results", headers=user, json={**body, "run_id": "invalid"}
        ).status_code
        == 422
    )
    exported = client.get("/settings/export?scope=all", headers=user).json()
    assert len(exported["game_results"]) == 7
    assert (
        "game_results"
        not in client.get("/settings/export?scope=public", headers=user).json()
    )


def test_opt_in_rankings_are_independent_paginated_and_block_safe(client, make_user):
    a = make_user("rank_alpha")
    b = make_user("rank_beta")
    c = make_user("rank_gamma")
    assert client.get("/games/visibility", headers=a).json() == {
        "global_visible": None,
        "friends_visible": None,
    }
    assert client.get("/games/leaderboard", headers=a).json()["total"] == 0

    def opt(user, audience, visible=True):
        r = client.put(
            "/games/visibility",
            headers=user,
            json={"audience": audience, "visible": visible},
        )
        assert r.status_code == 200, r.text

    for user in (a, b, c):
        opt(user, "global")

    def win(user, game):
        return client.post(
            "/games/results",
            headers=user,
            json={"run_id": str(uuid4()), "game": game, "outcome": "won", "moves": 10},
        )

    assert win(b, "mahjong").status_code == 200
    assert win(c, "hexa").status_code == 200
    win(c, "hexa")
    board = client.get("/games/leaderboard?limit=1", headers=a).json()
    assert (
        board["total"] == 3
        and board["next_offset"] == 1
        and board["items"][0]["user"]["username"] == "rank_gamma"
    )
    assert board["me"]["place"] == 3
    next_page = client.get("/games/leaderboard?limit=1&offset=1", headers=a).json()
    assert next_page["items"][0]["user"]["username"] == "rank_beta"
    opt(a, "global", False)
    board = client.get("/games/leaderboard", headers=a).json()
    assert board["total"] == 2 and board["me"] is None
    assert client.get("/games/visibility", headers=a).json()["friends_visible"] is None
    opt(a, "friends")
    opt(b, "friends")
    assert (
        client.get("/games/leaderboard?audience=friends", headers=a).json()[
            "other_count"
        ]
        == 0
    )
    assert client.post("/users/rank_beta/follow", headers=a).status_code == 204
    assert client.post("/users/rank_alpha/follow", headers=b).status_code == 204
    board = client.get("/games/leaderboard?audience=friends", headers=a).json()
    assert board["total"] == 2 and board["other_count"] == 1
    opt(b, "friends", False)
    assert (
        client.get("/games/leaderboard?audience=friends", headers=a).json()[
            "other_count"
        ]
        == 0
    )
    assert client.get("/games/leaderboard", headers=a).json()["total"] == 2
    # A one-way follow is not a friend, and blocked users disappear both ways.
    client.post("/users/rank_gamma/follow", headers=a)
    assert (
        client.get("/games/leaderboard?audience=friends", headers=a).json()["total"]
        == 1
    )
    blocked = client.post("/users/rank_gamma/block", headers=a)
    assert blocked.status_code == 204, blocked.text
    assert [
        r["user"]["username"]
        for r in client.get("/games/leaderboard", headers=a).json()["items"]
    ] == ["rank_beta"]
    export = client.get("/settings/export?scope=all", headers=a).json()
    assert export["game_visibility"] == {
        "global_visible": False,
        "friends_visible": True,
    }
    assert client.get("/games/leaderboard").status_code == 401
    assert (
        client.put(
            "/games/visibility", headers=a, json={"audience": "bad", "visible": True}
        ).status_code
        == 422
    )
