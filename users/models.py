from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


class User(AbstractUser):
    """Loyihaning yagona foydalanuvchi modeli: bot xodimlari ham, admin panel foydalanuvchilari ham.

    Bot xodimiga telegram_id kifoya, unda username avtomatik "tg_<telegram_id>" bo'ladi.
    """

    first_name = None
    last_name = None
    username = models.CharField(
        "login",
        max_length=150,
        unique=True,
        blank=True,
        validators=[AbstractUser.username_validator],
        help_text="Bo'sh qoldirilsa, Telegram ID asosida yaratiladi.",
    )
    full_name = models.CharField("to'liq ismi", max_length=200, blank=True)
    telegram_id = models.BigIntegerField("Telegram ID", unique=True, null=True, blank=True)
    is_superadmin = models.BooleanField(
        "bot super admini",
        default=False,
        help_text="Rasmni qayta ishlash so'rovlariga botda javob beradi.",
    )
    store = models.ForeignKey(
        "stores.Store",
        verbose_name="do'kon",
        on_delete=models.PROTECT,
        related_name="users",
        null=True,
        blank=True,
        help_text="Super admin uchun bo'sh qoldiriladi.",
    )

    class Meta:
        db_table = "users"
        verbose_name = "foydalanuvchi"
        verbose_name_plural = "foydalanuvchilar"

    def __str__(self) -> str:
        return self.full_name or self.username

    def clean(self) -> None:
        super().clean()
        if not self.username and self.telegram_id is None:
            raise ValidationError("Telegram ID yoki login kiritilishi shart.")
        if self.is_superadmin and self.telegram_id is None:
            raise ValidationError({"telegram_id": "Bot super admini uchun Telegram ID shart."})

    def save(self, *args, **kwargs) -> None:
        if not self.username and self.telegram_id is not None:
            self.username = f"tg_{self.telegram_id}"
        super().save(*args, **kwargs)

    def get_full_name(self) -> str:
        return self.full_name

    def get_short_name(self) -> str:
        return self.full_name
