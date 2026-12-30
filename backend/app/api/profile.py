"""Foto de perfil e dados públicos da barbearia."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.config import get_settings
from app.dependencies import AnyShop, DbSession, get_current_user
from app.models import Avatar, User
from app.photos import read_photo, set_photo
from app.schedule.booking import load_shop_settings
from app.schemas import ShopResponse, UserResponse

router = APIRouter(prefix="/api/v1", tags=["profile"])
CurrentUser = Annotated[User, Depends(get_current_user)]

@router.get("/shop", response_model=ShopResponse)
async def get_shop(shop: AnyShop, db: DbSession) -> ShopResponse:
    """Público: a tela de login mostra o nome, e o aviso de indisponível também."""
    return ShopResponse(
        slug=shop.slug,
        name=(await load_shop_settings(db)).name,
        suspended=shop.suspended_at is not None,
        avatar_id=shop.avatar_id,
        password_reset_by_email=get_settings().emails_reach_customers,
    )


@router.put("/auth/me/avatar", response_model=UserResponse)
async def save_avatar(request: Request, user: CurrentUser, db: DbSession) -> User:
    await set_photo(db, user, await read_photo(request))
    await db.commit()
    return user


@router.delete("/auth/me/avatar", response_model=UserResponse)
async def remove_avatar(user: CurrentUser, db: DbSession) -> User:
    await set_photo(db, user, None)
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
