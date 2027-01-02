"""Mahalliy administrator uchun saqlangan shikoyatlarni ko‘rsatadi."""

import asyncio
import json

from sqlalchemy import select

from config import load_settings
from database.engine import Database
from database.models import Message, Report


async def main() -> None:
    """Saqlangan shikoyatlarni mahalliy admin uchun chiqaradi."""
    database = Database(load_settings().database_url)
    try:
        async with database.sessions() as session:
            rows = await session.execute(select(Report, Message)
                .join(Message, Message.id == Report.message_id)
                .order_by(Report.created_at.desc()))
            found = False
            for report, message in rows:
                found = True
                print(f"{report.created_at:%Y-%m-%d %H:%M} UTC | {message.id}")
                print(json.dumps({"type": message.media.kind if message.media else "text",
                                  "caption_or_text": message.body}, ensure_ascii=False))
            if not found:
                print("Shikoyatlar yo‘q.")
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())
