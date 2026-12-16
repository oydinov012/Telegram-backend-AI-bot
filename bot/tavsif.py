"""Super admin tavsifi: Haiku to'g'ri o'qiy olmagan yoki qo'lda yozilgan nakladnoy haqida izoh.

Worker bunday nakladnoyni rasm va natija bilan super adminga "Tavsif yozish" tugmasi bilan yuboradi
(invoices.tasks). Tugma bosilgach, super adminning keyingi xabari tavsif sifatida saqlanadi va
yuboruvchiga yuboriladi. Qo'lda yozilgan nakladnoyning guruhdagi "qayta ishlanmoqda" xabari
"ko'rib chiqildi" ga almashtiriladi.
Kutish holati xotirada turadi: bot qayta ishga tushsa, tugmani qayta bosish kifoya.
"""

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from asgiref.sync import sync_to_async

from invoices import services
from invoices.models import Invoice
from users.models import User

from .callbacks import TAVSIF, NakladnoyCB
from .matn import escape
from .natija import GURUH_KORIB_CHIQILDI
from .qidiruv import QIDIRUV
from .tarix import TARIX

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)

MAX_UZUNLIK = 2000  # yuboruvchiga boradigan xabar 4096 belgidan oshmasligi uchun


class TavsifHolati(StatesGroup):
    matn = State()


@router.callback_query(NakladnoyCB.filter(F.amal == TAVSIF))
async def tavsif_tugmasi(query: CallbackQuery, callback_data: NakladnoyCB, user: User, state: FSMContext) -> None:
    if not user.is_superadmin:
        await query.answer("Tavsifni faqat super admin yozadi.", show_alert=True)
        return
    if not await Invoice.objects.filter(pk=callback_data.id).aexists():
        await query.answer("Nakladnoy topilmadi.", show_alert=True)
        return
    await state.set_state(TavsifHolati.matn)
    await state.update_data(invoice_id=callback_data.id)
    await query.answer()
    await query.message.answer(f"Nakladnoy #{callback_data.id} uchun tavsifni yozing. Bekor qilish: /bekor")


@router.message(Command("bekor"), StateFilter(TavsifHolati.matn))
async def bekor(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Tavsif yozish bekor qilindi.")


# Menyu tugmalari tavsif bo'lib saqlanmasin.
@router.message(StateFilter(TavsifHolati.matn), F.text, ~F.text.startswith("/"), ~F.text.in_({QIDIRUV, TARIX}))
async def tavsifni_saqla(message: Message, state: FSMContext, bot: Bot) -> None:
    matn = message.text.strip()
    if len(matn) > MAX_UZUNLIK:
        await message.answer(f"Tavsif {MAX_UZUNLIK} belgidan oshmasin, qisqartirib qayta yozing.")
        return
    invoice_id = (await state.get_data())["invoice_id"]
    await state.clear()
    invoice = await sync_to_async(services.admin_tavsifini_yoz)(invoice_id, matn)
    if invoice is None:
        await message.answer("Nakladnoy topilmadi, tavsif saqlanmadi.")
        return
    await message.answer(f"Nakladnoy #{invoice.pk} tavsifi saqlandi.")
    if invoice.group_message_id and invoice.photo_request:
        try:
            guruh = invoice.photo_request.chat.telegram_id
            await bot.edit_message_text(GURUH_KORIB_CHIQILDI, chat_id=guruh, message_id=invoice.group_message_id)
        except TelegramBadRequest:
            pass  # xabar o'chirilgan yoki allaqachon tahrirlangan (tavsif qayta yozilgan)
    if invoice.created_by.telegram_id and invoice.created_by.telegram_id != message.chat.id:
        try:
            await bot.send_message(
                invoice.created_by.telegram_id,
                f"<b>Super admin nakladnoy #{invoice.pk} haqida yozdi:</b>\n{escape(matn)}",
            )
        except (TelegramForbiddenError, TelegramBadRequest):
            await message.answer("Yuboruvchiga yetkazib bo'lmadi: u botni to'xtatgan.")
