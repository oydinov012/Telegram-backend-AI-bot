"""Shaxsiy chatdagi "Qidiruv".

"Qidiruv" tugmasi qidiruv turlarini ko'rsatadi: mahsulot nomi, kategoriya, yetkazib beruvchi, kelgan
sana, nakladnoy raqami. Tur tanlangach, keyingi xabar shu tur bo'yicha qidiriladi (bir marta).
Mahsulot nomidan boshqa turlarda tayyor variant tugmalari ham chiqadi (eng ko'p uchraydigan
kategoriya va yetkazib beruvchilar, sana oraliqlari, eng yangi nakladnoy raqamlari).
Tur tanlanmasdan yozilgan oddiy matn hamma bo'yicha qidiriladi, shuning uchun bu router eng oxirida
ulanadi. Kirill va lotin farqi yo'q (invoices.qidiruv).
Mahsulot rasmi yuborilsa, Haiku undan qidiruv so'zlarini oladi va shular bo'yicha qidiriladi.
Mahsulot topilganda nakladnoylarning rasmi ham keladi. Nakladnoy raqami guruhdagi rasm xabariga
havola: uni bosib guruhda aynan shu nakladnoyni ko'rish mumkin.
Natijadagi nakladnoyni tugma bilan ochish mumkin; tahrirlash huquqi bo'lsa, tasdiqlash tugmalari ham chiqadi.
"""

import io
import logging

import anthropic
from aiogram import Bot, F, Router
from aiogram.enums import ChatAction, ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    LinkPreviewOptions,
    Message,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from asgiref.sync import sync_to_async
from django.conf import settings
from PIL import UnidentifiedImageError

from invoices import qidiruv, tasdiq
from invoices.models import Invoice, InvoiceItem
from invoices.oqish import mahsulot
from invoices.qidiruv import KATEGORIYA, NOM, QATOR_TURLARI, RAQAM, SANA, TURLAR, YETKAZUVCHI, SanaXatosi
from users.models import User

from .callbacks import KORISH, NakladnoyCB, QidiruvCB, VariantCB
from .matn import escape
from .natija import boshqaruv_tugmalari, natija_matni, summa
from .tarix import TARIX

logger = logging.getLogger(__name__)
router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)

QIDIRUV = "Qidiruv"
YORDAM = (
    "Nima bo'yicha qidiramiz? Tugmani tanlang.\n\n"
    "Yoki shunchaki yozing, hamma bo'yicha qidiriladi: <i>un</i>, <i>shakar 50</i> yoki <i>56577</i>.\n"
    "Kirill yoki lotinda yozish farqi yo'q: <i>brekfast</i> «Брекфаст» ni ham topadi.\n"
    "Tovar yoki qadog'ining rasmini yuborsangiz, rasm bo'yicha qidiriladi."
)
TUR_YORDAMI = {
    NOM: "Mahsulot nomini yozing, masalan: <i>brekfast</i> yoki <i>чай 100</i>. Yoki tovar rasmini yuboring.",
    KATEGORIYA: "Kategoriyani yozing, masalan: <i>choy</i> yoki <i>ichimliklar</i>.",
    YETKAZUVCHI: "Yetkazib beruvchi nomini yozing, masalan: <i>uzbegim</i>.",
    SANA: (
        "Sanani yozing: <i>14.12.2026</i>, <i>14.12</i>, butun oy <i>12.2026</i>, "
        "<i>bugun</i>, <i>kecha</i> yoki oraliq <i>1.12 - 14.12</i>."
    ),
    RAQAM: "Nakladnoy raqamini yoki uning bir qismini yozing, masalan: <i>SO54070</i>.",
}
TANLANG = "Pastdagi tugmalardan tanlang yoki o'zingiz yozing."
SANA_NOMLARI = {
    "bugun": "Bugun",
    "kecha": "Kecha",
    "shu hafta": "Shu hafta",
    "o'tgan hafta": "O'tgan hafta",
    "shu oy": "Shu oy",
    "o'tgan oy": "O'tgan oy",
}
HAVOLASIZ = LinkPreviewOptions(is_disabled=True)
ALBOM_CHEGARASI = 10  # Telegram: bitta albomda ko'pi bilan 10 ta rasm
CALLBACK_CHEGARASI = 64  # Telegram: callback_data baytlarda
QATOR_QIDIRUVI = {NOM: qidiruv.nom_boyicha, KATEGORIYA: qidiruv.kategoriya_boyicha}
NAKLADNOY_QIDIRUVI = {YETKAZUVCHI: qidiruv.yetkazuvchi_boyicha, RAQAM: qidiruv.raqam_boyicha}


class QidiruvHolati(StatesGroup):
    qiymat = State()


def turlar_tugmalari() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for tur, nomi in TURLAR.items():
        kb.button(text=nomi, callback_data=QidiruvCB(tur=tur))
    kb.adjust(2)
    return kb.as_markup()


def ochish_tugmalari(invoice_idlar: list[int]) -> InlineKeyboardMarkup | None:
    """Natijadagi har bir nakladnoy uchun bitta "ochish" tugmasi (tartib saqlanadi)."""
    idlar = list(dict.fromkeys(invoice_idlar))
    if not idlar:
        return None
    kb = InlineKeyboardBuilder()
    for invoice_id in idlar:
        kb.button(text=f"📄 #{invoice_id}", callback_data=NakladnoyCB(amal=KORISH, id=invoice_id))
    kb.adjust(5)
    return kb.as_markup()


@router.message(F.text == QIDIRUV)
async def qidiruv_tugmasi(message: Message, state: FSMContext) -> None:
    await state.clear()  # boshqa tur tanlangan bo'lsa, qaytadan
    await message.answer(YORDAM, reply_markup=turlar_tugmalari())


def _variant(tur: str, qiymat: str) -> VariantCB | None:
    """Callback ga sig'adigan variant. ":" ajratuvchi bo'lgani uchun olib tashlanadi; uzun qiymat kesiladi
    (kategoriya "o'z ichiga oladi" bo'yicha qidirilgani uchun boshi yetarli)."""
    qiymat = qiymat.replace(":", " ")
    joy = CALLBACK_CHEGARASI - len(VariantCB(tur=tur, qiymat="").pack().encode())
    qiymat = qiymat.encode()[:joy].decode(errors="ignore").strip()
    return VariantCB(tur=tur, qiymat=qiymat) if qiymat else None


def variant_tugmalari(tur: str, user: User) -> InlineKeyboardMarkup | None:
    """Tur ostidagi tayyor variantlar. Mahsulot nomi uchun yo'q: uni yozish kerak."""
    kb = InlineKeyboardBuilder()
    if tur == KATEGORIYA:
        for skelet_nomi, nomi in qidiruv.kategoriya_variantlari(user):
            if cb := _variant(tur, skelet_nomi):
                kb.button(text=nomi, callback_data=cb)
        kb.adjust(2)
    elif tur == YETKAZUVCHI:
        for supplier_id, nomi in qidiruv.yetkazuvchi_variantlari(user):
            kb.button(text=nomi, callback_data=VariantCB(tur=tur, qiymat=str(supplier_id)))
        kb.adjust(2)
    elif tur == SANA:
        for qiymat in qidiruv.SANA_VARIANTLARI:
            kb.button(text=SANA_NOMLARI[qiymat], callback_data=VariantCB(tur=tur, qiymat=qiymat))
        kb.adjust(2)
    elif tur == RAQAM:
        for invoice_id, raqam in qidiruv.raqam_variantlari(user):
            kb.button(text=f"№{raqam}", callback_data=NakladnoyCB(amal=KORISH, id=invoice_id))
        kb.adjust(2)
    return kb.as_markup() if list(kb.buttons) else None


@router.callback_query(QidiruvCB.filter(F.tur.in_(TURLAR)))
async def tur_tanlandi(query: CallbackQuery, callback_data: QidiruvCB, user: User, state: FSMContext) -> None:
    tur = callback_data.tur
    await state.set_state(QidiruvHolati.qiymat)
    await state.update_data(tur=tur)
    await query.answer(TURLAR[tur])
    markup = await sync_to_async(variant_tugmalari)(tur, user)
    yordam = TUR_YORDAMI[tur] + (f"\n{TANLANG}" if markup else "")
    await query.message.answer(f"<b>{TURLAR[tur]} bo'yicha</b>\n{yordam}", reply_markup=markup)


@router.callback_query(VariantCB.filter(F.tur.in_((KATEGORIYA, YETKAZUVCHI, SANA))))
async def variant_tanlandi(query: CallbackQuery, callback_data: VariantCB, user: User, state: FSMContext) -> None:
    await state.clear()  # variant tanlandi: yozilgan matn endi umumiy qidiruvga ketadi
    await query.answer()
    tur, qiymat = callback_data.tur, callback_data.qiymat
    if tur == KATEGORIYA:
        nomi = dict(await sync_to_async(qidiruv.kategoriya_variantlari)(user)).get(qiymat, qiymat)
        topilganlar = await sync_to_async(qidiruv.kategoriya_boyicha)(user, qiymat)
        await qatorlarni_yubor(query.message, nomi, topilganlar, TURLAR[tur].lower())
        return
    if tur == YETKAZUVCHI:
        if not qiymat.isdigit():
            return
        topilganlar = await sync_to_async(qidiruv.yetkazuvchi_id_boyicha)(user, int(qiymat))
        nomi = topilganlar[0].supplier.name if topilganlar else qiymat
        await nakladnoylarni_yubor(query.message, f"«{escape(nomi)}»", topilganlar, tur)
        return
    try:
        dan, gacha, topilganlar = await sync_to_async(qidiruv.sana_boyicha)(user, qiymat)
    except SanaXatosi:
        return
    await nakladnoylarni_yubor(query.message, _oraliq(dan, gacha), topilganlar, tur)


def _oraliq(dan, gacha) -> str:
    return dan.strftime("%d.%m.%Y") + ("" if dan == gacha else " – " + gacha.strftime("%d.%m.%Y"))


@router.message(Command("qidir"))
async def qidir_buyrugi(message: Message, user: User, command: CommandObject) -> None:
    """/qidir un — tugmasiz, bitta xabarda hamma bo'yicha qidirish. So'zsiz /qidir yordamni ko'rsatadi."""
    if not command.args:
        await message.answer(YORDAM, reply_markup=turlar_tugmalari())
        return
    await natijani_yubor(message, user, command.args)


# "Tarix" tugmasi qidiruv so'rovi bo'lib ketmasin.
@router.message(StateFilter(QidiruvHolati.qiymat), F.text, ~F.text.startswith("/"), F.text != TARIX)
async def tur_boyicha(message: Message, user: User, state: FSMContext) -> None:
    tur = (await state.get_data())["tur"]
    await state.clear()
    matn = message.text
    if tur in QATOR_TURLARI:
        topilganlar = await sync_to_async(QATOR_QIDIRUVI[tur])(user, matn)
        await qatorlarni_yubor(message, matn, topilganlar, TURLAR[tur].lower())
        return
    if tur == SANA:
        try:
            dan, gacha, topilganlar = await sync_to_async(qidiruv.sana_boyicha)(user, matn)
        except SanaXatosi:
            await state.set_state(QidiruvHolati.qiymat)  # qayta yozsin
            await state.update_data(tur=tur)
            await message.answer(f"Sanani tushunmadim.\n{TUR_YORDAMI[SANA]}")
            return
        sarlavha = _oraliq(dan, gacha)
    else:
        topilganlar = await sync_to_async(NAKLADNOY_QIDIRUVI[tur])(user, matn)
        sarlavha = f"«{escape(matn)}»"
    await nakladnoylarni_yubor(message, sarlavha, topilganlar, tur)


# --- Rasm bilan qidiruv ---

RASM_XATOSI = "Rasmni hozir aniqlab bo'lmadi. Birozdan keyin qayta yuboring yoki tovar nomini yozing."


async def _rasm_baytlari(message: Message, bot: Bot) -> bytes:
    fayl = message.photo[-1] if message.photo else message.document
    bufer = io.BytesIO()
    await bot.download(fayl, destination=bufer)
    return bufer.getvalue()


@router.message(F.photo | F.document.mime_type.startswith("image/"), StateFilter(None, QidiruvHolati.qiymat))
async def rasm_bilan_qidiruv(message: Message, user: User, state: FSMContext, bot: Bot) -> None:
    await state.clear()
    if not settings.ANTHROPIC_API_KEY:
        await message.answer("Rasm bilan qidiruv sozlanmagan. Tovar nomini yozing.")
        return
    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    try:
        rasm = await sync_to_async(mahsulot.kichraytir)(await _rasm_baytlari(message, bot))
    except (OSError, UnidentifiedImageError):
        await message.answer("Rasmni ochib bo'lmadi. Boshqa rasm yuboring.")
        return
    kategoriyalar = [nomi for _, nomi in await sync_to_async(qidiruv.kategoriya_variantlari)(user, 50)]
    try:
        natija = await mahsulot.aniqla(anthropic.AsyncAnthropic(), rasm, kategoriyalar, message.caption or "")
    except anthropic.APIError:
        logger.exception("Rasm bilan qidiruv: Claude API xatosi")
        await message.answer(RASM_XATOSI)
        return
    if natija is None:
        await message.answer(RASM_XATOSI)
        return
    if not natija.is_product or not (natija.search_terms or natija.category):
        await message.answer("Rasmda tovarni taniy olmadim. Tovarni yaqinroqdan suratga oling yoki nomini yozing.")
        return

    rasmda = f"Rasmda: <i>{escape(natija.description)}</i>" if natija.description else ""
    soz, tur, topilganlar = await sync_to_async(qidiruv.rasm_boyicha)(user, natija.search_terms, natija.category)
    if not topilganlar:
        sinalgan = ", ".join(f"<i>{escape(s)}</i>" for s in [*natija.search_terms, natija.category] if s)
        await message.answer(
            "\n".join(filter(None, [rasmda, f"Nakladnoylarda topilmadi. Qidirilgan so'zlar: {sinalgan}."])),
            reply_markup=turlar_tugmalari(),
        )
        return
    if rasmda:
        await message.answer(rasmda)
    await qatorlarni_yubor(message, soz, topilganlar, TURLAR[tur].lower())


# StateFilter(None): tahrirlash kabi biror qiymat kutilayotganda matn qidiruvga ketmaydi.
@router.message(F.text, ~F.text.startswith("/"), StateFilter(None))
async def matnli_qidiruv(message: Message, user: User) -> None:
    await natijani_yubor(message, user, message.text)


async def natijani_yubor(message: Message, user: User, matn: str) -> None:
    topilganlar = await sync_to_async(qidiruv.qidir)(user, matn)
    await qatorlarni_yubor(message, matn, topilganlar)


async def qatorlarni_yubor(message: Message, matn: str, topilganlar: list[InvoiceItem], tur: str = "") -> None:
    turi = f" ({tur})" if tur else ""
    if not topilganlar:
        await message.answer(
            f"«{escape(matn)}»{turi} bo'yicha hech narsa topilmadi.\n\n{YORDAM}", reply_markup=turlar_tugmalari()
        )
        return
    sarlavha = f"<b>«{escape(matn)}»{turi} bo'yicha {len(topilganlar)} ta natija</b> (eng yangilari)"
    qatorlar = [f"{i}. {natija_qatori(q)}" for i, q in enumerate(topilganlar, 1)]
    await rasmlarni_yubor(message, list({q.invoice_id: q.invoice for q in topilganlar}.values()))
    await message.answer(
        "\n\n".join([sarlavha, *qatorlar]),
        reply_markup=ochish_tugmalari([q.invoice_id for q in topilganlar]),
        link_preview_options=HAVOLASIZ,
    )


async def nakladnoylarni_yubor(message: Message, sarlavha: str, topilganlar: list[Invoice], tur: str) -> None:
    turi = TURLAR[tur].lower()
    if not topilganlar:
        await message.answer(
            f"{sarlavha} ({turi}) bo'yicha nakladnoy topilmadi.\n\n{YORDAM}", reply_markup=turlar_tugmalari()
        )
        return
    qatorlar = [f"<b>{sarlavha} ({turi}) bo'yicha {len(topilganlar)} ta nakladnoy</b> (eng yangilari)"]
    qatorlar += [nakladnoy_qatori(n) for n in topilganlar]
    await message.answer(
        "\n\n".join(qatorlar),
        reply_markup=ochish_tugmalari([n.pk for n in topilganlar]),
        link_preview_options=HAVOLASIZ,
    )


def natija_qatori(q: InvoiceItem) -> str:
    """Un 1-nav — 350 000 / qop (bonus)
    Do'stlik MChJ · 14.12.2026 · nakladnoy #12, tasdiq kutilmoqda"""
    narx = summa(q.unit_price) + (f" / {escape(q.unit)}" if q.unit else "")
    nom = f"<b>{escape(q.raw_name)}</b> — {narx}" + (" (bonus)" if q.is_bonus else "")
    n = q.invoice
    yetkazuvchi = escape(n.supplier.name) if n.supplier else "yetkazib beruvchi noma'lum"
    sana = n.invoice_date.strftime("%d.%m.%Y") if n.invoice_date else "sanasiz"
    return f"{nom}\n{yetkazuvchi} · {sana} · nakladnoy {raqam_havolasi(n)}, {n.get_status_display()}"


def nakladnoy_qatori(n: Invoice) -> str:
    """#12 · 14.12.2026 · Do'stlik MChJ · №SO54070
    9 ta qator, jami 1 250 000 · tasdiq kutilmoqda"""
    sana = n.invoice_date.strftime("%d.%m.%Y") if n.invoice_date else f"yuklangan {n.created_at:%d.%m.%Y}"
    yetkazuvchi = escape(n.supplier.name) if n.supplier else "yetkazib beruvchi noma'lum"
    raqam = f" · №{escape(n.invoice_number)}" if n.invoice_number else ""
    return (
        f"<b>{raqam_havolasi(n)}</b> · {sana} · {yetkazuvchi}{raqam}\n"
        f"{n.qatorlar_soni} ta qator, jami {summa(n.total_amount)} · {n.get_status_display()}"
    )


# --- Guruhdagi xabar havolasi va nakladnoy rasmlari ---


def guruh_havolasi(n: Invoice) -> str:
    """Guruhdagi rasm xabarining havolasi. Faqat supergroup da bor (ID -100 bilan boshlanadi);
    oddiy guruh va admindan yuklangan nakladnoyda bo'sh. Havola guruh a'zolariga ochiladi."""
    sorov = n.photo_request
    if sorov is None:
        return ""
    chat_id = str(sorov.chat.telegram_id)
    if not chat_id.startswith("-100"):
        return ""
    return f"https://t.me/c/{chat_id[4:]}/{sorov.message_id}"


def raqam_havolasi(n: Invoice) -> str:
    """#12 — guruhdagi xabar bo'lsa, unga havola."""
    havola = guruh_havolasi(n)
    return f'<a href="{havola}">#{n.pk}</a>' if havola else f"#{n.pk}"


def rasm_izohi(n: Invoice) -> str:
    havola = guruh_havolasi(n)
    return f"Nakladnoy {raqam_havolasi(n)}" + (f' · <a href="{havola}">guruhda ko\'rish</a>' if havola else "")


async def rasmlarni_yubor(message: Message, nakladnoylar: list[Invoice]) -> None:
    """Har bir nakladnoyning birinchi rasmi (albom). Rasm yuborilmasa ham natija matni baribir boradi."""
    nakladnoylar = nakladnoylar[:ALBOM_CHEGARASI]
    fayllar = await sync_to_async(qidiruv.birinchi_rasmlar)([n.pk for n in nakladnoylar])
    albom = [
        InputMediaPhoto(media=fayl.telegram_file_id or FSInputFile(fayl.file.path), caption=rasm_izohi(n))
        for n in nakladnoylar
        if (fayl := fayllar.get(n.pk))
    ]
    try:
        if len(albom) == 1:
            await message.answer_photo(albom[0].media, caption=albom[0].caption)
        elif albom:
            await message.answer_media_group(albom)
    except TelegramBadRequest:
        logger.warning("Qidiruv natijasi rasmlari yuborilmadi", exc_info=True)


# --- Nakladnoyni ochish ---


def _nakladnoy(invoice_id: int, user: User) -> tuple[Invoice, str, InlineKeyboardMarkup | None] | None:
    invoice = qidiruv.ochiladigan(user, invoice_id)
    if invoice is None:
        return None
    matn = natija_matni(
        invoice,
        tasdiq.arifmetika(invoice),
        rasmdagi_yetkazuvchi=tasdiq.rasmdagi_yetkazuvchi(invoice),
        sarlavha=f"· {invoice.get_status_display()}",
    )
    if invoice.status in tasdiq.TAHRIRLANADI and tasdiq.ruxsat_bor(user, invoice):
        return invoice, matn, boshqaruv_tugmalari(invoice.pk, tavsif=user.is_superadmin)
    return invoice, matn, None


@router.callback_query(NakladnoyCB.filter(F.amal == KORISH))
async def nakladnoyni_och(query: CallbackQuery, callback_data: NakladnoyCB, user: User) -> None:
    natija = await sync_to_async(_nakladnoy)(callback_data.id, user)
    if natija is None:
        await query.answer("Nakladnoy topilmadi.", show_alert=True)
        return
    await query.answer()
    invoice, matn, markup = natija
    await rasmlarni_yubor(query.message, [invoice])
    await query.message.answer(matn, reply_markup=markup)
