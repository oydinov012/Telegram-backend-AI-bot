"""Bot tashqarisidan (Celery worker'dan) Telegram'ga xabar yuborish."""

import asyncio
import logging

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from django.conf import settings

from .dispatcher import create_bot

logger = logging.getLogger(__name__)


def xabar_yubor(chat_id: int, matn: str) -> bool:
    """Shaxsiy chatga xabar yuboradi. Foydalanuvchi botni to'xtatgan bo'lsa, False qaytaradi."""
    return asyncio.run(_yubor(chat_id, matn))


async def _yubor(chat_id: int, matn: str) -> bool:
    async with create_bot(settings.TELEGRAM_BOT_TOKEN) as bot:
        try:
            await bot.send_message(chat_id, matn)
        except (TelegramForbiddenError, TelegramBadRequest) as xato:
            logger.warning("%s ga xabar yetmadi: %s", chat_id, xato)
            return False
    return True
