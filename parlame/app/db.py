from app.core.config import settings
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlmodel import SQLModel
import ssl

DB_URL = settings.DB_URL

ssl_context = ssl.create_default_context()

engine = create_async_engine(settings.DB_URL, 
                             echo=True,
                            connect_args={"ssl": ssl_context})

async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False
)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


async def get_session():
    async with async_session() as session:
        yield session
