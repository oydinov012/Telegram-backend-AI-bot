from aiogram import Dispatcher

from . import qidiruv, ruxsat, tarix, tasdiq, tavsif
from .handlers import router
from .middlewares import KirishNazorati

dp = Dispatcher()
dp.update.outer_middleware(KirishNazorati())
# qidiruv oxirida: u shaxsiy chatdagi qolgan har qanday matnni ushlaydi.
dp.include_routers(router, ruxsat.router, tarix.router, tavsif.router, tasdiq.router, qidiruv.router)
