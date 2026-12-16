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
from collections import Counter
from datetime import date, timedelta

from django.db.models import Count, F, Max, Q, QuerySet

from catalog.translit import skelet
from users.models import User

from . import services
from .models import Invoice, InvoiceFile, InvoiceItem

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
VARIANTLAR_SONI = 10
# Kelgan sana tugmalari: matnni sana_oraligi() tushunadi.
SANA_VARIANTLARI = ("bugun", "kecha", "shu hafta", "o'tgan hafta", "shu oy", "o'tgan oy")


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
    return nakladnoylar.select_related("supplier", "photo_request__chat").filter(pk=invoice_id).first()


def _qatorlar(user: User) -> QuerySet[InvoiceItem]:
    qatorlar = InvoiceItem.objects.filter(invoice__status__in=KORINADIGAN_HOLATLAR)
    return qatorlar if user.is_superadmin else qatorlar.filter(invoice__store_id=user.store_id)


def _qator_natijasi(qatorlar: QuerySet[InvoiceItem], soni: int) -> list[InvoiceItem]:
    return list(
        qatorlar.select_related("invoice__supplier", "invoice__photo_request__chat").order_by(
            F("invoice__invoice_date").desc(nulls_last=True), "-invoice__created_at", "pk"
        )[:soni]
    )


def _nakladnoy_natijasi(nakladnoylar: QuerySet[Invoice], soni: int) -> list[Invoice]:
    return list(
        nakladnoylar.select_related("supplier", "photo_request__chat")
        .annotate(qatorlar_soni=Count("items"))
        .order_by(F("invoice_date").desc(nulls_last=True), "-created_at")[:soni]
    )


def birinchi_rasmlar(invoice_idlar: list[int]) -> dict[int, InvoiceFile]:
    """Har bir nakladnoyning birinchi rasmi (natijaga rasm qo'shish uchun)."""
    natija = {}
    for fayl in InvoiceFile.objects.filter(invoice_id__in=invoice_idlar).order_by("invoice_id", "pk"):
        natija.setdefault(fayl.invoice_id, fayl)
    return natija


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


def rasm_boyicha(
    user: User, qidiruv_sozlari: list[str], kategoriya: str = "", soni: int = NATIJALAR_SONI
) -> tuple[str, str, list[InvoiceItem]]:
    """Rasmdan olingan so'zlar (eng aniqdan umumiyga) bo'yicha birinchi topilgan natija.

    Hech biri nomda topilmasa kategoriya bo'yicha. (so'z, tur, qatorlar) qaytadi.
    """
    for soz in qidiruv_sozlari:
        if topilganlar := nom_boyicha(user, soz, soni):
            return soz, NOM, topilganlar
    if kategoriya and (topilganlar := kategoriya_boyicha(user, kategoriya, soni)):
        return kategoriya, KATEGORIYA, topilganlar
    return "", "", []


def yetkazuvchi_id_boyicha(user: User, supplier_id: int, soni: int = NATIJALAR_SONI) -> list[Invoice]:
    return _nakladnoy_natijasi(korinadigan_nakladnoylar(user).filter(supplier_id=supplier_id), soni)


# --- Tugmalardagi variantlar (foydalanuvchi ko'radigan nakladnoylardan) ---


def kategoriya_variantlari(user: User, soni: int = VARIANTLAR_SONI) -> list[tuple[str, str]]:
    """Eng ko'p uchraydigan kategoriyalar: (skelet, ko'rinadigan nom). Kirill/lotin yozilishi bitta bo'ladi."""
    sanoq, nomlar = Counter(), {}
    qatorlar = _qatorlar(user)
    juftlar = [
        *qatorlar.exclude(search_category="").values_list("search_category", "category_suggestion"),
        *qatorlar.filter(product__category__isnull=False).values_list(
            "product__category__search_name", "product__category__name"
        ),
    ]
    for skelet_nomi, nomi in juftlar:
        if skelet_nomi:
            sanoq[skelet_nomi] += 1
            nomlar.setdefault(skelet_nomi, nomi)
    return [(k, nomlar[k]) for k, _ in sanoq.most_common(soni)]


def yetkazuvchi_variantlari(user: User, soni: int = VARIANTLAR_SONI) -> list[tuple[int, str]]:
    """Eng ko'p nakladnoy kelgan yetkazib beruvchilar: (id, nom)."""
    qatorlar = (
        korinadigan_nakladnoylar(user)
        .filter(supplier__isnull=False)
        .values_list("supplier_id", "supplier__name")
        .annotate(soni=Count("id"), oxirgi=Max("created_at"))
        .order_by("-soni", "-oxirgi", "supplier__name")[:soni]
    )
    return [(supplier_id, nomi) for supplier_id, nomi, *_ in qatorlar]


def raqam_variantlari(user: User, soni: int = VARIANTLAR_SONI) -> list[tuple[int, str]]:
    """Eng yangi raqamli nakladnoylar: (id, raqam)."""
    return list(
        korinadigan_nakladnoylar(user)
        .exclude(invoice_number="")
        .order_by("-created_at")
        .values_list("pk", "invoice_number")[:soni]
    )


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
    """ "14.12.2026", "14.12" (shu yil), "12.2026" (butun oy), "1.12 - 14.12" yoki SANA_VARIANTLARI."""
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
    matn = " ".join(re.sub(r"[ʻʼ‘’`´]", "'", matn).casefold().split())
    if matn == "bugun":
        return bugun, bugun
    if matn == "kecha":
        kecha = bugun - timedelta(days=1)
        return kecha, kecha
    dushanba = bugun - timedelta(days=bugun.weekday())
    if matn == "shu hafta":
        return dushanba, bugun
    if matn == "o'tgan hafta":
        return dushanba - timedelta(days=7), dushanba - timedelta(days=1)
    if matn == "shu oy":
        return bugun.replace(day=1), bugun
    if matn == "o'tgan oy":
        oxirgi = bugun.replace(day=1) - timedelta(days=1)
        return oxirgi.replace(day=1), oxirgi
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
