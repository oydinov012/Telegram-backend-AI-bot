"""Shaxsiy chatda o'qilgan nakladnoyni tahrirlash va tasdiqlash (6-bosqich).

Worker natija xabarini "Tasdiqlash" va "Tahrirlash" tugmalari bilan yuboradi (invoices.tasks).
"Tahrirlash" shu xabar tugmalarini menyuga almashtiradi: bosh qism maydonlari va qatorlar.
Maydon tanlangach, foydalanuvchining keyingi xabari yangi qiymat sifatida saqlanadi, arifmetika
qayta tekshiriladi va yangilangan natija yangi xabar bo'lib keladi (eski xabar tugmalari olinadi).
Ruxsat va holat har bosishda bazadan qayta tekshiriladi (invoices.tasdiq): eski xabardagi
tugma bosilsa ham tasdiqlangan nakladnoy o'zgarmaydi.
Kutish holati xotirada turadi: bot qayta ishga tushsa, maydonni qayta tanlash kifoya.
"""

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from asgiref.sync import sync_to_async

from invoices import tasdiq
from invoices.models import Invoice
from invoices.tasdiq import BOSH_MAYDONLAR, BOSHATISH, QATOR_MAYDONLAR, QiymatXatosi, TahrirXatosi
from users.models import User

from .callbacks import (
    OCHIR,
    OCHIR_HA,
    ORQAGA,
    QATOR_MENYU,
    QATORLAR,
    TAHRIR,
    TASDIQ,
    MaydonCB,
    NakladnoyCB,
    QatorCB,
)
from .matn import escape
from .natija import (
    GURUH_TASDIQLANDI,
    boshqaruv_tugmalari,
    natija_matni,
    ochirish_tasdigi,
    qator_menyusi,
    qatorlar_menyusi,
    summa,
    tahrir_menyusi,
)
from .qidiruv import QIDIRUV
from .tarix import TARIX

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)

YORDAM = {
    "yetkazuvchi": "Yetkazib beruvchi nomini yoki INN ini yozing. Bazada bo'lmasa, yangisi qo'shiladi.",
    "raqam": "Nakladnoy raqamini yozing.",
    "sana": "Sanani yozing, masalan: 14.12.2026.",
    "jami": "Jami summani yozing, masalan: 1 250 000.",
    "tolov": "To'lanadigan summani yozing, masalan: 1 125 000.",
    "nom": "Tovar nomini yozing.",
    "miqdor": "Miqdorni yozing, masalan: 12 yoki 2,5.",
    "narx": "Narxni yozing, masalan: 12 500.",
    "summa": "Qator summasini yozing, masalan: 150 000.",
}


class TahrirHolati(StatesGroup):
    qiymat = State()


# --- Matn va menyular (bazadan, sync) ---


def _yangi_natija(invoice_id: int, user: User, sarlavha: str = "tahrirlandi") -> tuple[str, InlineKeyboardMarkup]:
    invoice = Invoice.objects.select_related("supplier").get(pk=invoice_id)
    matn = natija_matni(
        invoice,
        tasdiq.arifmetika(invoice),
        rasmdagi_yetkazuvchi=tasdiq.rasmdagi_yetkazuvchi(invoice),
        sarlavha=sarlavha,
    )
    return matn, boshqaruv_tugmalari(invoice.pk, tavsif=user.is_superadmin)


def _hozirgi_qiymat(invoice: Invoice, maydon: str) -> str:
    if maydon == "yetkazuvchi":
        return invoice.supplier.name if invoice.supplier else ""
    if maydon == "raqam":
        return invoice.invoice_number
    if maydon == "sana":
        return invoice.invoice_date.strftime("%d.%m.%Y") if invoice.invoice_date else ""
    qiymat = invoice.total_amount if maydon == "jami" else invoice.payable_amount
    return summa(qiymat) if qiymat is not None else ""


def _qator_qiymati(item, maydon: str) -> str:
    qiymat = {"nom": item.raw_name, "miqdor": item.quantity, "narx": item.unit_price, "summa": item.total_price}[maydon]
    if qiymat is None or isinstance(qiymat, str):
        return qiymat or ""
    return summa(qiymat)


def _maydon_sorovi(invoice_id: int, user: User, maydon: str) -> str:
    invoice = tasdiq.tahrirga_ol(invoice_id, user)
    return _sorov_matni(
        f"Nakladnoy #{invoice.pk}: {BOSH_MAYDONLAR[maydon].lower()}", maydon, _hozirgi_qiymat(invoice, maydon)
    )


def _qator_sorovi(item_id: int, user: User, maydon: str) -> tuple[int, str]:
    item = tasdiq.qatorni_ol(item_id, user)
    sarlavha = f"Nakladnoy #{item.invoice_id}, «{item.raw_name}»: {QATOR_MAYDONLAR[maydon].lower()}"
    return item.invoice_id, _sorov_matni(sarlavha, maydon, _qator_qiymati(item, maydon))


def _sorov_matni(sarlavha: str, maydon: str, hozir: str) -> str:
    qatorlar = [f"<b>{escape(sarlavha)}</b>", f"Hozir: {escape(hozir) or '—'}", "", YORDAM[maydon]]
    pastki = "Bekor qilish: /bekor" if maydon == "nom" else f"Bo'shatish: {BOSHATISH} · bekor qilish: /bekor"
    return "\n".join([*qatorlar, pastki])


def _qatorlar(invoice_id: int, user: User) -> InlineKeyboardMarkup:
    invoice = tasdiq.tahrirga_ol(invoice_id, user)
    return qatorlar_menyusi(invoice)


def _qator(item_id: int, user: User) -> InlineKeyboardMarkup:
    item = tasdiq.qatorni_ol(item_id, user)
    return qator_menyusi(item.pk, item.invoice_id)


def _ochirish(item_id: int, user: User) -> InlineKeyboardMarkup:
    item = tasdiq.qatorni_ol(item_id, user)
    return ochirish_tasdigi(item.pk, item.invoice_id)


def _menyu(invoice_id: int, user: User, amal: str) -> InlineKeyboardMarkup:
    tasdiq.tahrirga_ol(invoice_id, user)
    if amal == TAHRIR:
        return tahrir_menyusi(invoice_id)
    return boshqaruv_tugmalari(invoice_id, tavsif=user.is_superadmin)


# --- Yordamchilar ---


async def _xato(query: CallbackQuery, xato: TahrirXatosi) -> None:
    await query.answer(str(xato), show_alert=True)


async def _tugmalarni_ol(bot: Bot, chat_id: int, message_id: int | None) -> None:
    """Eski natija xabaridagi tugmalarni olib tashlaydi: yangilangan natija pastda keladi."""
    if message_id is None:
        return
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=None)
    except TelegramBadRequest:
        pass  # xabar o'chirilgan yoki eskirgan


# --- Menyular ---


@router.callback_query(NakladnoyCB.filter(F.amal.in_({TAHRIR, ORQAGA})))
async def menyu(query: CallbackQuery, callback_data: NakladnoyCB, user: User) -> None:
    try:
        markup = await sync_to_async(_menyu)(callback_data.id, user, callback_data.amal)
    except TahrirXatosi as xato:
        await _xato(query, xato)
        return
    await query.answer()
    await query.message.edit_reply_markup(reply_markup=markup)


@router.callback_query(NakladnoyCB.filter(F.amal == QATORLAR))
async def qatorlar(query: CallbackQuery, callback_data: NakladnoyCB, user: User) -> None:
    try:
        markup = await sync_to_async(_qatorlar)(callback_data.id, user)
    except TahrirXatosi as xato:
        await _xato(query, xato)
        return
    await query.answer("Qatorni tanlang")
    await query.message.edit_reply_markup(reply_markup=markup)


@router.callback_query(QatorCB.filter(F.amal.in_({QATOR_MENYU, OCHIR})))
async def qator(query: CallbackQuery, callback_data: QatorCB, user: User) -> None:
    funksiya = _qator if callback_data.amal == QATOR_MENYU else _ochirish
    try:
        markup = await sync_to_async(funksiya)(callback_data.id, user)
    except TahrirXatosi as xato:
        await _xato(query, xato)
        return
    await query.answer("Qator o'chirilsinmi?" if callback_data.amal == OCHIR else None)
    await query.message.edit_reply_markup(reply_markup=markup)


# --- Qiymat kiritish ---


@router.callback_query(MaydonCB.filter(F.maydon.in_(BOSH_MAYDONLAR)))
async def maydon_tanlandi(query: CallbackQuery, callback_data: MaydonCB, user: User, state: FSMContext) -> None:
    try:
        matn = await sync_to_async(_maydon_sorovi)(callback_data.id, user, callback_data.maydon)
    except TahrirXatosi as xato:
        await _xato(query, xato)
        return
    await state.set_state(TahrirHolati.qiymat)
    await state.update_data(
        invoice_id=callback_data.id, maydon=callback_data.maydon, qator_id=None, xabar_id=query.message.message_id
    )
    await query.answer()
    await query.message.answer(matn)


@router.callback_query(QatorCB.filter(F.amal.in_(QATOR_MAYDONLAR)))
async def qator_maydoni_tanlandi(query: CallbackQuery, callback_data: QatorCB, user: User, state: FSMContext) -> None:
    try:
        invoice_id, matn = await sync_to_async(_qator_sorovi)(callback_data.id, user, callback_data.amal)
    except TahrirXatosi as xato:
        await _xato(query, xato)
        return
    await state.set_state(TahrirHolati.qiymat)
    await state.update_data(
        invoice_id=invoice_id, maydon=callback_data.amal, qator_id=callback_data.id, xabar_id=query.message.message_id
    )
    await query.answer()
    await query.message.answer(matn)


@router.message(Command("bekor"), StateFilter(TahrirHolati.qiymat))
async def bekor(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Tahrirlash bekor qilindi.")


# Menyu tugmalari qiymat bo'lib saqlanmasin.
@router.message(StateFilter(TahrirHolati.qiymat), F.text, ~F.text.startswith("/"), ~F.text.in_({QIDIRUV, TARIX}))
async def qiymat_kiritildi(message: Message, user: User, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    try:
        if data["qator_id"]:
            await sync_to_async(tasdiq.qatorni_ozgartir)(data["qator_id"], user, data["maydon"], message.text)
        else:
            await sync_to_async(tasdiq.bosh_qismni_ozgartir)(data["invoice_id"], user, data["maydon"], message.text)
    except QiymatXatosi as xato:
        await message.answer(escape(str(xato)))  # holat saqlanadi: foydalanuvchi qayta yozadi
        return
    except TahrirXatosi as xato:
        await state.clear()  # nakladnoy tasdiqlangan yoki qator o'chirilgan
        await message.answer(escape(str(xato)))
        return
    await state.clear()
    await _tugmalarni_ol(bot, message.chat.id, data["xabar_id"])
    matn, markup = await sync_to_async(_yangi_natija)(data["invoice_id"], user)
    await message.answer(matn, reply_markup=markup)


@router.callback_query(QatorCB.filter(F.amal == OCHIR_HA))
async def qator_ochirildi(query: CallbackQuery, callback_data: QatorCB, user: User, bot: Bot) -> None:
    try:
        invoice = await sync_to_async(tasdiq.qatorni_ochir)(callback_data.id, user)
    except TahrirXatosi as xato:
        await _xato(query, xato)
        return
    await query.answer("Qator o'chirildi")
    await _tugmalarni_ol(bot, query.message.chat.id, query.message.message_id)
    matn, markup = await sync_to_async(_yangi_natija)(invoice.pk, user)
    await query.message.answer(matn, reply_markup=markup)


# --- Tasdiqlash ---


@router.callback_query(NakladnoyCB.filter(F.amal == TASDIQ))
async def tasdiqlash(query: CallbackQuery, callback_data: NakladnoyCB, user: User, bot: Bot) -> None:
    try:
        natija = await sync_to_async(tasdiq.tasdiqla)(callback_data.id, user)
    except TahrirXatosi as xato:
        await _xato(query, xato)
        return
    invoice = natija.invoice
    await query.answer("Tasdiqlandi")
    await _tugmalarni_ol(bot, query.message.chat.id, query.message.message_id)

    qismlar = [
        f"✅ <b>Nakladnoy #{invoice.pk} tasdiqlandi.</b>",
        f"Tovarlar: {natija.tovarlar} ta qator bazaga bog'landi",
    ]
    if natija.yangi_tovarlar:
        qismlar[-1] += f", shundan {natija.yangi_tovarlar} tasi yangi tovar"
    if natija.yangi_kategoriyalar:
        qismlar.append(f"Yangi kategoriyalar: {natija.yangi_kategoriyalar} ta")
    if invoice.supplier:
        qismlar.append(f"Yetkazib beruvchi: {escape(invoice.supplier.name)}")
    await query.message.answer("\n".join(qismlar))

    if invoice.group_message_id and invoice.photo_request:
        try:
            guruh = invoice.photo_request.chat.telegram_id
            await bot.edit_message_text(GURUH_TASDIQLANDI, chat_id=guruh, message_id=invoice.group_message_id)
        except TelegramBadRequest:
            pass  # xabar o'chirilgan
    egasi = invoice.created_by.telegram_id
    if egasi and egasi != query.message.chat.id:
        try:
            await bot.send_message(egasi, f"✅ Super admin nakladnoy #{invoice.pk} ni tasdiqladi.")
        except (TelegramForbiddenError, TelegramBadRequest):
            pass  # yuboruvchi botni to'xtatgan
