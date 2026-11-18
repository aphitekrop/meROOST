"""Community management must keep one owner and respect membership permissions."""


def test_ownership_transfer_and_member_counts(client, make_user):
    owner = make_user("roost_owner")
    admin = make_user("roost_admin")
    member = make_user("roost_member")
    client.post("/communities", headers=owner, json={"slug": "roost_group", "name": "Группа"})
    base = "/communities/roost_group"
    for headers in (admin, member):
        assert client.post(base + "/join", headers=headers).status_code == 200
        assert client.post(base + "/join", headers=headers).status_code == 200
    assert client.get(base).json()["members_count"] == 3
    assert client.post(base + "/owner", headers=member, json={"username": "roost_admin"}).status_code == 403
    assert client.post(base + "/owner", headers=owner, json={"username": "roost_member"}).status_code == 400
    assert client.put(base + "/members/roost_admin/role", headers=owner, json={"role": "admin"}).status_code == 204
    assert client.post(base + "/owner", headers=admin, json={"username": "roost_owner"}).status_code == 403
    result = client.post(base + "/owner", headers=owner, json={"username": "roost_admin"})
    assert result.status_code == 200, result.text
    assert result.json()["my_role"] == "admin"
    assert result.json()["members_count"] == 3
    members = client.get(base + "/members", params={"count": 1}).json()
    assert [(m["user"]["username"], m["role"]) for m in members] == [("roost_admin", "owner")]
    assert client.get(base + "/members", params={"offset": 1, "count": 1}).json()[0]["role"] == "admin"
    assert client.delete(base, headers=owner).status_code == 403
    assert client.delete(base + "/join", headers=admin).status_code == 400
    assert client.delete(base + "/members/roost_admin", headers=owner).status_code == 403
    assert client.delete(base + "/join", headers=owner).json()["members_count"] == 2
    assert client.delete(base + "/join", headers=owner).json()["members_count"] == 2
    assert client.delete(base, headers=admin).status_code == 204


def test_russian_search_literal_wildcards_and_pages(client, make_user):
    owner = make_user("roost_search")
    for slug, name, kind in [("cats_one", "КОТЫ", "group"), ("cats_two", "Коты_100%", "channel")]:
        assert client.post("/communities", headers=owner, json={"slug": slug, "name": name, "kind": kind}).status_code == 201
    assert len(client.get("/communities", params={"q": "кОтЫ"}).json()) == 2
    assert [c["slug"] for c in client.get("/communities", params={"q": "%"}).json()] == ["cats_two"]
    assert [c["slug"] for c in client.get("/communities", params={"q": "_100"}).json()] == ["cats_two"]
    assert [c["slug"] for c in client.get("/communities", params={"q": "коты", "kind": "channel"}).json()] == ["cats_two"]
    first = client.get("/communities", params={"count": 1}).json()
    second = client.get("/communities", params={"count": 1, "offset": 1}).json()
    assert len(first) == len(second) == 1 and first[0]["id"] != second[0]["id"]
    assert client.get("/communities", params={"offset": -1}).status_code == 422
    assert client.get("/communities/cats_one/members", params={"count": 501}).status_code == 422


def test_transferred_ownership_respects_creation_limit(client, make_user):
    owner = make_user("limit_owner")
    recipient = make_user("limit_recipient")
    for i in range(10):
        assert client.post("/communities", headers=recipient, json={"slug": f"limit_{i}", "name": "Группа"}).status_code == 201
    client.post("/communities", headers=owner, json={"slug": "limit_transfer", "name": "Передача"})
    base = "/communities/limit_transfer"
    client.post(base + "/join", headers=recipient)
    client.put(base + "/members/limit_recipient/role", headers=owner, json={"role": "admin"})
    assert client.post(base + "/owner", headers=owner, json={"username": "limit_recipient"}).status_code == 409
    assert client.get(base, headers=owner).json()["my_role"] == "owner"


def test_parallel_membership_changes_are_idempotent(client, make_user):
    from concurrent.futures import ThreadPoolExecutor

    owner = make_user("parallel_owner")
    member = make_user("parallel_member")
    client.post("/communities", headers=owner, json={"slug": "parallel_group", "name": "Группа"})
    base = "/communities/parallel_group"
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: client.post(base + "/join", headers=member), range(4)))
    assert all(r.status_code == 200 for r in responses)
    assert client.get(base).json()["members_count"] == 2
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: client.delete(base + "/join", headers=member), range(4)))
    assert all(r.status_code == 200 for r in responses)
    assert client.get(base).json()["members_count"] == 1


def test_community_names_cannot_be_blank(client, make_user):
    owner = make_user("blank_owner")
    assert client.post("/communities", headers=owner, json={"slug": "blank_group", "name": "   "}).status_code == 422
    result = client.post("/communities", headers=owner, json={"slug": "blank_group", "name": "  Группа  "})
    assert result.status_code == 201 and result.json()["name"] == "Группа"
    assert client.patch("/communities/blank_group", headers=owner, json={"name": "\n\t"}).status_code == 422
    assert client.get("/communities/blank_group").json()["name"] == "Группа"
