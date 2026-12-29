"""Um único DATABASE_URL para a API (asyncpg) e as migrações (psycopg2).

Os serviços na nuvem entregam `postgresql://...?sslmode=require&channel_binding=require`. O asyncpg não
aceita esses parâmetros no endereço, e o psycopg2 não aceita o `ssl` do asyncpg.
"""
import ssl
from typing import Any

import certifi
from sqlalchemy.engine import URL, make_url


def _ssl_mode(url: URL) -> str | None:
    mode = url.query.get("sslmode") or url.query.get("ssl")
    return mode if isinstance(mode, str) else None


def async_database(database_url: str) -> tuple[URL, dict[str, Any]]:
    """Endereço e argumentos de conexão para o asyncpg."""
    url = make_url(database_url)
    mode = _ssl_mode(url)
    arguments: dict[str, Any] = {}
    if mode == "verify-full":
        arguments["ssl"] = ssl.create_default_context(cafile=certifi.where())
    elif mode:
        arguments["ssl"] = mode
    clean = url.difference_update_query(["ssl", "sslmode", "sslrootcert", "channel_binding"])
    return clean.set(drivername="postgresql+asyncpg"), arguments


def sync_database(database_url: str) -> URL:
    """Endereço para o psycopg2. Driver explícito: sem ele, o SQLAlchemy 2.1 exige o psycopg 3."""
    url = make_url(database_url)
    mode = _ssl_mode(url)
    url = url.difference_update_query(["ssl"])
    if mode:
        url = url.update_query_dict({"sslmode": mode})
    if mode == "verify-full" and "sslrootcert" not in url.query:
        url = url.update_query_dict({"sslrootcert": certifi.where()})
    return url.set(drivername="postgresql+psycopg2")
