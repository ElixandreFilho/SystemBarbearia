from datetime import date, datetime, timedelta
from itertools import pairwise
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.api.appointments import admin_responses
from app.dependencies import DbSession, require_role
from app.audit import record_audit
from app.models import Appointment, Avatar, BarbershopSettings, BlockedSlot, BusinessHours, Shop, SpecialDate, User, UserRole
from app.photos import read_photo, set_photo
from app.schedule.booking import ACTIVE_STATUSES, load_shop_settings, lock_schedule
from app.schemas import (
    AdminAppointmentResponse,
    BlockedSlotCreate,
    BlockedSlotResponse,
    BusinessHoursItem,
    BusinessHoursResponse,
    PhotoResponse,
    SettingsResponse,
    SettingsUpdate,
    SpecialDateBase,
    SpecialDateCreate,
    SpecialDateResponse,
    SpecialDateUpdate,
    SpecialPeriodCreate,
)

router = APIRouter(prefix="/api/v1/admin", tags=["schedule"])
AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]


@router.get("/settings", response_model=SettingsResponse)
async def get_settings(admin: AdminUser, db: DbSession) -> BarbershopSettings:
    settings = await db.get(BarbershopSettings, admin.shop_id)
    if settings is None:
        settings = BarbershopSettings(shop_id=admin.shop_id)
        db.add(settings)
        await db.commit()
        await db.refresh(settings)
    return settings


@router.patch("/settings", response_model=SettingsResponse)
async def update_settings(payload: SettingsUpdate, request: Request, admin: AdminUser, db: DbSession) -> BarbershopSettings:
    settings = await db.get(BarbershopSettings, admin.shop_id)
    if settings is None:
        settings = BarbershopSettings(shop_id=admin.shop_id)
        db.add(settings)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(settings, field, value)
    if (settings.lunch_start is None) != (settings.lunch_end is None):
        raise HTTPException(status_code=422, detail="informe o início e o fim do almoço")
    if settings.lunch_start is not None and settings.lunch_start >= settings.lunch_end:
        raise HTTPException(status_code=422, detail="o início do almoço deve ser antes do fim")
    record_audit(db, request, admin.id, "SETTINGS_UPDATED", "BarbershopSettings", str(admin.shop_id), {"fields": list(payload.model_dump(exclude_unset=True))})
    await db.commit()
    await db.refresh(settings)
    return settings


async def change_shop_photo(db: DbSession, request: Request, admin: User, photo: Avatar | None) -> PhotoResponse:
    shop = await db.get_one(Shop, admin.shop_id)
    await set_photo(db, shop, photo)
    record_audit(db, request, admin.id, "SHOP_PHOTO_CHANGED", "Shop", str(shop.id))
    await db.commit()
    return PhotoResponse(avatar_id=shop.avatar_id)


@router.put("/shop/avatar", response_model=PhotoResponse)
async def save_shop_photo(request: Request, admin: AdminUser, db: DbSession) -> PhotoResponse:
    return await change_shop_photo(db, request, admin, await read_photo(request))


@router.delete("/shop/avatar", response_model=PhotoResponse)
async def remove_shop_photo(request: Request, admin: AdminUser, db: DbSession) -> PhotoResponse:
    return await change_shop_photo(db, request, admin, None)


@router.get("/business-hours", response_model=list[BusinessHoursResponse])
async def list_business_hours(_: AdminUser, db: DbSession) -> list[BusinessHours]:
    result = await db.scalars(select(BusinessHours).order_by(BusinessHours.weekday, BusinessHours.start_time))
    return list(result)


@router.put("/business-hours", response_model=list[BusinessHoursResponse])
async def replace_business_hours(payload: list[BusinessHoursItem], request: Request, admin: AdminUser, db: DbSession) -> list[BusinessHours]:
    ordered = sorted(payload, key=lambda item: (item.weekday, item.start_time))
    if any(a.weekday == b.weekday and b.start_time < a.end_time for a, b in pairwise(ordered)):
        raise HTTPException(
            status_code=422, detail="há intervalos sobrepostos no mesmo dia"
        )
    await db.execute(delete(BusinessHours))
    rows = [BusinessHours(**item.model_dump()) for item in payload]
    db.add_all(rows)
    record_audit(db, request, admin.id, "BUSINESS_HOURS_REPLACED", "BusinessHours", metadata={"interval_count": len(rows)})
    await db.commit()
    return rows


@router.get("/special-dates", response_model=list[SpecialDateResponse])
async def list_special_dates(_: AdminUser, db: DbSession) -> list[SpecialDate]:
    result = await db.scalars(select(SpecialDate).order_by(SpecialDate.date))
    return list(result)


@router.post("/special-dates", response_model=SpecialDateResponse, status_code=status.HTTP_201_CREATED)
async def create_special_date(payload: SpecialDateCreate, request: Request, admin: AdminUser, db: DbSession) -> SpecialDate:
    row = SpecialDate(**payload.model_dump())
    db.add(row)
    record_audit(db, request, admin.id, "SPECIAL_DATE_CREATED", "SpecialDate", metadata=payload.model_dump())
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="já existe uma exceção para esta data") from exc
    await db.refresh(row)
    return row


@router.post("/special-dates/period", response_model=list[SpecialDateResponse], status_code=status.HTTP_201_CREATED)
async def create_special_period(
    payload: SpecialPeriodCreate, request: Request, admin: AdminUser, db: DbSession
) -> list[SpecialDate]:
    """Aplica a exceção a cada dia do período; a que já existia no dia é substituída."""
    days = [payload.date + timedelta(days=offset) for offset in range((payload.end_date - payload.date).days + 1)]
    # Um agendamento em andamento termina antes, e aparece na consulta de clientes afetados.
    await lock_schedule(db, *days)
    await db.execute(delete(SpecialDate).where(SpecialDate.date.in_(days)))
    values = payload.model_dump(exclude={"date", "end_date"})
    rows = [SpecialDate(date=day, **values) for day in days]
    db.add_all(rows)
    record_audit(db, request, admin.id, "SPECIAL_PERIOD_CREATED", "SpecialDate", metadata=payload.model_dump())
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="já existe uma exceção neste período") from exc
    return rows


@router.delete("/special-dates", status_code=status.HTTP_204_NO_CONTENT)
async def delete_special_period(
    request: Request,
    admin: AdminUser,
    db: DbSession,
    start_date: date = Query(alias="from"),
    end_date: date = Query(alias="to"),
) -> None:
    await db.execute(delete(SpecialDate).where(SpecialDate.date.between(start_date, end_date)))
    record_audit(
        db, request, admin.id, "SPECIAL_PERIOD_DELETED", "SpecialDate", metadata={"from": start_date, "to": end_date}
    )
    await db.commit()


@router.get("/schedule-conflicts", response_model=list[AdminAppointmentResponse])
async def list_schedule_conflicts(_: AdminUser, db: DbSession) -> list[AdminAppointmentResponse]:
    """Clientes que ainda vão chegar em um dia fechado, fora do horário especial ou em um horário bloqueado."""
    now = datetime.now(ZoneInfo((await load_shop_settings(db)).timezone))
    today = now.date()
    special = {row.date: row for row in await db.scalars(select(SpecialDate).where(SpecialDate.date >= today))}
    blocks = list(await db.scalars(select(BlockedSlot).where(BlockedSlot.date >= today)))
    dates = {*special, *(block.date for block in blocks)}
    if not dates:
        return []

    def affected(item: Appointment) -> bool:
        if item.date == today and item.start_time <= now.time():
            return False
        exception = special.get(item.date)
        if exception and exception.is_closed:
            return True
        if exception and exception.custom_open_time and exception.custom_close_time:
            if item.start_time < exception.custom_open_time or item.end_time > exception.custom_close_time:
                return True
        return any(
            block.date == item.date and item.start_time < block.end_time and block.start_time < item.end_time
            for block in blocks
        )

    rows = await db.scalars(
        select(Appointment)
        .where(Appointment.date.in_(dates), Appointment.status.in_(ACTIVE_STATUSES))
        .order_by(Appointment.date, Appointment.start_time)
    )
    return await admin_responses(db, [item for item in rows if affected(item)])


@router.patch("/special-dates/{special_date_id}", response_model=SpecialDateResponse)
async def update_special_date(special_date_id: UUID, payload: SpecialDateUpdate, request: Request, admin: AdminUser, db: DbSession) -> SpecialDate:
    row = await db.get(SpecialDate, special_date_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="data especial não encontrada")
    updates = payload.model_dump(exclude_unset=True)
    current = {name: getattr(row, name) for name in SpecialDateBase.model_fields}
    try:
        merged = SpecialDateBase(**{**current, **updates})
    except ValidationError as exc:
        detail = str(exc.errors()[0]["msg"]).removeprefix("Value error, ")
        raise HTTPException(status_code=422, detail=detail) from exc
    for field in updates:
        setattr(row, field, getattr(merged, field))
    record_audit(db, request, admin.id, "SPECIAL_DATE_UPDATED", "SpecialDate", str(row.id), payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/special-dates/{special_date_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_special_date(special_date_id: UUID, request: Request, admin: AdminUser, db: DbSession) -> None:
    row = await db.get(SpecialDate, special_date_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="data especial não encontrada")
    await db.delete(row)
    record_audit(db, request, admin.id, "SPECIAL_DATE_DELETED", "SpecialDate", str(row.id))
    await db.commit()


@router.get("/blocked-slots", response_model=list[BlockedSlotResponse])
async def list_blocked_slots(_: AdminUser, db: DbSession, target_date: date | None = Query(default=None, alias="date")) -> list[BlockedSlot]:
    query = select(BlockedSlot).order_by(BlockedSlot.date, BlockedSlot.start_time)
    if target_date:
        query = query.where(BlockedSlot.date == target_date)
    result = await db.scalars(query)
    return list(result)


@router.post("/blocked-slots", response_model=BlockedSlotResponse, status_code=status.HTTP_201_CREATED)
async def create_blocked_slot(payload: BlockedSlotCreate, request: Request, admin: AdminUser, db: DbSession) -> BlockedSlot:
    await lock_schedule(db, payload.date)
    row = BlockedSlot(**payload.model_dump(), created_by=admin.id)
    db.add(row)
    record_audit(db, request, admin.id, "BLOCKED_SLOT_CREATED", "BlockedSlot", metadata=payload.model_dump())
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/blocked-slots/{blocked_slot_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_blocked_slot(blocked_slot_id: UUID, request: Request, admin: AdminUser, db: DbSession) -> None:
    row = await db.get(BlockedSlot, blocked_slot_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="bloqueio não encontrado")
    await db.delete(row)
    record_audit(db, request, admin.id, "BLOCKED_SLOT_DELETED", "BlockedSlot", str(row.id))
    await db.commit()
