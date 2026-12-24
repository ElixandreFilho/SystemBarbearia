"""Regras de identificação das contas: contato, nome de usuário e senha provisória."""

import re
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User

TEMPORARY_PASSWORD_DURATION = timedelta(hours=24)
# A senha provisória é curta para caber numa mensagem; por isso deixa de valer com poucos erros.
TEMPORARY_PASSWORD_ATTEMPTS = 10
TEMPORARY_PASSWORD_WORDS = (
    "barba", "bigode", "boina", "cabelo", "cadeira", "corte", "degrade", "espelho",
    "navalha", "pente", "pincel", "tesoura", "toalha", "topete", "tranca", "visual",
)  # fmt: skip


def normalize_email(email: str | None) -> str | None:
    return email.strip().lower() if email else None


def normalize_phone(phone: str) -> str:
    """Só DDD e número: "+55 (85) 99999-0000" e "85999990000" são o mesmo telefone."""
    digits = re.sub(r"\D", "", phone).lstrip("0")
    return digits[2:] if len(digits) in (12, 13) and digits.startswith("55") else digits


def new_temporary_password() -> str:
    return f"{secrets.choice(TEMPORARY_PASSWORD_WORDS)}-{secrets.randbelow(10_000):04}"


def temporary_password_expired(user: User) -> bool:
    expires_at = user.temporary_password_expires_at
    return expires_at is not None and expires_at <= datetime.now(UTC)


async def find_by_identifier(db: AsyncSession, identifier: str) -> User | None:
    """Usuário, telefone ou e-mail. Usuário começa com letra e não tem "@": um não se confunde com o outro."""
    value = identifier.strip().lower()
    phone = normalize_phone(value)
    conditions = [func.lower(User.email) == value, User.username == value, User.phone == value]
    if phone and not re.search(r"[a-z@]", value):
        conditions.append(User.phone == phone)
    # Cadastros antigos podem repetir o número com outra escrita: vale primeiro o idêntico ao digitado.
    return await db.scalar(select(User).where(or_(*conditions)).order_by(case((User.phone == value, 0), else_=1)).limit(1))


async def find_conflict(
    db: AsyncSession, *, username: str | None, email: str | None, phone: str | None, ignore: UUID | None = None
) -> str | None:
    """Qual dado já pertence a outra conta."""
    checks = (
        ("nome de usuário", username, User.username == username),
        ("telefone", phone, User.phone == phone),
        ("e-mail", email, func.lower(User.email) == email),
    )
    for label, value, condition in checks:
        if not value:
            continue
        query = select(User.id).where(condition)
        if ignore:
            query = query.where(User.id != ignore)
        if await db.scalar(query.limit(1)):
            return label
    return None
