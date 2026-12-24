"""Nome de usuário, telefone obrigatório e senha provisória."""

import re

import pytest

from app.accounts import TEMPORARY_PASSWORD_ATTEMPTS, normalize_phone

from .conftest import PASSWORD

AUTH = "/api/v1/auth"
CUSTOMERS = "/api/v1/admin/customers"
CONFIRM = f"{AUTH}/password-reset/confirm"


@pytest.fixture
def admin(api) -> dict[str, str]:
    return api.headers("admin@example.com")


def generate(api, admin, name: str = "Ana") -> str:
    response = api.client.post(f"{CUSTOMERS}/{api.customer(name)}/temporary-password", headers=admin)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()["temporary_password"]


@pytest.mark.parametrize("phone", ["85999990000", "(85) 99999-0000", "+55 85 99999-0000", "085 99999 0000"])
def test_phone_is_stored_without_formatting(phone):
    assert normalize_phone(phone) == "85999990000"


def test_login_accepts_username_phone_or_email(api):
    payload = {"full_name": "Davi", "phone": "(85) 98888-7777", "username": "Davi.Silva", "password": "Senha-1234"}
    created = api.client.post(f"{AUTH}/register", json=payload)
    assert created.status_code == 201, created.text
    assert (created.json()["user"]["username"], created.json()["user"]["email"]) == ("davi.silva", None)
    for identifier in ("davi.silva", " DAVI.Silva ", "85988887777", "+55 (85) 98888-7777"):
        assert api.login(identifier, "Senha-1234").status_code == 200, identifier
    assert api.login("ana@example.com").status_code == 200


def test_old_duplicated_phone_opens_the_account_that_was_typed(api):
    api.sql("UPDATE users SET phone = '+5585999990000' WHERE full_name = 'Ana'")
    api.sql("UPDATE users SET phone = '85999990000' WHERE full_name = 'Bruno'")
    assert api.login("+5585999990000").json()["user"]["full_name"] == "Ana"
    assert api.login("85999990000").json()["user"]["full_name"] == "Bruno"


def test_register_only_names_the_conflict_for_the_username(api):
    api.sql("UPDATE users SET username = 'ana', phone = '85999990000' WHERE full_name = 'Ana'")
    base = {"full_name": "Davi", "phone": "85988887777", "password": "Senha-1234"}
    username = api.client.post(f"{AUTH}/register", json={**base, "username": "ANA"})
    phone = api.client.post(f"{AUTH}/register", json={**base, "phone": "(85) 99999-0000"})
    assert (username.status_code, phone.status_code) == (409, 409)
    assert "usuário" in username.json()["detail"] and "telefone" not in phone.json()["detail"]


def test_admin_creates_customer_with_temporary_password(api, admin):
    payload = {"full_name": "Davi", "phone": "(85) 98888-7777"}
    assert api.client.post(CUSTOMERS, json={"full_name": "Davi"}, headers=admin).status_code == 422
    created = api.client.post(CUSTOMERS, json=payload, headers=admin)
    assert created.status_code == 201 and created.json()["customer"]["phone"] == "85988887777"
    assert re.fullmatch(r"[a-z]+-\d{4}", created.json()["temporary_password"])
    assert "password_change_token" in api.login("85988887777", created.json()["temporary_password"]).json()
    repeated = api.client.post(CUSTOMERS, json=payload, headers=admin)
    assert repeated.status_code == 409 and "telefone" in repeated.json()["detail"]
    found = api.client.get(CUSTOMERS, params={"search": "(85) 98888"}, headers=admin).json()
    assert [item["full_name"] for item in found] == ["Davi"]


def test_temporary_password_only_lets_the_customer_create_a_new_one(api, admin):
    api.login("ana@example.com")
    old_session = {"Cookie": f"refresh_token={api.client.cookies['refresh_token']}"}
    api.client.cookies.clear()
    temporary = generate(api, admin)
    assert api.client.post(f"{AUTH}/refresh", headers=old_session).status_code == 401
    assert api.login("ana@example.com").status_code == 401

    entered = api.login("ana@example.com", temporary)
    assert entered.status_code == 200 and set(entered.json()) == {"password_change_token"}
    assert "refresh_token" not in api.client.cookies
    payload = {"token": entered.json()["password_change_token"], "password": "Minha-senha-1"}
    assert api.client.post(CONFIRM, json=payload).status_code == 200
    assert api.client.post(CONFIRM, json=payload).status_code == 400
    assert api.login("ana@example.com", temporary).status_code == 401
    assert "access_token" in api.login("ana@example.com", "Minha-senha-1").json()


def test_temporary_password_expires_and_a_new_one_replaces_it(api, admin):
    first = generate(api, admin)
    token = api.login("ana@example.com", first).json()["password_change_token"]
    second = generate(api, admin)
    assert api.client.post(CONFIRM, json={"token": token, "password": "Minha-senha-1"}).status_code == 400
    api.sql("UPDATE users SET temporary_password_expires_at = now() - interval '1 minute' WHERE full_name = 'Ana'")
    expired = api.login("ana@example.com", second)
    assert expired.status_code == 403 and "venceu" in expired.json()["detail"]
    assert api.login("ana@example.com", "errada").status_code == 401


def test_temporary_password_stops_working_after_a_few_wrong_attempts(api, admin):
    temporary = generate(api, admin)
    api.sql(
        "UPDATE users SET failed_login_attempts = :count WHERE full_name = 'Ana'", count=TEMPORARY_PASSWORD_ATTEMPTS - 1
    )
    assert api.login("ana@example.com", "errada").status_code == 401
    assert api.login("ana@example.com", temporary).status_code == 403


def test_only_the_admin_generates_and_nothing_is_logged(api, admin):
    path = f"{CUSTOMERS}/{api.customer('Ana')}/temporary-password"
    assert api.client.post(path).status_code == 401
    assert api.client.post(path, headers=api.headers("bruno@example.com")).status_code == 403
    own = f"{CUSTOMERS}/{api.customer('Admin')}/temporary-password"
    assert api.client.post(own, headers=admin).status_code == 404
    temporary = generate(api, admin)
    logs = api.sql("SELECT metadata_json FROM audit_logs WHERE action = 'CUSTOMER_PASSWORD_RESET'")
    assert len(logs) == 1 and temporary not in str(logs)
    api.sql("UPDATE users SET is_active = false WHERE full_name = 'Ana'")
    assert api.client.post(path, headers=admin).status_code == 409


def test_profile_and_customer_form_protect_phone_and_username(api, admin):
    api.sql("UPDATE users SET username = 'bruno', phone = '85999990000' WHERE full_name = 'Bruno'")
    ana = api.headers("ana@example.com")
    for change, code in (({"phone": ""}, 422), ({"username": "bruno"}, 409), ({"username": "ana"}, 200)):
        response = api.client.patch(f"{AUTH}/me", json={**change, "current_password": PASSWORD}, headers=ana)
        assert response.status_code == code, response.text
    path = f"{CUSTOMERS}/{api.customer('Ana')}"
    for change, code in (({"phone": None}, 422), ({"phone": "85999990000"}, 409), ({"phone": "(85) 3333-4444"}, 200)):
        assert api.client.patch(path, json=change, headers=admin).status_code == code
    # O dono da barbearia pode continuar só com e-mail.
    assert api.client.patch(f"{AUTH}/me", json={"phone": None}, headers=admin).status_code == 200


def test_whatsapp_choice_is_remembered_until_the_phone_changes(api, admin):
    path = f"{CUSTOMERS}/whatsapp"
    api.sql("UPDATE users SET phone = '85999990000' WHERE full_name = 'Ana'")
    choice = {"phone": "85999990000", "without_ninth": True}
    assert api.client.put(path, json=choice).status_code == 401
    bruno = api.headers("bruno@example.com")
    assert api.client.put(path, json=choice, headers=bruno).status_code == 403
    assert api.client.get(path, headers=bruno).status_code == 403
    assert api.client.put(path, json={**choice, "phone": "85911112222"}, headers=admin).status_code == 404

    assert api.client.get(path, headers=admin).json() == []
    assert api.client.put(path, json=choice, headers=admin).status_code == 204
    assert api.client.get(path, headers=admin).json() == ["85999990000"]
    assert api.client.put(path, json={**choice, "without_ninth": False}, headers=admin).status_code == 204
    assert api.client.get(path, headers=admin).json() == []

    api.client.put(path, json=choice, headers=admin)
    customer = f"{CUSTOMERS}/{api.customer('Ana')}"
    # Salvar o cadastro com o mesmo telefone não perde a escolha; trocar o número, sim.
    same = {"full_name": "Ana", "phone": "(85) 99999-0000"}
    assert api.client.patch(customer, json=same, headers=admin).status_code == 200
    assert api.client.get(path, headers=admin).json() == ["85999990000"]
    assert api.client.patch(customer, json={"phone": "85988887777"}, headers=admin).status_code == 200
    assert api.client.get(path, headers=admin).json() == []
