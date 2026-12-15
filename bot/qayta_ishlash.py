import logging

from aiogram import Bot

from chats.models import PhotoRequest

logger = logging.getLogger(__name__)


async def qayta_ishlashga_yubor(bot: Bot, sorov: PhotoRequest) -> None:
    """Qabul qilingan rasmni o'qishga yuboradi.

    Hozircha faqat qayd qiladi. 5-bosqichda shu yerda rasm saqlanadi va
    nakladnoy AI bilan o'qish navbatiga qo'yiladi.
    """
    logger.info("So'rov #%s qayta ishlashga qabul qilindi (%s ta rasm)", sorov.pk, len(sorov.telegram_file_ids))
