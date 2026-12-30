"""AnonimBot konfiguratsiyasi."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str = field(repr=False)
    database_url: str = field(repr=False)


def load_settings() -> Settings:
    """Muhit o‘zgaruvchilarini o‘qiydi va majburiy qiymatlarni tekshiradi."""
    load_dotenv(BASE_DIR / ".env", override=False)
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise ValueError("BOT_TOKEN sozlanmagan. Uni .env fayliga kiriting.")

    default_database = f"sqlite+aiosqlite:///{BASE_DIR / 'anonim_bot.db'}"
    database_url = os.getenv("DATABASE_URL", "").strip() or default_database
    return Settings(bot_token=token, database_url=database_url)
