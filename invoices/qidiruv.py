"""Nakladnoy qatorlari bo'yicha oddiy matnli qidiruv.

Har bir so'z mahsulot nomida yoki yetkazib beruvchi nomida uchrashi, yoki nakladnoy raqamiga
to'liq teng bo'lishi kerak. Ma'no bo'yicha (vektorli) qidiruv 8-bosqichda shu yerga qo'shiladi.
"""

from django.db.models import F, Q, QuerySet

from users.models import User

from .models import Invoice, InvoiceItem

NATIJALAR_SONI = 10
ENG_QISQA_SOROV = 2

# O'qilayotgan va o'qib bo'lmagan nakladnoylarda ishonchli raqam yo'q.
KORINADIGAN_HOLATLAR = (Invoice.Status.PENDING, Invoice.Status.CONFIRMED)


def qidir(user: User, matn: str, soni: int = NATIJALAR_SONI) -> list[InvoiceItem]:
    """Eng yangi nakladnoylardagi mos qatorlar. Oddiy foydalanuvchi faqat o'z do'konini ko'radi."""
    sozlar = matn.split()
    if len("".join(sozlar)) < ENG_QISQA_SOROV:
        return []
    qatorlar: QuerySet[InvoiceItem] = InvoiceItem.objects.filter(invoice__status__in=KORINADIGAN_HOLATLAR)
    if not user.is_superadmin:
        qatorlar = qatorlar.filter(invoice__store_id=user.store_id)
    for soz in sozlar:
        qatorlar = qatorlar.filter(
            Q(raw_name__icontains=soz) | Q(invoice__supplier__name__icontains=soz) | Q(invoice__invoice_number=soz)
        )
    return list(
        qatorlar.select_related("invoice__supplier").order_by(
            F("invoice__invoice_date").desc(nulls_last=True), "-invoice__created_at", "pk"
        )[:soni]
    )
