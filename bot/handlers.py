from html import escape

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import CommandStart
from aiogram.types import InlineQuery, InlineQueryResultsButton, Message

from users.models import User

router = Router()


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def start(message: Message, user: User) -> None:
    ism = escape(user.full_name or message.from_user.first_name)
    matn = (
        f"Assalomu alaykum, {ism}!\n\n"
        "Bot ishga tushdi. Guruhga yuborgan nakladnoylaringiz natijasi shu chatga keladi."
    )
    if user.is_superadmin:
        matn += "\n\nSiz super adminsiz: rasmni qayta ishlash so'rovlari ham shu yerga keladi."
    await message.answer(matn)


@router.inline_query()
async def botni_ochish(query: InlineQuery) -> None:
    """Inline rejim qidirmaydi, faqat botni ochish tugmasini ko'rsatadi."""
    await query.answer(
        results=[],
        button=InlineQueryResultsButton(text="Botni ochish", start_parameter="inline"),
        is_personal=True,
        cache_time=0,
    )
