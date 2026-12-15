"""Qabul qilingan rasmni saqlash va o'qish navbatiga qo'yish."""

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from asgiref.sync import sync_to_async
from django.db import transaction

from chats.models import PhotoRequest
from invoices.services import nakladnoy_yarat
from invoices.tasks import nakladnoyni_oqi

logger = logging.getLogger(__name__)


async def qayta_ishlashga_yubor(bot: Bot, sorov: PhotoRequest) -> None:
    """Rasm(lar)ni Telegram'dan yuklab, nakladnoy sifatida saqlaydi va o'qish navbatiga qo'yadi.

    Ruxsat berilgunga qadar rasm serverda saqlanmaydi: u faqat shu yerda, qabul qilingandan
    keyin yuklab olinadi. Natijani Celery worker yuboruvchining shaxsiy chatiga yuboradi.
    """
    try:
        rasmlar = [(file_id, await rasmni_yukla(bot, file_id)) for file_id in sorov.telegram_file_ids]
    except TelegramAPIError:
        logger.exception("So'rov #%s rasmini Telegram'dan yuklab bo'lmadi", sorov.pk)
        await _yuboruvchiga_ayt(bot, sorov, "Rasmni Telegram'dan yuklab bo'lmadi. Uni guruhga qayta yuboring.")
        return

    invoice_id = await sync_to_async(saqla_va_navbatga_qoy)(sorov, rasmlar)
    if invoice_id is None:
        logger.info("So'rov #%s uchun nakladnoy allaqachon bor", sorov.pk)
    else:
        logger.info("So'rov #%s: nakladnoy #%s o'qish navbatida", sorov.pk, invoice_id)


async def rasmni_yukla(bot: Bot, file_id: str) -> bytes:
    return (await bot.download(file_id)).getvalue()


def saqla_va_navbatga_qoy(sorov: PhotoRequest, rasmlar: list[tuple[str, bytes]]) -> int | None:
    with transaction.atomic():
        invoice = nakladnoy_yarat(sorov, rasmlar)
        if invoice is None:
            return None
        # Vazifa nakladnoy bazaga yozilgandan keyingina navbatga tushadi, aks holda worker uni topmaydi.
        transaction.on_commit(lambda: nakladnoyni_oqi.delay(invoice.pk))
    return invoice.pk


async def _yuboruvchiga_ayt(bot: Bot, sorov: PhotoRequest, matn: str) -> None:
    try:
        await bot.send_message(sorov.sender.telegram_id, matn)
    except TelegramForbiddenError:
        pass
