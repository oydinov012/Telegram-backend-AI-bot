import uuid
from pathlib import Path

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models

from catalog.models import Product
from catalog.translit import skelet_maydonlari
from chats.models import PhotoRequest
from stores.models import StoreOwnedModel


def nakladnoy_rasmi_yoli(instance: "InvoiceFile", filename: str) -> str:
    """Tasodifiy nom: asl fayl nomi oshkor bo'lmaydi va fayllar bir-birini bosib ketmaydi."""
    return f"nakladnoylar/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


def summa(nomi: str) -> models.DecimalField:
    """Pul maydoni. Rasmda topilmagan summa 0 emas, bo'sh (NULL) saqlanadi."""
    return models.DecimalField(nomi, max_digits=18, decimal_places=2, null=True, blank=True)


class Supplier(StoreOwnedModel):
    class Type(models.TextChoices):
        FIRM = "firm", "firma"
        BASE = "base", "baza"
        WHOLESALE = "wholesale", "ulgurji savdo"

    name = models.CharField("nomi", max_length=255)
    type = models.CharField("turi", max_length=16, choices=Type, blank=True)
    phone = models.CharField("telefon", max_length=64, blank=True)
    inn = models.CharField("INN", max_length=14, blank=True)
    search_name = models.TextField("qidiruv uchun nomi", blank=True, editable=False)
    created_at = models.DateTimeField("qo'shilgan", auto_now_add=True)

    class Meta:
        db_table = "suppliers"
        verbose_name = "yetkazib beruvchi"
        verbose_name_plural = "yetkazib beruvchilar"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["store", "inn"], condition=~models.Q(inn=""), name="supplier_inn_yagona"),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, update_fields=None, **kwargs) -> None:
        update_fields = skelet_maydonlari(self, update_fields, {"name": "search_name"})
        super().save(*args, update_fields=update_fields, **kwargs)


class Invoice(StoreOwnedModel):
    """Nakladnoy. Rasmda bo'lmagan maydonlar bo'sh qoladi, qarz ma'lumoti saqlanmaydi."""

    class Status(models.TextChoices):
        PROCESSING = "processing", "o'qilmoqda"
        PENDING = "pending", "tasdiq kutilmoqda"
        REVIEW = "review", "super admin ko'rib chiqmoqda"
        CONFIRMED = "confirmed", "tasdiqlangan"
        FAILED = "failed", "o'qib bo'lmadi"

    supplier = models.ForeignKey(
        Supplier,
        verbose_name="yetkazib beruvchi",
        on_delete=models.PROTECT,
        related_name="invoices",
        null=True,
        blank=True,
        help_text="Rasmda topilmasa, super admin aniqlaguncha bo'sh turadi.",
    )
    invoice_number = models.CharField("raqami", max_length=64, blank=True)
    search_number = models.TextField("qidiruv uchun raqami", blank=True, editable=False)
    invoice_date = models.DateField("sanasi", null=True, blank=True)
    total_amount = summa("jami")
    discount_amount = summa("chegirma")
    vat_amount = summa("QQS")
    payable_amount = summa("to'lanadigan")
    buyer_name = models.CharField("oluvchi", max_length=255, blank=True)
    buyer_inn = models.CharField("oluvchi INN", max_length=14, blank=True)
    status = models.CharField("holati", max_length=16, choices=Status, default=Status.PROCESSING)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="yuklagan", on_delete=models.PROTECT, related_name="invoices"
    )
    photo_request = models.ForeignKey(
        PhotoRequest,
        verbose_name="rasm so'rovi",
        on_delete=models.PROTECT,
        related_name="invoices",
        null=True,
        blank=True,
        help_text="Qaysi guruh va xabardan kelgani. Admindan yuklanganda bo'sh.",
    )
    group_message_id = models.BigIntegerField(
        "guruhdagi xabar ID si",
        null=True,
        blank=True,
        help_text='Qo\'lda yozilgan nakladnoy uchun guruhga yozilgan "qayta ishlanmoqda" xabari.',
    )
    admin_note = models.TextField(
        "super admin tavsifi",
        blank=True,
        help_text="Haiku to'g'ri o'qiy olmagan nakladnoy haqida super admin botda yozgan izoh.",
    )
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="tasdiqlagan",
        on_delete=models.PROTECT,
        related_name="confirmed_invoices",
        null=True,
        blank=True,
    )
    confirmed_at = models.DateTimeField("tasdiqlangan vaqti", null=True, blank=True)
    created_at = models.DateTimeField("yuklangan", auto_now_add=True)

    class Meta:
        db_table = "invoices"
        verbose_name = "nakladnoy"
        verbose_name_plural = "nakladnoylar"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["store", "invoice_date"], name="invoice_sana_idx"),
        ]

    def __str__(self) -> str:
        return f"Nakladnoy №{self.invoice_number or self.pk}"

    def save(self, *args, update_fields=None, **kwargs) -> None:
        # Kirill "СО54070" va lotin "SO54070" bir xil topiladi.
        update_fields = skelet_maydonlari(self, update_fields, {"invoice_number": "search_number"})
        super().save(*args, update_fields=update_fields, **kwargs)


class InvoiceFile(models.Model):
    invoice = models.ForeignKey(Invoice, verbose_name="nakladnoy", on_delete=models.CASCADE, related_name="files")
    file = models.ImageField("rasm", upload_to=nakladnoy_rasmi_yoli)
    telegram_file_id = models.CharField("Telegram file_id", max_length=255, blank=True)

    class Meta:
        db_table = "invoice_files"
        verbose_name = "nakladnoy rasmi"
        verbose_name_plural = "nakladnoy rasmlari"
        ordering = ["pk"]

    def __str__(self) -> str:
        return f"{self.invoice} rasmi"


class InvoiceItem(models.Model):
    """Nakladnoy qatori. raw_name rasmdagi yozuvni aynan saqlaydi, product esa topilgan tovar."""

    invoice = models.ForeignKey(Invoice, verbose_name="nakladnoy", on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        Product, verbose_name="tovar", on_delete=models.PROTECT, related_name="invoice_items", null=True, blank=True
    )
    item_code = models.CharField("kodi", max_length=64, blank=True)
    raw_name = models.CharField("rasmdagi nomi", max_length=500)
    quantity = models.DecimalField("miqdori", max_digits=14, decimal_places=3, null=True, blank=True)
    unit = models.CharField("birligi", max_length=32, blank=True)
    unit_price = summa("narxi")
    discount = summa("chegirma")
    total_price = summa("summasi")
    is_bonus = models.BooleanField(
        "bonus", default=False, help_text="Aksiya sifatida tekin berilgan: jamiga va narx qidiruviga kirmaydi."
    )
    # AI takliflari: tasdiqlanganda yangi tovarning kategoriyasi va tavsifi shulardan olinadi.
    category_suggestion = models.CharField("kategoriya taklifi", max_length=150, blank=True)
    description = models.TextField("AI tavsifi", blank=True)
    # Kirill va lotinda bir xil qidirish uchun (catalog.translit).
    search_name = models.TextField("qidiruv uchun nomi", blank=True, editable=False)
    search_category = models.TextField("qidiruv uchun kategoriyasi", blank=True, editable=False)

    class Meta:
        db_table = "invoice_items"
        verbose_name = "nakladnoy qatori"
        verbose_name_plural = "nakladnoy qatorlari"
        ordering = ["pk"]
        indexes = [
            models.Index(fields=["unit_price"], name="invoice_item_narx_idx"),
            GinIndex(fields=["search_name"], opclasses=["gin_trgm_ops"], name="invoice_item_qidiruv_idx"),
        ]

    def __str__(self) -> str:
        return self.raw_name

    def skeletlar(self, update_fields=None):
        """bulk_create save() ni chaqirmaydi: u yerda skeletlar shu bilan to'ldiriladi."""
        return skelet_maydonlari(
            self, update_fields, {"raw_name": "search_name", "category_suggestion": "search_category"}
        )

    def save(self, *args, update_fields=None, **kwargs) -> None:
        update_fields = self.skeletlar(update_fields)
        super().save(*args, update_fields=update_fields, **kwargs)

    def clean(self) -> None:
        super().clean()
        if self.product and self.product.store_id != self.invoice.store_id:
            raise ValidationError({"product": "Bu tovar boshqa do'konga tegishli."})


class ExtractionJob(models.Model):
    """Nakladnoyni AI bilan o'qishning bitta urinishi. Aniqlik va xarajatni kuzatish uchun saqlanadi."""

    class Status(models.TextChoices):
        RUNNING = "running", "bajarilmoqda"
        SUCCEEDED = "succeeded", "to'g'ri o'qildi"
        MISMATCH = "mismatch", "arifmetika mos kelmadi"
        FAILED = "failed", "xato"

    invoice = models.ForeignKey(
        Invoice, verbose_name="nakladnoy", on_delete=models.CASCADE, related_name="extraction_jobs"
    )
    model = models.CharField("AI modeli", max_length=64)
    status = models.CharField("holati", max_length=16, choices=Status, default=Status.RUNNING)
    result = models.JSONField("natija", null=True, blank=True)
    errors = models.JSONField("xatolar", default=list, blank=True)
    input_tokens = models.PositiveIntegerField("kirish tokenlari", default=0)
    output_tokens = models.PositiveIntegerField("chiqish tokenlari", default=0)
    cost_usd = models.DecimalField("narxi, $", max_digits=10, decimal_places=6, default=0)
    created_at = models.DateTimeField("boshlangan", auto_now_add=True)
    finished_at = models.DateTimeField("tugagan", null=True, blank=True)

    class Meta:
        db_table = "extraction_jobs"
        verbose_name = "o'qish urinishi"
        verbose_name_plural = "o'qish urinishlari"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.invoice}: {self.model}"
