"""O'qilgan nakladnoyni shaxsiy chatda ko'rsatish matni."""

from decimal import Decimal

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from invoices.models import Invoice
from invoices.oqish.claude import Urinish

from .callbacks import TAVSIF, NakladnoyCB
from .matn import escape

KORSATILADIGAN_QATORLAR = 30  # Telegram xabari 4096 belgidan oshmasligi uchun
KORSATILADIGAN_XATOLAR = 5


def summa(qiymat: Decimal | None) -> str:
    """1234567.50 -> "1 234 567,5"; butun son kasrsiz yoziladi."""
    if qiymat is None:
        return "—"
    return f"{qiymat.normalize():,f}".replace(",", " ").replace(".", ",")


def natija_matni(invoice: Invoice, urinish: Urinish, ogohlantirishlar: list[str]) -> str:
    """urinish: nakladnoyga yozilgan AI javobi. Undan rasmdagi yetkazib beruvchi nomi va xatolar olinadi."""
    if invoice.supplier:
        yetkazuvchi = escape(invoice.supplier.name)
    elif urinish.malumot and urinish.malumot.supplier_name:
        yetkazuvchi = f"{escape(urinish.malumot.supplier_name)} (bazada yo'q)"
    else:
        yetkazuvchi = "rasmda topilmadi"
    sana = invoice.invoice_date.strftime("%d.%m.%Y") if invoice.invoice_date else "—"
    qismlar = [
        f"<b>Nakladnoy #{invoice.pk} o'qildi</b>",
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

    if urinish.xatolar:
        qismlar += ["", "⚠️ <b>Arifmetika mos kelmadi, rasm bilan solishtirib tekshiring:</b>"]
        qismlar += [f"• {escape(x)}" for x in urinish.xatolar[:KORSATILADIGAN_XATOLAR]]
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
