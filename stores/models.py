from django.core.exceptions import ValidationError
from django.db import models


class Store(models.Model):
    """Do'kon. 2-versiyada barcha ma'lumotlar shu jadval orqali ajratiladi."""

    name = models.CharField("nomi", max_length=200, unique=True)
    is_active = models.BooleanField("faol", default=True)
    created_at = models.DateTimeField("yaratilgan", auto_now_add=True)

    class Meta:
        db_table = "stores"
        verbose_name = "do'kon"
        verbose_name_plural = "do'konlar"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


def default_store_id() -> int | None:
    """Birinchi do'konning id si.

    1-versiyada do'kon bitta, shuning uchun u avtomatik tanlanadi. 2-versiyada bu
    standart qiymat olib tashlanadi: do'kon doim foydalanuvchi yoki guruhdan olinadi.
    """
    return Store.objects.order_by("pk").values_list("pk", flat=True).first()


class StoreOwnedModel(models.Model):
    """Bitta do'konga tegishli barcha modellarning asosi."""

    store = models.ForeignKey(
        Store,
        verbose_name="do'kon",
        on_delete=models.PROTECT,
        default=default_store_id,
    )

    class Meta:
        abstract = True

    def clean(self) -> None:
        """Boshqa do'konning yozuviga bog'lanishga yo'l qo'ymaydi."""
        super().clean()
        xatolar = {}
        for field in self._meta.fields:
            if not field.is_relation or getattr(self, field.attname) is None:
                continue
            boglangan_dokon = getattr(getattr(self, field.name), "store_id", None)
            if boglangan_dokon is not None and boglangan_dokon != self.store_id:
                xatolar[field.name] = "Bu yozuv boshqa do'konga tegishli."
        if xatolar:
            raise ValidationError(xatolar)
