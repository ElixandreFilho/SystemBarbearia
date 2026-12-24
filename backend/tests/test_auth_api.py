import re
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError

from app import rate_limit
from app.config import Settings

from .conftest import PASSWORD

AUTH = "/api/v1/auth"


def test_production_requires_strong_secret():
    for secret in ("", "curto", "development-only-change-me"):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, environment="production", jwt_secret_key=secret)
    assert Settings(_env_file=None, environment="production", jwt_secret_key="x" * 40).refresh_cookie_secure


def test_development_never_uses_a_public_secret():
    first = Settings(_env_file=None, environment="development", jwt_secret_key="development-only-change-me")
    second = Settings(_env_file=None, environment="development", jwt_secret_key="")
    assert len(first.jwt_secret_key) >= 32 and first.jwt_secret_key != second.jwt_secret_key


def test_token_forged_with_old_default_secret_is_rejected(api):
    now = datetime.now(UTC)
    claims = {"sub": api.customer("Admin"), "role": "ADMIN", "iat": now, "exp": now + timedelta(minutes=5)}
    forged = jwt.encode(claims, "development-only-change-me", algorithm="HS256")
    response = api.client.get("/api/v1/admin/customers", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_login_is_rate_limited_without_locking_the_account(api):
    codes = [api.login("ana@example.com", "errada").status_code for _ in range(7)]
    assert codes == [401] * 5 + [429] * 2
    assert api.sql("SELECT locked_until FROM users WHERE email='ana@example.com'")[0][0] is None
    assert api.login("bruno@example.com").status_code == 200


def test_locked_account_answers_like_a_wrong_password(api):
    api.sql("UPDATE users SET locked_until = now() + interval '5 minutes' WHERE email='ana@example.com'")
    locked, unknown = api.login("ana@example.com"), api.login("ninguem@example.com")
    assert (locked.status_code, locked.json()) == (unknown.status_code, unknown.json())


def test_reused_refresh_token_revokes_every_session(api):
    api.login("ana@example.com")
    stolen = api.client.cookies["refresh_token"]
    assert api.client.post(f"{AUTH}/refresh").status_code == 200
    api.sql("UPDATE refresh_tokens SET revoked_at = now() - interval '5 minutes' WHERE revoked_at IS NOT NULL")
    current = api.client.cookies["refresh_token"]
    api.client.cookies.clear()
    for token in (stolen, current):
        response = api.client.post(f"{AUTH}/refresh", headers={"Cookie": f"refresh_token={token}"})
        assert response.status_code == 401


def test_two_tabs_can_refresh_with_the_same_cookie(api):
    api.login("ana@example.com")
    cookie = {"Cookie": f"refresh_token={api.client.cookies['refresh_token']}"}
    api.client.cookies.clear()
    for _ in range(2):
        assert api.client.post(f"{AUTH}/refresh", headers=cookie).status_code == 200
        api.client.cookies.clear()


def test_logged_out_token_cannot_be_refreshed(api):
    api.login("ana@example.com")
    cookie = {"Cookie": f"refresh_token={api.client.cookies['refresh_token']}"}
    assert api.client.post(f"{AUTH}/logout").status_code == 204
    api.client.cookies.clear()
    assert api.client.post(f"{AUTH}/refresh", headers=cookie).status_code == 401


def test_password_reset_ends_sessions_and_link_works_once(api):
    api.login("ana@example.com")
    assert api.client.post(f"{AUTH}/password-reset/request", json={"email": "ana@example.com"}).status_code == 200
    assert api.client.post(f"{AUTH}/password-reset/request", json={"email": "ana@example.com"}).status_code == 200
    first, second = (re.search(r"token=([\w-]+)", html).group(1) for html in api.email_html)
    confirm = f"{AUTH}/password-reset/confirm"
    assert api.client.post(confirm, json={"token": first, "password": "Nova-senha-1"}).status_code == 400
    assert api.client.post(confirm, json={"token": second, "password": "Nova-senha-1"}).status_code == 200
    assert api.client.post(confirm, json={"token": second, "password": "Nova-senha-2"}).status_code == 400
    assert api.client.post(f"{AUTH}/refresh").status_code == 401
    assert api.login("ana@example.com", "Nova-senha-1").status_code == 200


def test_changing_password_or_contact_requires_current_password(api):
    headers = api.headers("ana@example.com")
    me = f"{AUTH}/me"
    assert api.client.patch(me, json={"full_name": "Ana Paula"}, headers=headers).status_code == 200
    assert api.client.patch(me, json={"email": "ana@example.com"}, headers=headers).status_code == 200
    changes = ({"password": "Nova-senha-1"}, {"email": "outra@example.com"}, {"phone": "85999990000"}, {"username": "ana"})
    for change in changes:
        rate_limit.login_by_account.clear()
        assert api.client.patch(me, json=change, headers=headers).status_code == 400
        wrong = {**change, "current_password": "errada"}
        assert api.client.patch(me, json=wrong, headers=headers).status_code in (400, 429)


def test_changing_password_keeps_only_the_current_session(api):
    api.login("ana@example.com")
    other = {"Cookie": f"refresh_token={api.client.cookies['refresh_token']}"}
    api.client.cookies.clear()
    token = api.login("ana@example.com").json()["access_token"]
    response = api.client.patch(
        f"{AUTH}/me",
        json={"password": "Nova-senha-1", "current_password": PASSWORD},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert api.client.post(f"{AUTH}/refresh").status_code == 200
    api.client.cookies.clear()
    assert api.client.post(f"{AUTH}/refresh", headers=other).status_code == 401


def test_register_validates_and_escapes(api):
    register = f"{AUTH}/register"
    base = {"full_name": "<b>Davi</b>", "password": "Senha-1234", "phone": "(85) 98888-7777"}
    for invalid in ({"email": "invalido"}, {"phone": ""}, {"phone": "98888-7777"}, {"username": "da vi"}, {"username": "85"}):
        assert api.client.post(register, json={**base, **invalid}).status_code == 422
    created = api.client.post(register, json={**base, "email": "Davi@Example.com"})
    assert created.status_code == 201 and created.json()["user"]["email"] == "davi@example.com"
    assert created.json()["user"]["phone"] == "85988887777"
    assert "<b>" not in api.email_html[0]


def test_patch_rejects_null_and_invalid_timezone(api):
    headers = api.headers("admin@example.com")
    for payload in ({"full_name": None}, {"password": None}):
        assert api.client.patch(f"{AUTH}/me", json=payload, headers=headers).status_code == 422
    for payload in ({"timezone": "Lua/Cratera"}, {"timezone": "../etc"}, {"name": None}):
        assert api.client.patch("/api/v1/admin/settings", json=payload, headers=headers).status_code == 422


def test_security_headers_and_roles(api):
    headers = api.headers("ana@example.com")
    response = api.client.get("/api/v1/admin/customers", headers=headers)
    assert response.status_code == 403
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
