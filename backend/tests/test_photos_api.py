"""Foto da barbearia, posta pelo barbeiro ou pelo dono do sistema, e a do cliente posta pelo barbeiro."""

import pytest

from .conftest import PASSWORD, PASSWORD_HASH, create_shop

JPEG = b"\xff\xd8\xff\xe0" + b"foto" * 50
PNG = b"\x89PNG\r\n\x1a\n" + b"foto" * 50
SHOP_PHOTO = "/api/v1/admin/shop/avatar"


@pytest.fixture
def other(api) -> str:
    with api.engine.begin() as connection:
        people = (("Rita", "ADMIN"), ("Olga", "CUSTOMER"))
        return create_shop(connection, "navalha", "Navalha", people=people, services=())


def public_photo(api, slug: str):
    return api.client.get("/api/v1/shop", headers={"X-Shop": slug}).json()["avatar_id"]


def count(api) -> int:
    return api.sql("SELECT count(*) FROM avatars")[0][0]


def test_barber_changes_only_the_own_shop_photo(api, other):
    admin = api.headers("admin@example.com", "barbearia")
    first = api.client.put(SHOP_PHOTO, content=JPEG, headers=admin).json()["avatar_id"]
    second = api.client.put(SHOP_PHOTO, content=PNG, headers=admin).json()["avatar_id"]
    # Público: aparece para o cliente antes do login. A foto anterior é apagada.
    assert public_photo(api, "barbearia") == second != first
    assert public_photo(api, "navalha") is None
    assert api.client.get(f"/api/v1/avatars/{second}").content == PNG
    assert api.client.get(f"/api/v1/avatars/{first}").status_code == 404
    assert api.client.delete(SHOP_PHOTO, headers=admin).json() == {"avatar_id": None}
    assert public_photo(api, "barbearia") is None and count(api) == 0


def test_shop_and_barber_photos_are_independent(api):
    admin = api.headers("admin@example.com")
    shop = api.client.put(SHOP_PHOTO, content=JPEG, headers=admin).json()["avatar_id"]
    mine = api.client.put("/api/v1/auth/me/avatar", content=PNG, headers=admin).json()["avatar_id"]
    assert api.client.delete("/api/v1/auth/me/avatar", headers=admin).status_code == 200
    assert api.client.get(f"/api/v1/avatars/{mine}").status_code == 404
    assert public_photo(api, "barbearia") == shop


def test_customer_cannot_change_shop_or_other_people(api):
    ana = api.headers("ana@example.com")
    for headers, code in ((ana, 403), ({}, 401)):
        for path in (SHOP_PHOTO, f"/api/v1/admin/customers/{api.customer('Bruno')}/avatar"):
            assert api.client.put(path, content=JPEG, headers=headers).status_code == code
            assert api.client.delete(path, headers=headers).status_code == code
    assert count(api) == 0


def test_barber_sets_the_photo_of_own_customers(api, other):
    admin = api.headers("admin@example.com", "barbearia")
    path = f"/api/v1/admin/customers/{api.customer('Ana')}/avatar"
    saved = api.client.put(path, content=JPEG, headers=admin)
    assert saved.status_code == 200, saved.text
    ana = api.client.get("/api/v1/auth/me", headers=api.headers("ana@example.com", "barbearia")).json()
    assert ana["avatar_id"] == saved.json()["avatar_id"]
    assert api.client.delete(path, headers=admin).json()["avatar_id"] is None
    # Nem cliente de outra barbearia nem o próprio administrador por este caminho.
    for name in ("Olga", "Rita", "Admin"):
        url = f"/api/v1/admin/customers/{api.customer(name)}/avatar"
        assert api.client.put(url, content=JPEG, headers=admin).status_code == 404, name
    assert count(api) == 0


def test_owner_sets_the_shop_photo(api, other):
    api.sql(
        "INSERT INTO owners (id, name, email, password_hash) VALUES (gen_random_uuid(), 'Dono', 'dono@example.com', :h)",
        h=PASSWORD_HASH,
    )
    login = {"email": "dono@example.com", "password": PASSWORD}
    token = api.client.post("/api/v1/owner/login", json=login).json()["access_token"]
    owner = {"Authorization": f"Bearer {token}"}
    path = f"/api/v1/owner/shops/{other}/avatar"
    saved = api.client.put(path, content=JPEG, headers=owner)
    assert saved.status_code == 200, saved.text
    assert public_photo(api, "navalha") == saved.json()["avatar_id"] is not None
    assert public_photo(api, "barbearia") is None
    listed = {s["slug"]: s["avatar_id"] for s in api.client.get("/api/v1/owner/shops", headers=owner).json()}
    assert listed == {"navalha": saved.json()["avatar_id"], "barbearia": None}
    # Arquivo recusado mantém a atual.
    assert api.client.put(path, content=b"<svg>", headers=owner).status_code == 422
    assert public_photo(api, "navalha") == saved.json()["avatar_id"]
    assert api.client.delete(path, headers=owner).json()["avatar_id"] is None
    assert count(api) == 0
