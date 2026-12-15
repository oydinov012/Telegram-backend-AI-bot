from aiogram import Dispatcher

from . import ruxsat, tarix
from .handlers import router
from .middlewares import KirishNazorati

dp = Dispatcher()
dp.update.outer_middleware(KirishNazorati())
dp.include_routers(router, ruxsat.router, tarix.router)
