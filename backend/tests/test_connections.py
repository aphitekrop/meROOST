"""Друзья, подписчики и подписки — свои списки."""


def test_connections(client, make_user):
    me = make_user("cn_me")
    fr = make_user("cn_friend")
    fan = make_user("cn_fan")
    make_user("cn_star")
    for who, target in ((me, "cn_friend"), (fr, "cn_me"), (fan, "cn_me"), (me, "cn_star")):
        assert client.post(f"/users/{target}/follow", headers=who).status_code == 204

    counts = client.get("/users/me/connections/counts", headers=me).json()
    assert counts == {"friends": 1, "followers": 2, "following": 2}

    def names(tab, **params):
        r = client.get("/users/me/connections", params={"tab": tab, **params}, headers=me)
        assert r.status_code == 200, r.text
        return {i["user"]["username"]: i for i in r.json()["items"]}

    assert set(names("friends")) == {"cn_friend"}
    followers = names("followers")
    assert set(followers) == {"cn_friend", "cn_fan"}
    assert followers["cn_fan"]["i_follow"] is False and followers["cn_fan"]["follows_me"] is True
    assert followers["cn_friend"]["i_follow"] is True
    assert set(names("following")) == {"cn_friend", "cn_star"}
    assert set(names("followers", q="FAN")) == {"cn_fan"}
    assert client.get("/users/me/connections", params={"tab": "x"}, headers=me).status_code == 400

    # Убрать из подписчиков
    assert client.delete("/users/me/followers/cn_fan", headers=me).status_code == 204
    assert set(names("followers")) == {"cn_friend"}
    assert client.get("/users/me/connections").status_code == 401
