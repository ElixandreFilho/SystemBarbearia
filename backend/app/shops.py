"""Separação dos dados por barbearia.

O filtro fica aqui, e não em cada rota: toda leitura, alteração ou exclusão de uma tabela com
`ShopMixin` só alcança a barbearia da sessão, e todo registro novo nasce nela. Sessão sem
barbearia definida não lê nem grava nada dessas tabelas.
"""

import re
import unicodedata
from uuid import UUID

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from app.models import ShopMixin

SESSION_KEY = "shop_id"
# Uso raro e deliberado: `.execution_options(all_shops=True)`.
ALL_SHOPS = "all_shops"
# Endereços que a própria aplicação usa ou pode vir a usar.
RESERVED_SLUGS = {
    "admin", "api", "assets", "cadastro", "dashboard", "health", "login", "recuperar-senha", "reset-password", "sistema",
}  # fmt: skip


class MissingShopError(RuntimeError):
    pass


def enter_shop(db: AsyncSession | Session, shop_id: UUID) -> None:
    """Prende a sessão a uma barbearia. Trocar no meio do pedido é erro de programação."""
    if db.info.setdefault(SESSION_KEY, shop_id) != shop_id:
        raise MissingShopError("a sessão já pertence a outra barbearia")


def current_shop_id(db: AsyncSession | Session) -> UUID:
    shop_id = db.info.get(SESSION_KEY)
    if shop_id is None:
        raise MissingShopError("nenhuma barbearia definida para esta sessão")
    return shop_id


def make_slug(name: str) -> str:
    """ "Barbearia do João" vira "barbearia-do-joao"."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60].strip("-")
    return slug if len(slug) >= 3 and slug not in RESERVED_SLUGS else f"barbearia-{slug}".strip("-")


@event.listens_for(Session, "do_orm_execute")
def read_only_own_shop(state: ORMExecuteState) -> None:
    # Recarregar um objeto já lido não precisa de filtro: ele só foi lido por ser desta barbearia.
    if state.is_column_load or state.execution_options.get(ALL_SHOPS):
        return
    if not (state.is_select or state.is_update or state.is_delete):
        return
    shop_id = state.session.info.get(SESSION_KEY)
    if shop_id is None and any(issubclass(mapper.class_, ShopMixin) for mapper in state.all_mappers):
        raise MissingShopError("consulta a dados de barbearia sem uma barbearia definida")
    state.statement = state.statement.options(
        with_loader_criteria(ShopMixin, lambda cls: cls.shop_id == shop_id, include_aliases=True)
    )


@event.listens_for(Session, "before_flush")
def write_only_own_shop(session: Session, *_: object) -> None:
    for row in (*session.new, *session.dirty, *session.deleted):
        if not isinstance(row, ShopMixin):
            continue
        shop_id = current_shop_id(session)
        if row.shop_id is None and row in session.new:
            row.shop_id = shop_id
        if row.shop_id != shop_id:
            raise MissingShopError("registro de outra barbearia")
