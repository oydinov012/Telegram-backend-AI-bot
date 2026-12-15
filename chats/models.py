from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.validators import MaxValueValidator
from django.db import models
from django.utils import timezone

from stores.models import StoreOwnedModel

SOROV_MUDDATI = timedelta(hours=4)


def sorov_tugash_vaqti() -> datetime:
    return timezone.now() + SOROV_MUDDATI


class Chat(StoreOwnedModel):
    """Bot ishlashi mumkin bo'lgan Telegram guruhi. Ro'yxatda yo'q guruhda bot jim turadi."""

    telegram_id = models.BigIntegerField(
        "Telegram ID",
        unique=True,
        help_text="Guruh ID si manfiy son bo'ladi, masalan -1001234567890. Uni bot logidan oling.",
        # Musbat ID odamniki: guruh o'rniga foydalanuvchi ID sini yozib qo'yishdan saqlaydi.
        validators=[MaxValueValidator(-1, "Bu foydalanuvchi ID siga o'xshaydi. Guruh ID si minus bilan boshlanadi.")],
    )
    title = models.CharField("nomi", max_length=255)
    is_active = models.BooleanField("faol", default=True)
    created_at = models.DateTimeField("qo'shilgan", auto_now_add=True)

    class Meta:
        db_table = "chats"
        verbose_name = "guruh"
        verbose_name_plural = "guruhlar"
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title


class PhotoRequest(StoreOwnedModel):
    """Guruhga yuborilgan rasmni (yoki butun albomni) qayta ishlash so'rovi.

    Ruxsat berilmaguncha rasmning o'zi saqlanmaydi, faqat Telegram file_id lari eslab qolinadi.
    """

    class Status(models.TextChoices):
        WAITING_SENDER = "waiting_sender", "yuboruvchi javobi kutilmoqda"
        WAITING_SUPERADMIN = "waiting_superadmin", "super admin javobi kutilmoqda"
        APPROVED = "approved", "qabul qilingan"
        REJECTED = "rejected", "rad etilgan"
        EXPIRED = "expired", "muddati o'tgan"

    # "Saqlanmaganlar" ro'yxatida ko'rinadigan holatlar.
    UNSAVED_STATUSES = [Status.REJECTED, Status.EXPIRED]

    chat = models.ForeignKey(Chat, verbose_name="guruh", on_delete=models.PROTECT, related_name="photo_requests")
    message_id = models.BigIntegerField("rasm xabari ID si")
    prompt_message_id = models.BigIntegerField(
        "bot so'rovi ID si", null=True, blank=True, help_text="Qarordan keyin guruhdan o'chiriladigan xabar."
    )
    media_group_id = models.CharField("albom ID si", max_length=64, blank=True)
    telegram_file_ids = ArrayField(models.CharField(max_length=255), verbose_name="Telegram file_id lari")
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="yuboruvchi", on_delete=models.PROTECT, related_name="photo_requests"
    )
    status = models.CharField("holati", max_length=20, choices=Status, default=Status.WAITING_SENDER)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="qaror qilgan",
        on_delete=models.PROTECT,
        related_name="decided_photo_requests",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField("yaratilgan", auto_now_add=True)
    decided_at = models.DateTimeField("qaror vaqti", null=True, blank=True)
    expires_at = models.DateTimeField("muddati", default=sorov_tugash_vaqti)

    class Meta:
        db_table = "photo_requests"
        verbose_name = "rasm so'rovi"
        verbose_name_plural = "rasm so'rovlari"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["chat", "message_id"], name="photo_request_xabar_yagona"),
            # Albomdagi rasmlar alohida xabar bo'lib, deyarli bir vaqtda keladi.
            # Bitta albomga ikkita so'rov chiqib ketmasligini baza kafolatlaydi.
            models.UniqueConstraint(
                fields=["chat", "media_group_id"],
                condition=~models.Q(media_group_id=""),
                name="photo_request_albom_yagona",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "expires_at"], name="photo_request_muddat_idx"),
            models.Index(fields=["sender", "-created_at"], name="photo_request_tarix_idx"),
        ]

    def __str__(self) -> str:
        return f"#{self.pk} {self.chat}: {self.get_status_display()}"
