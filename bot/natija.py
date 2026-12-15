"""O'qilgan nakladnoyni shaxsiy chatda ko'rsatish matni."""

from decimal import Decimal

from invoices.models import Invoice

from .matn import escape

KORSATILADIGAN_QATORLAR = 30  # Telegram xabari 4096 belgidan oshmasligi uchun
KORSATILADIGAN_XATOLAR = 5


def summa(qiymat: Decimal | None) -> str:
    """1234567.50 -> "1 234 567,5"; butun son kasrsiz yoziladi."""
    if qiymat is None:
        return "—"
    return f"{qiymat.normalize():,f}".replace(",", " ").replace(".", ",")


def natija_matni(invoice: Invoice, xatolar: list[str], ogohlantirishlar: list[str]) -> str:
    sarlavha = f"<b>Nakladnoy #{invoice.pk} o'qildi</b>"
    yetkazuvchi = invoice.supplier.name if invoice.supplier else "bazada topilmadi"
    sana = invoice.invoice_date.strftime("%d.%m.%Y") if invoice.invoice_date else "—"
    qismlar = [
        sarlavha,
        f"Yetkazib beruvchi: {escape(yetkazuvchi)}",
        f"Raqami: {escape(invoice.invoice_number) or '—'}, sanasi: {sana}",
        "",
    ]

    qatorlar = list(invoice.items.all())
    for i, q in enumerate(qatorlar[:KORSATILADIGAN_QATORLAR], 1):
        bonus = " (bonus)" if q.is_bonus else ""
        qismlar.append(
            f"{i}. {escape(q.raw_name)}{bonus}: {summa(q.quantity)} {escape(q.unit)} × {summa(q.unit_price)}"
            f" = {summa(q.total_price)}"
        )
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
