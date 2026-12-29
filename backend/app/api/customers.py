from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.accounts import find_conflict, normalize_email, normalize_phone
from app.dependencies import DbSession, require_role
from app.audit import record_audit
from app.models import Avatar, User, UserRole
from app.photos import read_photo, set_photo
from app.schemas import (
    CustomerCreate,
    CustomerCreatedResponse,
    CustomerUpdate,
    TemporaryPasswordResponse,
    UserResponse,
    WhatsappChoice,
)
from app.sessions import revoke_sessions
from app.temporary_access import replace_password, set_temporary_password

router = APIRouter(prefix="/api/v1/admin/customers", tags=["admin-customers"])
AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]


@router.get("", response_model=list[UserResponse])
async def list_customers(
    _: AdminUser,
    db: DbSession,
    search: str | None = Query(default=None, max_length=120),
    is_active: bool | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[User]:
    query = select(User).where(User.role == UserRole.CUSTOMER).order_by(User.created_at.desc(), User.id).offset(offset).limit(limit)
    if is_active is not None:
        query = query.where(User.is_active.is_(is_active))
    if search:
        pattern = f"%{search.strip()}%"
        fields = [User.full_name.ilike(pattern), User.email.ilike(pattern), User.username.ilike(pattern)]
        # O telefone é guardado sem formatação: "(85) 9" precisa encontrar "859...".
        if (digits := normalize_phone(search)) and not any(char.isalpha() for char in search):
            fields.append(User.phone.contains(digits))
        query = query.where(or_(*fields))
    return list(await db.scalars(query))


async def ensure_available(db: DbSession, payload: CustomerCreate | CustomerUpdate, ignore: UUID | None = None) -> None:
    conflict = await find_conflict(
        db, username=payload.username, email=normalize_email(payload.email), phone=payload.phone, ignore=ignore
    )
    if conflict:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"este {conflict} já está em outro cadastro")


@router.post("", response_model=CustomerCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreate, request: Request, response: Response, admin: AdminUser, db: DbSession
) -> CustomerCreatedResponse:
    await ensure_available(db, payload)
    customer = User(
        full_name=payload.full_name.strip(),
        email=normalize_email(payload.email),
        phone=payload.phone,
        username=payload.username,
        role=UserRole.CUSTOMER,
    )
    access = await set_temporary_password(customer)
    db.add(customer)
    record_audit(
        db, request, admin.id, "CUSTOMER_CREATED", "User", metadata={"email": customer.email, "phone": customer.phone}
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="não foi possível criar o cliente") from exc
    await db.refresh(customer)
    response.headers["Cache-Control"] = "no-store"
    return CustomerCreatedResponse(customer=UserResponse.model_validate(customer), **access.model_dump())


@router.post("/{customer_id}/temporary-password", response_model=TemporaryPasswordResponse)
async def generate_temporary_password(
    customer_id: UUID, request: Request, response: Response, admin: AdminUser, db: DbSession
) -> TemporaryPasswordResponse:
    """Substitui a senha esquecida. A anterior não pode ser lida por ninguém."""
    customer = await db.scalar(
        select(User).where(User.id == customer_id, User.role == UserRole.CUSTOMER).with_for_update()
    )
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="cliente não encontrado")
    if not customer.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="este cadastro está desativado")
    access = await replace_password(db, customer)
    record_audit(db, request, admin.id, "CUSTOMER_PASSWORD_RESET", "User", str(customer.id))
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return access


@router.get("/whatsapp", response_model=list[str])
async def list_phones_without_ninth(_: AdminUser, db: DbSession) -> list[str]:
    """Telefones cuja conta do WhatsApp só abre sem o nono dígito."""
    return list(
        await db.scalars(
            select(User.phone).where(
                User.role == UserRole.CUSTOMER, User.whatsapp_without_ninth.is_(True), User.phone.is_not(None)
            )
        )
    )


@router.put("/whatsapp", status_code=status.HTTP_204_NO_CONTENT)
async def choose_whatsapp_number(payload: WhatsappChoice, _: AdminUser, db: DbSession) -> None:
    customer = await db.scalar(select(User).where(User.phone == payload.phone, User.role == UserRole.CUSTOMER))
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="cliente não encontrado")
    customer.whatsapp_without_ninth = payload.without_ninth
    await db.commit()


@router.get("/{customer_id}", response_model=UserResponse)
async def get_customer(customer_id: UUID, _: AdminUser, db: DbSession) -> User:
    customer = await db.scalar(select(User).where(User.id == customer_id, User.role == UserRole.CUSTOMER))
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="cliente não encontrado")
    return customer


@router.patch("/{customer_id}", response_model=UserResponse)
async def update_customer(customer_id: UUID, payload: CustomerUpdate, request: Request, admin: AdminUser, db: DbSession) -> User:
    customer = await db.scalar(select(User).where(User.id == customer_id, User.role == UserRole.CUSTOMER))
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="cliente não encontrado")
    updates = payload.model_dump(exclude_unset=True)
    if "phone" in updates and not updates["phone"]:
        raise HTTPException(status_code=422, detail="informe o telefone do cliente com DDD")
    await ensure_available(db, payload, ignore=customer.id)
    if "email" in updates:
        updates["email"] = normalize_email(updates["email"])
    for field, value in updates.items():
        setattr(customer, field, value)
    record_audit(db, request, admin.id, "CUSTOMER_UPDATED", "User", str(customer.id), {"fields": list(updates)})
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="dados já cadastrados") from exc
    await db.refresh(customer)
    return customer


async def change_photo(
    db: DbSession, request: Request, admin: User, customer_id: UUID, photo: Avatar | None
) -> User:
    customer = await db.scalar(select(User).where(User.id == customer_id, User.role == UserRole.CUSTOMER))
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="cliente não encontrado")
    await set_photo(db, customer, photo)
    record_audit(db, request, admin.id, "CUSTOMER_PHOTO_CHANGED", "User", str(customer.id))
    await db.commit()
    await db.refresh(customer)
    return customer


@router.put("/{customer_id}/avatar", response_model=UserResponse)
async def save_customer_photo(customer_id: UUID, request: Request, admin: AdminUser, db: DbSession) -> User:
    return await change_photo(db, request, admin, customer_id, await read_photo(request))


@router.delete("/{customer_id}/avatar", response_model=UserResponse)
async def remove_customer_photo(customer_id: UUID, request: Request, admin: AdminUser, db: DbSession) -> User:
    return await change_photo(db, request, admin, customer_id, None)


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_customer(customer_id: UUID, request: Request, admin: AdminUser, db: DbSession) -> None:
    customer = await db.scalar(select(User).where(User.id == customer_id, User.role == UserRole.CUSTOMER))
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="cliente não encontrado")
    customer.is_active = False
    await revoke_sessions(db, customer.id)
    record_audit(db, request, admin.id, "CUSTOMER_DEACTIVATED", "User", str(customer.id))
    await db.commit()
