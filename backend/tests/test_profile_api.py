import pytest

AVATAR = "/api/v1/auth/me/avatar"
JPEG = b"\xff\xd8\xff\xe0" + b"foto" * 50
PNG = b"\x89PNG\r\n\x1a\n" + b"foto" * 50
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"foto" * 50


@pytest.mark.parametrize("data, content_type", [(JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp")])
@pytest.mark.parametrize("email", ["admin@example.com", "ana@example.com"])
def test_admin_and_customer_can_upload_a_photo(api, email, data, content_type):
    headers = api.headers(email)
    assert api.client.get("/api/v1/auth/me", headers=headers).json()["avatar_id"] is None
    # O tipo servido vem do conteúdo, não do que o cliente declarou.
    saved = api.client.put(AVATAR, content=data, headers={**headers, "Content-Type": "text/html"})
    assert saved.status_code == 200, saved.text
    photo = api.client.get(f"/api/v1/avatars/{saved.json()['avatar_id']}")
    assert (photo.status_code, photo.content, photo.headers["content-type"]) == (200, data, content_type)
    assert photo.headers["x-content-type-options"] == "nosniff"
    assert "max-age" in photo.headers["cache-control"]


def test_new_photo_replaces_the_old_and_can_be_removed(api):
    headers = api.headers("ana@example.com")
    first = api.client.put(AVATAR, content=JPEG, headers=headers).json()["avatar_id"]
    second = api.client.put(AVATAR, content=PNG, headers=headers).json()["avatar_id"]
    assert first != second
    assert api.client.get(f"/api/v1/avatars/{first}").status_code == 404
    assert api.client.delete(AVATAR, headers=headers).json()["avatar_id"] is None
    assert api.client.get(f"/api/v1/avatars/{second}").status_code == 404
    assert api.sql("SELECT count(*) FROM avatars")[0][0] == 0
    assert api.client.delete(AVATAR, headers=headers).status_code == 200


@pytest.mark.parametrize(
    "data, status",
    [(b"", 422), (b"<svg onload=alert(1)>", 422), (b"GIF89a", 422), (JPEG + b"0" * 512 * 1024, 413)],
    ids=["vazia", "svg", "gif", "grande"],
)
def test_invalid_photo_is_rejected_and_keeps_the_current_one(api, data, status):
    headers = api.headers("ana@example.com")
    current = api.client.put(AVATAR, content=JPEG, headers=headers).json()["avatar_id"]
    assert api.client.put(AVATAR, content=data, headers=headers).status_code == status
    assert api.client.get("/api/v1/auth/me", headers=headers).json()["avatar_id"] == current


def test_photo_requires_login_and_only_changes_the_owner(api):
    assert api.client.put(AVATAR, content=JPEG).status_code == 401
    assert api.client.delete(AVATAR).status_code == 401
    avatar_id = api.client.put(AVATAR, content=JPEG, headers=api.headers("ana@example.com")).json()["avatar_id"]
    customers = api.client.get("/api/v1/admin/customers", headers=api.headers("admin@example.com")).json()
    assert {item["full_name"]: item["avatar_id"] for item in customers} == {
        "Ana": avatar_id,
        "Bruno": None,
        "Carla": None,
    }


def test_admin_appointments_include_the_customer_photo(api, tomorrow):
    ana = api.headers("ana@example.com")
    avatar_id = api.client.put(AVATAR, content=JPEG, headers=ana).json()["avatar_id"]
    created = api.client.post(
        "/api/v1/appointments",
        json={"date": str(tomorrow), "start_time": "09:00", "service_ids": [api.service("Corte")]},
        headers={**ana, "Idempotency-Key": "foto-na-agenda"},
    )
    assert created.status_code == 201, created.text
    listed = api.client.get("/api/v1/admin/appointments", headers=api.headers("admin@example.com")).json()
    assert [item["customer_avatar_id"] for item in listed] == [avatar_id]


def test_shop_name_is_public_and_changes_for_everyone(api):
    assert api.client.get("/api/v1/shop").json() == {"slug": "barbearia", "name": "Barbearia", "suspended": False, "avatar_id": None, "password_reset_by_email": False}
    change = {"name": "  Navalha   & Cia "}
    denied = api.client.patch("/api/v1/admin/settings", json=change, headers=api.headers("ana@example.com"))
    assert denied.status_code == 403
    admin = api.headers("admin@example.com")
    assert api.client.patch("/api/v1/admin/settings", json=change, headers=admin).status_code == 200
    assert api.client.get("/api/v1/shop").json() == {"slug": "barbearia", "name": "Navalha & Cia", "suspended": False, "avatar_id": None, "password_reset_by_email": False}
    assert api.client.patch("/api/v1/admin/settings", json={"name": "    "}, headers=admin).status_code == 422
    # Também nos e-mails, com o nome escapado.
    api.client.post(
        "/api/v1/auth/register", json={"full_name": "Davi", "phone": "85988887777", "email": "davi@example.com", "password": "Senha-1234"}
    )
    assert "Navalha &amp; Cia" in api.email_html[-1]


def test_shop_name_has_a_default_before_configuration(api):
    api.sql("DELETE FROM barbershop_settings")
    assert api.client.get("/api/v1/shop").json() == {"slug": "barbearia", "name": "Barbearia", "suspended": False, "avatar_id": None, "password_reset_by_email": False}
