import asyncio
from datetime import UTC, datetime, timedelta
from html import escape
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app import rate_limit
from app.accounts import (
    TEMPORARY_PASSWORD_ATTEMPTS,
    find_by_identifier,
    find_conflict,
    normalize_email,
    temporary_password_expired,
)
from app.audit import record_audit
from app.config import get_settings
from app.dependencies import CurrentShop, DbSession, get_current_user
from app.models import PasswordResetToken, RefreshToken, Shop, User, UserRole
from app.notifications import SendBeforeResponseRoute, deliver_email
from app.schedule.booking import load_shop_settings
from app.schemas import (
    AuthResponse,
    LoginRequest,
    PasswordChangeRequired,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UserResponse,
)
from app.security import create_access_token, create_opaque_token, hash_password, hash_token, verify_password
from app.sessions import revoke_sessions

router = APIRouter(prefix="/api/v1/auth", tags=["auth"], route_class=SendBeforeResponseRoute)

# Com ou sem conta, o pedido de nova senha demora o mesmo: o tempo não revela quem é cliente.
PASSWORD_RESET_SECONDS = 2
REFRESH_COOKIE_PATH = "/api/v1/auth"
# Duas abas podem renovar com o mesmo cookie; fora dessa folga, reuso indica cookie roubado.
REFRESH_REUSE_LEEWAY = timedelta(seconds=30)
# Barreira contra ataque distribuído. O limite por IP age bem antes, então um terceiro
# não consegue bloquear a conta de alguém com poucas tentativas.
ACCOUNT_LOCK_THRESHOLD = 50
ACCOUNT_LOCK_DURATION = timedelta(minutes=15)
# Verificado quando a conta não existe, para que o tempo de resposta não a revele.
DUMMY_PASSWORD_HASH = hash_password(create_opaque_token())


def refresh_cookie(shop_id: UUID) -> str:
    """Um cookie por barbearia: entrar numa não encerra a sessão aberta em outra."""
    return f"refresh_token_{shop_id.hex}"


def set_refresh_cookie(response: Response, shop: Shop, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        refresh_cookie(shop.id),
        token,
        max_age=settings.refresh_token_expire_days * 86400,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
    )


async def persist_refresh_token(db: DbSession, user: User, request: Request) -> str:
    raw_token = create_opaque_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_expire_days),
            user_agent=request.headers.get("user-agent"),
            ip_address=rate_limit.client_ip(request),
        )
    )
    return raw_token


def auth_response(user: User) -> AuthResponse:
    return AuthResponse(access_token=create_access_token(user.id, user.role), user=UserResponse.model_validate(user))


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    shop: CurrentShop,
    db: DbSession,
    background: BackgroundTasks,
) -> AuthResponse:
    rate_limit.register_by_ip.acquire(rate_limit.client_ip(request))
    email = normalize_email(payload.email)
    # O nome de usuário pode ser trocado na hora; telefone e e-mail alheios não são confirmados a estranhos.
    taken = HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="não foi possível criar a conta; se você já tem cadastro, entre ou peça uma nova senha à barbearia",
    )
    conflict = await find_conflict(db, username=payload.username, email=email, phone=payload.phone)
    if conflict == "nome de usuário":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="este nome de usuário já está em uso")
    if conflict:
        raise taken
    password_hash = await run_in_threadpool(hash_password, payload.password)
    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        phone=payload.phone,
        username=payload.username,
        password_hash=password_hash,
        role=UserRole.CUSTOMER,
    )
    db.add(user)
    try:
        await db.flush()
        raw_refresh = await persist_refresh_token(db, user, request)
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise taken from exc
    if user.email:
        shop_name = (await load_shop_settings(db)).name
        background.add_task(
            deliver_email,
            user.email,
            "REGISTRATION_CONFIRMED",
            f"Cadastro confirmado | {shop_name}",
            f"<p>Olá, {escape(user.full_name)}.</p><p>Seu cadastro em {escape(shop_name)} foi confirmado.</p>",
        )
    set_refresh_cookie(response, shop, raw_refresh)
    return auth_response(user)


@router.post("/login", response_model=AuthResponse | PasswordChangeRequired)
async def login(
    payload: LoginRequest, request: Request, response: Response, shop: CurrentShop, db: DbSession
) -> AuthResponse | PasswordChangeRequired:
    identifier = payload.identifier.strip()
    ip = rate_limit.client_ip(request)
    account_key = f"{ip}|{shop.id}|{identifier.lower()}"
    rate_limit.login_by_ip.acquire(ip)
    rate_limit.login_by_account.acquire(account_key)

    user = await find_by_identifier(db, identifier)
    password_ok = await run_in_threadpool(
        verify_password, payload.password, user.password_hash if user else DUMMY_PASSWORD_HASH
    )
    now = datetime.now(UTC)
    locked = user is not None and user.locked_until is not None and user.locked_until > now
    if user is None or not user.is_active or locked or not password_ok:
        if user is not None and not locked and not password_ok:
            user.failed_login_attempts += 1
            temporary = user.temporary_password_expires_at is not None
            if temporary and user.failed_login_attempts >= TEMPORARY_PASSWORD_ATTEMPTS:
                user.temporary_password_expires_at = min(now, user.temporary_password_expires_at)
            if user.failed_login_attempts >= ACCOUNT_LOCK_THRESHOLD:
                user.failed_login_attempts = 0
                user.locked_until = now + ACCOUNT_LOCK_DURATION
            await db.commit()
        # Mesma resposta em todos os casos: não revela se a conta existe, está inativa ou bloqueada.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="credenciais inválidas")

    rate_limit.login_by_ip.refund(ip)
    rate_limit.login_by_account.reset(account_key)
    if temporary_password_expired(user):
        # Só quem digitou a senha certa chega aqui: dizer o motivo não revela a conta a estranhos.
        issuer = "ao suporte" if user.role == UserRole.ADMIN else "à barbearia"
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=f"esta senha provisória venceu; peça outra {issuer}"
        )
    user.failed_login_attempts = 0
    user.locked_until = None
    if user.temporary_password_expires_at is not None:
        token = await create_reset_token(db, user, now)
        await db.commit()
        return PasswordChangeRequired(password_change_token=token)
    raw_refresh = await persist_refresh_token(db, user, request)
    await db.commit()
    set_refresh_cookie(response, shop, raw_refresh)
    return auth_response(user)


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    request: Request, response: Response, shop: CurrentShop, db: DbSession
) -> AuthResponse:
    refresh_token = request.cookies.get(refresh_cookie(shop.id))
    invalid_session = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="sessão inválida")
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="sessão ausente")
    stored = await db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)).with_for_update()
    )
    now = datetime.now(UTC)
    if stored is None or stored.expires_at <= now:
        raise invalid_session
    if stored.revoked_at is not None:
        if stored.replaced_by_id is None:
            raise invalid_session
        replacement = await db.get(RefreshToken, stored.replaced_by_id)
        recent = now - stored.revoked_at <= REFRESH_REUSE_LEEWAY
        if not recent:
            await revoke_sessions(db, stored.user_id)
            record_audit(db, request, stored.user_id, "REFRESH_TOKEN_REUSED", "User", str(stored.user_id))
            await db.commit()
        if not recent or replacement is None or replacement.revoked_at is not None:
            raise invalid_session
    user = await db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise invalid_session
    new_raw = await persist_refresh_token(db, user, request)
    await db.flush()
    if stored.revoked_at is None:
        stored.revoked_at = now
        stored.replaced_by_id = await db.scalar(
            select(RefreshToken.id).where(RefreshToken.token_hash == hash_token(new_raw))
        )
    await db.commit()
    set_refresh_cookie(response, shop, new_raw)
    return auth_response(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, shop: CurrentShop, db: DbSession) -> None:
    refresh_token = request.cookies.get(refresh_cookie(shop.id))
    if refresh_token:
        stored = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token)))
        if stored and stored.revoked_at is None:
            stored.revoked_at = datetime.now(UTC)
            await db.commit()
    response.delete_cookie(refresh_cookie(shop.id), path=REFRESH_COOKIE_PATH)


@router.get("/me", response_model=UserResponse)
async def me(user: Annotated[User, Depends(get_current_user)]) -> UserResponse:
    return UserResponse.model_validate(user)


@router.patch("/me", response_model=UserResponse)
async def update_me(
    payload: UpdateProfileRequest,
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    db: DbSession,
) -> UserResponse:
    refresh_token = request.cookies.get(refresh_cookie(user.shop_id))
    updates = payload.model_dump(exclude_unset=True)
    current_password = updates.pop("current_password", None)
    if "email" in updates:
        updates["email"] = normalize_email(updates["email"])
    if user.role == UserRole.CUSTOMER and "phone" in updates and not updates["phone"]:
        raise HTTPException(status_code=422, detail="informe seu telefone com DDD")
    if not updates.get("email", user.email) and not updates.get("phone", user.phone):
        raise HTTPException(status_code=422, detail="informe e-mail ou telefone")

    changes_password = "password" in updates
    # E-mail recebe a recuperação de senha e todos servem de login: trocá-los equivale a trocar a senha.
    changes_login = any(
        field in updates and updates[field] != getattr(user, field) for field in ("email", "phone", "username")
    )
    if changes_password or changes_login:
        key = f"profile|{user.id}"
        rate_limit.login_by_account.acquire(key)
        if not current_password or not await run_in_threadpool(
            verify_password, current_password, user.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="informe sua senha atual corretamente para alterar usuário, telefone, e-mail ou senha",
            )
        rate_limit.login_by_account.reset(key)
    # Só depois da senha, para não servir de consulta a telefones e e-mails alheios.
    conflict = await find_conflict(
        db,
        username=updates.get("username"),
        email=updates.get("email"),
        phone=updates.get("phone"),
        ignore=user.id,
    )
    if conflict:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"este {conflict} já está em uso")
    if changes_password:
        updates["password_hash"] = await run_in_threadpool(hash_password, updates.pop("password"))
        user.temporary_password_expires_at = None
        await revoke_sessions(db, user.id, keep_token_hash=hash_token(refresh_token) if refresh_token else None)
    for field, value in updates.items():
        setattr(user, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="dados já cadastrados") from exc
    return UserResponse.model_validate(user)


@router.post("/password-reset/request")
async def request_password_reset(
    payload: PasswordResetRequest, request: Request, shop: CurrentShop, db: DbSession, background: BackgroundTasks
) -> dict[str, str]:
    email = payload.email.lower()
    rate_limit.password_reset_by_ip.acquire(rate_limit.client_ip(request))
    rate_limit.password_reset_by_account.acquire(f"{shop.id}|{email}")
    background.add_task(asyncio.sleep, PASSWORD_RESET_SECONDS)
    user = await db.scalar(select(User).where(func.lower(User.email) == email, User.is_active.is_(True)))
    if user and user.email:
        raw_token = await create_reset_token(db, user, datetime.now(UTC))
        await db.commit()
        shop_name = (await load_shop_settings(db)).name
        reset_url = f"{get_settings().app_base_url}/{shop.slug}/reset-password?token={raw_token}"
        background.add_task(
            deliver_email,
            user.email,
            "PASSWORD_RESET_REQUESTED",
            f"Redefinição de senha | {shop_name}",
            f'<p>Olá, {escape(user.full_name)}.</p><p><a href="{escape(reset_url)}">Redefina sua senha</a>. '
            "O link expira em 30 minutos.</p>",
        )
    return {"message": "se os dados estiverem corretos, você receberá instruções para redefinir a senha"}


async def create_reset_token(db: DbSession, user: User, now: datetime) -> str:
    """Autoriza criar uma nova senha por 30 minutos; os pedidos anteriores deixam de valer."""
    raw_token = create_opaque_token()
    await invalidate_reset_tokens(db, user, now)
    db.add(
        PasswordResetToken(user_id=user.id, token_hash=hash_token(raw_token), expires_at=now + timedelta(minutes=30))
    )
    return raw_token


async def invalidate_reset_tokens(db: DbSession, user: User, now: datetime) -> None:
    await db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )


@router.post("/password-reset/confirm")
async def confirm_password_reset(
    payload: PasswordResetConfirm, request: Request, _: CurrentShop, db: DbSession
) -> dict[str, str]:
    rate_limit.password_reset_by_ip.acquire(f"confirm|{rate_limit.client_ip(request)}")
    invalid_token = HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="token inválido ou expirado")
    now = datetime.now(UTC)
    token = await db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_token(payload.token), PasswordResetToken.used_at.is_(None))
        .with_for_update()
    )
    if token is None or token.expires_at <= now:
        raise invalid_token
    user = await db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise invalid_token
    user.password_hash = await run_in_threadpool(hash_password, payload.password)
    user.temporary_password_expires_at = None
    user.failed_login_attempts = 0
    user.locked_until = None
    await invalidate_reset_tokens(db, user, now)
    await revoke_sessions(db, user.id)
    await db.commit()
    return {"message": "senha redefinida com sucesso"}
