from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest

MINE = "/api/v1/appointments"
ADMIN = "/api/v1/admin/appointments"


@pytest.fixture
def ana(api):
    return api.headers("ana@example.com")


@pytest.fixture
def admin(api):
    return api.headers("admin@example.com")


def book(api, headers, day, start, service="Corte", key=None):
    return api.client.post(
        MINE,
        json={"date": str(day), "start_time": start, "service_ids": [api.service(service)]},
        headers={**headers, "Idempotency-Key": key or str(uuid4())},
    )


def admin_book(api, headers, day, start, customer="Ana", service="Corte", replace=()):
    return api.client.post(
        ADMIN,
        json={
            "customer_id": api.customer(customer),
            "date": str(day),
            "start_time": start,
            "service_ids": [api.service(service)],
            "replace_appointment_ids": list(replace),
        },
        headers=headers,
    )


def test_booking_returns_services_and_notifies(api, ana, tomorrow):
    response = book(api, ana, tomorrow, "09:00")
    assert response.status_code == 201
    assert response.json()["service_ids"] == [api.service("Corte")]
    assert response.json()["end_time"] == "09:30:00"
    assert api.emails == [("ana@example.com", "APPOINTMENT_CONFIRMED")]


def test_retry_with_same_key_does_not_duplicate(api, ana, tomorrow):
    first, second = (book(api, ana, tomorrow, "09:00", key="mesma") for _ in range(2))
    assert first.json() == second.json()
    assert len(api.client.get(f"{MINE}/me", headers=ana).json()) == 1
    assert len(api.emails) == 1


def test_only_one_of_many_concurrent_bookings_wins(api, tomorrow):
    people = [api.headers(f"{name}@example.com") for name in ("ana", "bruno", "carla")] * 2
    with ThreadPoolExecutor(6) as pool:
        codes = sorted(pool.map(lambda headers: book(api, headers, tomorrow, "09:00").status_code, people))
    assert codes == [201] + [409] * 5


def test_lunch_and_closing_time_are_respected(api, ana, tomorrow):
    assert book(api, ana, tomorrow, "11:30", "Barba").status_code == 409
    assert book(api, ana, tomorrow, "13:00").status_code == 409
    assert book(api, ana, tomorrow, "18:30", "Barba").status_code == 409


def test_lunch_break_is_configurable(api, ana, admin, tomorrow):
    def patch(**payload):
        return api.client.patch("/api/v1/admin/settings", json=payload, headers=admin)

    hours = [{"weekday": day, "start_time": "08:00", "end_time": "19:00"} for day in range(7)]
    assert api.client.put("/api/v1/admin/business-hours", json=hours, headers=admin).status_code == 200
    assert book(api, ana, tomorrow, "12:00").status_code == 409

    moved = patch(lunch_start="13:00", lunch_end="14:00")
    assert (moved.json()["lunch_start"], moved.json()["lunch_end"]) == ("13:00:00", "14:00:00")
    assert book(api, ana, tomorrow, "12:30", "Barba").status_code == 409
    assert book(api, ana, tomorrow, "12:00").status_code == 201
    assert admin_book(api, admin, tomorrow, "13:00").status_code == 409

    assert patch(lunch_start=None).status_code == 422
    assert patch(lunch_start="15:00").status_code == 422
    assert patch(name="Outro nome").json()["lunch_start"] == "13:00:00"

    assert patch(lunch_start=None, lunch_end=None).status_code == 200
    assert admin_book(api, admin, tomorrow, "13:00").status_code == 201


def test_only_admin_can_book_beyond_the_window(api, ana, admin, today):
    later = today + timedelta(days=10)
    assert book(api, ana, later, "09:00").status_code == 409
    assert admin_book(api, admin, later, "09:00").status_code == 201
    assert admin_book(api, admin, today - timedelta(days=1), "09:00").status_code == 409


def test_customer_cannot_touch_or_probe_other_appointments(api, ana, tomorrow):
    appointment_id = book(api, ana, tomorrow, "09:00").json()["id"]
    bruno = api.headers("bruno@example.com")
    assert api.client.delete(f"{MINE}/{appointment_id}", headers=bruno).status_code == 404
    edit = {"service_ids": [api.service("Barba")]}
    assert api.client.patch(f"{MINE}/{appointment_id}", json=edit, headers=bruno).status_code == 404
    params = {"date": str(tomorrow), "service_ids": api.service("Corte"), "exclude_appointment_id": appointment_id}
    assert "09:00:00" in api.client.get("/api/v1/availability", params=params, headers=ana).json()["slots"]
    assert "09:00:00" not in api.client.get("/api/v1/availability", params=params, headers=bruno).json()["slots"]


def test_replacement_warns_and_audits_the_replaced_customer(api, ana, admin, tomorrow):
    replaced = book(api, ana, tomorrow, "09:00").json()["id"]
    assert admin_book(api, admin, tomorrow, "09:00", "Bruno").status_code == 409
    api.emails.clear()
    assert admin_book(api, admin, tomorrow, "09:00", "Bruno", replace=[replaced]).status_code == 201
    assert api.emails == [
        ("ana@example.com", "APPOINTMENT_CANCELLED"),
        ("bruno@example.com", "APPOINTMENT_CONFIRMED"),
    ]
    assert api.sql("SELECT entity_id FROM audit_logs WHERE action='APPOINTMENT_REPLACED'") == [(replaced,)]


def test_failed_replacement_changes_nothing(api, ana, admin, tomorrow):
    first = book(api, ana, tomorrow, "09:00").json()["id"]
    assert admin_book(api, admin, tomorrow, "09:30", "Carla").status_code == 201
    api.emails.clear()
    assert admin_book(api, admin, tomorrow, "09:00", "Bruno", "Barba", [first]).status_code == 409
    assert api.sql("SELECT status::text FROM appointments WHERE id = :id", id=first) == [("CONFIRMED",)]
    assert api.emails == []


def test_reorder_validates_the_day_and_notifies(api, admin, tomorrow):
    def reorder(*ids):
        payload = {"date": str(tomorrow), "appointment_ids": ids}
        return api.client.post(f"{ADMIN}/reorder", json=payload, headers=admin)

    short = admin_book(api, admin, tomorrow, "11:30", "Ana").json()["id"]
    long = admin_book(api, admin, tomorrow, "09:00", "Bruno", "Barba").json()["id"]
    other = admin_book(api, admin, tomorrow, "14:00", "Carla", "Barba").json()["id"]
    api.emails.clear()
    assert reorder(short, long).status_code == 409  # 11:30–12:30 invade o almoço
    assert api.emails == []
    assert reorder(other, long).status_code == 200
    assert sorted(api.emails) == [
        ("bruno@example.com", "APPOINTMENT_RESCHEDULED"),
        ("carla@example.com", "APPOINTMENT_RESCHEDULED"),
    ]


def test_admin_reschedule_notifies_only_when_time_changes(api, admin, tomorrow):
    created = admin_book(api, admin, tomorrow, "09:00").json()
    api.emails.clear()
    payload = {"date": str(tomorrow), "start_time": "09:00", "service_ids": created["service_ids"], "notes": "oi"}
    url = f"{ADMIN}/{created['id']}"
    assert api.client.patch(url, json=payload, headers=admin).status_code == 200
    assert api.emails == []
    moved = api.client.patch(url, json={**payload, "start_time": "10:00"}, headers=admin)
    assert moved.json()["end_time"] == "10:30:00"
    assert api.emails == [("ana@example.com", "APPOINTMENT_RESCHEDULED")]


def test_status_transitions(api, admin, today, tomorrow):
    future = admin_book(api, admin, tomorrow, "09:00").json()["id"]
    assert api.client.patch(f"{ADMIN}/{future}/complete", headers=admin).status_code == 409
    assert api.client.patch(f"{ADMIN}/{future}/no-show", headers=admin).status_code == 409
    api.sql("UPDATE appointments SET date = :day", day=today - timedelta(days=1))
    assert api.client.get(ADMIN, headers=admin).json()[0]["possible_no_show"] is True
    assert api.client.patch(f"{ADMIN}/{future}/no-show", headers=admin).json()["status"] == "NO_SHOW"
    assert api.client.patch(f"{ADMIN}/{future}/complete", headers=admin).status_code == 409


def test_list_filters_and_dashboard_period(api, admin, today, tomorrow):
    admin_book(api, admin, tomorrow, "09:00", "Ana", "Corte")
    admin_book(api, admin, today + timedelta(days=5), "09:00", "Bruno", "Barba")
    params = {"from": str(today), "to": str(tomorrow)}
    listed = api.client.get(ADMIN, params=params, headers=admin).json()
    assert [(item["customer_name"], item["service_names"]) for item in listed] == [("Ana", ["Corte"])]
    newest = api.client.get(ADMIN, params={"order": "desc", "limit": 1}, headers=admin).json()
    assert [item["customer_name"] for item in newest] == ["Bruno"]
    dashboard = api.client.get(f"{ADMIN}/dashboard", params=params, headers=admin).json()
    assert dashboard["total_revenue_cents"] == 4000
    assert dashboard["popular_services"] == [{"name": "Corte", "bookings": 1, "revenue_cents": 4000}]
    assert dashboard["daily_bookings"] == [
        {"date": str(tomorrow), "bookings": 1, "completed": 0, "revenue_cents": 4000, "received_cents": 0}
    ]
    assert (dashboard["received_cents"], dashboard["customers"]) == (0, 1)


def test_customer_counter_grows_only_with_completed_appointments(api, admin, today, tomorrow):
    def counters():
        listed = api.client.get(ADMIN, headers=admin).json()
        return {(item["customer_name"], item["customer_completed_count"]) for item in listed}

    ids = [admin_book(api, admin, tomorrow, start).json()["id"] for start in ("09:00", "10:00", "11:00")]
    admin_book(api, admin, tomorrow, "15:00", "Bruno")
    assert counters() == {("Ana", 0), ("Bruno", 0)}
    api.sql("UPDATE appointments SET date = :day", day=today - timedelta(days=1))
    assert api.client.patch(f"{ADMIN}/{ids[0]}/complete", headers=admin).status_code == 200
    assert api.client.patch(f"{ADMIN}/{ids[1]}/complete", headers=admin).status_code == 200
    assert api.client.patch(f"{ADMIN}/{ids[2]}/no-show", headers=admin).status_code == 200
    assert counters() == {("Ana", 2), ("Bruno", 0)}
    # O total é do histórico inteiro, mesmo quando a lista traz um só atendimento.
    page = api.client.get(ADMIN, params={"limit": 1}, headers=admin).json()
    assert [item["customer_completed_count"] for item in page] == [2]


def test_booking_rules_follow_the_shop_settings(api, ana, admin, today):
    api.client.patch("/api/v1/admin/settings", json={"booking_window_days": 7}, headers=admin)
    rules = api.client.get("/api/v1/booking-rules", headers=ana).json()
    assert rules == {"today": str(today), "booking_window_days": 7, "min_cancellation_notice_minutes": 60}


def test_customer_list_can_hide_inactive(api, admin):
    api.sql("UPDATE users SET is_active = false WHERE full_name = 'Ana'")
    names = [
        item["full_name"]
        for item in api.client.get("/api/v1/admin/customers?is_active=true", headers=admin).json()
    ]
    assert sorted(names) == ["Bruno", "Carla"]


def test_listing_uses_a_constant_number_of_queries(api, admin, tomorrow):
    from sqlalchemy import event

    from app.db import engine

    counter = []
    event.listen(engine.sync_engine, "before_cursor_execute", lambda *_: counter.append(1))
    totals = []
    for start in ("08:00", "09:00", "10:00"):
        admin_book(api, admin, tomorrow, start)
        counter.clear()
        api.client.get(ADMIN, headers=admin)
        totals.append(len(counter))
    assert len(set(totals)) == 1


def test_schedule_configuration_is_validated(api, admin, tomorrow):
    special = "/api/v1/admin/special-dates"
    created = api.client.post(special, json={"date": str(tomorrow), "is_closed": True}, headers=admin).json()
    url = f"{special}/{created['id']}"
    assert api.client.patch(url, json={"custom_open_time": "09:00"}, headers=admin).status_code == 422
    assert api.client.get(special, headers=admin).status_code == 200
    fixed = {"is_closed": False, "custom_open_time": "09:00", "custom_close_time": "11:00"}
    assert api.client.patch(url, json=fixed, headers=admin).status_code == 200
    overlapping = [
        {"weekday": 0, "start_time": "08:00", "end_time": "12:00"},
        {"weekday": 0, "start_time": "11:00", "end_time": "13:00"},
    ]
    hours = "/api/v1/admin/business-hours"
    assert api.client.put(hours, json=overlapping, headers=admin).status_code == 422
    assert len(api.client.get(hours, headers=admin).json()) == 14


def availability(api, headers, day, *names, **extra):
    params = {"date": str(day), "service_ids": [api.service(name) for name in names], **extra}
    response = api.client.get("/api/v1/availability", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_admin_sets_duration_for_one_appointment(api, ana, admin, tomorrow):
    base = {"customer_id": api.customer("Ana"), "date": str(tomorrow), "service_ids": [api.service("Corte")]}

    def create(start, minutes):
        payload = {**base, "start_time": start, "duration_minutes": minutes}
        return api.client.post(ADMIN, json=payload, headers=admin)

    created = create("09:00", 60)
    assert created.status_code == 201
    assert (created.json()["end_time"], created.json()["total_duration_minutes"]) == ("10:00:00", 60)
    assert create("08:30", 60).status_code == 409
    assert create("11:30", 60).status_code == 409
    assert create("10:00", 0).status_code == 422
    assert "09:30:00" not in availability(api, ana, tomorrow, "Corte")["slots"]

    # Mover ou editar observações mantém o tempo combinado; trocar o serviço recalcula.
    url = f"{ADMIN}/{created.json()['id']}"
    moved = api.client.patch(url, json={**base, "start_time": "10:00"}, headers=admin)
    assert (moved.status_code, moved.json()["end_time"]) == (200, "11:00:00")
    mine = f"{MINE}/{created.json()['id']}"
    noted = api.client.patch(mine, json={"service_ids": base["service_ids"], "notes": "oi"}, headers=ana)
    assert (noted.status_code, noted.json()["total_duration_minutes"]) == (200, 60)
    shorter = api.client.patch(url, json={**base, "start_time": "10:00", "duration_minutes": 20}, headers=admin)
    assert (shorter.status_code, shorter.json()["end_time"]) == (200, "10:20:00")
    combo = {**base, "start_time": "10:00", "service_ids": [api.service("Combo")]}
    changed = api.client.patch(url, json=combo, headers=admin)
    assert (changed.status_code, changed.json()["total_duration_minutes"]) == (200, 90)


def test_customer_cannot_choose_duration(api, ana, tomorrow):
    assert availability(api, ana, tomorrow, "Barba", duration_minutes=10)["duration_minutes"] == 60
    payload = {
        "date": str(tomorrow),
        "start_time": "09:00",
        "service_ids": [api.service("Barba")],
        "duration_minutes": 10,
    }
    response = api.client.post(MINE, json=payload, headers={**ana, "Idempotency-Key": "k"})
    assert (response.status_code, response.json()["total_duration_minutes"]) == (201, 60)


def test_partial_slots_offer_only_the_free_time(api, ana, tomorrow):
    bruno = api.headers("bruno@example.com")
    assert book(api, bruno, tomorrow, "10:00").status_code == 201
    data = availability(api, ana, tomorrow, "Corte", "Barba")
    partial = {item["start_time"]: item["available_minutes"] for item in data["partial_slots"]}
    # 90 min pedidos: antes das 10h, antes do almoço (12h) e antes de fechar (19h).
    assert partial == {
        "09:00:00": 60, "09:30:00": 30, "11:00:00": 60, "11:30:00": 30, "18:00:00": 60, "18:30:00": 30,
    }
    assert not set(partial) & set(data["slots"])
    assert availability(api, ana, tomorrow, "Barba")["partial_slots"] == []
    assert book(api, ana, tomorrow, "09:30", "Barba").status_code == 409
    assert book(api, ana, tomorrow, "09:30", "Corte").status_code == 201


def test_period_closes_every_day_and_lists_affected_customers(api, ana, admin, tomorrow):
    schedule = "/api/v1/admin"
    base = {"customer_id": api.customer("Ana"), "service_ids": [api.service("Corte")]}
    after = tomorrow + timedelta(days=1)
    for day, start in ((tomorrow, "09:00"), (tomorrow, "15:00"), (after, "09:00")):
        assert api.client.post(ADMIN, json={**base, "date": str(day), "start_time": start}, headers=admin).status_code == 201

    def conflicts():
        response = api.client.get(f"{schedule}/schedule-conflicts", headers=admin)
        assert response.status_code == 200, response.text
        return [(item["date"], item["start_time"][:5]) for item in response.json()]

    assert conflicts() == []
    block = {"date": str(tomorrow), "start_time": "14:30", "end_time": "15:10"}
    assert api.client.post(f"{schedule}/blocked-slots", json=block, headers=admin).status_code == 201
    assert conflicts() == [(str(tomorrow), "15:00")]

    # O dia já tinha outra exceção: o período a substitui.
    short = {"date": str(tomorrow), "is_closed": False, "custom_open_time": "10:00", "custom_close_time": "19:00"}
    assert api.client.post(f"{schedule}/special-dates", json=short, headers=admin).status_code == 201
    assert len(conflicts()) == 2
    end = tomorrow + timedelta(days=9)
    period = {"date": str(tomorrow), "end_date": str(end), "is_closed": True, "label": "Recesso"}
    created = api.client.post(f"{schedule}/special-dates/period", json=period, headers=admin)
    assert created.status_code == 201, created.text
    assert len(created.json()) == 10
    assert conflicts() == [(str(tomorrow), "09:00"), (str(tomorrow), "15:00"), (str(after), "09:00")]
    assert availability(api, ana, after, "Corte")["slots"] == []

    first = api.client.get(f"{schedule}/schedule-conflicts", headers=admin).json()[0]
    assert first["customer_name"] == "Ana"
    cancelled = api.client.patch(f"{ADMIN}/{first['id']}/cancel", json={"reason": "Recesso"}, headers=admin)
    assert cancelled.status_code == 200, cancelled.text
    assert len(conflicts()) == 2

    dates = {"from": str(after), "to": str(end)}
    assert api.client.delete(f"{schedule}/special-dates", params=dates, headers=admin).status_code == 204
    assert [row["date"] for row in api.client.get(f"{schedule}/special-dates", headers=admin).json()] == [str(tomorrow)]
    assert api.client.get(f"{schedule}/schedule-conflicts", headers=ana).status_code == 403


def test_period_limits(api, admin, tomorrow):
    url = "/api/v1/admin/special-dates/period"
    for end in (tomorrow - timedelta(days=1), tomorrow + timedelta(days=90)):
        payload = {"date": str(tomorrow), "end_date": str(end), "is_closed": True}
        assert api.client.post(url, json=payload, headers=admin).status_code == 422


def test_barber_writes_the_whatsapp_messages(api, admin):
    url = "/api/v1/admin/settings"
    assert api.client.get(url, headers=admin).json()["reminder_message"] is None
    saved = api.client.patch(url, json={"reminder_message": " Oi, {cliente}!\nTe espero. "}, headers=admin).json()
    assert saved["reminder_message"] == "Oi, {cliente}!\nTe espero."
    assert saved["cancellation_message"] is None
    assert api.client.patch(url, json={"reminder_message": "  "}, headers=admin).json()["reminder_message"] is None
    assert api.client.patch(url, json={"cancellation_message": "x" * 601}, headers=admin).status_code == 422
