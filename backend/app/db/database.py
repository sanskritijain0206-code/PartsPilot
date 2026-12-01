from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from app.config import settings

# Base class for SQLAlchemy models
Base = declarative_base()

# Configure engine arguments based on driver
engine_args = {
    "echo": settings.DEBUG,
    "future": True,
}

if settings.DATABASE_URL.startswith("sqlite"):
    # SQLite specific connect args
    # timeout: wait (instead of failing) when the background agent and an API request write at the same time
    engine_args["connect_args"] = {"check_same_thread": False, "timeout": 30}
else:
    # PostgreSQL / other production DBs
    engine_args["pool_size"] = 10
    engine_args["max_overflow"] = 20

# Create async engine
engine = create_async_engine(settings.DATABASE_URL, **engine_args)

# Create sessionmaker
async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def init_db() -> None:
    """
    Initializes database schema.
    Creates tables if they do not exist.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency yielding an async database session.
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
