"""Shaxsiy chatdagi "Tarix": saqlanmagan (rad etilgan va muddati o'tgan) rasmlar."""

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from asgiref.sync import sync_to_async

from chats import services
from users.models import User

from .callbacks import QAYTA, SorovCB
from .matn import escape
from .ruxsat import vaqt

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)

TARIX = "Tarix"


@router.message(F.text == TARIX)
@router.message(Command("tarix"))
async def tarix(message: Message, user: User) -> None:
    sorovlar = await sync_to_async(services.saqlanmaganlar)(user)
    if not sorovlar:
        await message.answer("Saqlanmagan rasmlar yo'q.")
        return

    qatorlar = ["<b>Saqlanmaganlar</b> (oxirgi 10 ta)\n"]
    kb = InlineKeyboardBuilder()
    for s in sorovlar:
        kim = f" · {escape(str(s.sender))}" if user.is_superadmin else ""
        qatorlar.append(f"#{s.pk} · {vaqt(s)} · {escape(s.chat.title)} · {s.get_status_display()}{kim}")
        kb.button(text=f"#{s.pk} ni qayta qo'shish", callback_data=SorovCB(amal=QAYTA, id=s.pk))
    kb.adjust(1)
    await message.answer("\n".join(qatorlar), reply_markup=kb.as_markup())
