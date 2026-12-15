"""4 soat ichida javob berilmagan so'rovlarni yopish."""

import asyncio
import logging

from aiogram import Bot
from asgiref.sync import sync_to_async
from django.db import close_old_connections

from chats import services
from chats.models import PhotoRequest

from .ruxsat import sorov_xabarini_ochir

logger = logging.getLogger(__name__)
TEKSHIRISH_ORALIGI = 60  # soniya


async def muddati_otganlarni_yop(bot: Bot) -> int:
    """So'rovlarni "muddati o'tgan" qiladi va guruhdagi so'rov xabarini jimgina o'chiradi."""
    yopilganlar = await sync_to_async(services.muddati_otganlarni_yop)()
    for sorov in yopilganlar:
        # Super admin kutayotgan so'rovning guruhdagi xabari "Yo'q" bosilganda o'chirilgan.
        if sorov.status == PhotoRequest.Status.WAITING_SENDER:
            await sorov_xabarini_ochir(bot, sorov)
        logger.info("So'rov #%s muddati o'tdi", sorov.pk)
    return len(yopilganlar)


async def muddat_nazorati(bot: Bot) -> None:
    """Bot ishlab turgan paytda har daqiqada muddati o'tgan so'rovlarni yopadi."""
    while True:
        try:
            await sync_to_async(close_old_connections)()
            await muddati_otganlarni_yop(bot)
        except Exception:
            # Bitta xato (masalan, baza qisqa uzilishi) nazoratni to'xtatib qo'ymasin.
            logger.exception("Muddat nazoratida xato")
        await asyncio.sleep(TEKSHIRISH_ORALIGI)
