"""Foto de pessoas e de barbearias: conferência do arquivo, troca e remoção."""

from uuid import uuid4

from fastapi import HTTPException, Request, status
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Avatar, Shop, User

# O navegador já envia a foto reduzida; o limite só barra envios fora da tela.
MAX_PHOTO_BYTES = 512 * 1024


def detect_image_type(data: bytes) -> str | None:
    """Confere a assinatura do arquivo: o tipo declarado por quem envia não é confiável."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def read_photo(request: Request) -> Avatar:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_PHOTO_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="a foto deve ter no máximo 512 KB"
            )
    data = bytes(body)
    content_type = detect_image_type(data)
    if content_type is None:
        raise HTTPException(status_code=422, detail="envie uma foto em JPG, PNG ou WebP")
    # O id muda a cada envio: serve de endereço não adivinhável e renova o cache.
    return Avatar(id=uuid4(), content_type=content_type, data=data)


async def set_photo(db: AsyncSession, target: User | Shop, photo: Avatar | None) -> None:
    """Troca a foto; sem `photo`, remove. Quem chama confirma a transação."""
    # A trava evita que dois envios simultâneos disputem a única foto.
    await db.refresh(target, with_for_update=True)
    previous = target.avatar_id
    if previous is not None:
        target.avatar_id = None
        await db.flush()
        await db.execute(delete(Avatar).where(Avatar.id == previous))
    if photo is not None:
        photo.user_id = target.id if isinstance(target, User) else None
        db.add(photo)
        await db.flush()
        target.avatar_id = photo.id
