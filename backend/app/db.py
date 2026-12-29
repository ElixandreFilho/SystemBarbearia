from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings
from app.database_url import async_database

database_url, connect_args = async_database(get_settings().database_url)
# O banco na nuvem dorme quando fica parado e derruba as conexões abertas: confere antes de usar.
engine = create_async_engine(database_url, connect_args=connect_args, pool_pre_ping=True)
session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session
