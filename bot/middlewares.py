import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from asgiref.sync import sync_to_async
from django.db import close_old_connections

from users.models import User

logger = logging.getLogger(__name__)


class KirishNazorati(BaseMiddleware):
    """Faqat Django adminda qo'shilgan faol foydalanuvchini o'tkazadi, qolganlarga bot jim turadi."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        if tg_user is None:
            return None
        # Bot uzoq ishlaydi, uzilib qolgan baza ulanishini shu yerda yangilaymiz.
        await sync_to_async(close_old_connections)()
        user = await User.objects.filter(telegram_id=tg_user.id, is_active=True).afirst()
        if user is None:
            logger.info("Ruxsatsiz foydalanuvchi: %s", tg_user.id)
            return None
        data["user"] = user
        return await handler(event, data)
