"""Загрузка фото через API: посты с фото и аватар."""
import io

from PIL import Image


def png_bytes(size=(800, 600)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (90, 150, 210)).save(out, "PNG")
    return out.getvalue()


def upload(client, headers, data=None, name="photo.png", ctype="image/png"):
    return client.post(
        "/media", files={"file": (name, data or png_bytes(), ctype)}, headers=headers
    )


def test_post_with_photos(client, make_user):
    erin = make_user("erin")

    r = upload(client, erin)
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["url"].startswith("/files/") and first["width"] == 800

    # Файл действительно отдаётся сервером
    assert client.get(first["url"]).status_code == 200

    second = upload(client, erin, png_bytes((300, 900))).json()

    # Пост только из фото (без текста) — можно. Порядок фото сохраняется.
    r = client.post("/posts", json={"media_ids": [second["id"], first["id"]]}, headers=erin)
    assert r.status_code == 201, r.text
    post = r.json()
    assert [m["id"] for m in post["media"]] == [second["id"], first["id"]]

    # Повторно прикрепить то же фото нельзя
    r = client.post("/posts", json={"text": "ещё раз", "media_ids": [first["id"]]}, headers=erin)
    assert r.status_code == 400

    # Чужое фото прикрепить нельзя
    frank = make_user("frank")
    foreign = upload(client, erin).json()
    r = client.post("/posts", json={"media_ids": [foreign["id"]]}, headers=frank)
    assert r.status_code == 400

    # В ленте и в репосте фото видны
    r = client.post("/posts", json={"repost_of_id": post["id"]}, headers=frank)
    assert len(r.json()["repost_of"]["media"]) == 2


def test_upload_validation(client, make_user):
    gina = make_user("gina")
    assert upload(client, gina, b"not an image at all").status_code == 400
    assert upload(client, gina, b"text", name="a.txt", ctype="text/plain").status_code == 415
    assert client.post("/media", files={"file": ("a.png", png_bytes(), "image/png")}).status_code == 401


def test_avatar(client, make_user):
    hank = make_user("hank")
    r = client.post(
        "/users/me/avatar",
        files={"file": ("me.png", png_bytes((1000, 400)), "image/png")},
        headers=hank,
    )
    assert r.status_code == 200, r.text
    url = r.json()["avatar_url"]
    assert url.startswith("/files/")
    assert client.get(url).status_code == 200

    # Новый аватар заменяет старый, старый файл удаляется
    r = client.post(
        "/users/me/avatar", files={"file": ("me2.png", png_bytes(), "image/png")}, headers=hank
    )
    assert client.get(url).status_code == 404
    assert client.delete("/users/me/avatar", headers=hank).json()["avatar_url"] is None
