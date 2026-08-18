from __future__ import annotations

import asyncio

from aiogram import Bot

from wordstat_bot.config import Settings
from wordstat_bot.wordstat_client import WordstatClient


async def main() -> None:
    settings = Settings.from_env()

    bot = Bot(settings.telegram_bot_token)
    try:
        me = await bot.get_me()
        print(f"Telegram: OK (@{me.username}, id={me.id})")
    finally:
        await bot.session.close()

    async with WordstatClient(
        settings.yandex_api_key,
        settings.yandex_folder_id,
        requests_per_second=settings.requests_per_second,
    ) as client:
        result = await client.get_top_requests(
            "seo блог",
            num_phrases=5,
            regions=settings.wordstat_regions,
        )
        print(
            "Wordstat: OK "
            f"(total={result.total_count}, results={len(result.results)}, "
            f"associations={len(result.associations)})"
        )


if __name__ == "__main__":
    asyncio.run(main())
