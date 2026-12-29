"""Senha provisória: gerada para o cliente pelo barbeiro e para o barbeiro pelo dono do sistema."""

from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.accounts import TEMPORARY_PASSWORD_DURATION, new_temporary_password
from app.models import PasswordResetToken, User
from app.schemas import TemporaryPasswordResponse
from app.security import hash_password
from app.sessions import revoke_sessions


async def set_temporary_password(user: User) -> TemporaryPasswordResponse:
    password = new_temporary_password()
    expires_at = datetime.now(UTC) + TEMPORARY_PASSWORD_DURATION
    user.password_hash = await run_in_threadpool(hash_password, password)
    user.temporary_password_expires_at = expires_at
    user.failed_login_attempts = 0
    user.locked_until = None
    return TemporaryPasswordResponse(temporary_password=password, expires_at=expires_at)


async def replace_password(db: AsyncSession, user: User) -> TemporaryPasswordResponse:
    """Troca a senha esquecida. Sessões, links e trocas de senha pendentes também deixam de valer."""
    access = await set_temporary_password(user)
    await db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=datetime.now(UTC))
    )
    await revoke_sessions(db, user.id)
    return access
