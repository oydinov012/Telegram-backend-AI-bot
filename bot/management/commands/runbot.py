import asyncio

from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.utils.token import TokenValidationError
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from bot.dispatcher import dp
from bot.klient import create_bot
from bot.muddat import muddat_nazorati


class Command(BaseCommand):
    help = "Telegram botni polling rejimida ishga tushiradi"

    def handle(self, *args, **options) -> None:
        try:
            asyncio.run(self.ishga_tushir())
        except (TokenValidationError, TelegramUnauthorizedError):
            raise CommandError("TELEGRAM_BOT_TOKEN noto'g'ri. Uni @BotFather dan qayta nusxalang.") from None

    async def ishga_tushir(self) -> None:
        async with create_bot(settings.TELEGRAM_BOT_TOKEN) as bot:
            me = await bot.get_me()
            self.stdout.write(f"Bot ishga tushdi: @{me.username}")
            if not me.supports_inline_queries:
                self.stdout.write("Diqqat: inline rejim o'chiq, @BotFather da /setinline ni yoqing.")
            nazorat = asyncio.create_task(muddat_nazorati(bot))
            try:
                await dp.start_polling(bot)
            finally:
                nazorat.cancel()
