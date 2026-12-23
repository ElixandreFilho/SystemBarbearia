"""Testes de integração usam um PostgreSQL descartável indicado em TEST_DATABASE_URL.

Sem a variável eles são ignorados; os testes unitários continuam rodando.
"""
import os
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET_KEY"] = "segredo-usado-somente-nos-testes-automatizados"
os.environ["RESEND_API_KEY"] = ""
if TEST_DATABASE_URL:
    # Os testes apagam todas as tabelas: nunca aceitar um banco que não seja de teste.
    if "test" not in TEST_DATABASE_URL.rsplit("/", 1)[-1]:
        raise RuntimeError("o nome do banco em TEST_DATABASE_URL precisa conter 'test'")
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app import rate_limit  # noqa: E402
from app.security import hash_password  # noqa: E402

PASSWORD = "Senha-de-teste-1"
PASSWORD_HASH = hash_password(PASSWORD)


@pytest.fixture(scope="session")
def engine():
    if not TEST_DATABASE_URL:
        pytest.skip("defina TEST_DATABASE_URL para rodar os testes de integração")
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parent.parent
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "head")
    engine = create_engine(TEST_DATABASE_URL.replace("+asyncpg", "+psycopg2"))
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def app_client(engine) -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as client:
        yield client


class Api:
    """Cliente autenticado; cada instância tem os próprios cookies."""

    def __init__(self, client: TestClient, emails: list[tuple[str, str]], engine) -> None:
        self.client, self.emails, self.engine = client, emails, engine

    def sql(self, statement: str, **params):
        with self.engine.begin() as connection:
            result = connection.execute(text(statement), params)
            return result.all() if result.returns_rows else None

    def login(self, identifier: str, password: str = PASSWORD):
        return self.client.post("/api/v1/auth/login", json={"identifier": identifier, "password": password})

    def headers(self, identifier: str) -> dict[str, str]:
        response = self.login(identifier)
        assert response.status_code == 200, response.text
        self.client.cookies.clear()
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def customer(self, name: str) -> str:
        return str(self.sql("SELECT id FROM users WHERE full_name = :name", name=name)[0][0])

    def service(self, name: str) -> str:
        return str(self.sql("SELECT id FROM services WHERE name = :name", name=name)[0][0])


@pytest.fixture
def api(app_client, engine, monkeypatch) -> Api:
    with engine.begin() as connection:
        tables = connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'")
        ).scalars()
        connection.execute(text(f"TRUNCATE {', '.join(tables)} CASCADE"))
        for name, role in (("Admin", "ADMIN"), ("Ana", "CUSTOMER"), ("Bruno", "CUSTOMER"), ("Carla", "CUSTOMER")):
            connection.execute(
                text(
                    "INSERT INTO users (id, full_name, email, password_hash, role, is_active, failed_login_attempts)"
                    " VALUES (gen_random_uuid(), :name, :email, :hash, :role, true, 0)"
                ),
                {"name": name, "email": f"{name.lower()}@example.com", "hash": PASSWORD_HASH, "role": role},
            )
        for name, minutes, price in (("Corte", 30, 4000), ("Barba", 60, 3000), ("Combo", 90, 6500)):
            connection.execute(
                text(
                    "INSERT INTO services (id, name, price_cents, duration_minutes, is_active)"
                    " VALUES (gen_random_uuid(), :name, :price, :minutes, true)"
                ),
                {"name": name, "price": price, "minutes": minutes},
            )
        connection.execute(
            text(
                "INSERT INTO barbershop_settings (id, name, timezone, capacity, booking_window_days,"
                " min_cancellation_notice_minutes, no_show_grace_minutes, slot_granularity_minutes)"
                " VALUES (1, 'Barbearia', 'America/Fortaleza', 1, 2, 60, 30, 30)"
            )
        )
        for weekday in range(7):
            for start, end in (("08:00", "12:00"), ("14:00", "19:00")):
                connection.execute(
                    text(
                        "INSERT INTO business_hours (id, weekday, start_time, end_time)"
                        " VALUES (gen_random_uuid(), :weekday, :start, :end)"
                    ),
                    {"weekday": weekday, "start": start, "end": end},
                )
    for limiter in rate_limit.ALL_LIMITERS:
        limiter.clear()
    app_client.cookies.clear()

    emails: list[tuple[str, str]] = []

    async def record_email(recipient, event, subject, html, metadata=None):
        emails.append((recipient, event))
        record_email.html.append(html)

    record_email.html = []
    for module in ("app.api.auth", "app.api.appointments"):
        monkeypatch.setattr(f"{module}.deliver_email", record_email)
    helper = Api(app_client, emails, engine)
    helper.email_html = record_email.html
    return helper


@pytest.fixture
def today() -> date:
    return datetime.now(ZoneInfo("America/Fortaleza")).date()


@pytest.fixture
def tomorrow(today) -> date:
    return today + timedelta(days=1)
