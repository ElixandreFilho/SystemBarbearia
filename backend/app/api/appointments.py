from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from html import escape
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import case, delete, distinct, func, select
from sqlalchemy.exc import IntegrityError

from app.audit import record_audit
from app.dependencies import DbSession, get_current_user, require_role
from app.models import (
    Appointment,
    AppointmentService,
    AppointmentStatus,
    BarbershopSettings,
    IdempotencyRecord,
    Service,
    User,
    UserRole,
)
from app.notifications import SendBeforeResponseRoute, deliver_email
from app.schedule.availability import MAX_CONCURRENT_APPOINTMENTS, TimeInterval, max_concurrent_overlaps
from app.schedule.booking import (
    ACTIVE_STATUSES,
    add_minutes,
    build_service_items,
    compute_availability,
    fits_open_windows,
    load_active_services,
    load_open_windows,
    load_shop_settings,
    lock_schedule,
)
from app.schemas import (
    AdminAppointmentCreate,
    AdminAppointmentReorder,
    AdminAppointmentResponse,
    AdminAppointmentUpdate,
    AdminDashboardResponse,
    AppointmentCreate,
    AppointmentResponse,
    AppointmentUpdate,
    CancelAppointmentRequest,
)

router = APIRouter(prefix="/api/v1/appointments", tags=["appointments"], route_class=SendBeforeResponseRoute)
admin_router = APIRouter(
    prefix="/api/v1/admin/appointments", tags=["admin-appointments"], route_class=SendBeforeResponseRoute
)
AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]
CurrentUser = Annotated[User, Depends(get_current_user)]


def appointment_email_html(shop_name: str, customer_name: str, appointment: Appointment, message: str) -> str:
    return f"""<div style=\"font-family:Arial,sans-serif;line-height:1.6;color:#0F1B2E\">
      <h2>{escape(shop_name)}</h2>
      <p>Olá, {escape(customer_name)}.</p>
      <p>{escape(message)}</p>
      <p><strong>Data:</strong> {appointment.date.strftime('%d/%m/%Y')}<br>
      <strong>Horário:</strong> {appointment.start_time.strftime('%H:%M')}<br>
      <strong>Duração:</strong> {appointment.total_duration_minutes} minutos</p>
      <p>Até breve!</p>
    </div>"""


EMAIL_SUBJECTS = {
    "APPOINTMENT_CONFIRMED": "Agendamento confirmado",
    "APPOINTMENT_CANCELLED": "Agendamento cancelado",
    "APPOINTMENT_RESCHEDULED": "Agendamento remarcado",
}


async def notify(
    db: DbSession,
    background: BackgroundTasks,
    customer: User | None,
    appointment: Appointment,
    event: str,
    message: str,
) -> None:
    """Agenda o aviso ao cliente. Chame somente depois do commit."""
    if customer is None or not customer.email:
        return
    shop_name = (await load_shop_settings(db)).name
    background.add_task(
        deliver_email,
        customer.email,
        event,
        f"{EMAIL_SUBJECTS[event]} | {shop_name}",
        appointment_email_html(shop_name, customer.full_name, appointment, message),
        {"appointment_id": str(appointment.id)},
    )


async def load_customers(db: DbSession, appointments: Iterable[Appointment]) -> dict[UUID, User]:
    customer_ids = {item.customer_id for item in appointments}
    return {user.id: user for user in await db.scalars(select(User).where(User.id.in_(customer_ids)))}


async def load_service_refs(db: DbSession, appointments: Iterable[Appointment]) -> dict[UUID, list[tuple[UUID, str]]]:
    rows = await db.execute(
        select(AppointmentService.appointment_id, Service.id, Service.name)
        .join(Service, Service.id == AppointmentService.service_id)
        .where(AppointmentService.appointment_id.in_([item.id for item in appointments]))
        .order_by(Service.name)
    )
    refs: dict[UUID, list[tuple[UUID, str]]] = defaultdict(list)
    for appointment_id, service_id, name in rows:
        refs[appointment_id].append((service_id, name))
    return refs


async def customer_responses(db: DbSession, appointments: Sequence[Appointment]) -> list[AppointmentResponse]:
    refs = await load_service_refs(db, appointments)
    return [
        AppointmentResponse.model_validate(item).model_copy(
            update={"service_ids": [service_id for service_id, _ in refs[item.id]]}
        )
        for item in appointments
    ]


def is_possible_no_show(appointment: Appointment, settings: BarbershopSettings) -> bool:
    zone = ZoneInfo(settings.timezone)
    end = datetime.combine(appointment.date, appointment.end_time, tzinfo=zone)
    grace = timedelta(minutes=settings.no_show_grace_minutes)
    return appointment.status == AppointmentStatus.CONFIRMED and end + grace <= datetime.now(zone)


async def count_completed(db: DbSession, appointments: Iterable[Appointment]) -> dict[UUID, int]:
    """Quantos atendimentos cada cliente já concluiu, em todo o histórico."""
    rows = await db.execute(
        select(Appointment.customer_id, func.count(Appointment.id))
        .where(
            Appointment.customer_id.in_({item.customer_id for item in appointments}),
            Appointment.status == AppointmentStatus.COMPLETED,
        )
        .group_by(Appointment.customer_id)
    )
    return {customer_id: count for customer_id, count in rows}


async def admin_responses(db: DbSession, appointments: Sequence[Appointment]) -> list[AdminAppointmentResponse]:
    settings = await load_shop_settings(db)
    customers = await load_customers(db, appointments)
    completed = await count_completed(db, appointments)
    names = {
        appointment_id: [name for _, name in refs]
        for appointment_id, refs in (await load_service_refs(db, appointments)).items()
    }
    return [
        AdminAppointmentResponse(
            **base.model_dump(),
            customer_name=customers[item.customer_id].full_name if item.customer_id in customers else "Cliente removido",
            customer_phone=customers[item.customer_id].phone if item.customer_id in customers else None,
            customer_avatar_id=customers[item.customer_id].avatar_id if item.customer_id in customers else None,
            customer_completed_count=completed.get(item.customer_id, 0),
            service_names=names.get(item.id, []),
            possible_no_show=is_possible_no_show(item, settings),
        )
        for item, base in zip(appointments, await customer_responses(db, appointments), strict=True)
    ]


async def find_customer_overlap(
    db: DbSession,
    customer_id: UUID,
    target_date: date,
    start_time: time,
    end_time: time,
    exclude_appointment_id: UUID | None = None,
) -> bool:
    query = select(Appointment.id).where(
        Appointment.customer_id == customer_id,
        Appointment.date == target_date,
        Appointment.status.in_(ACTIVE_STATUSES),
        Appointment.start_time < end_time,
        Appointment.end_time > start_time,
    )
    if exclude_appointment_id:
        query = query.where(Appointment.id != exclude_appointment_id)
    return await db.scalar(query.limit(1)) is not None


async def lock_appointment(db: DbSession, appointment_id: UUID) -> Appointment:
    """Lê com trava de linha, para que duas mudanças de status não partam do mesmo estado."""
    appointment = await db.scalar(
        select(Appointment)
        .where(Appointment.id == appointment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if appointment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="agendamento não encontrado")
    return appointment


def require_active(appointment: Appointment, action: str) -> None:
    if appointment.status not in ACTIVE_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"agendamento não pode ser {action}")


async def load_active_customer(db: DbSession, customer_id: UUID) -> User:
    customer = await db.scalar(
        select(User).where(User.id == customer_id, User.role == UserRole.CUSTOMER, User.is_active.is_(True))
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="cliente não encontrado")
    return customer


async def create_confirmed_appointment(
    db: DbSession,
    *,
    customer: User,
    actor: User,
    payload: AppointmentCreate,
    services: Sequence[Service],
    overlap_message: str,
    duration_minutes: int | None = None,
) -> Appointment:
    """Valida e grava a reserva. Exige que a trava do dia já esteja com a transação."""
    availability = await compute_availability(
        db,
        payload.date,
        services,
        enforce_window=actor.role != UserRole.ADMIN,
        duration_minutes=duration_minutes,
    )
    if payload.start_time not in availability.slots:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="horário não está mais disponível")
    duration = availability.duration_minutes
    end_time = add_minutes(payload.date, payload.start_time, duration)
    if await find_customer_overlap(db, customer.id, payload.date, payload.start_time, end_time):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=overlap_message)
    appointment = Appointment(
        customer_id=customer.id,
        date=payload.date,
        start_time=payload.start_time,
        end_time=end_time,
        status=AppointmentStatus.CONFIRMED,
        total_price_cents=sum(service.price_cents for service in services),
        total_duration_minutes=duration,
        notes=payload.notes,
        created_by=actor.id,
    )
    db.add(appointment)
    await db.flush()
    db.add_all(build_service_items(appointment.id, services))
    return appointment


async def resolve_duration(
    db: DbSession, appointment: Appointment, services: Sequence[Service], requested: int | None = None
) -> int:
    """Mantém o tempo combinado pelo barbeiro enquanto os serviços forem os mesmos."""
    if requested:
        return requested
    current = await db.scalars(
        select(AppointmentService.service_id).where(AppointmentService.appointment_id == appointment.id)
    )
    if set(current) == {service.id for service in services}:
        return appointment.total_duration_minutes
    return sum(service.duration_minutes for service in services)


async def replace_services(db: DbSession, appointment: Appointment, services: Sequence[Service]) -> None:
    await db.execute(delete(AppointmentService).where(AppointmentService.appointment_id == appointment.id))
    db.add_all(build_service_items(appointment.id, services))


async def find_idempotent_appointment(db: DbSession, user: User, key: str) -> Appointment | None:
    return await db.scalar(
        select(Appointment)
        .join(IdempotencyRecord, IdempotencyRecord.appointment_id == Appointment.id)
        .where(IdempotencyRecord.user_id == user.id, IdempotencyRecord.key == key)
    )


@router.post("", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
async def create_appointment(
    payload: AppointmentCreate,
    user: CurrentUser,
    db: DbSession,
    background: BackgroundTasks,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> AppointmentResponse:
    if not idempotency_key:
        raise HTTPException(status_code=400, detail="Idempotency-Key é obrigatório")
    if len(idempotency_key) > 100:
        raise HTTPException(status_code=400, detail="Idempotency-Key inválido")

    await lock_schedule(db, payload.date)
    existing = await find_idempotent_appointment(db, user, idempotency_key)
    if existing:
        return (await customer_responses(db, [existing]))[0]

    services = await load_active_services(db, payload.service_ids)
    appointment = await create_confirmed_appointment(
        db,
        customer=user,
        actor=user,
        payload=payload,
        services=services,
        overlap_message="você já possui um agendamento nesse intervalo",
    )
    db.add(IdempotencyRecord(user_id=user.id, key=idempotency_key, appointment_id=appointment.id))
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="requisição duplicada ou inválida") from exc
    await notify(db, background, user, appointment, "APPOINTMENT_CONFIRMED", "Seu horário foi confirmado com sucesso.")
    return (await customer_responses(db, [appointment]))[0]


@router.get("/me", response_model=list[AppointmentResponse])
async def list_my_appointments(
    user: CurrentUser,
    db: DbSession,
    target_date: date | None = Query(default=None, alias="date"),
    appointment_status: AppointmentStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=200, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[AppointmentResponse]:
    query = (
        select(Appointment)
        .where(Appointment.customer_id == user.id)
        .order_by(Appointment.date.desc(), Appointment.start_time.desc(), Appointment.id)
    )
    if target_date:
        query = query.where(Appointment.date == target_date)
    if appointment_status:
        query = query.where(Appointment.status == appointment_status)
    return await customer_responses(db, list(await db.scalars(query.limit(limit).offset(offset))))


@router.delete("/{appointment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_my_appointment(
    appointment_id: UUID, user: CurrentUser, db: DbSession, background: BackgroundTasks
) -> None:
    appointment = await lock_appointment(db, appointment_id)
    if appointment.customer_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="agendamento não encontrado")
    require_active(appointment, "cancelado")
    settings = await load_shop_settings(db)
    zone = ZoneInfo(settings.timezone)
    start = datetime.combine(appointment.date, appointment.start_time, tzinfo=zone)
    if start - datetime.now(zone) < timedelta(minutes=settings.min_cancellation_notice_minutes):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="o prazo mínimo para cancelamento foi ultrapassado"
        )
    appointment.status = AppointmentStatus.CANCELLED
    appointment.cancelled_at = datetime.now(UTC)
    appointment.cancelled_by = user.id
    await db.commit()
    await notify(db, background, user, appointment, "APPOINTMENT_CANCELLED", "Seu agendamento foi cancelado.")


@router.patch("/{appointment_id}", response_model=AppointmentResponse)
async def update_my_appointment(
    appointment_id: UUID, payload: AppointmentUpdate, user: CurrentUser, db: DbSession
) -> AppointmentResponse:
    original = await db.get(Appointment, appointment_id)
    if original is None or original.customer_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="agendamento não encontrado")
    locked_date = original.date
    await lock_schedule(db, locked_date)
    appointment = await lock_appointment(db, appointment_id)
    if appointment.date != locked_date or appointment.customer_id != user.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="o agendamento mudou; atualize a página")
    require_active(appointment, "editado")

    services = await load_active_services(db, payload.service_ids)
    duration = await resolve_duration(db, appointment, services)
    availability = await compute_availability(
        db,
        appointment.date,
        services,
        enforce_window=True,
        exclude_appointment_id=appointment.id,
        duration_minutes=duration,
    )
    if appointment.start_time not in availability.slots:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="os serviços não cabem nesse horário; combine com o barbeiro")
    end_time = add_minutes(appointment.date, appointment.start_time, duration)
    if await find_customer_overlap(
        db, user.id, appointment.date, appointment.start_time, end_time, exclude_appointment_id=appointment.id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="você já possui um agendamento nesse intervalo"
        )

    await replace_services(db, appointment, services)
    appointment.end_time = end_time
    appointment.total_price_cents = sum(service.price_cents for service in services)
    appointment.total_duration_minutes = duration
    appointment.notes = payload.notes
    await db.commit()
    return (await customer_responses(db, [appointment]))[0]


@admin_router.get("", response_model=list[AdminAppointmentResponse])
async def list_admin_appointments(
    _: AdminUser,
    db: DbSession,
    target_date: date | None = Query(default=None, alias="date"),
    start_date: date | None = Query(default=None, alias="from"),
    end_date: date | None = Query(default=None, alias="to"),
    appointment_status: AppointmentStatus | None = Query(default=None, alias="status"),
    order: str = Query(default="asc", pattern="^(asc|desc)$"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[AdminAppointmentResponse]:
    columns = (Appointment.date, Appointment.start_time, Appointment.id)
    query = select(Appointment).order_by(*(column.desc() if order == "desc" else column for column in columns))
    if target_date:
        query = query.where(Appointment.date == target_date)
    if start_date:
        query = query.where(Appointment.date >= start_date)
    if end_date:
        query = query.where(Appointment.date <= end_date)
    if appointment_status:
        query = query.where(Appointment.status == appointment_status)
    return await admin_responses(db, list(await db.scalars(query.limit(limit).offset(offset))))


@admin_router.post("", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
async def create_admin_appointment(
    payload: AdminAppointmentCreate, request: Request, admin: AdminUser, db: DbSession, background: BackgroundTasks
) -> AppointmentResponse:
    customer = await load_active_customer(db, payload.customer_id)
    await lock_schedule(db, payload.date)
    services = await load_active_services(db, payload.service_ids)
    end_time = add_minutes(payload.date, payload.start_time, payload.duration_minutes or sum(item.duration_minutes for item in services))

    replacements: list[Appointment] = []
    replacement_ids = set(payload.replace_appointment_ids)
    if replacement_ids:
        replacements = list(
            await db.scalars(
                select(Appointment)
                .where(
                    Appointment.date == payload.date,
                    Appointment.id.in_(replacement_ids),
                    Appointment.status.in_(ACTIVE_STATUSES),
                )
                .with_for_update()
            )
        )
        if len(replacements) != len(replacement_ids):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="o agendamento a substituir não está mais ativo"
            )
        if any(item.start_time >= end_time or item.end_time <= payload.start_time for item in replacements):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="o agendamento a substituir não ocupa esse intervalo"
            )
        for item in replacements:
            item.status = AppointmentStatus.CANCELLED
            item.cancelled_at = datetime.now(UTC)
            item.cancelled_by = admin.id
            item.cancellation_reason = "Substituído pela barbearia."
        await db.flush()

    appointment = await create_confirmed_appointment(
        db,
        customer=customer,
        actor=admin,
        payload=payload,
        services=services,
        overlap_message="este cliente já possui um agendamento nesse intervalo",
        duration_minutes=payload.duration_minutes,
    )
    for item in replacements:
        record_audit(
            db, request, admin.id, "APPOINTMENT_REPLACED", "Appointment", str(item.id), {"replaced_by": appointment.id}
        )
    record_audit(
        db,
        request,
        admin.id,
        "APPOINTMENT_CREATED_FOR_CUSTOMER",
        "Appointment",
        str(appointment.id),
        {"customer_id": customer.id},
    )
    await db.commit()

    replaced_customers = await load_customers(db, replacements)
    for item in replacements:
        await notify(
            db,
            background,
            replaced_customers.get(item.customer_id),
            item,
            "APPOINTMENT_CANCELLED",
            "A barbearia precisou cancelar este horário. Entre em contato ou escolha um novo horário.",
        )
    await notify(
        db, background, customer, appointment, "APPOINTMENT_CONFIRMED", "Seu horário foi confirmado pela barbearia."
    )
    return (await customer_responses(db, [appointment]))[0]


@admin_router.patch("/{appointment_id}", response_model=AppointmentResponse)
async def update_admin_appointment(
    appointment_id: UUID,
    payload: AdminAppointmentUpdate,
    request: Request,
    admin: AdminUser,
    db: DbSession,
    background: BackgroundTasks,
) -> AppointmentResponse:
    original = await db.get(Appointment, appointment_id)
    if original is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="agendamento não encontrado")
    await lock_schedule(db, original.date, payload.date)
    appointment = await lock_appointment(db, appointment_id)
    require_active(appointment, "editado")
    previous = (appointment.customer_id, appointment.date, appointment.start_time)
    customer = await load_active_customer(db, payload.customer_id or appointment.customer_id)

    services = await load_active_services(db, payload.service_ids)
    duration = await resolve_duration(db, appointment, services, payload.duration_minutes)
    end_time = add_minutes(payload.date, payload.start_time, duration)
    keeps_interval = previous[1:] == (payload.date, payload.start_time) and end_time == appointment.end_time
    # Trocar só cliente ou observação não pode falhar porque o horário já começou.
    if not keeps_interval:
        availability = await compute_availability(
            db,
            payload.date,
            services,
            enforce_window=False,
            exclude_appointment_id=appointment.id,
            duration_minutes=duration,
        )
        if payload.start_time not in availability.slots:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="horário não está mais disponível")

    appointment.customer_id = customer.id
    appointment.date = payload.date
    appointment.start_time = payload.start_time
    appointment.end_time = end_time
    appointment.total_duration_minutes = duration
    appointment.total_price_cents = sum(service.price_cents for service in services)
    appointment.notes = payload.notes
    await replace_services(db, appointment, services)
    record_audit(db, request, admin.id, "APPOINTMENT_UPDATED_BY_ADMIN", "Appointment", str(appointment.id))
    await db.commit()

    if previous[0] != customer.id:
        await notify(
            db,
            background,
            await db.get(User, previous[0]),
            Appointment(
                id=appointment.id, date=previous[1], start_time=previous[2], total_duration_minutes=duration
            ),
            "APPOINTMENT_CANCELLED",
            "Seu agendamento foi cancelado pela barbearia.",
        )
        await notify(
            db, background, customer, appointment, "APPOINTMENT_CONFIRMED", "Seu horário foi confirmado pela barbearia."
        )
    elif previous[1:] != (appointment.date, appointment.start_time):
        await notify(
            db,
            background,
            customer,
            appointment,
            "APPOINTMENT_RESCHEDULED",
            "Seu horário foi remarcado pela barbearia.",
        )
    return (await customer_responses(db, [appointment]))[0]


@admin_router.post("/reorder", response_model=list[AdminAppointmentResponse])
async def reorder_admin_appointments(
    payload: AdminAppointmentReorder, request: Request, admin: AdminUser, db: DbSession, background: BackgroundTasks
) -> list[AdminAppointmentResponse]:
    """Move active appointments between their existing start slots atomically."""
    await lock_schedule(db, payload.date)
    selected = list(
        await db.scalars(
            select(Appointment)
            .where(Appointment.date == payload.date, Appointment.id.in_(payload.appointment_ids))
            .with_for_update()
        )
    )
    selected_by_id = {item.id: item for item in selected}
    if len(selected) != len(payload.appointment_ids) or any(item.status not in ACTIVE_STATUSES for item in selected):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="apenas agendamentos pendentes ou confirmados podem ser reorganizados",
        )

    windows = await load_open_windows(db, payload.date)
    slots = sorted(item.start_time for item in selected)
    moved: list[Appointment] = []
    for item_id, start_time in zip(payload.appointment_ids, slots, strict=True):
        appointment = selected_by_id[item_id]
        if appointment.start_time == start_time:
            continue
        appointment.start_time = start_time
        appointment.end_time = add_minutes(payload.date, start_time, appointment.total_duration_minutes)
        if not fits_open_windows(TimeInterval(appointment.start_time, appointment.end_time), windows):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="a nova ordem deixa um atendimento fora do horário de funcionamento ou sobre o almoço",
            )
        moved.append(appointment)

    await db.flush()
    all_active = list(
        await db.scalars(
            select(Appointment).where(Appointment.date == payload.date, Appointment.status.in_(ACTIVE_STATUSES))
        )
    )
    for appointment in moved:
        candidate = TimeInterval(appointment.start_time, appointment.end_time)
        others = [TimeInterval(item.start_time, item.end_time) for item in all_active if item.id != appointment.id]
        if max_concurrent_overlaps(candidate, others) >= MAX_CONCURRENT_APPOINTMENTS:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="a nova ordem faz dois atendimentos se sobreporem"
            )

    record_audit(
        db,
        request,
        admin.id,
        "APPOINTMENTS_REORDERED",
        "Appointment",
        str(payload.date),
        {"appointment_ids": [str(item_id) for item_id in payload.appointment_ids]},
    )
    await db.commit()
    customers = await load_customers(db, moved)
    for appointment in moved:
        await notify(
            db,
            background,
            customers.get(appointment.customer_id),
            appointment,
            "APPOINTMENT_RESCHEDULED",
            "Seu horário foi remarcado pela barbearia.",
        )
    return await admin_responses(db, sorted(selected, key=lambda item: item.start_time))


@admin_router.get("/dashboard", response_model=AdminDashboardResponse)
async def admin_dashboard(
    _: AdminUser,
    db: DbSession,
    start_date: date | None = Query(default=None, alias="from"),
    end_date: date | None = Query(default=None, alias="to"),
) -> dict:
    period = []
    if start_date:
        period.append(Appointment.date >= start_date)
    if end_date:
        period.append(Appointment.date <= end_date)
    not_cancelled = Appointment.status != AppointmentStatus.CANCELLED

    def count_status(value: AppointmentStatus):
        return func.count(case((Appointment.status == value, 1)))

    earns = Appointment.status.not_in((AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW))

    def revenue_of(column):
        return func.coalesce(func.sum(case((earns, column), else_=0)), 0)

    received = func.coalesce(
        func.sum(case((Appointment.status == AppointmentStatus.COMPLETED, Appointment.total_price_cents), else_=0)), 0
    )
    total, confirmed, completed, cancelled, no_show, revenue, received_total, customers = (
        await db.execute(
            select(
                func.count(case((not_cancelled, 1))),
                count_status(AppointmentStatus.CONFIRMED),
                count_status(AppointmentStatus.COMPLETED),
                count_status(AppointmentStatus.CANCELLED),
                count_status(AppointmentStatus.NO_SHOW),
                revenue_of(Appointment.total_price_cents),
                received,
                func.count(distinct(case((not_cancelled, Appointment.customer_id)))),
            ).where(*period)
        )
    ).one()
    bookings = func.count(AppointmentService.id)
    popular = await db.execute(
        select(Service.name, bookings, revenue_of(AppointmentService.price_cents_snapshot))
        .join(AppointmentService, AppointmentService.service_id == Service.id)
        .join(Appointment, Appointment.id == AppointmentService.appointment_id)
        .where(not_cancelled, *period)
        .group_by(Service.name)
        .order_by(bookings.desc(), Service.name)
        .limit(5)
    )
    daily = await db.execute(
        select(
            Appointment.date,
            func.count(Appointment.id),
            count_status(AppointmentStatus.COMPLETED),
            revenue_of(Appointment.total_price_cents),
            received,
        )
        .where(not_cancelled, *period)
        .group_by(Appointment.date)
        .order_by(Appointment.date)
    )
    return {
        "total_appointments": total,
        "confirmed_appointments": confirmed,
        "completed_appointments": completed,
        "cancelled_appointments": cancelled,
        "no_show_appointments": no_show,
        "total_revenue_cents": revenue,
        "received_cents": received_total,
        "customers": customers,
        "popular_services": [
            {"name": name, "bookings": count, "revenue_cents": cents} for name, count, cents in popular
        ],
        "daily_bookings": [
            {"date": day, "bookings": count, "completed": done, "revenue_cents": cents, "received_cents": paid}
            for day, count, done, cents, paid in daily
        ],
    }


@admin_router.delete("/{appointment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cancelled_appointment(
    appointment_id: UUID, request: Request, admin: AdminUser, db: DbSession
) -> None:
    appointment = await lock_appointment(db, appointment_id)
    if appointment.status != AppointmentStatus.CANCELLED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="apenas agendamentos cancelados podem ser excluídos"
        )
    record_audit(db, request, admin.id, "APPOINTMENT_DELETED", "Appointment", str(appointment.id))
    await db.delete(appointment)
    await db.commit()


@admin_router.patch("/{appointment_id}/cancel", response_model=AppointmentResponse)
async def admin_cancel_appointment(
    appointment_id: UUID,
    payload: CancelAppointmentRequest,
    request: Request,
    admin: AdminUser,
    db: DbSession,
    background: BackgroundTasks,
) -> AppointmentResponse:
    appointment = await lock_appointment(db, appointment_id)
    require_active(appointment, "cancelado")
    appointment.status = AppointmentStatus.CANCELLED
    appointment.cancelled_at = datetime.now(UTC)
    appointment.cancelled_by = admin.id
    appointment.cancellation_reason = payload.reason
    record_audit(
        db, request, admin.id, "APPOINTMENT_CANCELLED", "Appointment", str(appointment.id), {"reason": payload.reason}
    )
    customer = await db.get(User, appointment.customer_id)
    await db.commit()
    await notify(
        db, background, customer, appointment, "APPOINTMENT_CANCELLED", "Seu agendamento foi cancelado pela barbearia."
    )
    return (await customer_responses(db, [appointment]))[0]


@admin_router.patch("/{appointment_id}/complete", response_model=AppointmentResponse)
async def complete_appointment(
    appointment_id: UUID, request: Request, admin: AdminUser, db: DbSession
) -> AppointmentResponse:
    appointment = await lock_appointment(db, appointment_id)
    if appointment.status != AppointmentStatus.CONFIRMED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="apenas agendamentos confirmados podem ser concluídos"
        )
    settings = await load_shop_settings(db)
    if appointment.date > datetime.now(ZoneInfo(settings.timezone)).date():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="não é possível concluir um agendamento de uma data futura"
        )
    appointment.status = AppointmentStatus.COMPLETED
    record_audit(db, request, admin.id, "APPOINTMENT_COMPLETED", "Appointment", str(appointment.id))
    await db.commit()
    return (await customer_responses(db, [appointment]))[0]


@admin_router.patch("/{appointment_id}/no-show", response_model=AppointmentResponse)
async def mark_no_show(
    appointment_id: UUID, request: Request, admin: AdminUser, db: DbSession
) -> AppointmentResponse:
    appointment = await lock_appointment(db, appointment_id)
    if appointment.status != AppointmentStatus.CONFIRMED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="apenas agendamentos confirmados podem ser marcados como não compareceu",
        )
    if not is_possible_no_show(appointment, await load_shop_settings(db)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="o horário ainda não ultrapassou a tolerância de atraso"
        )
    appointment.status = AppointmentStatus.NO_SHOW
    record_audit(db, request, admin.id, "APPOINTMENT_NO_SHOW", "Appointment", str(appointment.id))
    await db.commit()
    return (await customer_responses(db, [appointment]))[0]
