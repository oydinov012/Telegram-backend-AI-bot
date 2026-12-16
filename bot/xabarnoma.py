"""Bot tashqarisidan (Celery worker'dan) Telegram'ga xabar yuborish."""

import asyncio
import logging
from collections.abc import Sequence

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardMarkup, InputMediaPhoto, ReplyParameters
from django.conf import settings

from .klient import create_bot

logger = logging.getLogger(__name__)


def xabar_yubor(
    chat_id: int, matn: str, rasmlar: Sequence[str] = (), markup: InlineKeyboardMarkup | None = None
) -> bool:
    """Shaxsiy chatga xabar yuboradi. Foydalanuvchi botni to'xtatgan bo'lsa, False qaytaradi.

    rasmlar: Telegram file_id lari. Ular matndan oldin alohida yuboriladi, chunki rasm izohi
    1024 belgidan oshmasligi kerak, nakladnoy natijasi esa uzunroq bo'ladi.
    """
    return asyncio.run(_yubor(chat_id, matn, rasmlar, markup))


async def _yubor(chat_id: int, matn: str, rasmlar: Sequence[str], markup: InlineKeyboardMarkup | None) -> bool:
    async with create_bot(settings.TELEGRAM_BOT_TOKEN) as bot:
        try:
            if len(rasmlar) == 1:
                await bot.send_photo(chat_id, rasmlar[0])
            elif rasmlar:
                await bot.send_media_group(chat_id, [InputMediaPhoto(media=r) for r in rasmlar[:10]])
            await bot.send_message(chat_id, matn, reply_markup=markup)
        except (TelegramForbiddenError, TelegramBadRequest) as xato:
            logger.warning("%s ga xabar yetmadi: %s", chat_id, xato)
            return False
    return True


def guruhga_yoz(chat_id: int, matn: str, javob_xabari: int) -> int | None:
    """Guruhdagi rasm xabariga javob yozadi va yangi xabar ID sini qaytaradi.

    Rasm xabari o'chirilgan bo'lsa ham xabar yoziladi (allow_sending_without_reply).
    Bot guruhdan chiqarilgan bo'lsa, None qaytaradi.
    """
    return asyncio.run(_guruhga(chat_id, matn, javob_xabari))


async def _guruhga(chat_id: int, matn: str, javob_xabari: int) -> int | None:
    async with create_bot(settings.TELEGRAM_BOT_TOKEN) as bot:
        try:
            xabar = await bot.send_message(
                chat_id,
                matn,
                reply_parameters=ReplyParameters(message_id=javob_xabari, allow_sending_without_reply=True),
            )
        except (TelegramForbiddenError, TelegramBadRequest) as xato:
            logger.warning("%s guruhiga xabar yetmadi: %s", chat_id, xato)
            return None
    return xabar.message_id
