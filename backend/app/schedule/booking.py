"""Consultas e regras de agenda compartilhadas pelas rotas de cliente e administrador."""
import hashlib
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import (
    Appointment,
    AppointmentService,
    AppointmentStatus,
    BarbershopSettings,
    BlockedSlot,
    BusinessHours,
    Service,
    SpecialDate,
)
from app.schedule.availability import (
    MAX_CONCURRENT_APPOINTMENTS,
    TimeInterval,
    free_minutes_from,
    generate_candidate_slots,
    max_concurrent_overlaps,
    subtract_intervals,
)
from app.schemas import AvailabilityResponse, PartialSlotResponse
from app.shops import current_shop_id

ACTIVE_STATUSES = (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED)


async def lock_schedule(db: AsyncSession, *dates: date) -> None:
    """Serializa escritas por barbearia e dia. A ordem fixa evita deadlock ao mover entre datas."""
    for target_date in sorted(set(dates)):
        digest = hashlib.sha256(f"{current_shop_id(db)}|{target_date.isoformat()}".encode()).digest()
        key = int.from_bytes(digest[:8], byteorder="big", signed=True)
        await db.execute(select(func.pg_advisory_xact_lock(key)))


async def load_shop_settings(db: AsyncSession) -> BarbershopSettings:
    settings = await db.get(BarbershopSettings, current_shop_id(db))
    if settings is not None:
        return settings
    return BarbershopSettings(
        name="Barbearia",
        timezone=get_settings().barbershop_timezone,
        booking_window_days=6,
        min_cancellation_notice_minutes=60,
        no_show_grace_minutes=30,
        slot_granularity_minutes=30,
        lunch_start=time(12, 0),
        lunch_end=time(14, 0),
    )


async def load_active_services(db: AsyncSession, service_ids: Sequence[UUID]) -> list[Service]:
    services = list(await db.scalars(select(Service).where(Service.id.in_(service_ids), Service.is_active.is_(True))))
    if len(services) != len(set(service_ids)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="um ou mais serviços não estão disponíveis")
    return services


def add_minutes(target_date: date, start: time, minutes: int) -> time:
    end = datetime.combine(target_date, start) + timedelta(minutes=minutes)
    if end.date() != target_date:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="o atendimento ultrapassa o fim do dia")
    return end.time()


async def load_open_windows(db: AsyncSession, target_date: date) -> list[TimeInterval]:
    special = await db.scalar(select(SpecialDate).where(SpecialDate.date == target_date))
    if special and special.is_closed:
        return []
    if special and special.custom_open_time and special.custom_close_time:
        windows = [TimeInterval(special.custom_open_time, special.custom_close_time)]
    else:
        hours = await db.scalars(
            select(BusinessHours).where(BusinessHours.weekday == target_date.weekday()).order_by(BusinessHours.start_time)
        )
        windows = [TimeInterval(row.start_time, row.end_time) for row in hours]
    blocks = await db.scalars(select(BlockedSlot).where(BlockedSlot.date == target_date))
    blocked = [TimeInterval(row.start_time, row.end_time) for row in blocks]
    settings = await load_shop_settings(db)
    if settings.lunch_start and settings.lunch_end:
        blocked.append(TimeInterval(settings.lunch_start, settings.lunch_end))
    return [segment for window in windows for segment in subtract_intervals(window, blocked)]


def fits_open_windows(interval: TimeInterval, windows: Sequence[TimeInterval]) -> bool:
    return any(window.start <= interval.start and interval.end <= window.end for window in windows)


async def compute_availability(
    db: AsyncSession,
    target_date: date,
    services: Sequence[Service],
    *,
    enforce_window: bool,
    exclude_appointment_id: UUID | None = None,
    duration_minutes: int | None = None,
) -> AvailabilityResponse:
    """`duration_minutes` substitui a soma dos serviços quando o barbeiro define outro tempo."""
    settings = await load_shop_settings(db)
    duration = duration_minutes or sum(service.duration_minutes for service in services)
    response = AvailabilityResponse(date=target_date, duration_minutes=duration, slots=[])
    now = datetime.now(ZoneInfo(settings.timezone))
    days_ahead = (target_date - now.date()).days
    if days_ahead < 0 or (enforce_window and days_ahead > settings.booking_window_days):
        return response

    windows = await load_open_windows(db, target_date)
    earliest = now.replace(tzinfo=None) if days_ahead == 0 else None
    granularity = settings.slot_granularity_minutes
    candidates = generate_candidate_slots(windows, duration, granularity, now=earliest, target_date=target_date)
    query = select(Appointment).where(Appointment.date == target_date, Appointment.status.in_(ACTIVE_STATUSES))
    if exclude_appointment_id:
        query = query.where(Appointment.id != exclude_appointment_id)
    existing = [TimeInterval(item.start_time, item.end_time) for item in await db.scalars(query)]
    for slot in dict.fromkeys(candidates):
        end = (datetime.combine(target_date, slot) + timedelta(minutes=duration)).time()
        busy = max_concurrent_overlaps(TimeInterval(slot, end), existing) >= MAX_CONCURRENT_APPOINTMENTS
        (response.occupied_slots if busy else response.slots).append(slot)

    if duration_minutes is None and len(services) > 1:
        shortest = min(service.duration_minutes for service in services)
        starts = generate_candidate_slots(windows, shortest, granularity, now=earliest, target_date=target_date)
        for slot in sorted(set(starts) - set(response.slots)):
            minutes = free_minutes_from(slot, windows, existing)
            if shortest <= minutes < duration:
                response.partial_slots.append(PartialSlotResponse(start_time=slot, available_minutes=minutes))
    return response


def build_service_items(appointment_id: UUID, services: Sequence[Service]) -> list[AppointmentService]:
    return [
        AppointmentService(
            appointment_id=appointment_id,
            service_id=service.id,
            price_cents_snapshot=service.price_cents,
            duration_minutes_snapshot=service.duration_minutes,
        )
        for service in services
    ]
