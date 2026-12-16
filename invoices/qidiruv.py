"""Nakladnoylar bo'yicha matnli qidiruv.

Nomlar kirill va lotinda bir xil topiladi: so'rov ham, bazadagi nom ham catalog.translit.skelet()
ko'rinishida solishtiriladi ("Brekfast" -> "Брекфаст", "СО54070" -> "SO54070").

- qidir(): hamma bo'yicha. Har bir so'z mahsulot nomida, kategoriyada, yetkazib beruvchi nomida
  uchrashi yoki nakladnoy raqamiga to'liq teng bo'lishi kerak. Natija: nakladnoy qatorlari.
- nom/kategoriya bo'yicha: nakladnoy qatorlari.
- yetkazib beruvchi, raqam, sana bo'yicha: nakladnoylar.
Ma'no bo'yicha (vektorli) qidiruv 8-bosqichda shu yerga qo'shiladi.
"""

import calendar
import re
from datetime import date, timedelta

from django.db.models import Count, F, Q, QuerySet

from catalog.translit import skelet
from users.models import User

from . import services
from .models import Invoice, InvoiceItem

NATIJALAR_SONI = 10
ENG_QISQA_SOROV = 2

# O'qilayotgan va o'qib bo'lmagan nakladnoylarda ishonchli raqam yo'q.
KORINADIGAN_HOLATLAR = (Invoice.Status.PENDING, Invoice.Status.CONFIRMED)

# Qidiruv turlari: kalit -> tugma matni. Kalitlar tugma ma'lumotiga yoziladi.
NOM, KATEGORIYA, YETKAZUVCHI, RAQAM, SANA = "nom", "kategoriya", "yetkazuvchi", "raqam", "sana"
TURLAR = {
    NOM: "Mahsulot nomi",
    KATEGORIYA: "Kategoriya",
    YETKAZUVCHI: "Yetkazib beruvchi",
    SANA: "Kelgan sana",
    RAQAM: "Nakladnoy raqami",
}
QATOR_TURLARI = (NOM, KATEGORIYA)


class SanaXatosi(ValueError):
    pass


def sozlar(matn: str) -> list[str]:
    """So'rovning skelet so'zlari. Juda qisqa so'rov bo'sh ro'yxat beradi."""
    natija = skelet(matn).split()
    return natija if len("".join(natija)) >= ENG_QISQA_SOROV else []


def korinadigan_nakladnoylar(user: User) -> QuerySet[Invoice]:
    """Oddiy foydalanuvchi faqat o'z do'konini ko'radi, super admin hammasini."""
    nakladnoylar = Invoice.objects.filter(status__in=KORINADIGAN_HOLATLAR)
    return nakladnoylar if user.is_superadmin else nakladnoylar.filter(store_id=user.store_id)


def ochiladigan(user: User, invoice_id: int) -> Invoice | None:
    """Qidiruv natijasidan ochiladigan nakladnoy: ko'rinadiganlar va foydalanuvchining o'zi yuborganlari."""
    if user.is_superadmin:
        nakladnoylar = Invoice.objects.all()
    else:
        korinadi = Q(store_id=user.store_id, status__in=KORINADIGAN_HOLATLAR)
        nakladnoylar = Invoice.objects.filter(korinadi | Q(created_by=user))
    return nakladnoylar.select_related("supplier").filter(pk=invoice_id).first()


def _qatorlar(user: User) -> QuerySet[InvoiceItem]:
    qatorlar = InvoiceItem.objects.filter(invoice__status__in=KORINADIGAN_HOLATLAR)
    return qatorlar if user.is_superadmin else qatorlar.filter(invoice__store_id=user.store_id)


def _qator_natijasi(qatorlar: QuerySet[InvoiceItem], soni: int) -> list[InvoiceItem]:
    return list(
        qatorlar.select_related("invoice__supplier").order_by(
            F("invoice__invoice_date").desc(nulls_last=True), "-invoice__created_at", "pk"
        )[:soni]
    )


def _nakladnoy_natijasi(nakladnoylar: QuerySet[Invoice], soni: int) -> list[Invoice]:
    return list(
        nakladnoylar.select_related("supplier")
        .annotate(qatorlar_soni=Count("items"))
        .order_by(F("invoice_date").desc(nulls_last=True), "-created_at")[:soni]
    )


def _kategoriya_sharti(soz: str) -> Q:
    """AI taklif qilgan kategoriya yoki tasdiqlangandan keyin bog'langan tovarning kategoriyasi."""
    return Q(search_category__contains=soz) | Q(product__category__search_name__contains=soz)


def qidir(user: User, matn: str, soni: int = NATIJALAR_SONI) -> list[InvoiceItem]:
    """Hamma bo'yicha qidiruv: eng yangi nakladnoylardagi mos qatorlar."""
    if not (s := sozlar(matn)):
        return []
    qatorlar = _qatorlar(user)
    for soz in s:
        qatorlar = qatorlar.filter(
            Q(search_name__contains=soz)
            | _kategoriya_sharti(soz)
            | Q(invoice__supplier__search_name__contains=soz)
            | Q(invoice__search_number=soz)
        )
    return _qator_natijasi(qatorlar, soni)


def nom_boyicha(user: User, matn: str, soni: int = NATIJALAR_SONI) -> list[InvoiceItem]:
    if not (s := sozlar(matn)):
        return []
    qatorlar = _qatorlar(user)
    for soz in s:
        qatorlar = qatorlar.filter(search_name__contains=soz)
    return _qator_natijasi(qatorlar, soni)


def kategoriya_boyicha(user: User, matn: str, soni: int = NATIJALAR_SONI) -> list[InvoiceItem]:
    if not (s := sozlar(matn)):
        return []
    qatorlar = _qatorlar(user)
    for soz in s:
        qatorlar = qatorlar.filter(_kategoriya_sharti(soz))
    return _qator_natijasi(qatorlar, soni)


def yetkazuvchi_boyicha(user: User, matn: str, soni: int = NATIJALAR_SONI) -> list[Invoice]:
    if not (s := sozlar(matn)):
        return []
    nakladnoylar = korinadigan_nakladnoylar(user)
    for soz in s:
        nakladnoylar = nakladnoylar.filter(supplier__search_name__contains=soz)
    return _nakladnoy_natijasi(nakladnoylar, soni)


def raqam_boyicha(user: User, matn: str, soni: int = NATIJALAR_SONI) -> list[Invoice]:
    """Raqamning bir qismi ham topiladi: "4070" -> "SO54070"."""
    raqam = skelet(matn).replace(" ", "")
    if not raqam:
        return []
    nakladnoylar = korinadigan_nakladnoylar(user).filter(search_number__contains=raqam)
    return _nakladnoy_natijasi(nakladnoylar, soni)


def sana_boyicha(
    user: User, matn: str, soni: int = NATIJALAR_SONI, bugun: date | None = None
) -> tuple[date, date, list[Invoice]]:
    """Nakladnoy sanasi, u o'qilmagan bo'lsa yuklangan kun oralig'iga tushganlar. SanaXatosi chiqishi mumkin."""
    dan, gacha = sana_oraligi(matn, bugun or date.today())
    nakladnoylar = korinadigan_nakladnoylar(user).filter(
        Q(invoice_date__range=(dan, gacha)) | Q(invoice_date__isnull=True, created_at__date__range=(dan, gacha))
    )
    return dan, gacha, _nakladnoy_natijasi(nakladnoylar, soni)


def sana_oraligi(matn: str, bugun: date) -> tuple[date, date]:
    """ "14.12.2026", "14.12" (shu yil), "12.2026" (butun oy), "bugun", "kecha" yoki "1.12 - 14.12"."""
    qismlar = re.split(r"\s+[-–—]\s+|\s*[–—]\s*", matn.strip())
    if len(qismlar) == 2:
        dan, _ = _bitta(qismlar[0], bugun)
        _, gacha = _bitta(qismlar[1], bugun)
        if dan > gacha:
            dan, gacha = gacha, dan
        return dan, gacha
    if len(qismlar) == 1:
        return _bitta(qismlar[0], bugun)
    raise SanaXatosi


def _bitta(matn: str, bugun: date) -> tuple[date, date]:
    matn = matn.strip().casefold()
    if matn == "bugun":
        return bugun, bugun
    if matn == "kecha":
        kecha = bugun - timedelta(days=1)
        return kecha, kecha
    if kun := services.sana(matn):
        return kun, kun
    try:
        if m := re.fullmatch(r"(\d{1,2})[./](\d{1,2})", matn):  # kun.oy
            kun = date(bugun.year, int(m[2]), int(m[1]))
            return kun, kun
        if m := re.fullmatch(r"(\d{1,2})[./](\d{4})", matn):  # oy.yil
            yil, oy = int(m[2]), int(m[1])
            return date(yil, oy, 1), date(yil, oy, calendar.monthrange(yil, oy)[1])
    except ValueError:
        pass  # 31.02 kabi
    raise SanaXatosi
