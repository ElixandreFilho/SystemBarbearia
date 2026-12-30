"""O que muda fora da máquina de desenvolvimento: banco na nuvem, proxy e e-mails."""
import asyncio
import ssl
import time

import httpx
import pytest
from fastapi import APIRouter, BackgroundTasks, FastAPI
from fastapi.testclient import TestClient

from app import rate_limit
from app.config import Settings, get_settings
from app.database_url import async_database, sync_database
from app.notifications import SendBeforeResponseRoute

CLOUD = "postgresql://dono:se%40nha@ep-x.sa-east-1.aws.neon.tech/barbearia"


def test_one_database_url_serves_both_drivers():
    url, arguments = async_database(f"{CLOUD}?sslmode=require&channel_binding=require")
    assert (url.drivername, url.password, dict(url.query)) == ("postgresql+asyncpg", "se@nha", {})
    assert arguments == {"ssl": "require"}
    url = sync_database(f"{CLOUD}?sslmode=require&channel_binding=require")
    assert (url.drivername, url.password) == ("postgresql+psycopg2", "se@nha")
    assert dict(url.query) == {"sslmode": "require", "channel_binding": "require"}
    # Formato do asyncpg, aceito também nas migrações.
    assert dict(sync_database(f"{CLOUD}?ssl=require").query) == {"sslmode": "require"}


def test_verify_full_checks_the_server_certificate():
    _, arguments = async_database(f"{CLOUD}?sslmode=verify-full")
    assert arguments["ssl"].verify_mode == ssl.CERT_REQUIRED and arguments["ssl"].check_hostname
    assert sync_database(f"{CLOUD}?sslmode=verify-full").query["sslrootcert"].endswith(".pem")


def test_local_database_url_is_unchanged():
    url, arguments = async_database("postgresql+asyncpg://a:b@db:5432/barbearia")
    assert (url.render_as_string(False), arguments) == ("postgresql+asyncpg://a:b@db:5432/barbearia", {})


def test_background_tasks_finish_before_the_response():
    done = []
    router = APIRouter(route_class=SendBeforeResponseRoute)

    async def slow(name):
        await asyncio.sleep(0.2)
        done.append(name)

    async def broken():
        raise RuntimeError("provedor fora do ar")

    @router.post("/")
    async def endpoint(background: BackgroundTasks):
        for task in (slow, slow):
            background.add_task(task, "ok")
        background.add_task(broken)
        return {"ok": True}

    app = FastAPI()
    app.include_router(router)
    seen = []

    @app.middleware("http")
    async def watch(request, call_next):
        response = await call_next(request)
        seen.extend(done)
        return response

    started = time.monotonic()
    assert TestClient(app).post("/").json() == {"ok": True}
    assert seen == ["ok", "ok"]
    assert time.monotonic() - started < 0.39


@pytest.fixture
def behind_proxy(monkeypatch):
    monkeypatch.setattr(get_settings(), "proxy_secret", "p" * 40)
    return lambda ip, **extra: {"X-Proxy-Secret": "p" * 40, "X-Client-IP": ip, **extra}


def test_only_the_site_reaches_the_api(api, behind_proxy):
    url = "/api/v1/shop"
    assert api.client.get(url).status_code == 403
    assert api.client.get(url, headers={"X-Proxy-Secret": "errado"}).status_code == 403
    assert api.client.get(url, headers=behind_proxy("203.0.113.7")).status_code == 200
    assert api.client.get("/health").status_code == 200


def test_wrong_passwords_only_block_who_missed(api, behind_proxy):
    def login(ip, identifier, password):
        payload = {"identifier": identifier, "password": password}
        return api.client.post("/api/v1/auth/login", json=payload, headers=behind_proxy(ip)).status_code

    codes = [login("203.0.113.7", f"ninguem{number}@example.com", "errada-123") for number in range(31)]
    assert set(codes[:30]) == {401} and codes[30] == 429
    assert login("203.0.113.7", "ana@example.com", "Senha-de-teste-1") == 429
    assert login("2001:db8::1", "ana@example.com", "Senha-de-teste-1") == 200
    assert [row[0] for row in api.sql("SELECT ip_address FROM refresh_tokens")] == ["2001:db8::1"]


def test_forged_ip_is_ignored_without_the_proxy(api):
    request = httpx.Request("GET", "http://x", headers={"X-Client-IP": "1.2.3.4"})
    request.client = None
    assert rate_limit.client_ip(request) == "unknown"


def test_proxy_secret_must_be_long():
    with pytest.raises(ValueError, match="PROXY_SECRET"):
        Settings(environment="test", proxy_secret="curto")


def test_password_reset_time_does_not_reveal_the_account(api, monkeypatch):
    monkeypatch.setattr("app.api.auth.PASSWORD_RESET_SECONDS", 0.6)
    for email in ("ana@example.com", "ninguem@example.com"):
        started = time.monotonic()
        assert api.client.post("/api/v1/auth/password-reset/request", json={"email": email}).status_code == 200
        assert time.monotonic() - started >= 0.55, email
    assert [event for _, event in api.emails] == ["PASSWORD_RESET_REQUESTED"]


def test_password_reset_by_email_needs_a_real_sender(api, monkeypatch):
    def offered():
        return api.client.get("/api/v1/shop").json()["password_reset_by_email"]

    settings = get_settings()
    assert offered() is False
    monkeypatch.setattr(settings, "resend_api_key", "chave")
    monkeypatch.setattr(settings, "resend_from_email", "Barbearia <onboarding@resend.dev>")
    assert offered() is False
    monkeypatch.setattr(settings, "resend_from_email", "Barbearia <aviso@exemplo.com.br>")
    assert offered() is True
