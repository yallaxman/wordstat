from __future__ import annotations

import asyncio
import io
import logging

from aiogram import Bot, F, Router, html
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message

from .config import Settings
from .formatter import format_markdown, report_filename
from .parser import SeedParseError, parse_seeds
from .semantic_service import SemanticService

logger = logging.getLogger(__name__)
router = Router(name=__name__)


class JobRegistry:
    def __init__(self) -> None:
        self._active_users: set[int] = set()
        self._lock = asyncio.Lock()

    async def acquire(self, user_id: int) -> bool:
        async with self._lock:
            if user_id in self._active_users:
                return False
            self._active_users.add(user_id)
            return True

    async def release(self, user_id: int) -> None:
        async with self._lock:
            self._active_users.discard(user_id)


@router.message(Command("start"))
@router.message(Command("help"))
async def help_handler(message: Message, settings: Settings) -> None:
    if not _is_allowed(message, settings):
        await _deny(message)
        return
    await message.answer(
        "<b>Сборщик семантики Wordstat</b>\n\n"
        "Пришлите один запрос обычным сообщением или несколько запросов — "
        "по одному на строку. Также можно отправить файл <code>.md</code>.\n\n"
        f"Лимит одной пачки: <b>{settings.max_seeds}</b> запросов.\n"
        "В результате придёт Markdown-файл с частотностями, вложенными "
        "запросами и ассоциациями.\n\n"
        "Команда <code>/myid</code> показывает ваш Telegram ID."
    )


@router.message(Command("myid"))
async def my_id_handler(message: Message) -> None:
    if message.from_user:
        await message.answer(f"Ваш Telegram ID: <code>{message.from_user.id}</code>")


@router.message(F.document)
async def document_handler(
    message: Message,
    bot: Bot,
    settings: Settings,
    semantic_service: SemanticService,
    job_registry: JobRegistry,
) -> None:
    if not _is_allowed(message, settings):
        await _deny(message)
        return
    document = message.document
    if document is None:
        return
    filename = (document.file_name or "").lower()
    if not filename.endswith((".md", ".markdown")):
        await message.answer(
            "Поддерживаются Markdown-файлы с расширением .md или .markdown."
        )
        return
    if document.file_size and document.file_size > settings.max_input_file_bytes:
        await message.answer(
            f"Файл слишком большой. Лимит: {settings.max_input_file_bytes // 1024} КБ."
        )
        return

    buffer = io.BytesIO()
    await bot.download(document, destination=buffer)
    try:
        content = buffer.getvalue().decode("utf-8-sig")
    except UnicodeDecodeError:
        await message.answer("Файл должен быть сохранён в кодировке UTF-8.")
        return
    await _process_content(message, content, settings, semantic_service, job_registry)


@router.message(F.text)
async def text_handler(
    message: Message,
    settings: Settings,
    semantic_service: SemanticService,
    job_registry: JobRegistry,
) -> None:
    if not _is_allowed(message, settings):
        await _deny(message)
        return
    if not message.text or message.text.startswith("/"):
        return
    await _process_content(
        message, message.text, settings, semantic_service, job_registry
    )


@router.message()
async def unsupported_handler(message: Message, settings: Settings) -> None:
    if not _is_allowed(message, settings):
        await _deny(message)
        return
    await message.answer("Пришлите текстовый запрос или Markdown-файл .md.")


async def _process_content(
    message: Message,
    content: str,
    settings: Settings,
    semantic_service: SemanticService,
    job_registry: JobRegistry,
) -> None:
    try:
        seeds = parse_seeds(content, max_seeds=settings.max_seeds)
    except SeedParseError as exc:
        await message.answer(html.quote(str(exc)))
        return

    user_id = message.from_user.id if message.from_user else message.chat.id
    if not await job_registry.acquire(user_id):
        await message.answer(
            "Предыдущая пачка ещё обрабатывается. Дождитесь готового файла."
        )
        return

    status = await message.answer(
        f"Собираю семантику: <b>0/{len(seeds)}</b>. Это может занять несколько минут."
    )
    last_shown = 0

    async def show_progress(completed: int, total: int) -> None:
        nonlocal last_shown
        if completed != total and completed - last_shown < 5:
            return
        last_shown = completed
        try:
            await status.edit_text(
                f"Собираю семантику: <b>{completed}/{total}</b>. "
                "Учитываю лимиты Wordstat."
            )
        except Exception:
            logger.debug("Не удалось обновить прогресс", exc_info=True)

    try:
        report = await semantic_service.collect(seeds, progress=show_progress)
        markdown = format_markdown(report)
        output = BufferedInputFile(markdown.encode("utf-8"), filename=report_filename())
        caption = (
            f"Готово: {len(report.phrases)} уникальных фраз, "
            f"успешно обработано {len(report.summaries)}/{len(report.seeds)}."
        )
        if report.errors:
            caption += f" Ошибок: {len(report.errors)} — детали внутри файла."
        await message.answer_document(document=output, caption=caption)
        try:
            await status.delete()
        except Exception:
            logger.debug("Не удалось удалить сообщение прогресса", exc_info=True)
    except Exception:
        logger.exception("Ошибка обработки семантики")
        await status.edit_text(
            "Не удалось сформировать отчёт из-за внутренней ошибки. "
            "Подробности записаны в журнал бота."
        )
    finally:
        await job_registry.release(user_id)


def _is_allowed(message: Message, settings: Settings) -> bool:
    if not settings.allowed_user_ids:
        return True
    return bool(message.from_user and message.from_user.id in settings.allowed_user_ids)


async def _deny(message: Message) -> None:
    user_id = message.from_user.id if message.from_user else "неизвестен"
    await message.answer(
        f"Доступ к боту закрыт. Ваш Telegram ID: <code>{user_id}</code>."
    )
