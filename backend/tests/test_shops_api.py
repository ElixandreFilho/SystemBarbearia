"""Uma barbearia nunca lê, altera ou descobre dados de outra."""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Appointment, AppointmentService, Base, BusinessHours, Service, ShopMixin, SpecialDate, User
from app.shops import MissingShopError, enter_shop, make_slug

from .conftest import PASSWORD, create_shop

AUTH = "/api/v1/auth"
ADMIN = "/api/v1/admin"
OTHER = "navalha"


@pytest.fixture
def other(api) -> str:
    """Segunda barbearia. O e-mail do administrador é igual ao da primeira de propósito."""
    with api.engine.begin() as connection:
        shop = create_shop(
            connection,
            OTHER,
            "Navalha",
            people=(("Admin", "ADMIN"), ("Olga", "CUSTOMER")),
            services=(("Platinado", 30, 9000),),
        )
        connection.exec_driver_sql(f"UPDATE users SET full_name = 'Outro Admin' WHERE shop_id = '{shop}' AND role = 'ADMIN'")
    return shop


@pytest.fixture
def admins(api, other) -> tuple[dict, dict]:
    return api.headers("admin@example.com", "barbearia"), api.headers("admin@example.com", OTHER)


def book(api, admin, day, customer: str, service: str, start: str = "09:00"):
    payload = {
        "customer_id": api.customer(customer),
        "date": day.isoformat(),
        "start_time": start,
        "service_ids": [api.service(service)],
    }
    return api.client.post(f"{ADMIN}/appointments", json=payload, headers=admin)


def test_every_table_with_shop_data_is_filtered():
    models = {mapper.class_ for mapper in Base.registry.mappers}
    assert {m for m in models if "shop_id" in m.__table__.columns} == {m for m in models if issubclass(m, ShopMixin)}
    # Tabelas sem a coluna: a própria barbearia, o dono do sistema, os registros internos e as que dependem de um usuário ou agendamento.
    assert {m.__name__ for m in models if not issubclass(m, ShopMixin)} == {
        "Shop",
        "Owner",
        "OwnerSession",
        "Avatar",
        "RefreshToken",
        "PasswordResetToken",
        "IdempotencyRecord",
        "AppointmentService",
        "AuditLog",
        "Notification",
    }


def test_each_link_opens_its_own_shop(api, other, tomorrow):
    get = api.client.get
    for slug, name, service in (("barbearia", "Barbearia", "Corte"), ("NAVALHA", "Navalha", "Platinado")):
        headers = {"X-Shop": slug}
        assert get("/api/v1/shop", headers=headers).json() == {"slug": slug.lower(), "name": name, "suspended": False, "avatar_id": None, "password_reset_by_email": False}
        assert service in [item["name"] for item in get("/api/v1/services", headers=headers).json()]
    assert len(get("/api/v1/services", headers={"X-Shop": OTHER}).json()) == 1
    # Sem link não dá para adivinhar de qual barbearia se trata.
    for path in ("shop", "services", "booking-rules", f"availability?date={tomorrow}"):
        assert get(f"/api/v1/{path}").status_code == 404, path
        assert get(f"/api/v1/{path}", headers={"X-Shop": "nao-existe"}).status_code == 404, path


def test_same_person_has_independent_accounts(api, other):
    person = {"full_name": "Davi", "phone": "85988887777", "username": "davi", "email": "davi@example.com"}
    for slug, password in (("barbearia", "Senha-aaaa"), (OTHER, "Senha-bbbb")):
        created = api.client.post(f"{AUTH}/register", json={**person, "password": password}, headers={"X-Shop": slug})
        assert created.status_code == 201, created.text
    repeated = api.client.post(f"{AUTH}/register", json={**person, "password": "x" * 9}, headers={"X-Shop": OTHER})
    assert repeated.status_code == 409
    for identifier in ("davi", "85988887777", "davi@example.com"):
        assert api.login(identifier, "Senha-bbbb", shop=OTHER).status_code == 200
        assert api.login(identifier, "Senha-aaaa", shop=OTHER).status_code == 401
    assert api.login("ana@example.com", PASSWORD, shop=OTHER).status_code == 401
    assert api.login("ana@example.com", PASSWORD, shop="barbearia").status_code == 200


def test_sessions_do_not_cross_shops(api, other):
    first, second = {"X-Shop": "barbearia"}, {"X-Shop": OTHER}
    api.login("ana@example.com", shop="barbearia")
    api.login("olga@example.com", shop=OTHER)
    # As duas ficam abertas no mesmo navegador.
    names = [api.client.post(f"{AUTH}/refresh", headers=h).json()["user"]["full_name"] for h in (first, second)]
    assert names == ["Ana", "Olga"]
    assert api.client.post(f"{AUTH}/logout", headers=second).status_code == 204
    assert api.client.post(f"{AUTH}/refresh", headers=second).status_code == 401
    renewed = api.client.post(f"{AUTH}/refresh", headers=first)
    assert renewed.status_code == 200
    token = {"Authorization": f"Bearer {renewed.json()['access_token']}"}
    assert api.client.get(f"{AUTH}/me", headers={**token, **first}).status_code == 200
    assert api.client.get(f"{AUTH}/me", headers={**token, **second}).status_code == 401
    assert api.client.get("/api/v1/services", headers={**token, **second}).status_code == 401
    # O cookie de uma, apresentado com o nome da outra, também não serve.
    value = next(item.value for item in api.client.cookies.jar if item.name.startswith("refresh_token_"))
    api.client.cookies.clear()
    forged = {"Cookie": f"refresh_token_{UUID(other).hex}={value}", **second}
    assert api.client.post(f"{AUTH}/refresh", headers=forged).status_code == 401


def test_password_reset_stays_in_the_shop(api, other):
    api.client.post(f"{AUTH}/password-reset/request", json={"email": "admin@example.com"}, headers={"X-Shop": OTHER})
    link = api.email_html[-1]
    assert f"/{OTHER}/reset-password?token=" in link and "Outro Admin" in link
    confirm = {"token": link.split("token=")[1].split('"')[0], "password": "Senha-nova-1"}
    path = f"{AUTH}/password-reset/confirm"
    assert api.client.post(path, json=confirm, headers={"X-Shop": "barbearia"}).status_code == 400
    assert api.client.post(path, json=confirm, headers={"X-Shop": OTHER}).status_code == 200
    assert api.login("admin@example.com", "Senha-nova-1", shop=OTHER).status_code == 200
    assert api.login("admin@example.com", shop="barbearia").status_code == 200


def test_admin_lists_only_show_the_own_shop(api, admins, tomorrow):
    mine, theirs = admins
    assert book(api, mine, tomorrow, "Ana", "Corte").status_code == 201
    block = {"date": tomorrow.isoformat(), "start_time": "16:00", "end_time": "17:00", "reason": "segredo"}
    assert api.client.post(f"{ADMIN}/blocked-slots", json=block, headers=mine).status_code == 201
    special = {"date": tomorrow.isoformat(), "is_closed": False, "label": "segredo"}
    special |= {"custom_open_time": "08:00", "custom_close_time": "18:00"}
    assert api.client.post(f"{ADMIN}/special-dates", json=special, headers=mine).status_code == 201

    for path in ("appointments", "blocked-slots", "special-dates", "schedule-conflicts", "reports/customers", "customers/whatsapp"):
        response = api.client.get(f"{ADMIN}/{path}", headers=theirs)
        assert (response.status_code, response.json()) == (200, []), path
    people = api.client.get(f"{ADMIN}/customers", headers=theirs).json()
    assert [item["full_name"] for item in people] == ["Olga"]
    assert api.client.get(f"{ADMIN}/customers?search=ana", headers=theirs).json() == []
    assert [item["name"] for item in api.client.get(f"{ADMIN}/services", headers=theirs).json()] == ["Platinado"]
    numbers = api.client.get(f"{ADMIN}/appointments/dashboard", headers=theirs).json()
    assert numbers["total_appointments"] == numbers["total_revenue_cents"] == numbers["customers"] == 0
    assert numbers["popular_services"] == numbers["daily_bookings"] == []
    assert api.client.get(f"{ADMIN}/settings", headers=theirs).json()["name"] == "Navalha"
    # O mesmo dia e horário continuam livres e a mesma data pode ter outra exceção.
    assert book(api, theirs, tomorrow, "Olga", "Platinado").status_code == 201
    assert api.client.post(f"{ADMIN}/special-dates", json=special, headers=theirs).status_code == 201
    sheet = api.client.get(f"{ADMIN}/reports/spreadsheet", headers=theirs)
    assert sheet.status_code == 200


def test_admin_cannot_reach_records_of_another_shop(api, admins, tomorrow):
    mine, theirs = admins
    appointment = book(api, mine, tomorrow, "Ana", "Corte").json()["id"]
    day = tomorrow.isoformat()
    block = {"date": day, "start_time": "16:00", "end_time": "17:00"}
    block_id = api.client.post(f"{ADMIN}/blocked-slots", json=block, headers=mine).json()["id"]
    special_id = api.client.post(f"{ADMIN}/special-dates", json={"date": day, "is_closed": True}, headers=mine).json()["id"]
    ana, corte = api.customer("Ana"), api.service("Corte")
    edit = {"date": day, "start_time": "10:00", "service_ids": [api.service("Platinado")]}
    phone = {"phone": "85999990000", "without_ninth": True}
    api.sql("UPDATE users SET phone = '85999990000' WHERE full_name = 'Ana'")
    before = [api.sql(f"SELECT * FROM {table} ORDER BY id") for table in ("users", "services", "appointments")]
    for method, path, body in (
        ("GET", f"customers/{ana}", None),
        ("PATCH", f"customers/{ana}", {"full_name": "Invadida"}),
        ("DELETE", f"customers/{ana}", None),
        ("POST", f"customers/{ana}/temporary-password", None),
        ("PUT", "customers/whatsapp", phone),
        ("PATCH", f"services/{corte}", {"price_cents": 1}),
        ("DELETE", f"services/{corte}", None),
        ("PATCH", f"special-dates/{special_id}", {"is_closed": True}),
        ("DELETE", f"special-dates/{special_id}", None),
        ("DELETE", f"blocked-slots/{block_id}", None),
        ("PATCH", f"appointments/{appointment}", edit),
        ("PATCH", f"appointments/{appointment}/cancel", {}),
        ("PATCH", f"appointments/{appointment}/complete", None),
        ("PATCH", f"appointments/{appointment}/no-show", None),
        ("DELETE", f"appointments/{appointment}", None),
    ):
        response = api.client.request(method, f"{ADMIN}/{path}", json=body, headers=theirs)
        assert response.status_code == 404, (method, path, response.text)
    assert before == [api.sql(f"SELECT * FROM {table} ORDER BY id") for table in ("users", "services", "appointments")]
    # Nem usando cliente, serviço ou agendamento alheio dentro de um pedido próprio.
    assert book(api, theirs, tomorrow, "Ana", "Platinado").status_code == 404
    assert book(api, theirs, tomorrow, "Olga", "Corte").status_code == 400
    reorder = {"date": day, "appointment_ids": [appointment, str(uuid4())]}
    assert api.client.post(f"{ADMIN}/appointments/reorder", json=reorder, headers=theirs).status_code == 409


def test_changing_one_shop_keeps_the_other(api, admins):
    mine, theirs = admins
    hours = [{"weekday": 0, "start_time": "10:00", "end_time": "11:00"}]
    assert api.client.put(f"{ADMIN}/business-hours", json=hours, headers=theirs).status_code == 200
    assert len(api.client.get(f"{ADMIN}/business-hours", headers=theirs).json()) == 1
    assert len(api.client.get(f"{ADMIN}/business-hours", headers=mine).json()) == 14
    assert api.client.patch(f"{ADMIN}/settings", json={"name": "Navalha 2"}, headers=theirs).status_code == 200
    assert api.client.get(f"{ADMIN}/settings", headers=mine).json()["name"] == "Barbearia"


def test_customer_cannot_touch_an_appointment_of_another_shop(api, admins, tomorrow):
    appointment = book(api, admins[0], tomorrow, "Ana", "Corte").json()["id"]
    olga = api.headers("olga@example.com", OTHER)
    path = f"/api/v1/appointments/{appointment}"
    assert api.client.delete(path, headers=olga).status_code == 404
    assert api.client.patch(path, json={"service_ids": [api.service("Platinado")]}, headers=olga).status_code == 404
    assert api.client.get("/api/v1/appointments/me", headers=olga).json() == []


def test_filter_covers_every_kind_of_query(api, other):
    first = UUID(str(api.sql("SELECT id FROM shops WHERE slug = 'barbearia'")[0][0]))
    ana = UUID(api.customer("Ana"))
    with Session(api.engine) as db:
        for statement in (select(User), select(User.full_name), select(func.count(User.id)), delete(BusinessHours)):
            with pytest.raises(MissingShopError):
                db.execute(statement)
        with pytest.raises(MissingShopError):
            db.get(User, ana)
        enter_shop(db, UUID(other))
        with pytest.raises(MissingShopError):
            enter_shop(db, first)
        assert db.get(User, ana) is None
        assert db.scalar(select(func.count(User.id))) == 2
        assert db.scalar(select(func.count()).select_from(User)) == 2
        assert db.scalar(select(func.count()).select_from(select(User.id).subquery())) == 2
        assert db.execute(update(Service).values(price_cents=1)).rowcount == 1
        assert db.execute(delete(BusinessHours)).rowcount == 14
        db.rollback()


def test_own_database_refuses_mixing_shops(api, other, tomorrow):
    first = UUID(str(api.sql("SELECT id FROM shops WHERE slug = 'barbearia'")[0][0]))
    with Session(api.engine) as db:
        enter_shop(db, UUID(other))
        db.add(SpecialDate(shop_id=first, date=tomorrow, is_closed=True))
        with pytest.raises(MissingShopError):
            db.flush()
        db.rollback()
        ana = UUID(api.customer("Ana"))
        times = {"start_time": "09:00", "end_time": "09:30", "total_price_cents": 1, "total_duration_minutes": 30}
        db.add(Appointment(customer_id=ana, created_by=ana, date=tomorrow, **times))
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
        assert db.scalar(select(func.count(AppointmentService.id))) == 0


@pytest.mark.parametrize(
    ("name", "slug"),
    [("Barbearia do João", "barbearia-do-joao"), ("  Navalha & Cia ", "navalha-cia"), ("Admin", "barbearia-admin"), ("É", "barbearia-e")],
)
def test_slug_from_name(name, slug):
    assert make_slug(name) == slug == make_slug(slug)


def test_period_only_changes_the_own_shop(api, admins, tomorrow):
    mine, theirs = admins
    period = {"date": tomorrow.isoformat(), "end_date": tomorrow.isoformat(), "is_closed": True}
    for headers in (mine, theirs, theirs):
        assert api.client.post(f"{ADMIN}/special-dates/period", json=period, headers=headers).status_code == 201
    interval = {"from": tomorrow.isoformat(), "to": tomorrow.isoformat()}
    assert api.client.delete(f"{ADMIN}/special-dates", params=interval, headers=theirs).status_code == 204
    assert api.client.get(f"{ADMIN}/special-dates", headers=theirs).json() == []
    assert len(api.client.get(f"{ADMIN}/special-dates", headers=mine).json()) == 1
