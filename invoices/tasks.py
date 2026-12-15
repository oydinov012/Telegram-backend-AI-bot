"""Celery vazifalari: nakladnoyni navbatda o'qish."""

import logging

import anthropic
from celery import shared_task
from django.conf import settings
from PIL import UnidentifiedImageError

from bot.natija import natija_matni, xato_matni
from bot.xabarnoma import xabar_yubor
from catalog.models import Category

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

    Vaqtinchalik API xatosida 1, 2, 4 daqiqadan keyin qayta uriniladi. Baribir bo'lmasa
    nakladnoy "o'qib bo'lmadi" holatiga o'tadi va yuboruvchiga aytiladi.
    """
    kutilayotgan = Invoice.objects.select_related("created_by").filter(status=Invoice.Status.PROCESSING)
    invoice = kutilayotgan.filter(pk=invoice_id).first()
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
    if invoice.status == Invoice.Status.FAILED:
        _xabar(invoice, xato_matni(invoice))
        return
    _xabar(invoice, natija_matni(invoice, services.tanlangan_urinish(urinishlar).xatolar, ogohlantirishlar))


def _oqi_fayl(fayl) -> bytes:
    with fayl.open("rb") as f:
        return f.read()


def _muvaffaqiyatsiz(invoice: Invoice, sabab: str) -> None:
    if services.muvaffaqiyatsiz(invoice.pk, sabab):
        _xabar(invoice, xato_matni(invoice))


def _xabar(invoice: Invoice, matn: str) -> None:
    if invoice.created_by.telegram_id:
        xabar_yubor(invoice.created_by.telegram_id, matn)
