"""Asinxron SQLAlchemy ulanishi."""

from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database.models import Base, IdentityVisibility, NameFeatureEpoch, User


class Database:
    """Asinxron baza ulanishi va sessiyalarini boshqaradi."""

    def __init__(self, url: str) -> None:
        """Obyekt uchun zarur bog'lanish va sozlamalarni tayyorlaydi."""
        self.engine = create_async_engine(url, hide_parameters=True)

        if self.engine.dialect.name == "sqlite":
            @event.listens_for(self.engine.sync_engine, "connect")
            def enable_foreign_keys(dbapi_connection, _connection_record) -> None:
                """SQLite ulanishida tashqi kalit tekshiruvini yoqadi."""
                cursor = dbapi_connection.cursor()
                try:
                    cursor.execute("PRAGMA foreign_keys=ON")
                finally:
                    cursor.close()

        self.sessions = async_sessionmaker(
            bind=self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

    async def initialize(self) -> None:
        """Jadvallarni yaratadi va boshlang'ich yozuvlarni tayyorlaydi."""
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        async with self.sessions.begin() as session:
            epoch = await session.get(NameFeatureEpoch, 1)
            if epoch is None:
                session.add(NameFeatureEpoch(id=1))

            # Eski foydalanuvchilar uchun standart share_name=True ni bir marta to'ldiradi.
            user_ids = list(await session.scalars(select(User.telegram_id)))
            if user_ids:
                rows = [{"user_id": uid, "share_name": True} for uid in user_ids]
                dialect = self.engine.dialect.name
                if dialect == "sqlite":
                    await session.execute(
                        sqlite_insert(IdentityVisibility).values(rows).on_conflict_do_nothing()
                    )
                elif dialect == "postgresql":
                    await session.execute(
                        pg_insert(IdentityVisibility).values(rows).on_conflict_do_nothing()
                    )
                else:
                    for uid in user_ids:
                        if await session.get(IdentityVisibility, uid) is None:
                            session.add(IdentityVisibility(user_id=uid, share_name=True))

    async def close(self) -> None:
        """Baza ulanishlarini yopadi."""
        await self.engine.dispose()
