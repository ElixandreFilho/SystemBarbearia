import argparse
import asyncio

from sqlalchemy import select

from app.accounts import normalize_phone
from app.db import session_factory
from app.models import BarbershopSettings, Shop, User, UserRole
from app.security import hash_password
from app.shops import RESERVED_SLUGS, enter_shop, make_slug


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cria ou atualiza o administrador de uma barbearia.")
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--phone")
    parser.add_argument("--shop", help="endereço da barbearia; dispensável quando só existe uma")
    parser.add_argument("--new-shop", metavar="NOME", help="cria uma barbearia com este nome antes do administrador")
    return parser.parse_args()


async def find_or_create_shop(db, slug: str | None, new_name: str | None) -> Shop:
    if new_name:
        slug = slug or make_slug(new_name)
        if slug in RESERVED_SLUGS or slug != make_slug(slug):
            raise SystemExit(f"endereço inválido: {slug}")
        if await db.scalar(select(Shop.id).where(Shop.slug == slug)):
            raise SystemExit(f"já existe uma barbearia com o endereço {slug}")
        shop = Shop(slug=slug)
        db.add(shop)
        await db.flush()
        enter_shop(db, shop.id)
        db.add(BarbershopSettings(name=new_name.strip()))
        return shop
    query = select(Shop).order_by(Shop.slug)
    shops = list(await db.scalars(query.where(Shop.slug == slug) if slug else query))
    if len(shops) != 1:
        raise SystemExit("informe --shop com o endereço de uma barbearia existente")
    enter_shop(db, shops[0].id)
    return shops[0]


async def main() -> None:
    args = parse_args()
    email = args.email.strip().lower()
    phone = normalize_phone(args.phone) if args.phone else None
    async with session_factory() as db:
        shop = await find_or_create_shop(db, args.shop, args.new_shop)
        admin = await db.scalar(select(User).where(User.email == email))
        if admin is None:
            admin = User(
                full_name=args.name.strip(),
                email=email,
                phone=phone,
                password_hash=hash_password(args.password),
                role=UserRole.ADMIN,
            )
            db.add(admin)
        else:
            admin.full_name = args.name.strip()
            admin.phone = phone
            admin.password_hash = hash_password(args.password)
            admin.temporary_password_expires_at = None
            admin.role = UserRole.ADMIN
            admin.is_active = True
        await db.commit()
        print(f"Administrador configurado: {admin.email} em /{shop.slug}")


if __name__ == "__main__":
    asyncio.run(main())
