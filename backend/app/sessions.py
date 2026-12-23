from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken


async def revoke_sessions(db: AsyncSession, user_id: UUID, *, keep_token_hash: str | None = None) -> None:
    """Encerra as sessões do usuário; o access token já emitido expira sozinho em minutos."""
    query = update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
    if keep_token_hash:
        query = query.where(RefreshToken.token_hash != keep_token_hash)
    await db.execute(query.values(revoked_at=datetime.now(UTC)))
