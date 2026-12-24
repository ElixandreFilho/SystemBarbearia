from collections import defaultdict
from datetime import date, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import case, func, select
from starlette.concurrency import run_in_threadpool

from app.audit import record_audit
from app.dependencies import DbSession, require_role
from app.models import Appointment, AppointmentService, AppointmentStatus, Service, User, UserRole
from app.reports import ReportAppointment, build_report
from app.schedule.booking import load_shop_settings
from app.schemas import CustomerSummaryResponse

router = APIRouter(prefix="/api/v1/admin/reports", tags=["reports"])
AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def period_filters(
    start_date: Annotated[date | None, Query(alias="from")] = None,
    end_date: Annotated[date | None, Query(alias="to")] = None,
) -> tuple[date | None, date | None]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="a data inicial deve ser anterior à final")
    return start_date, end_date


Period = Annotated[tuple[date | None, date | None], Depends(period_filters)]


def within(period: tuple[date | None, date | None]) -> list:
    start, end = period
    return [*([Appointment.date >= start] if start else []), *([Appointment.date <= end] if end else [])]


@router.get("/customers", response_model=list[CustomerSummaryResponse])
async def list_period_customers(
    _: AdminUser,
    db: DbSession,
    period: Period,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[CustomerSummaryResponse]:
    """Cada cliente do período uma única vez, com o total de atendimentos concluídos na história."""
    completed = func.count(case((Appointment.status == AppointmentStatus.COMPLETED, 1)))
    totals = (
        select(Appointment.customer_id, completed.label("completed"))
        .group_by(Appointment.customer_id)
        .subquery()
    )
    in_period = select(Appointment.customer_id).where(
        Appointment.status != AppointmentStatus.CANCELLED, *within(period)
    )
    rows = await db.execute(
        select(User.id, User.full_name, User.phone, User.avatar_id, totals.c.completed)
        .join(totals, totals.c.customer_id == User.id)
        .where(User.id.in_(in_period))
        .order_by(func.lower(User.full_name), User.id)
        .limit(limit)
        .offset(offset)
    )
    return [
        CustomerSummaryResponse(
            customer_id=customer_id,
            customer_name=name,
            customer_phone=phone,
            customer_avatar_id=avatar_id,
            customer_completed_count=count,
        )
        for customer_id, name, phone, avatar_id, count in rows
    ]


def describe(period: tuple[date | None, date | None]) -> str:
    start, end = period
    if start and end:
        return f"{start:%d/%m/%Y}" if start == end else f"{start:%d/%m/%Y} a {end:%d/%m/%Y}"
    if start:
        return f"A partir de {start:%d/%m/%Y}"
    return f"Até {end:%d/%m/%Y}" if end else "Todo o histórico"


@router.get("/spreadsheet")
async def download_spreadsheet(request: Request, admin: AdminUser, db: DbSession, period: Period) -> Response:
    rows = (
        await db.execute(
            select(Appointment, User.full_name, User.phone, User.email)
            .join(User, User.id == Appointment.customer_id)
            .where(*within(period))
            .order_by(Appointment.date, Appointment.start_time, Appointment.id)
        )
    ).all()
    services: dict[UUID, list[tuple[str, int]]] = defaultdict(list)
    for appointment_id, name, cents in await db.execute(
        select(AppointmentService.appointment_id, Service.name, AppointmentService.price_cents_snapshot)
        .join(Service, Service.id == AppointmentService.service_id)
        .join(Appointment, Appointment.id == AppointmentService.appointment_id)
        .where(*within(period))
        .order_by(Service.name)
    ):
        services[appointment_id].append((name, cents))
    items = [
        ReportAppointment(
            customer_id=item.customer_id,
            customer_name=name,
            phone=phone,
            email=email,
            services=services[item.id],
            date=item.date,
            start_time=item.start_time,
            end_time=item.end_time,
            minutes=item.total_duration_minutes,
            status=item.status,
            cents=item.total_price_cents,
            notes=item.notes,
        )
        for item, name, phone, email in rows
    ]
    shop = await load_shop_settings(db)
    # O arquivo leva contatos de clientes: fica registrado quem o baixou.
    record_audit(
        db, request, admin.id, "REPORT_EXPORTED", "Appointment", metadata={"from": period[0], "to": period[1]}
    )
    await db.commit()
    now = datetime.now(ZoneInfo(shop.timezone))
    content = await run_in_threadpool(build_report, shop.name, describe(period), now, items)
    return Response(
        content=content,
        media_type=XLSX,
        headers={"Content-Disposition": 'attachment; filename="relatorio-barbearia.xlsx"'},
    )
