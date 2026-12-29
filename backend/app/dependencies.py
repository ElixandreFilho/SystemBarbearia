from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import Shop, User, UserRole
from app.rate_limit import client_ip, public_schedule_by_ip
from app.security import decode_access_token
from app.shops import ALL_SHOPS, enter_shop

bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_requested_shop(
    db: DbSession, slug: Annotated[str | None, Header(alias="X-Shop", max_length=60)] = None
) -> Shop | None:
    """Barbearia do endereço aberto no navegador."""
    if slug is None:
        return None
    shop = await db.scalar(select(Shop).where(Shop.slug == slug.lower()))
    if shop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="barbearia não encontrada")
    return shop


RequestedShop = Annotated[Shop | None, Depends(get_requested_shop)]


def refuse_suspended(shop: Shop) -> None:
    # Um código só para isto: a tela mostra o aviso sem encerrar a sessão, que volta a valer ao reativar.
    if shop.suspended_at is not None:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail="agenda temporariamente indisponível")


async def get_any_shop(db: DbSession, shop: RequestedShop) -> Shop:
    """Inclui as suspensas. Sem endereço, só serve quando existe uma única barbearia."""
    if shop is None:
        shops = list(await db.scalars(select(Shop).limit(2)))
        if len(shops) != 1:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="abra o link da sua barbearia")
        shop = shops[0]
    enter_shop(db, shop.id)
    return shop


async def get_shop(shop: Annotated[Shop, Depends(get_any_shop)]) -> Shop:
    """Para rotas sem login."""
    refuse_suspended(shop)
    return shop


AnyShop = Annotated[Shop, Depends(get_any_shop)]
CurrentShop = Annotated[Shop, Depends(get_shop)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
    shop: RequestedShop,
) -> User:
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="credenciais inválidas")
    if credentials is None:
        raise unauthorized
    try:
        user_id, _ = decode_access_token(credentials.credentials)
    except Exception as exc:
        raise unauthorized from exc
    # É a conta que diz qual é a barbearia; daqui em diante a sessão só enxerga a dela.
    user = await db.scalar(
        select(User).where(User.id == user_id, User.is_active.is_(True)).execution_options(**{ALL_SHOPS: True})
    )
    if user is None or (shop is not None and user.shop_id != shop.id):
        raise unauthorized
    refuse_suspended(shop or await db.get_one(Shop, user.shop_id))
    enter_shop(db, user.shop_id)
    return user


async def get_visitor_or_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
    shop: RequestedShop,
) -> User | None:
    """Consulta aberta: sem login devolve None e conta no limite por IP. Token inválido continua sendo recusado."""
    if credentials is None:
        public_schedule_by_ip.acquire(client_ip(request))
        await get_shop(await get_any_shop(db, shop))
        return None
    return await get_current_user(credentials, db, shop)


def require_role(role: UserRole):
    async def dependency(user: Annotated[User, Depends(get_current_user)]) -> User:
        if user.role != role:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="acesso não autorizado")
        return user

    return dependency
