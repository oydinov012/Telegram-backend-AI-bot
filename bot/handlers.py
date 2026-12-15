from html import escape

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import CommandStart
from aiogram.types import InlineQuery, InlineQueryResultsButton, KeyboardButton, Message, ReplyKeyboardMarkup

from users.models import User

from .qidiruv import QIDIRUV
from .tarix import TARIX

router = Router()

ASOSIY_MENYU = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=QIDIRUV), KeyboardButton(text=TARIX)]], resize_keyboard=True
)


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def start(message: Message, user: User) -> None:
    ism = escape(user.full_name or message.from_user.first_name)
    matn = (
        f"Assalomu alaykum, {ism}!\n\nBot ishga tushdi. Guruhga yuborgan nakladnoylaringiz natijasi shu chatga keladi."
        "\n\nNakladnoylardan mahsulot yoki yetkazib beruvchini topish uchun «Qidiruv» ni bosing."
    )
    if user.is_superadmin:
        matn += "\n\nSiz super adminsiz: rasmni qayta ishlash so'rovlari ham shu yerga keladi."
    await message.answer(matn, reply_markup=ASOSIY_MENYU)


@router.inline_query()
async def botni_ochish(query: InlineQuery) -> None:
    """Inline rejim qidirmaydi, faqat botni ochish tugmasini ko'rsatadi."""
    await query.answer(
        results=[],
        button=InlineQueryResultsButton(text="Botni ochish", start_parameter="inline"),
        is_personal=True,
        cache_time=0,
    )
