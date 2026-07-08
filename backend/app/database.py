from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.config import settings

DATABASE_URL = settings.database_url

engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with async_session() as session:
        yield session


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with engine.connect() as conn:
        result = await conn.exec_driver_sql(
            "SELECT name FROM pragma_table_info('messages') WHERE name='artifact_id'"
        )
        if not result.fetchone():
            await conn.exec_driver_sql(
                "ALTER TABLE messages ADD COLUMN artifact_id TEXT REFERENCES artifacts(id)"
            )
        await conn.commit()
