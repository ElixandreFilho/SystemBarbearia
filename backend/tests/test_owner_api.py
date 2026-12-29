"""Área do dono do sistema: administra as barbearias sem enxergar os dados delas."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from .conftest import PASSWORD, PASSWORD_HASH

AUTH = "/api/v1/auth"
OWNER = "/api/v1/owner"
EMAIL = "dono@example.com"
NEW_SHOP = {"name": "Navalha de Ouro", "barber_name": "João Silva", "barber_phone": "(85) 98888-7777"}


@pytest.fixture
def owner(api) -> dict[str, str]:
    api.sql(
        "INSERT INTO owners (id, name, email, password_hash) VALUES (gen_random_uuid(), 'Dono', :email, :hash)",
        email=EMAIL,
        hash=PASSWORD_HASH,
    )
    response = owner_login(api)
    assert response.status_code == 200, response.text
    assert response.json()["owner"] == {"name": "Dono", "email": EMAIL}
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def owner_login(api, password: str = PASSWORD, email: str = EMAIL):
    return api.client.post(f"{OWNER}/login", json={"email": email, "password": password})


def create(api, owner, **changes):
    return api.client.post(f"{OWNER}/shops", json={**NEW_SHOP, **changes}, headers=owner)


def shop_id(api, slug: str = "barbearia") -> str:
    return str(api.sql("SELECT id FROM shops WHERE slug = :slug", slug=slug)[0][0])


def act(api, owner, action: str, shop: str):
    return api.client.post(f"{OWNER}/shops/{shop}/{action}", headers=owner)


def test_only_the_owner_enters(api, owner):
    target = shop_id(api)
    routes = [
        ("GET", "/shops"),
        ("POST", "/shops"),
        ("PATCH", f"/shops/{target}"),
        ("PUT", f"/shops/{target}/avatar"),
        ("DELETE", f"/shops/{target}/avatar"),
        ("POST", f"/shops/{target}/suspend"),
        ("POST", f"/shops/{target}/reactivate"),
        ("POST", f"/shops/{target}/temporary-password"),
    ]
    for headers in ({}, api.headers("admin@example.com"), api.headers("ana@example.com")):
        for method, path in routes:
            assert api.client.request(method, OWNER + path, json={}, headers=headers).status_code == 401, path
    assert owner_login(api, email="admin@example.com").status_code == 401


def test_owner_token_opens_nothing_in_a_shop(api, owner):
    headers = {**owner, "X-Shop": "barbearia"}
    for path in ("/auth/me", "/admin/customers", "/admin/appointments", "/admin/settings", "/services"):
        assert api.client.get(f"/api/v1{path}", headers=headers).status_code == 401, path
    assert api.login(EMAIL).status_code == 401


def test_owner_session_and_logout(api, owner):
    renewed = api.client.post(f"{OWNER}/refresh")
    assert renewed.status_code == 200
    (cookie,) = [item for item in api.client.cookies.jar if item.name == "owner_session"]
    assert cookie.path == OWNER and cookie.has_nonstandard_attr("HttpOnly")
    stored = api.sql("SELECT token_hash FROM owner_sessions")
    assert len(stored) == 1 and stored[0][0] != cookie.value
    assert api.client.post(f"{OWNER}/logout").status_code == 204
    api.client.cookies.clear()
    api.client.cookies.set("owner_session", cookie.value, path=OWNER)
    assert api.client.post(f"{OWNER}/refresh").status_code == 401
    # Vencida também não serve.
    owner_login(api)
    api.sql("UPDATE owner_sessions SET expires_at = now() - interval '1 minute'")
    assert api.client.post(f"{OWNER}/refresh").status_code == 401


def test_owner_login_limits_attempts(api, owner):
    codes = [owner_login(api, "errada").status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_new_shop_is_ready_for_the_barber(api, owner, today):
    response = create(api, owner, monthly_price_cents=4990)
    assert response.status_code == 201, response.text
    shop, password = response.json()["shop"], response.json()["temporary_password"]
    assert shop["slug"] == "navalha-de-ouro" and shop["status"] == "TRIAL"
    assert shop["due_on"] == (today + timedelta(days=14)).isoformat()
    assert shop["monthly_price_cents"] == 4990
    assert shop["barber"] == {"full_name": "João Silva", "phone": "85988887777", "email": None}

    # A senha provisória só leva à criação da definitiva.
    first = api.login("85988887777", password, shop="navalha-de-ouro")
    token = first.json()["password_change_token"]
    confirm = {"token": token, "password": "Senha-nova-1"}
    assert (
        api.client.post(
            f"{AUTH}/password-reset/confirm", json=confirm, headers={"X-Shop": "navalha-de-ouro"}
        ).status_code
        == 200
    )
    entered = api.login("85988887777", "Senha-nova-1", shop="navalha-de-ouro")
    assert entered.json()["user"]["role"] == "ADMIN"
    barber = {"Authorization": f"Bearer {entered.json()['access_token']}"}
    assert api.client.get("/api/v1/admin/customers", headers=barber).json() == []
    assert api.client.get("/api/v1/admin/settings", headers=barber).json()["name"] == "Navalha de Ouro"
    assert password not in str(api.sql("SELECT metadata_json FROM audit_logs"))


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"slug": "barbearia"}, 409),
        ({"slug": "sistema"}, 422),
        ({"slug": "Com Espaço"}, 422),
        ({"slug": "ab"}, 422),
        ({"name": " "}, 422),
        ({"barber_phone": "123"}, 422),
        ({"barber_phone": ""}, 422),
        ({"monthly_price_cents": -1}, 422),
    ],
)
def test_invalid_shop_creates_nothing(api, owner, changes, code):
    response = create(api, owner, **changes)
    assert response.status_code == code, response.text
    assert api.sql("SELECT count(*) FROM shops")[0][0] == 1
    assert api.sql("SELECT count(*) FROM users WHERE role = 'ADMIN'")[0][0] == 1


def test_list_shows_only_counts(api, owner, today):
    second = create(api, owner).json()["shop"]["id"]
    first = shop_id(api)
    for status, day in (("CONFIRMED", today), ("CANCELLED", today), ("COMPLETED", today - timedelta(days=40))):
        api.sql(
            "INSERT INTO appointments (id, shop_id, customer_id, date, start_time, end_time, status,"
            " total_price_cents, total_duration_minutes, created_by) SELECT gen_random_uuid(), shop_id, id, :day,"
            " '09:00', '09:30', :status, 4000, 30, id FROM users WHERE full_name = 'Ana'",
            day=day,
            status=status,
        )
    listed = api.client.get(f"{OWNER}/shops", headers=owner)
    shops = {shop["id"]: shop for shop in listed.json()}
    assert shops.keys() == {first, second}
    assert (shops[first]["bookings_this_month"], shops[second]["bookings_this_month"]) == (1, 0)
    assert shops[first]["status"] == "ACTIVE" and shops[first]["barber"]["full_name"] == "Admin"
    for customer in ("Ana", "Bruno", "4000"):
        assert customer not in listed.text


def test_edit_shop(api, owner):
    target = create(api, owner).json()["shop"]["id"]
    url = f"{OWNER}/shops/{target}"
    changes = {
        "name": "Navalha Nova",
        "barber_name": "João S.",
        "barber_phone": "85977776666",
        "on_trial": False,
        "monthly_price_cents": 5990,
        "due_on": "2027-02-10",
    }
    edited = api.client.patch(url, json=changes, headers=owner)
    assert edited.status_code == 200, edited.text
    body = edited.json()
    assert (body["status"], body["due_on"], body["monthly_price_cents"]) == ("ACTIVE", "2027-02-10", 5990)
    assert (body["name"], body["barber"]["phone"], body["slug"]) == ("Navalha Nova", "85977776666", "navalha-de-ouro")
    # Só o que foi enviado muda, e as outras barbearias não são tocadas.
    cleared = api.client.patch(url, json={"due_on": None}, headers=owner).json()
    assert cleared["due_on"] is None and cleared["monthly_price_cents"] == 5990
    assert api.client.patch(url, json={"barber_phone": None}, headers=owner).status_code == 422
    assert api.client.patch(url, json={"on_trial": None}, headers=owner).status_code == 422
    assert api.sql("SELECT name FROM barbershop_settings WHERE shop_id = :id", id=shop_id(api))[0][0] == "Barbearia"
    # O telefone de um cliente da mesma barbearia não pode virar o do barbeiro.
    client = {"full_name": "Davi", "phone": "85966665555", "password": "Senha-aaaa"}
    api.client.post(f"{AUTH}/register", json=client, headers={"X-Shop": "navalha-de-ouro"})
    assert api.client.patch(url, json={"barber_phone": "85966665555"}, headers=owner).status_code == 409
    missing = "00000000-0000-0000-0000-000000000000"
    assert api.client.patch(f"{OWNER}/shops/{missing}", json={}, headers=owner).status_code == 404


def test_suspended_shop_closes_for_everyone_and_comes_back_intact(api, owner, tomorrow):
    create(api, owner)
    admin, ana = api.headers("admin@example.com", "barbearia"), api.headers("ana@example.com", "barbearia")
    shop = {"X-Shop": "barbearia"}
    api.login("ana@example.com", shop="barbearia")
    counts = "SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM services), (SELECT count(*) FROM refresh_tokens)"
    before = api.sql(counts)
    target = shop_id(api)

    assert act(api, owner, "suspend", target).json()["status"] == "SUSPENDED"
    booking = {"date": tomorrow.isoformat(), "start_time": "09:00", "service_ids": [api.service("Corte")]}
    new_client = {"full_name": "Davi", "phone": "85966665555", "password": "Senha-aaaa"}
    client = api.client
    refused = [
        client.get("/api/v1/services", headers=shop),
        client.get("/api/v1/booking-rules", headers=shop),
        client.get(f"/api/v1/availability?date={tomorrow}", headers=shop),
        client.post(f"{AUTH}/register", json=new_client, headers=shop),
        client.post(f"{AUTH}/refresh", headers=shop),
        client.post(f"{AUTH}/password-reset/request", json={"email": "ana@example.com"}, headers=shop),
        api.login("ana@example.com", shop="barbearia"),
        api.login("admin@example.com", shop="barbearia"),
        # Quem já estava dentro também para, mesmo sem informar a barbearia no pedido.
        client.get(f"{AUTH}/me", headers=ana),
        client.get("/api/v1/services", headers=ana),
        client.post("/api/v1/appointments", json=booking, headers={**ana, "Idempotency-Key": "suspensa"}),
        client.get("/api/v1/admin/customers", headers=admin),
        client.get("/api/v1/admin/customers", headers={**admin, **shop}),
    ]
    assert [response.status_code for response in refused] == [423] * len(refused)
    assert {response.json()["detail"] for response in refused} == {"agenda temporariamente indisponível"}
    # A tela ainda descobre o nome, para mostrar o aviso; a outra barbearia segue normal.
    assert client.get("/api/v1/shop", headers=shop).json()["suspended"] is True
    assert client.get("/api/v1/services", headers={"X-Shop": "navalha-de-ouro"}).status_code == 200
    assert api.sql(counts) == before

    assert act(api, owner, "reactivate", target).json()["status"] == "ACTIVE"
    assert client.get("/api/v1/shop", headers=shop).json()["suspended"] is False
    assert client.post(f"{AUTH}/refresh", headers=shop).status_code == 200
    assert client.get("/api/v1/admin/customers", headers=admin).status_code == 200


def test_trial_survives_suspension(api, owner):
    target = create(api, owner).json()["shop"]["id"]
    for _ in range(2):
        assert act(api, owner, "suspend", target).json()["status"] == "SUSPENDED"
    assert act(api, owner, "reactivate", target).json()["status"] == "TRIAL"
    assert api.sql("SELECT count(*) FROM audit_logs WHERE action = 'SHOP_SUSPENDED'")[0][0] == 1


def test_overdue_shop_keeps_working(api, owner):
    api.sql("UPDATE shops SET due_on = '2020-01-01', on_trial = true")
    assert api.login("ana@example.com", shop="barbearia").status_code == 200


def test_new_password_for_the_barber(api, owner):
    api.login("admin@example.com", shop="barbearia")
    response = act(api, owner, "temporary-password", shop_id(api))
    assert response.status_code == 200, response.text
    assert api.client.post(f"{AUTH}/refresh", headers={"X-Shop": "barbearia"}).status_code == 401
    assert api.login("admin@example.com", shop="barbearia").status_code == 401
    password = response.json()["temporary_password"]
    assert "password_change_token" in api.login("admin@example.com", password, shop="barbearia").json()
    assert api.login("ana@example.com", shop="barbearia").status_code == 200
    api.sql("UPDATE users SET temporary_password_expires_at = now() WHERE role = 'ADMIN'")
    expired = api.login("admin@example.com", password, shop="barbearia")
    assert expired.status_code == 403 and "suporte" in expired.json()["detail"]


def test_script_creates_owner_and_replaces_password(api, owner):
    from app.db import engine as app_engine
    from scripts.create_owner import save_owner

    async def run():
        await app_engine.dispose(close=False)
        await save_owner("Dono Novo", EMAIL, "Outra-senha-1")
        await app_engine.dispose()

    asyncio.run(run())
    assert api.sql("SELECT count(*), min(name) FROM owners")[0] == (1, "Dono Novo")
    assert api.client.post(f"{OWNER}/refresh").status_code == 401
    assert owner_login(api).status_code == 401
    assert owner_login(api, "Outra-senha-1").status_code == 200


def test_database_refuses_two_shops_with_the_same_link(api):
    with pytest.raises(IntegrityError):
        api.sql("INSERT INTO shops (id, slug) VALUES (gen_random_uuid(), 'barbearia')")
