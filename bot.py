from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from wordstat_bot.config import Settings
from wordstat_bot.handlers import JobRegistry, router
from wordstat_bot.semantic_service import SemanticService
from wordstat_bot.wordstat_client import WordstatClient


async def main() -> None:
    settings = Settings.from_env()
    bot = Bot(
        token=settings.telegram_bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher()
    dispatcher.include_router(router)

    async with WordstatClient(
        settings.yandex_api_key,
        settings.yandex_folder_id,
        requests_per_second=settings.requests_per_second,
    ) as wordstat_client:
        semantic_service = SemanticService(
            wordstat_client,
            regions=settings.wordstat_regions,
            num_phrases=settings.wordstat_num_phrases,
            concurrency=settings.concurrency,
            max_report_phrases=settings.max_report_phrases,
        )
        try:
            await bot.delete_webhook(drop_pending_updates=False)
            await dispatcher.start_polling(
                bot,
                settings=settings,
                semantic_service=semantic_service,
                job_registry=JobRegistry(),
            )
        finally:
            await bot.session.close()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stdout,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    asyncio.run(main())
