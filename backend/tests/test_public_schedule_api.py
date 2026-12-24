from datetime import timedelta
from uuid import uuid4

import pytest

from app import rate_limit

AVAILABILITY = "/api/v1/availability"


def book(api, name, day, start, service):
    response = api.client.post(
        "/api/v1/appointments",
        json={"date": str(day), "start_time": start, "service_ids": [api.service(service)], "notes": "segredo"},
        headers={**api.headers(f"{name.lower()}@example.com"), "Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 201, response.text
    return response.json()


def board(api, day, *names, **extra):
    params = {"date": str(day), "service_ids": [api.service(name) for name in names], **extra}
    response = api.client.get(AVAILABILITY, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_visitor_sees_free_and_occupied_times_without_customer_data(api, tomorrow):
    booked = book(api, "Ana", tomorrow, "09:00", "Barba")
    data = board(api, tomorrow)
    # O serviço mais curto (30 min) define o que conta como livre.
    assert data["duration_minutes"] == 30
    assert data["occupied_slots"] == ["09:00:00", "09:30:00"]
    assert {"08:30:00", "10:00:00", "11:30:00", "18:30:00"} <= set(data["slots"])
    assert "12:00:00" not in data["slots"] + data["occupied_slots"]
    assert set(data) == {"date", "duration_minutes", "slots", "occupied_slots", "partial_slots"}
    text = str(data)
    assert not any(secret in text for secret in ("Ana", "segredo", booked["id"], api.customer("Ana")))


def test_visitor_board_follows_the_chosen_service(api, tomorrow):
    book(api, "Ana", tomorrow, "09:00", "Corte")
    slots = board(api, tomorrow, "Barba")["slots"]
    assert "08:30:00" not in slots and "11:30:00" not in slots
    assert {"08:00:00", "09:30:00", "11:00:00"} <= set(slots)


def test_visitor_has_customer_limits(api, today, tomorrow):
    booked = book(api, "Ana", tomorrow, "09:00", "Corte")
    # O período para agendar é de 2 dias; e o visitante não escolhe duração nem ignora um atendimento.
    far = today + timedelta(days=40)
    assert board(api, far)["slots"] == board(api, far)["occupied_slots"] == []
    tricked = board(api, tomorrow, "Barba", duration_minutes=5, exclude_appointment_id=booked["id"])
    assert tricked["duration_minutes"] == 60
    assert "09:00:00" not in tricked["slots"]


def test_cancelled_time_is_free_again_for_visitors(api, tomorrow):
    booked = book(api, "Ana", tomorrow, "09:00", "Corte")
    assert "09:00:00" in board(api, tomorrow)["occupied_slots"]
    cancelled = api.client.delete(f"/api/v1/appointments/{booked['id']}", headers=api.headers("ana@example.com"))
    assert cancelled.status_code == 204
    assert "09:00:00" in board(api, tomorrow)["slots"]


def test_visitor_reads_catalog_and_rules_but_nothing_else(api, today):
    api.sql("UPDATE services SET is_active = false WHERE name = 'Combo'")
    services = api.client.get("/api/v1/services").json()
    assert [item["name"] for item in services] == ["Barba", "Corte"]
    assert api.client.get("/api/v1/booking-rules").json()["today"] == str(today)
    for path in ("appointments/me", "admin/appointments", "admin/services", "admin/customers", "auth/me"):
        assert api.client.get(f"/api/v1/{path}").status_code == 401, path
    assert api.client.post("/api/v1/appointments", json={}).status_code == 401


def test_board_without_active_services_is_empty(api, tomorrow):
    api.sql("UPDATE services SET is_active = false")
    data = board(api, tomorrow)
    assert (data["slots"], data["occupied_slots"]) == ([], [])


@pytest.mark.parametrize("path", ["services", "booking-rules", "availability"])
def test_expired_token_is_refused_so_the_app_can_renew_it(api, tomorrow, path):
    headers = {"Authorization": "Bearer vencido"}
    response = api.client.get(f"/api/v1/{path}", params={"date": str(tomorrow)}, headers=headers)
    assert response.status_code == 401


def test_visitors_are_limited_by_ip_and_customers_are_not(api, tomorrow, monkeypatch):
    monkeypatch.setattr(rate_limit.public_schedule_by_ip, "limit", 3)
    ana = api.headers("ana@example.com")
    params = {"date": str(tomorrow)}
    codes = [api.client.get(AVAILABILITY, params=params).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert api.client.get(AVAILABILITY, params=params, headers=ana).status_code == 200
