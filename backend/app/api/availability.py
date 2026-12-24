from datetime import date, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.dependencies import DbSession, get_visitor_or_user
from app.models import Appointment, Service, User, UserRole
from app.schedule.booking import compute_availability, load_active_services, load_shop_settings
from app.schemas import AvailabilityResponse, BookingRulesResponse

router = APIRouter(prefix="/api/v1", tags=["availability"])


@router.get("/booking-rules", response_model=BookingRulesResponse)
async def get_booking_rules(
    _: Annotated[User | None, Depends(get_visitor_or_user)], db: DbSession
) -> BookingRulesResponse:
    settings = await load_shop_settings(db)
    return BookingRulesResponse(
        today=datetime.now(ZoneInfo(settings.timezone)).date(),
        booking_window_days=settings.booking_window_days,
        min_cancellation_notice_minutes=settings.min_cancellation_notice_minutes,
    )


@router.get("/availability", response_model=AvailabilityResponse)
async def get_availability(
    user: Annotated[User | None, Depends(get_visitor_or_user)],
    db: DbSession,
    target_date: Annotated[date, Query(alias="date")],
    service_ids: Annotated[list[UUID] | None, Query(max_length=20)] = None,
    exclude_appointment_id: UUID | None = None,
    duration_minutes: Annotated[int | None, Query(gt=0, le=1440)] = None,
) -> AvailabilityResponse:
    """Horários livres e ocupados do dia, sem dizer de quem são. Aberto a visitantes.

    Sem `service_ids`, um horário é livre quando cabe pelo menos o serviço mais curto.
    """
    is_admin = user is not None and user.role == UserRole.ADMIN
    if user is None:
        exclude_appointment_id = None
    elif exclude_appointment_id and not is_admin:
        owner_id = await db.scalar(select(Appointment.customer_id).where(Appointment.id == exclude_appointment_id))
        if owner_id != user.id:
            exclude_appointment_id = None
    if not is_admin:
        duration_minutes = None
    services = await load_active_services(db, service_ids) if service_ids else []
    if not services and duration_minutes is None:
        duration_minutes = await db.scalar(
            select(func.min(Service.duration_minutes)).where(Service.is_active.is_(True))
        )
        if duration_minutes is None:
            return AvailabilityResponse(date=target_date, duration_minutes=0, slots=[])
    return await compute_availability(
        db,
        target_date,
        services,
        enforce_window=not is_admin,
        exclude_appointment_id=exclude_appointment_id,
        duration_minutes=duration_minutes,
    )
