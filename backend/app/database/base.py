from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings


class Base(DeclarativeBase):
    pass


engine_kwargs = {"echo": settings.DEBUG}
if not settings.DATABASE_URL.startswith("sqlite"):
    engine_kwargs.update({
        "pool_size": settings.DATABASE_POOL_SIZE,
        "max_overflow": settings.DATABASE_MAX_OVERFLOW,
    })

engine = create_async_engine(
    settings.DATABASE_URL,
    **engine_kwargs
)

async_session_maker = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def get_session() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    import app.models  # Ensure all models are registered
    from sqlalchemy import text
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Ensure new columns exist on pre-existing SQLite databases
        if settings.DATABASE_URL.startswith("sqlite"):
            res = await conn.execute(text("PRAGMA table_info(acoustic_patterns)"))
            existing_cols = {row[1] for row in res.fetchall()}
            alter_cols = [
                ("human_label", "VARCHAR(255)"),
                ("sound_category", "VARCHAR(100)"),
                ("is_biological", "BOOLEAN DEFAULT 1"),
                ("is_unique", "BOOLEAN DEFAULT 0"),
                ("parent_pattern_id", "INTEGER"),
                ("merged_into_pattern_id", "INTEGER"),
            ]
            for col_name, col_type in alter_cols:
                if col_name not in existing_cols:
                    await conn.execute(text(f"ALTER TABLE acoustic_patterns ADD COLUMN {col_name} {col_type}"))