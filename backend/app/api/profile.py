"""Foto de perfil e dados públicos da barbearia."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete

from app.dependencies import CurrentShop, DbSession, get_current_user
from app.models import Avatar, User
from app.schedule.booking import load_shop_settings
from app.schemas import ShopResponse, UserResponse

router = APIRouter(prefix="/api/v1", tags=["profile"])
CurrentUser = Annotated[User, Depends(get_current_user)]
# O navegador já envia a foto reduzida; o limite só barra envios fora da tela.
MAX_AVATAR_BYTES = 512 * 1024


def detect_image_type(data: bytes) -> str | None:
    """Confere a assinatura do arquivo: o tipo declarado por quem envia não é confiável."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def read_limited_body(request: Request, limit: int) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="a foto deve ter no máximo 512 KB"
            )
    return bytes(body)


@router.get("/shop", response_model=ShopResponse)
async def get_shop(shop: CurrentShop, db: DbSession) -> ShopResponse:
    """Público: a tela de login também mostra o nome da barbearia."""
    return ShopResponse(slug=shop.slug, name=(await load_shop_settings(db)).name)


@router.put("/auth/me/avatar", response_model=UserResponse)
async def save_avatar(request: Request, user: CurrentUser, db: DbSession) -> User:
    data = await read_limited_body(request, MAX_AVATAR_BYTES)
    content_type = detect_image_type(data)
    if content_type is None:
        raise HTTPException(status_code=422, detail="envie uma foto em JPG, PNG ou WebP")
    # A trava evita que dois envios simultâneos disputem a única foto do usuário.
    await db.refresh(user, with_for_update=True)
    await db.execute(delete(Avatar).where(Avatar.user_id == user.id))
    # O id muda a cada envio: serve de endereço não adivinhável e renova o cache.
    avatar = Avatar(id=uuid4(), user_id=user.id, content_type=content_type, data=data)
    db.add(avatar)
    user.avatar_id = avatar.id
    await db.commit()
    return user


@router.delete("/auth/me/avatar", response_model=UserResponse)
async def remove_avatar(user: CurrentUser, db: DbSession) -> User:
    await db.refresh(user, with_for_update=True)
    await db.execute(delete(Avatar).where(Avatar.user_id == user.id))
    user.avatar_id = None
    await db.commit()
    return user


@router.get("/avatars/{avatar_id}")
async def get_avatar(avatar_id: UUID, db: DbSession) -> Response:
    """Sem login porque a tag <img> não envia o token; só quem recebeu o id chega à foto."""
    avatar = await db.get(Avatar, avatar_id)
    if avatar is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="foto não encontrada")
    return Response(
        content=avatar.data,
        media_type=avatar.content_type,
        headers={"Cache-Control": "private, max-age=86400, immutable"},
    )
