"""O'qilgan nakladnoyni shaxsiy chatda ko'rsatish matni."""

from decimal import Decimal

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from invoices.models import Invoice
from invoices.tasdiq import BOSH_MAYDONLAR, QATOR_MAYDONLAR

from .callbacks import (
    OCHIR,
    OCHIR_HA,
    ORQAGA,
    QATOR_MENYU,
    QATORLAR,
    TAHRIR,
    TASDIQ,
    TAVSIF,
    MaydonCB,
    NakladnoyCB,
    QatorCB,
)
from .matn import escape

KORSATILADIGAN_QATORLAR = 30  # Telegram xabari 4096 belgidan oshmasligi uchun
KORSATILADIGAN_XATOLAR = 5


def summa(qiymat: Decimal | None) -> str:
    """1234567.50 -> "1 234 567,5"; butun son kasrsiz yoziladi."""
    if qiymat is None:
        return "—"
    return f"{qiymat.normalize():,f}".replace(",", " ").replace(".", ",")


def natija_matni(
    invoice: Invoice,
    xatolar: list[str],
    ogohlantirishlar: list[str] = (),
    rasmdagi_yetkazuvchi: str = "",
    sarlavha: str = "o'qildi",
) -> str:
    """xatolar: arifmetika tekshiruvi. rasmdagi_yetkazuvchi: bazada topilmagan yetkazib beruvchining AI o'qigan nomi."""
    if invoice.supplier:
        yetkazuvchi = escape(invoice.supplier.name)
    elif rasmdagi_yetkazuvchi:
        yetkazuvchi = f"{escape(rasmdagi_yetkazuvchi)} (bazada yo'q, tasdiqlanganda qo'shiladi)"
    else:
        yetkazuvchi = "rasmda topilmadi"
    sana = invoice.invoice_date.strftime("%d.%m.%Y") if invoice.invoice_date else "—"
    qismlar = [
        f"<b>Nakladnoy #{invoice.pk} {sarlavha}</b>",
        f"Yetkazib beruvchi: {yetkazuvchi}",
        f"Raqami: {escape(invoice.invoice_number) or '—'}, sanasi: {sana}",
        "",
    ]

    qatorlar = list(invoice.items.all())
    for i, q in enumerate(qatorlar[:KORSATILADIGAN_QATORLAR], 1):
        miqdor = summa(q.quantity) + (f" {escape(q.unit)}" if q.unit else "")
        qator = f"{i}. {escape(q.raw_name)}: {miqdor} × {summa(q.unit_price)} = {summa(q.total_price)}"
        if q.discount:
            qator += f", chegirma {summa(q.discount)}"
        if q.is_bonus:
            qator += " (bonus)"
        qismlar.append(qator)
    if len(qatorlar) > KORSATILADIGAN_QATORLAR:
        qismlar.append(f"... yana {len(qatorlar) - KORSATILADIGAN_QATORLAR} ta qator")

    qismlar += ["", f"<b>Jami:</b> {summa(invoice.total_amount)}"]
    if invoice.payable_amount is not None:
        qismlar.append(f"<b>To'lov:</b> {summa(invoice.payable_amount)}")

    if xatolar:
        qismlar += ["", "⚠️ <b>Arifmetika mos kelmadi, rasm bilan solishtirib tekshiring:</b>"]
        qismlar += [f"• {escape(x)}" for x in xatolar[:KORSATILADIGAN_XATOLAR]]
    if ogohlantirishlar:
        qismlar += ["", f"⚠️ Rasm sifati: {', '.join(ogohlantirishlar)}."]
    return "\n".join(qismlar)


def xato_matni(invoice: Invoice) -> str:
    return (
        f"<b>Nakladnoy #{invoice.pk} ni o'qib bo'lmadi.</b>\n"
        "Rasm aniq va to'liq tushganini tekshirib, guruhga qayta yuboring."
    )


GURUH_QAYTA_ISHLANMOQDA = "⏳ Qayta ishlanmoqda: qo'lda yozilgan nakladnoyni super admin ko'rib chiqadi."
GURUH_KORIB_CHIQILDI = "✅ Qo'lda yozilgan nakladnoy super admin tomonidan ko'rib chiqildi."
GURUH_TASDIQLANDI = "✅ Qo'lda yozilgan nakladnoy tasdiqlandi."


def qolyozma_matni(invoice: Invoice) -> str:
    """Qo'lda yozilgan nakladnoy yuboruvchisiga: natija o'rniga qisqa xabar."""
    return (
        f"<b>Nakladnoy #{invoice.pk} qo'lda yozilgan.</b>\n"
        "Bunday nakladnoylarni AI ishonchli o'qiy olmaydi, shuning uchun u super adminga yuborildi. "
        "Super admin tavsif yozgach, shu yerga xabar keladi."
    )


def super_admin_matni(invoice: Invoice, tafsilot: str, sarlavha: str = "Haiku to'g'ri o'qiy olmadi") -> str:
    """Haiku to'g'ri o'qiy olmagan yoki qo'lda yozilgan nakladnoy haqida super adminga xabar.

    tafsilot: o'qilgan natija (natija_matni) yoki o'qib bo'lmagani sababi.
    """
    yuboruvchi = escape(str(invoice.created_by))
    guruh = invoice.photo_request.chat.title if invoice.photo_request else "admin panel"
    return "\n".join(
        [
            f"<b>Nakladnoy #{invoice.pk}: {sarlavha}</b>",
            f"Yuboruvchi: {yuboruvchi} · guruh: {escape(guruh)}",
            "",
            tafsilot,
            "",
            "Rasmga qarab tavsif yozing: nima noto'g'ri o'qilgan, to'g'ri summalar qancha. "
            "Tavsif nakladnoyga saqlanadi va yuboruvchiga yuboriladi.",
        ]
    )


def tavsif_tugmasi(invoice_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="Tavsif yozish", callback_data=NakladnoyCB(amal=TAVSIF, id=invoice_id))
    return kb.as_markup()


def boshqaruv_tugmalari(invoice_id: int, tavsif: bool = False) -> InlineKeyboardMarkup:
    """O'qilgan nakladnoy tagidagi tugmalar. tavsif: super admin uchun "Tavsif yozish" ham."""
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Tasdiqlash", callback_data=NakladnoyCB(amal=TASDIQ, id=invoice_id))
    kb.button(text="✏️ Tahrirlash", callback_data=NakladnoyCB(amal=TAHRIR, id=invoice_id))
    if tavsif:
        kb.button(text="Tavsif yozish", callback_data=NakladnoyCB(amal=TAVSIF, id=invoice_id))
    kb.adjust(2, 1)
    return kb.as_markup()


def tahrir_menyusi(invoice_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for maydon, nomi in BOSH_MAYDONLAR.items():
        kb.button(text=nomi, callback_data=MaydonCB(maydon=maydon, id=invoice_id))
    kb.button(text="Qatorlar", callback_data=NakladnoyCB(amal=QATORLAR, id=invoice_id))
    kb.button(text="⬅️ Orqaga", callback_data=NakladnoyCB(amal=ORQAGA, id=invoice_id))
    kb.adjust(2, 2, 2, 1)
    return kb.as_markup()


def qatorlar_menyusi(invoice: Invoice) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, q in enumerate(list(invoice.items.all())[:KORSATILADIGAN_QATORLAR], 1):
        nom = q.raw_name if len(q.raw_name) <= 30 else q.raw_name[:29] + "…"
        kb.button(text=f"{i}. {nom}", callback_data=QatorCB(amal=QATOR_MENYU, id=q.pk))
    kb.button(text="⬅️ Orqaga", callback_data=NakladnoyCB(amal=TAHRIR, id=invoice.pk))
    kb.adjust(1)
    return kb.as_markup()


def qator_menyusi(item_id: int, invoice_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for maydon, nomi in QATOR_MAYDONLAR.items():
        kb.button(text=nomi, callback_data=QatorCB(amal=maydon, id=item_id))
    kb.button(text="🗑 O'chirish", callback_data=QatorCB(amal=OCHIR, id=item_id))
    kb.button(text="⬅️ Orqaga", callback_data=NakladnoyCB(amal=QATORLAR, id=invoice_id))
    kb.adjust(2, 2, 1, 1)
    return kb.as_markup()


def ochirish_tasdigi(item_id: int, invoice_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="Ha, o'chirilsin", callback_data=QatorCB(amal=OCHIR_HA, id=item_id))
    kb.button(text="Yo'q", callback_data=QatorCB(amal=QATOR_MENYU, id=item_id))
    return kb.as_markup()
