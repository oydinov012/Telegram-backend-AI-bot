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
