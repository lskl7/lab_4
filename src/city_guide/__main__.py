import asyncio
import logging
import os

import httpx
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from dotenv import load_dotenv

from city_guide.application.service import CityService
from city_guide.infrastructure.geonames import GeoNamesClient
from city_guide.infrastructure.sqlite import SQLiteUsers
from city_guide.presentation.handlers import create_router


async def run_bot(token: str, username: str, database: str) -> None:
    async with (
        Bot(
            token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML)
        ) as bot,
        httpx.AsyncClient() as client,
    ):
        await bot.delete_my_commands()
        users = SQLiteUsers(database)
        dispatcher = Dispatcher(
            storage=MemoryStorage(),
            service=CityService(GeoNamesClient(username, client), users),
        )
        dispatcher.include_router(create_router())
        try:
            await dispatcher.start_polling(
                bot,
                allowed_updates=dispatcher.resolve_used_update_types(),
                handle_as_tasks=False,
            )
        finally:
            await dispatcher.storage.close()
            users.close()


def main() -> None:
    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    username = os.getenv("GEONAMES_USERNAME")
    if not token or not username:
        raise SystemExit("Заполните TELEGRAM_BOT_TOKEN и GEONAMES_USERNAME в .env.")
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(
            run_bot(token, username, os.getenv("DATABASE_PATH", "data/users.sqlite3"))
        )
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
