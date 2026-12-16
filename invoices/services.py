"""Nakladnoyni bazaga yozish: rasm qabul qilinganda va AI o'qib bo'lgach."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from chats.models import PhotoRequest

from .models import ExtractionJob, Invoice, InvoiceFile, InvoiceItem, Supplier
from .oqish.claude import Urinish
from .oqish.sxema import Nakladnoy, Qator

Holat = Invoice.Status
SANA_FORMATLARI = ["%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y", "%d/%m/%Y"]
ENG_KATTA_SUMMA = Decimal("1e16")  # summa() maydoniga sig'adigan chegara (max_digits=18, 2 kasr)


@transaction.atomic
def nakladnoy_yarat(sorov: PhotoRequest, rasmlar: list[tuple[str, bytes]]) -> Invoice | None:
    """Qabul qilingan so'rov uchun "o'qilmoqda" holatidagi nakladnoy va uning rasmlarini yaratadi.

    rasmlar: (Telegram file_id, rasm baytlari) juftlari. Shu so'rovga nakladnoy allaqachon
    yaratilgan bo'lsa (masalan, tugma ikki marta ishlagan), None qaytaradi.
    """
    # So'rov qatorini qulflash bir vaqtda kelgan ikkita chaqiruvdan bittasini kutib turadi.
    PhotoRequest.objects.select_for_update().get(pk=sorov.pk)
    if Invoice.objects.filter(photo_request=sorov).exists():
        return None
    invoice = Invoice.objects.create(
        store_id=sorov.store_id, created_by_id=sorov.sender_id, photo_request=sorov, status=Holat.PROCESSING
    )
    for file_id, baytlar in rasmlar:
        InvoiceFile.objects.create(invoice=invoice, telegram_file_id=file_id, file=ContentFile(baytlar, "rasm.jpg"))
    return invoice


def natijani_yoz(invoice_id: int, urinishlar: list[Urinish]) -> Invoice | None:
    """AI urinishlarini jurnalga, oxirgi o'qilgan natijani nakladnoyga yozadi.

    Natija "tasdiq kutilmoqda" holatida saqlanadi: arifmetika mos kelmagan bo'lsa ham,
    foydalanuvchi uni ko'rib tuzatadi. Qo'lda yozilgan nakladnoy esa "super admin ko'rib
    chiqmoqda" holatiga o'tadi: uni Haiku ishonchli o'qiy olmaydi, qidiruvga ham chiqmaydi.
    Hech bir urinish javob bermasa, "o'qib bo'lmadi".
    Nakladnoy allaqachon o'qib bo'lingan bo'lsa (vazifa takrorlangan), hech narsa yozilmaydi.
    """
    with transaction.atomic():
        invoice = Invoice.objects.select_for_update().filter(pk=invoice_id, status=Holat.PROCESSING).first()
        if invoice is None:
            return None
        for urinish in urinishlar:
            jurnalga_yoz(invoice, urinish)

        tanlangan = tanlangan_urinish(urinishlar)
        if tanlangan is None:
            invoice.status = Holat.FAILED
            invoice.save(update_fields=["status"])
            return invoice

        natija = tanlangan.malumot
        invoice.supplier = yetkazib_beruvchini_top(invoice.store_id, natija)
        invoice.invoice_number = (natija.invoice_number or "")[:64]
        invoice.invoice_date = sana(natija.invoice_date)
        invoice.total_amount = pul(natija.total)
        invoice.discount_amount = pul(natija.discount)
        invoice.vat_amount = pul(natija.vat)
        invoice.payable_amount = pul(natija.payable)
        invoice.buyer_name = (natija.buyer_name or "")[:255]
        invoice.buyer_inn = inn(natija.buyer_inn)
        invoice.status = Holat.REVIEW if natija.handwritten else Holat.PENDING
        invoice.save()
        qatorlar = [qator_yoz(invoice, q) for q in natija.items]
        for qator in qatorlar:
            qator.skeletlar()
        InvoiceItem.objects.bulk_create(qatorlar)
        return invoice


def tanlangan_urinish(urinishlar: list[Urinish]) -> Urinish | None:
    """Nakladnoyga yoziladigan urinish: javob bergan oxirgisi."""
    return next((u for u in reversed(urinishlar) if u.malumot is not None), None)


def admin_tavsifini_yoz(invoice_id: int, matn: str) -> Invoice | None:
    """Super admin yozgan tavsifni saqlaydi. Qayta yozilsa, eskisi almashtiriladi."""
    invoice = Invoice.objects.select_related("created_by", "photo_request__chat").filter(pk=invoice_id).first()
    if invoice is None:
        return None
    invoice.admin_note = matn.strip()
    invoice.save(update_fields=["admin_note"])
    return invoice


def muvaffaqiyatsiz(invoice_id: int, sabab: str) -> bool:
    """O'qish umuman bajarilmagan (API ishlamadi, rasm buzuq) nakladnoyni "o'qib bo'lmadi" qiladi."""
    with transaction.atomic():
        invoice = Invoice.objects.select_for_update().filter(pk=invoice_id, status=Holat.PROCESSING).first()
        if invoice is None:
            return False
        ExtractionJob.objects.create(
            invoice=invoice, model="-", status=ExtractionJob.Status.FAILED, errors=[sabab], finished_at=timezone.now()
        )
        invoice.status = Holat.FAILED
        invoice.save(update_fields=["status"])
        return True


def jurnalga_yoz(invoice: Invoice, urinish: Urinish) -> ExtractionJob:
    if urinish.malumot is None:
        holat = ExtractionJob.Status.FAILED
    elif urinish.xatolar:
        holat = ExtractionJob.Status.MISMATCH
    else:
        holat = ExtractionJob.Status.SUCCEEDED
    return ExtractionJob.objects.create(
        invoice=invoice,
        model=urinish.model,
        status=holat,
        # To'liq javob: tasdiqlashda rasmdagi yetkazib beruvchi nomi, INN va telefoni shu yerdan olinadi.
        result=urinish.malumot.model_dump(mode="json") if urinish.malumot else None,
        errors=urinish.xatolar,
        input_tokens=urinish.kirish_tokenlari,
        output_tokens=urinish.chiqish_tokenlari,
        cost_usd=Decimal(str(round(urinish.narx_usd, 6))),
        finished_at=timezone.now(),
    )


def qator_yoz(invoice: Invoice, q: Qator) -> InvoiceItem:
    return InvoiceItem(
        invoice=invoice,
        item_code=(q.code or "")[:64],
        raw_name=(q.raw_name or "")[:500],
        quantity=son(q.quantity, "0.001", Decimal("1e11")),
        unit=(q.unit or "")[:32],
        unit_price=pul(q.unit_price),
        discount=chegirma(q),
        total_price=pul(q.line_total),
        is_bonus=q.is_bonus,
        category_suggestion=" ".join((q.category_suggestion or "").split())[:150],
        description=(q.description or "").strip(),
    )


def chegirma(q: Qator) -> Decimal | None:
    """Qator chegirmasi summada. Ko'p nakladnoyda faqat foiz yoziladi ("10%"): summa shundan hisoblanadi."""
    if q.discount_amount is not None:
        return pul(q.discount_amount)
    if q.discount_percent and q.quantity is not None and q.unit_price is not None:
        return pul(q.quantity * q.unit_price * q.discount_percent / 100)
    return None


def yetkazib_beruvchini_top(store_id: int, n: Nakladnoy) -> Supplier | None:
    """Avval INN, keyin aynan nom bo'yicha qidiradi. Topilmasa bo'sh qoladi: uni tasdiqlashda aniqlanadi."""
    dokondagilar = Supplier.objects.filter(store_id=store_id)
    if raqami := inn(n.supplier_inn):
        if topildi := dokondagilar.filter(inn=raqami).first():
            return topildi
    if n.supplier_name and n.supplier_name.strip():
        return dokondagilar.filter(name__iexact=n.supplier_name.strip()).first()
    return None


def son(qiymat: float | None, aniqlik: str, chegara: Decimal) -> Decimal | None:
    if qiymat is None:
        return None
    try:
        natija = Decimal(str(qiymat)).quantize(Decimal(aniqlik))
    except InvalidOperation:
        return None
    return natija if abs(natija) < chegara else None


def pul(qiymat: float | None) -> Decimal | None:
    return son(qiymat, "0.01", ENG_KATTA_SUMMA)


def sana(matn: str | None) -> date | None:
    if not matn:
        return None
    for fmt in SANA_FORMATLARI:
        try:
            return datetime.strptime(matn.strip(), fmt).date()
        except ValueError:
            continue
    return None


def inn(matn: str | None) -> str:
    """INN faqat raqamlardan iborat: yuridik shaxsda 9 ta, jismoniy shaxsda (JSHSHIR) 14 ta."""
    raqamlar = re.sub(r"\D", "", matn or "")
    return raqamlar if len(raqamlar) in (9, 14) else ""
