"""Área do dono do sistema: cria e administra barbearias, sem acesso à agenda nem aos clientes delas."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app import rate_limit
from app.accounts import find_conflict, normalize_email
from app.api.auth import ACCOUNT_LOCK_DURATION, ACCOUNT_LOCK_THRESHOLD, DUMMY_PASSWORD_HASH
from app.audit import record_audit
from app.config import get_settings
from app.dependencies import DbSession, bearer_scheme
from app.models import (
    Appointment,
    AppointmentStatus,
    Avatar,
    BarbershopSettings,
    Owner,
    OwnerSession,
    Shop,
    User,
    UserRole,
)
from app.photos import read_photo, set_photo
from app.schemas import (
    OwnerAuthResponse,
    OwnerLoginRequest,
    OwnerResponse,
    ShopAccountCreate,
    ShopAccountCreatedResponse,
    ShopAccountResponse,
    ShopAccountUpdate,
    ShopBarberResponse,
    TemporaryPasswordResponse,
)
from app.security import (
    create_opaque_token,
    create_owner_token,
    decode_owner_token,
    hash_token,
    verify_password,
)
from app.shops import ALL_SHOPS, enter_shop, make_slug
from app.temporary_access import replace_password, set_temporary_password

router = APIRouter(prefix="/api/v1/owner", tags=["owner"])
SESSION_COOKIE = "owner_session"
SESSION_COOKIE_PATH = "/api/v1/owner"
# Mais curta que a dos clientes: esta conta alcança todas as barbearias.
SESSION_DURATION = timedelta(days=7)
TRIAL_DAYS = 14
EVERY_SHOP = {ALL_SHOPS: True}


def today() -> date:
    return datetime.now(ZoneInfo(get_settings().barbershop_timezone)).date()


async def get_current_owner(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)], db: DbSession
) -> Owner:
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="credenciais inválidas")
    if credentials is None:
        raise unauthorized
    try:
        owner_id = decode_owner_token(credentials.credentials)
    except Exception as exc:
        raise unauthorized from exc
    owner = await db.get(Owner, owner_id)
    if owner is None:
        raise unauthorized
    return owner


CurrentOwner = Annotated[Owner, Depends(get_current_owner)]


def owner_response(owner: Owner) -> OwnerAuthResponse:
    return OwnerAuthResponse(access_token=create_owner_token(owner.id), owner=OwnerResponse.model_validate(owner))


@router.post("/login", response_model=OwnerAuthResponse)
async def login(payload: OwnerLoginRequest, request: Request, response: Response, db: DbSession) -> OwnerAuthResponse:
    email = payload.email.strip().lower()
    ip = rate_limit.client_ip(request)
    account_key = f"{ip}|owner|{email}"
    rate_limit.login_by_ip.acquire(ip)
    rate_limit.login_by_account.acquire(account_key)

    owner = await db.scalar(select(Owner).where(Owner.email == email))
    password_ok = await run_in_threadpool(
        verify_password, payload.password, owner.password_hash if owner else DUMMY_PASSWORD_HASH
    )
    now = datetime.now(UTC)
    locked = owner is not None and owner.locked_until is not None and owner.locked_until > now
    if owner is None or locked or not password_ok:
        if owner is not None and not locked:
            owner.failed_login_attempts += 1
            if owner.failed_login_attempts >= ACCOUNT_LOCK_THRESHOLD:
                owner.failed_login_attempts = 0
                owner.locked_until = now + ACCOUNT_LOCK_DURATION
            await db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="credenciais inválidas")

    rate_limit.login_by_ip.refund(ip)
    rate_limit.login_by_account.reset(account_key)
    owner.failed_login_attempts = 0
    owner.locked_until = None
    token = create_opaque_token()
    await db.execute(delete(OwnerSession).where(OwnerSession.expires_at <= now))
    db.add(OwnerSession(owner_id=owner.id, token_hash=hash_token(token), expires_at=now + SESSION_DURATION))
    await db.commit()
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_DURATION.total_seconds()),
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
        path=SESSION_COOKIE_PATH,
    )
    return owner_response(owner)


@router.post("/refresh", response_model=OwnerAuthResponse)
async def refresh(request: Request, db: DbSession) -> OwnerAuthResponse:
    token = request.cookies.get(SESSION_COOKIE, "")
    owner = await db.scalar(
        select(Owner)
        .join(OwnerSession, OwnerSession.owner_id == Owner.id)
        .where(OwnerSession.token_hash == hash_token(token), OwnerSession.expires_at > datetime.now(UTC))
    )
    if owner is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="sessão inválida")
    return owner_response(owner)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, db: DbSession) -> None:
    if token := request.cookies.get(SESSION_COOKIE):
        await db.execute(delete(OwnerSession).where(OwnerSession.token_hash == hash_token(token)))
        await db.commit()
    response.delete_cookie(SESSION_COOKIE, path=SESSION_COOKIE_PATH)


def barbers_query():
    """Um barbeiro por barbearia nesta fase: vale o administrador mais antigo."""
    return select(User).where(User.role == UserRole.ADMIN).order_by(User.created_at, User.id)


def shop_response(shop: Shop, name: str, barber: User | None, bookings: int = 0) -> ShopAccountResponse:
    return ShopAccountResponse(
        id=shop.id,
        slug=shop.slug,
        name=name,
        status="SUSPENDED" if shop.suspended_at else "TRIAL" if shop.on_trial else "ACTIVE",
        on_trial=shop.on_trial,
        due_on=shop.due_on,
        monthly_price_cents=shop.monthly_price_cents,
        created_at=shop.created_at,
        barber=ShopBarberResponse.model_validate(barber) if barber else None,
        bookings_this_month=bookings,
        avatar_id=shop.avatar_id,
    )


@router.get("/shops", response_model=list[ShopAccountResponse])
async def list_shops(_: CurrentOwner, db: DbSession) -> list[ShopAccountResponse]:
    shops = list(await db.scalars(select(Shop).order_by(Shop.created_at.desc(), Shop.id)))
    names = dict(
        (
            await db.execute(
                select(BarbershopSettings.shop_id, BarbershopSettings.name).execution_options(**EVERY_SHOP)
            )
        ).all()
    )
    barbers: dict[UUID, User] = {}
    for user in await db.scalars(barbers_query().execution_options(**EVERY_SHOP)):
        barbers.setdefault(user.shop_id, user)
    # Só a quantidade: nenhum dado de cliente ou de atendimento sai daqui.
    month_start = today().replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    bookings = dict(
        (
            await db.execute(
                select(Appointment.shop_id, func.count())
                .where(
                    Appointment.date >= month_start,
                    Appointment.date < next_month,
                    Appointment.status != AppointmentStatus.CANCELLED,
                )
                .group_by(Appointment.shop_id)
                .execution_options(**EVERY_SHOP)
            )
        ).all()
    )
    return [
        shop_response(shop, names.get(shop.id, "Barbearia"), barbers.get(shop.id), bookings.get(shop.id, 0))
        for shop in shops
    ]


async def load_shop(db: DbSession, shop_id: UUID) -> tuple[Shop, BarbershopSettings, User | None]:
    """Prende a sessão a esta barbearia: o resto do pedido não alcança as outras."""
    shop = await db.scalar(select(Shop).where(Shop.id == shop_id).with_for_update())
    if shop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="barbearia não encontrada")
    enter_shop(db, shop.id)
    settings = await db.get(BarbershopSettings, shop.id)
    if settings is None:
        settings = BarbershopSettings(shop_id=shop.id, name="Barbearia")
        db.add(settings)
    return shop, settings, await db.scalar(barbers_query().limit(1))


def audit(db: DbSession, request: Request, owner: Owner, action: str, shop: Shop, **metadata) -> None:
    record_audit(db, request, None, action, "Shop", str(shop.id), {"owner_id": owner.id, **metadata})


async def commit_or_conflict(db: DbSession) -> None:
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="dados já cadastrados") from exc


@router.post("/shops", response_model=ShopAccountCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_shop(
    payload: ShopAccountCreate, request: Request, owner: CurrentOwner, db: DbSession
) -> ShopAccountCreatedResponse:
    """Nasce em teste, com o barbeiro e a senha provisória dele."""
    slug = payload.slug or make_slug(payload.name)
    if await db.scalar(select(Shop.id).where(Shop.slug == slug)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="já existe uma barbearia com este link")
    shop = Shop(
        slug=slug,
        on_trial=True,
        due_on=payload.due_on or today() + timedelta(days=TRIAL_DAYS),
        monthly_price_cents=payload.monthly_price_cents,
    )
    db.add(shop)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="já existe uma barbearia com este link"
        ) from exc
    enter_shop(db, shop.id)
    db.add(BarbershopSettings(name=payload.name))
    barber = User(
        full_name=payload.barber_name,
        phone=payload.barber_phone,
        email=normalize_email(payload.barber_email),
        role=UserRole.ADMIN,
    )
    access = await set_temporary_password(barber)
    db.add(barber)
    audit(db, request, owner, "SHOP_CREATED", shop, slug=slug)
    await commit_or_conflict(db)
    return ShopAccountCreatedResponse(shop=shop_response(shop, payload.name, barber), **access.model_dump())


@router.patch("/shops/{shop_id}", response_model=ShopAccountResponse)
async def update_shop(
    shop_id: UUID, payload: ShopAccountUpdate, request: Request, owner: CurrentOwner, db: DbSession
) -> ShopAccountResponse:
    shop, settings, barber = await load_shop(db, shop_id)
    updates = payload.model_dump(exclude_unset=True)
    contact = {key: updates[f"barber_{key}"] for key in ("name", "phone", "email") if f"barber_{key}" in updates}
    if contact and barber is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="esta barbearia ainda não tem barbeiro")
    if contact:
        email = normalize_email(contact.get("email", barber.email))
        phone = contact.get("phone", barber.phone)
        if not email and not phone:
            raise HTTPException(status_code=422, detail="informe o telefone ou o e-mail do barbeiro")
        conflict = await find_conflict(db, username=None, email=email, phone=phone, ignore=barber.id)
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=f"este {conflict} já está em uso nesta barbearia"
            )
        barber.full_name = contact.get("name", barber.full_name)
        barber.phone = phone
        barber.email = email
    if "name" in updates:
        settings.name = updates["name"]
    for field in ("on_trial", "due_on", "monthly_price_cents"):
        if field in updates:
            setattr(shop, field, updates[field])
    audit(db, request, owner, "SHOP_UPDATED", shop, fields=list(updates))
    await commit_or_conflict(db)
    return shop_response(shop, settings.name, barber)


async def change_photo(
    db: DbSession, request: Request, owner: Owner, shop_id: UUID, photo: Avatar | None
) -> ShopAccountResponse:
    shop, settings, barber = await load_shop(db, shop_id)
    await set_photo(db, shop, photo)
    audit(db, request, owner, "SHOP_PHOTO_CHANGED", shop)
    await db.commit()
    return shop_response(shop, settings.name, barber)


@router.put("/shops/{shop_id}/avatar", response_model=ShopAccountResponse)
async def save_shop_photo(shop_id: UUID, request: Request, owner: CurrentOwner, db: DbSession) -> ShopAccountResponse:
    return await change_photo(db, request, owner, shop_id, await read_photo(request))


@router.delete("/shops/{shop_id}/avatar", response_model=ShopAccountResponse)
async def remove_shop_photo(shop_id: UUID, request: Request, owner: CurrentOwner, db: DbSession) -> ShopAccountResponse:
    return await change_photo(db, request, owner, shop_id, None)


async def set_suspended(
    db: DbSession, request: Request, owner: Owner, shop_id: UUID, suspended: bool
) -> ShopAccountResponse:
    shop, settings, barber = await load_shop(db, shop_id)
    if bool(shop.suspended_at) != suspended:
        shop.suspended_at = datetime.now(UTC) if suspended else None
        audit(db, request, owner, "SHOP_SUSPENDED" if suspended else "SHOP_REACTIVATED", shop)
    await db.commit()
    return shop_response(shop, settings.name, barber)


@router.post("/shops/{shop_id}/suspend", response_model=ShopAccountResponse)
async def suspend_shop(shop_id: UUID, request: Request, owner: CurrentOwner, db: DbSession) -> ShopAccountResponse:
    """Fecha o acesso de todos sem apagar nada."""
    return await set_suspended(db, request, owner, shop_id, True)


@router.post("/shops/{shop_id}/reactivate", response_model=ShopAccountResponse)
async def reactivate_shop(shop_id: UUID, request: Request, owner: CurrentOwner, db: DbSession) -> ShopAccountResponse:
    return await set_suspended(db, request, owner, shop_id, False)


@router.post("/shops/{shop_id}/temporary-password", response_model=TemporaryPasswordResponse)
async def generate_barber_password(
    shop_id: UUID, request: Request, owner: CurrentOwner, db: DbSession
) -> TemporaryPasswordResponse:
    shop, _, barber = await load_shop(db, shop_id)
    if barber is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="esta barbearia ainda não tem barbeiro")
    access = await replace_password(db, barber)
    audit(db, request, owner, "BARBER_PASSWORD_RESET", shop, user_id=barber.id)
    await db.commit()
    return access
