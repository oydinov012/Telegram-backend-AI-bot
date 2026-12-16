"""O'qilgan nakladnoyni tahrirlash va tasdiqlash (6-bosqich).

Nakladnoyni yuborgan odam va super admin tahrirlay va tasdiqlay oladi. Tahrirlash faqat
"tasdiq kutilmoqda" va "super admin ko'rib chiqmoqda" holatlarida mumkin.

Tasdiqlanganda:
- yetkazib beruvchi bo'sh bo'lsa, rasmda o'qilgan nom/INN bo'yicha topiladi yoki yangisi yaratiladi;
- har bir qator tovarga (products) bog'lanadi: nomi bo'yicha topiladi yoki yangisi yaratiladi.
  Yangi tovarning kategoriyasi AI taklifidan olinadi, bazada bo'lmasa kategoriya ham yaratiladi.
"""

from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from pydantic import ValidationError

from catalog.models import Category, Product, normalize_name
from users.models import User

from . import services
from .models import Invoice, InvoiceItem, Supplier
from .oqish.sxema import Nakladnoy, Qator, raqam
from .oqish.tekshiruv import tekshir

Holat = Invoice.Status
TAHRIRLANADI = (Holat.PENDING, Holat.REVIEW)
BOSHATISH = "-"

# Maydon kaliti -> foydalanuvchiga ko'rinadigan nomi. Kalitlar tugma ma'lumotiga yoziladi.
BOSH_MAYDONLAR = {
    "yetkazuvchi": "Yetkazib beruvchi",
    "raqam": "Raqami",
    "sana": "Sanasi",
    "jami": "Jami",
    "tolov": "To'lov",
}
QATOR_MAYDONLAR = {"nom": "Nomi", "miqdor": "Miqdori", "narx": "Narxi", "summa": "Summasi"}


class TahrirXatosi(Exception):
    """Matni foydalanuvchiga aynan ko'rsatiladi."""


class QiymatXatosi(TahrirXatosi):
    """Kiritilgan qiymat noto'g'ri: foydalanuvchi uni qayta yozadi."""


@dataclass
class Tasdiq:
    invoice: Invoice
    tovarlar: int  # tovarga bog'langan qatorlar
    yangi_tovarlar: int
    yangi_kategoriyalar: int


def ruxsat_bor(user: User, invoice: Invoice) -> bool:
    return user.is_superadmin or invoice.created_by_id == user.pk


def tahrirga_ol(invoice_id: int, user: User, qulflash: bool = False) -> Invoice:
    """Foydalanuvchi tahrirlay oladigan nakladnoyni qaytaradi, aks holda TahrirXatosi."""
    sorov = Invoice.objects.select_related("supplier", "created_by", "photo_request__chat")
    if qulflash:
        sorov = sorov.select_for_update(of=("self",))
    invoice = sorov.filter(pk=invoice_id).first()
    if invoice is None:
        raise TahrirXatosi("Nakladnoy topilmadi.")
    if not ruxsat_bor(user, invoice):
        raise TahrirXatosi("Bu nakladnoyni faqat uni yuborgan odam yoki super admin o'zgartiradi.")
    if invoice.status == Holat.CONFIRMED:
        raise TahrirXatosi(f"Nakladnoy #{invoice.pk} allaqachon tasdiqlangan.")
    if invoice.status not in TAHRIRLANADI:
        raise TahrirXatosi(f"Nakladnoy #{invoice.pk} {invoice.get_status_display()}: uni o'zgartirib bo'lmaydi.")
    return invoice


def qatorni_ol(item_id: int, user: User, qulflash: bool = False) -> InvoiceItem:
    item = InvoiceItem.objects.filter(pk=item_id).first()
    if item is None:
        raise TahrirXatosi("Qator topilmadi: u o'chirilgan bo'lishi mumkin.")
    item.invoice = tahrirga_ol(item.invoice_id, user, qulflash)
    return item


def ai_natija(invoice: Invoice) -> Nakladnoy | None:
    """Nakladnoyga yozilgan AI javobi (jurnaldagi oxirgi javob bergan urinish)."""
    job = invoice.extraction_jobs.filter(result__isnull=False).order_by("-created_at", "-pk").first()
    if job is None:
        return None
    try:
        return Nakladnoy.model_validate(job.result)
    except ValidationError:
        return None


def rasmdagi_yetkazuvchi(invoice: Invoice) -> str:
    natija = ai_natija(invoice)
    return (natija.supplier_name or "").strip() if natija else ""


def _f(qiymat: Decimal | None) -> float | None:
    return float(qiymat) if qiymat is not None else None


def arifmetika(invoice: Invoice) -> list[str]:
    """Bazadagi (tahrirlangan) qiymatlar bo'yicha o'qishdagi tekshiruvning o'zi."""
    qatorlar = [
        Qator(
            code=q.item_code,
            raw_name=q.raw_name,
            quantity=_f(q.quantity),
            unit=q.unit,
            unit_price=_f(q.unit_price),
            discount_percent=None,
            discount_amount=_f(q.discount),
            line_total=_f(q.total_price),
            category_suggestion=None,
            description=None,
            is_bonus=q.is_bonus,
        )
        for q in invoice.items.all()
    ]
    n = Nakladnoy(
        supplier_name=None,
        supplier_inn=None,
        supplier_phone=None,
        buyer_name=None,
        buyer_inn=None,
        invoice_number=None,
        invoice_date=None,
        items=qatorlar,
        total=_f(invoice.total_amount),
        discount=None,
        vat=None,
        payable=_f(invoice.payable_amount),
    )
    return tekshir(n)


# --- Qiymatlarni o'qish ---


def _son(matn: str, aniqlik: str, chegara: Decimal) -> Decimal:
    try:
        qiymat = raqam(matn)
    except ValueError:
        qiymat = None
    natija = services.son(qiymat, aniqlik, chegara) if qiymat is not None else None
    if natija is None or natija < 0:
        raise QiymatXatosi("Son yozing, masalan: 12 yoki 1 250 000.")
    return natija


def _pul(matn: str) -> Decimal:
    return _son(matn, "0.01", services.ENG_KATTA_SUMMA)


def _sana(matn: str):
    sana = services.sana(matn)
    if sana is None:
        raise QiymatXatosi("Sanani kun.oy.yil ko'rinishida yozing, masalan: 14.12.2026.")
    return sana


def _yetkazuvchi(store_id: int, matn: str, inn: str = "", telefon: str = "") -> Supplier:
    """INN, keyin aynan nom bo'yicha qidiradi; topilmasa yangi yetkazib beruvchi yaratadi."""
    dokondagilar = Supplier.objects.filter(store_id=store_id)
    nom = " ".join(matn.split())[:255]
    if not inn and nom.isdigit():
        inn, nom = services.inn(nom), ""
        if not inn:
            raise QiymatXatosi("INN 9 yoki 14 ta raqamdan iborat bo'ladi.")
    if inn and (topildi := dokondagilar.filter(inn=inn).first()):
        return topildi
    if not nom:
        raise QiymatXatosi("Bu INN bilan yetkazib beruvchi bazada yo'q: nomini yozing.")
    if topildi := dokondagilar.filter(name__iexact=nom).first():
        return topildi
    return Supplier.objects.create(store_id=store_id, name=nom, inn=inn, phone=telefon[:64])


# --- Tahrirlash ---


@transaction.atomic
def bosh_qismni_ozgartir(invoice_id: int, user: User, maydon: str, matn: str) -> Invoice:
    invoice = tahrirga_ol(invoice_id, user, qulflash=True)
    matn = matn.strip()
    bosh = matn == BOSHATISH
    if maydon == "yetkazuvchi":
        invoice.supplier = None if bosh else _yetkazuvchi(invoice.store_id, matn)
    elif maydon == "raqam":
        invoice.invoice_number = "" if bosh else matn[:64]
    elif maydon == "sana":
        invoice.invoice_date = None if bosh else _sana(matn)
    elif maydon == "jami":
        invoice.total_amount = None if bosh else _pul(matn)
    elif maydon == "tolov":
        invoice.payable_amount = None if bosh else _pul(matn)
    else:
        raise TahrirXatosi("Noma'lum maydon.")
    invoice.save()
    return invoice


@transaction.atomic
def qatorni_ozgartir(item_id: int, user: User, maydon: str, matn: str) -> Invoice:
    item = qatorni_ol(item_id, user, qulflash=True)
    matn = matn.strip()
    bosh = matn == BOSHATISH
    if maydon == "nom":
        nom = " ".join(matn.split())[:500]
        if bosh or not nom:
            raise QiymatXatosi("Tovar nomi bo'sh bo'lmaydi.")
        item.raw_name = nom
        item.product = None  # nom o'zgardi: tasdiqlashda qaytadan bog'lanadi
    elif maydon == "miqdor":
        item.quantity = None if bosh else _son(matn, "0.001", Decimal("1e11"))
    elif maydon == "narx":
        item.unit_price = None if bosh else _pul(matn)
    elif maydon == "summa":
        item.total_price = None if bosh else _pul(matn)
    else:
        raise TahrirXatosi("Noma'lum maydon.")
    item.save()
    return item.invoice


@transaction.atomic
def qatorni_ochir(item_id: int, user: User) -> Invoice:
    item = qatorni_ol(item_id, user, qulflash=True)
    if not item.invoice.items.exclude(pk=item.pk).exists():
        raise TahrirXatosi("Oxirgi qatorni o'chirib bo'lmaydi.")
    item.delete()
    return item.invoice


# --- Tasdiqlash ---


@transaction.atomic
def tasdiqla(invoice_id: int, user: User) -> Tasdiq:
    invoice = tahrirga_ol(invoice_id, user, qulflash=True)
    if invoice.supplier is None:
        natija = ai_natija(invoice)
        if natija and (natija.supplier_name or "").strip():
            invoice.supplier = _yetkazuvchi(
                invoice.store_id, natija.supplier_name, services.inn(natija.supplier_inn), natija.supplier_phone or ""
            )

    tovarlar = yangi_tovarlar = 0
    kategoriyalar_oldin = Category.objects.filter(store_id=invoice.store_id).count()
    for item in invoice.items.select_related("product"):
        if item.product is None:
            item.product, yangi = _tovar(invoice.store_id, item)
            item.save(update_fields=["product"])
            yangi_tovarlar += yangi
        tovarlar += 1

    invoice.status = Holat.CONFIRMED
    invoice.confirmed_by = user
    invoice.confirmed_at = timezone.now()
    invoice.save()
    yangi_kategoriyalar = Category.objects.filter(store_id=invoice.store_id).count() - kategoriyalar_oldin
    return Tasdiq(invoice, tovarlar, yangi_tovarlar, yangi_kategoriyalar)


def _tovar(store_id: int, item: InvoiceItem) -> tuple[Product, bool]:
    """Qatordagi nom bo'yicha tovar. Yangi bo'lsa, AI taklif qilgan kategoriya va tavsif bilan yaratiladi."""
    nom = " ".join(item.raw_name.split())[:500]
    tovar = Product.objects.filter(store_id=store_id, normalized_name=normalize_name(nom)).first()
    if tovar:
        if not tovar.description and item.description:
            tovar.description = item.description
            tovar.save(update_fields=["description", "updated_at"])
        return tovar, False
    tovar = Product.objects.create(
        store_id=store_id,
        name=nom,
        unit=item.unit,
        description=item.description,
        category=_kategoriya(store_id, item.category_suggestion),
    )
    return tovar, True


def _kategoriya(store_id: int, nom: str) -> Category | None:
    nom = " ".join(nom.split())[:150]
    if not nom:
        return None
    mavjud = Category.objects.filter(store_id=store_id, name__iexact=nom).first()
    return mavjud or Category.objects.create(store_id=store_id, name=nom)
