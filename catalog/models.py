import re
import uuid
from pathlib import Path

from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from pgvector.django import VectorField

from stores.models import StoreOwnedModel

from .translit import skelet_maydonlari

# Vaqtinchalik o'lcham: 7-bosqichda tanlanadigan embedding modeliga moslanadi.
EMBEDDING_OLCHAMI = 1024


def normalize_name(name: str) -> str:
    """Nomni solishtirish uchun bir xil ko'rinishga keltiradi: registr, bo'sh joy va apostroflar."""
    name = re.sub(r"[ʻʼ‘’`´]", "'", name)
    return " ".join(name.casefold().split())


def mahsulot_rasmi_yoli(instance: "ProductImage", filename: str) -> str:
    return f"tovarlar/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Category(StoreOwnedModel):
    name = models.CharField("nomi", max_length=150)
    search_name = models.TextField("qidiruv uchun nomi", blank=True, editable=False)

    class Meta:
        db_table = "categories"
        verbose_name = "kategoriya"
        verbose_name_plural = "kategoriyalar"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint("store", Lower("name"), name="category_nomi_yagona"),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, update_fields=None, **kwargs) -> None:
        update_fields = skelet_maydonlari(self, update_fields, {"name": "search_name"})
        super().save(*args, update_fields=update_fields, **kwargs)


class Product(StoreOwnedModel):
    """Do'kon tovari. Turli nakladnoylardagi bir xil tovar shu yozuvga bog'lanadi."""

    name = models.CharField("nomi", max_length=500)
    normalized_name = models.CharField("normallashgan nomi", max_length=500, editable=False)
    barcode = models.CharField("shtrix-kod", max_length=64, blank=True)
    unit = models.CharField("birligi", max_length=32, blank=True, help_text="Masalan: dona, kg, qop.")
    category = models.ForeignKey(
        Category,
        verbose_name="kategoriya",
        on_delete=models.PROTECT,
        related_name="products",
        null=True,
        blank=True,
    )
    description = models.TextField("tavsif", blank=True, help_text="AI yozadi, rasm bo'yicha qidiruvda ishlatiladi.")
    description_embedding = VectorField(
        "tavsif vektori", dimensions=EMBEDDING_OLCHAMI, null=True, blank=True, editable=False
    )
    created_at = models.DateTimeField("yaratilgan", auto_now_add=True)
    updated_at = models.DateTimeField("yangilangan", auto_now=True)

    class Meta:
        db_table = "products"
        verbose_name = "tovar"
        verbose_name_plural = "tovarlar"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["store", "normalized_name"], name="product_nomi_yagona"),
        ]
        indexes = [
            # Xato yozilgan nom bo'yicha ham topish uchun (pg_trgm).
            GinIndex(fields=["normalized_name"], opclasses=["gin_trgm_ops"], name="product_nomi_trgm_idx"),
        ]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        super().clean()
        # normalized_name formada ko'rinmaydi, shuning uchun Django uning takrorlanishini
        # o'zi tekshirmaydi. Bu yerda tekshirilmasa, saqlashda baza xatosi chiqadi.
        takror = Product.objects.filter(store_id=self.store_id, normalized_name=normalize_name(self.name))
        if takror.exclude(pk=self.pk).exists():
            raise ValidationError({"name": "Bu nomdagi tovar allaqachon bor."})

    def save(self, *args, **kwargs) -> None:
        self.normalized_name = normalize_name(self.name)
        super().save(*args, **kwargs)


class ProductImage(models.Model):
    """Admin qo'lda qo'shadigan tovar rasmi. Qidiruv rasmga emas, tavsifga tayanadi."""

    product = models.ForeignKey(Product, verbose_name="tovar", on_delete=models.CASCADE, related_name="images")
    image = models.ImageField("rasm", upload_to=mahsulot_rasmi_yoli)
    created_at = models.DateTimeField("qo'shilgan", auto_now_add=True)

    class Meta:
        db_table = "product_images"
        verbose_name = "tovar rasmi"
        verbose_name_plural = "tovar rasmlari"
        ordering = ["pk"]

    def __str__(self) -> str:
        return f"{self.product} rasmi"
