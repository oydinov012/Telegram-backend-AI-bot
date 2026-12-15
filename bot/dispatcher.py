from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from . import ruxsat, tarix
from .handlers import router
from .middlewares import KirishNazorati

dp = Dispatcher()
dp.update.outer_middleware(KirishNazorati())
dp.include_routers(router, ruxsat.router, tarix.router)


def create_bot(token: str, **kwargs) -> Bot:
    return Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML), **kwargs)
