from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode


def create_bot(token: str, **kwargs) -> Bot:
    """Barcha xabarlar HTML formatida yuboriladi: foydalanuvchi matni doim escape qilinadi."""
    return Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML), **kwargs)
