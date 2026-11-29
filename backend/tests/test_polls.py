from sqlalchemy import select, func
from app.db import SessionLocal
from app.models import PostPoll, PollVote
from tests.test_media import upload
from tests.helpers import PASSWORD

POLL = {"question": "Куда пойдём?", "options": ["В парк", "В кино"]}


def create(client, user, **extra):
    r = client.post("/posts", headers=user, json={"poll": POLL, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def test_poll_with_photo_text_title_and_anonymous_changes(client, make_user):
    owner = make_user("poll_author")
    voter = make_user("poll_voter")
    other = make_user("poll_other")
    photo = upload(client, owner).json()["id"]
    post = create(
        client, owner, title="Планы", text="Выберите вариант", media_ids=[photo]
    )
    assert (
        post["title"] == "Планы"
        and len(post["media"]) == 1
        and post["poll"]["total_votes"] == 0
    )
    pid = post["id"]
    url = f"/posts/{pid}/poll/vote"
    assert (
        client.put(url, headers=voter, json={"option_index": 0}).json()["my_vote"] == 0
    )
    assert (
        client.put(url, headers=voter, json={"option_index": 0}).json()["total_votes"]
        == 1
    )
    result = client.put(url, headers=voter, json={"option_index": 1}).json()
    assert [o["votes"] for o in result["options"]] == [0, 1] and result[
        "total_votes"
    ] == 1
    public = client.get(f"/posts/{pid}/poll", headers=owner).json()
    assert public["my_vote"] is None and public["can_close"]
    assert set(public) == {
        "post_id",
        "question",
        "options",
        "total_votes",
        "my_vote",
        "my_votes",
        "multiple",
        "closed",
        "can_close",
    }
    assert "poll_voter" not in str(public) and "user_id" not in str(public)
    assert client.get(f"/posts/{pid}", headers=other).json()["poll"]["my_vote"] is None
    assert client.put(url, json={"option_index": 0}).status_code == 401
    assert client.put(url, headers=voter, json={"option_index": 3}).status_code == 422
    assert (
        client.put(url, headers=voter, json={"option_index": True}).status_code == 422
    )
    assert (
        client.put(
            url, headers=voter, json={"option_index": 0, "user_id": 1}
        ).status_code
        == 422
    )
    assert client.delete(url, headers=voter).json()["total_votes"] == 0
    assert client.delete(url, headers=voter).json()["my_vote"] is None


def test_poll_only_validation_and_close(client, make_user):
    owner = make_user("poll_valid_owner")
    voter = make_user("poll_valid_voter")
    for poll in (
        {"question": "  ", "options": ["a", "b"]},
        {"question": "Q", "options": ["a"]},
        {"question": "Q", "options": [" a ", "A"]},
        {"question": "Q", "options": ["a", "  "]},
        {"question": "Q", "options": [str(i) for i in range(11)]},
    ):
        assert (
            client.post("/posts", headers=owner, json={"poll": poll}).status_code == 422
        )
    post = create(client, owner)
    assert post["text"] == "" and post["poll"]["question"] == POLL["question"]
    pid = post["id"]
    url = f"/posts/{pid}/poll"
    assert client.post(url + "/close", headers=voter).status_code == 403
    assert (
        client.put(url + "/vote", headers=voter, json={"option_index": 0}).status_code
        == 200
    )
    assert client.post(url + "/close", headers=owner).json()["closed"]
    assert client.post(url + "/close", headers=owner).json()["closed"]
    assert (
        client.put(url + "/vote", headers=voter, json={"option_index": 1}).status_code
        == 409
    )
    assert client.delete(url + "/vote", headers=voter).status_code == 409
    assert client.get(url, headers=voter).json()["total_votes"] == 1


def test_poll_visibility_and_repost_reaction_targets(client, make_user):
    owner = make_user("poll_private")
    reader = make_user("poll_reader")
    post = create(client, owner)
    pid = post["id"]
    quote = create(client, reader, repost_of_id=pid)
    assert quote["poll"] and quote["repost_of"]["poll"]
    result = client.post(f"/posts/{quote['id']}/like", headers=owner).json()
    assert result["likes_count"] == 1 and result["repost_of"]["likes_count"] == 0
    plain = client.post("/posts", headers=reader, json={"repost_of_id": pid}).json()
    assert plain["poll"] is None and plain["repost_of"]["poll"]
    client.patch("/settings", headers=owner, json={"posts_visibility": "nobody"})
    assert client.get(f"/posts/{pid}/poll", headers=reader).status_code == 404
    assert (
        client.put(
            f"/posts/{pid}/poll/vote", headers=reader, json={"option_index": 0}
        ).status_code
        == 404
    )
    hidden = client.get(f"/posts/{quote['id']}", headers=reader).json()
    assert (
        hidden["poll"] and hidden["repost_of"] is None and hidden["repost_unavailable"]
    )


def test_votes_export_and_cascade_on_user_and_post_deletion(client, make_user):
    owner = make_user("poll_export_owner")
    voter = make_user("poll_export_voter")
    post = create(client, owner)
    pid = post["id"]
    client.put(f"/posts/{pid}/poll/vote", headers=voter, json={"option_index": 1})
    full = client.get("/settings/export?scope=all", headers=voter).json()
    assert (
        full["poll_votes"][0]["post_id"] == pid
        and full["poll_votes"][0]["option_index"] == 1
    )
    assert (
        "poll_votes"
        not in client.get("/settings/export?scope=public", headers=voter).json()
    )
    pub = client.get("/settings/export?scope=public", headers=owner).json()
    assert pub["post_polls"][0]["question"] == POLL["question"]
    assert "user_id" not in str(pub["post_polls"])
    assert (
        client.post(
            "/settings/delete-account", headers=voter, json={"password": PASSWORD}
        ).status_code
        == 204
    )
    assert client.get(f"/posts/{pid}/poll", headers=owner).json()["total_votes"] == 0
    assert client.delete(f"/posts/{pid}", headers=owner).status_code == 204

    async def counts():
        async with SessionLocal() as db:
            return (
                await db.scalar(select(func.count()).select_from(PostPoll)),
                await db.scalar(select(func.count()).select_from(PollVote)),
            )

    assert client.portal.call(counts) == (0, 0)


def test_multiple_poll_counts_people_and_changes_choices(client, make_user):
    owner = make_user("multi_owner")
    a = make_user("multi_first")
    b = make_user("multi_second")
    post = create(
        client, owner, poll={**POLL, "multiple": True, "options": ["А", "Б", "В"]}
    )
    pid = post["id"]
    url = f"/posts/{pid}/poll/vote"
    assert post["poll"]["multiple"] is True
    for _ in range(2):
        r = client.put(url, headers=a, json={"option_indices": [0, 2]})
        assert r.status_code == 200, r.text
        assert r.json()["total_votes"] == 1 and r.json()["my_votes"] == [0, 2]
    assert (
        client.put(url, headers=b, json={"option_indices": [1, 2]}).json()[
            "total_votes"
        ]
        == 2
    )
    public = client.get(f"/posts/{pid}/poll", headers=owner).json()
    assert [o["votes"] for o in public["options"]] == [1, 1, 2]
    assert public["my_votes"] == []
    r = client.put(url, headers=a, json={"option_indices": [1]}).json()
    assert [o["votes"] for o in r["options"]] == [0, 2, 1] and r["total_votes"] == 2
    for indices in ([], [1, 1], [3], [True]):
        assert (
            client.put(url, headers=a, json={"option_indices": indices}).status_code
            == 422
        )
    assert (
        client.put(
            url, headers=a, json={"option_index": 0, "option_indices": [1]}
        ).status_code
        == 422
    )
    exported = client.get("/settings/export?scope=all", headers=a).json()
    assert exported["poll_choices"] == [{"post_id": pid, "option_index": 1}]
    assert client.delete(url, headers=a).json()["total_votes"] == 1
    public = client.get(f"/posts/{pid}/poll", headers=owner).json()
    assert [o["votes"] for o in public["options"]] == [0, 1, 1]
    single = create(client, owner)["id"]
    assert (
        client.put(
            f"/posts/{single}/poll/vote", headers=a, json={"option_indices": [0, 1]}
        ).status_code
        == 422
    )
    assert client.post(f"/posts/{pid}/poll/close", headers=owner).status_code == 200
    assert (
        client.put(url, headers=a, json={"option_indices": [0, 2]}).status_code == 409
    )
