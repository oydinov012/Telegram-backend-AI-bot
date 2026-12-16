"""Celery vazifalari: nakladnoyni navbatda o'qish."""

import logging

import anthropic
from aiogram.types import InlineKeyboardMarkup
from celery import shared_task
from django.conf import settings
from PIL import UnidentifiedImageError

from bot.matn import escape
from bot.natija import (
    GURUH_QAYTA_ISHLANMOQDA,
    boshqaruv_tugmalari,
    natija_matni,
    qolyozma_matni,
    super_admin_matni,
    tavsif_tugmasi,
    xato_matni,
)
from bot.xabarnoma import guruhga_yoz, xabar_yubor
from catalog.models import Category
from users.models import User

from . import services
from .models import Invoice
from .oqish.claude import oqi
from .oqish.rasm import tayyorla

logger = logging.getLogger(__name__)
MAX_KATEGORIYA = 300  # promptga qo'shiladigan kategoriyalar soni


def qayta_urinsa_boladi(xato: anthropic.APIError) -> bool:
    """Tarmoq uzilishi, limit (429) va Claude tomonidagi xatolar (5xx, 529) vaqtinchalik."""
    if isinstance(xato, anthropic.APIConnectionError):
        return True
    return isinstance(xato, anthropic.APIStatusError) and (xato.status_code == 429 or xato.status_code >= 500)


@shared_task(bind=True, max_retries=3)
def nakladnoyni_oqi(self, invoice_id: int) -> None:
    """Nakladnoy rasmlarini Claude bilan o'qiydi, natijani yozadi va yuboruvchiga xabar beradi.

    Natija "Tasdiqlash" va "Tahrirlash" tugmalari bilan yuboriladi (bot.tasdiq).
    Arifmetika mos kelmasa yoki o'qib bo'lmasa, nakladnoy rasm bilan super adminga ham boradi:
    u tavsif yozadi, o'qilgan bo'lsa tahrirlab tasdiqlay oladi. Qo'lda yozilgan nakladnoyning
    natijasi yuboruvchiga ko'rsatilmaydi: u faqat super adminga boradi, guruhda esa rasm tagida
    "qayta ishlanmoqda" xabari chiqadi.
    Vaqtinchalik API xatosida 1, 2, 4 daqiqadan keyin qayta uriniladi. Baribir bo'lmasa
    nakladnoy "o'qib bo'lmadi" holatiga o'tadi va yuboruvchiga aytiladi.
    """
    kutilayotgan = Invoice.objects.select_related("created_by", "photo_request__chat")
    invoice = kutilayotgan.filter(pk=invoice_id, status=Invoice.Status.PROCESSING).first()
    if invoice is None:
        return  # allaqachon o'qilgan yoki o'chirilgan

    try:
        tayyor = [tayyorla(_oqi_fayl(f.file)) for f in invoice.files.all()]
    except (OSError, UnidentifiedImageError):
        logger.exception("Nakladnoy #%s rasmini ochib bo'lmadi", invoice_id)
        _muvaffaqiyatsiz(invoice, "rasmni ochib bo'lmadi")
        return
    rasmlar = [jpeg for jpeg, _ in tayyor]
    ogohlantirishlar = sorted({o for _, rasm_ogohlantirishlari in tayyor for o in rasm_ogohlantirishlari})
    kategoriyalar = list(
        Category.objects.filter(store_id=invoice.store_id).values_list("name", flat=True)[:MAX_KATEGORIYA]
    )

    if not settings.ANTHROPIC_API_KEY:
        _muvaffaqiyatsiz(invoice, ".env da ANTHROPIC_API_KEY yo'q")
        return
    try:
        urinishlar = oqi(anthropic.Anthropic(), rasmlar, kategoriyalar)
    except anthropic.APIError as xato:
        if qayta_urinsa_boladi(xato) and self.request.retries < self.max_retries:
            raise self.retry(exc=xato, countdown=60 * 2**self.request.retries) from xato
        logger.exception("Nakladnoy #%s: Claude API xatosi", invoice_id)
        _muvaffaqiyatsiz(invoice, f"Claude API xatosi: {xato}")
        return

    invoice = services.natijani_yoz(invoice_id, urinishlar)
    if invoice is None:
        return
    urinish = services.tanlangan_urinish(urinishlar)
    if invoice.status == Invoice.Status.FAILED:
        _xabar(invoice, xato_matni(invoice))
        _super_adminlarga(invoice, "Sabab: " + escape("; ".join(urinishlar[-1].xatolar)))
        return
    natija = natija_matni(invoice, urinish.xatolar, ogohlantirishlar, urinish.malumot.supplier_name or "")
    tugmalar = boshqaruv_tugmalari(invoice.pk, tavsif=True)
    if invoice.status == Invoice.Status.REVIEW:
        _xabar(invoice, qolyozma_matni(invoice))
        _guruhga_xabar(invoice)
        _super_adminlarga(invoice, natija, "qo'lda yozilgan, tavsif kerak", tugmalar)
        return
    if not urinish.xatolar:
        _xabar(invoice, natija, boshqaruv_tugmalari(invoice.pk))
        return
    _xabar(
        invoice, natija + "\n\nNakladnoy super adminga ham tekshirish uchun yuborildi.", boshqaruv_tugmalari(invoice.pk)
    )
    _super_adminlarga(invoice, natija, markup=tugmalar)


def _oqi_fayl(fayl) -> bytes:
    with fayl.open("rb") as f:
        return f.read()


def _muvaffaqiyatsiz(invoice: Invoice, sabab: str) -> None:
    if services.muvaffaqiyatsiz(invoice.pk, sabab):
        _xabar(invoice, xato_matni(invoice))
        _super_adminlarga(invoice, "Sabab: " + escape(sabab))


def _xabar(invoice: Invoice, matn: str, markup: InlineKeyboardMarkup | None = None) -> None:
    if invoice.created_by.telegram_id:
        xabar_yubor(invoice.created_by.telegram_id, matn, markup=markup)


def _guruhga_xabar(invoice: Invoice) -> None:
    """Guruhdagi rasm tagiga "qayta ishlanmoqda" deb yozadi; tavsif yozilganda bot uni tahrirlaydi."""
    sorov = invoice.photo_request
    if sorov is None:
        return  # admin paneldan yuklangan
    xabar_id = guruhga_yoz(sorov.chat.telegram_id, GURUH_QAYTA_ISHLANMOQDA, sorov.message_id)
    if xabar_id:
        Invoice.objects.filter(pk=invoice.pk).update(group_message_id=xabar_id)


def _super_adminlarga(
    invoice: Invoice,
    tafsilot: str,
    sarlavha: str = "Haiku to'g'ri o'qiy olmadi",
    markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Nakladnoy rasmi va natijasini barcha super adminlarga yuboradi.

    markup berilmasa (o'qib bo'lmagan nakladnoy), faqat "Tavsif yozish" tugmasi bo'ladi.
    """
    rasmlar = list(invoice.files.exclude(telegram_file_id="").values_list("telegram_file_id", flat=True))
    matn = super_admin_matni(invoice, tafsilot, sarlavha)
    adminlar = User.objects.filter(is_superadmin=True, is_active=True, telegram_id__isnull=False)
    for telegram_id in adminlar.values_list("telegram_id", flat=True):
        xabar_yubor(telegram_id, matn, rasmlar, markup or tavsif_tugmasi(invoice.pk))
