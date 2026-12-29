"""Cria o login do dono do sistema ou troca a senha dele. Entra em /sistema."""

import argparse
import asyncio
import re
from getpass import getpass

from sqlalchemy import delete, select

from app.db import session_factory
from app.models import Owner, OwnerSession
from app.security import hash_password

MIN_PASSWORD_LENGTH = 10


def read_password() -> str:
    """Digitada sem aparecer na tela nem ficar no histórico do terminal."""
    password = getpass("Senha: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SystemExit(f"a senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres")
    if getpass("Repita a senha: ") != password:
        raise SystemExit("as senhas não coincidem")
    return password


async def save_owner(name: str, email: str, password: str) -> None:
    async with session_factory() as db:
        owner = await db.scalar(select(Owner).where(Owner.email == email))
        if owner is None:
            owner = Owner(email=email)
            db.add(owner)
        else:
            # Trocar a senha encerra as sessões abertas.
            await db.execute(delete(OwnerSession).where(OwnerSession.owner_id == owner.id))
        owner.name = name
        owner.password_hash = hash_password(password)
        owner.failed_login_attempts = 0
        owner.locked_until = None
        await db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    email = args.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise SystemExit("e-mail inválido")
    asyncio.run(save_owner(args.name.strip(), email, read_password()))
    print("Login do dono do sistema configurado. Entre em /sistema.")


if __name__ == "__main__":
    main()
