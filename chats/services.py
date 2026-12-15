"""Rasm so'rovlari holatini o'zgartiradigan funksiyalar.

Bot bir vaqtda bir nechta xabarni qayta ishlaydi (albom rasmlari, ikki marta bosilgan tugma),
shuning uchun har bir holat o'zgarishi "eski holat shu bo'lsa" sharti bilan bitta UPDATE da qilinadi.
Shart bajarilmasa (so'rovni kimdir allaqachon hal qilgan) funksiya False qaytaradi.
"""

from django.db import IntegrityError, transaction
from django.utils import timezone

from users.models import User

from .models import Chat, PhotoRequest

Holat = PhotoRequest.Status
KUTILAYOTGAN = [Holat.WAITING_SENDER, Holat.WAITING_SUPERADMIN]


def sorov_yarat(
    chat: Chat, sender: User, message_id: int, file_id: str, media_group_id: str = ""
) -> tuple[PhotoRequest, bool]:
    """Rasm uchun so'rov yaratadi. Albomning keyingi rasmlari mavjud so'rovga qo'shiladi.

    Ikkinchi qiymat True bo'lsa, so'rov yangi: guruhga "Qayta ishlaymi?" xabarini shu chaqiruvchi yuboradi.
    """
    yangi = dict(
        store_id=chat.store_id,
        chat=chat,
        sender=sender,
        message_id=message_id,
        media_group_id=media_group_id,
        telegram_file_ids=[file_id],
    )
    if not media_group_id:
        return PhotoRequest.objects.create(**yangi), True
    try:
        with transaction.atomic():
            return PhotoRequest.objects.create(**yangi), True
    except IntegrityError:
        pass  # Albomning birinchi rasmi so'rovni allaqachon yaratgan.
    with transaction.atomic():
        sorov = PhotoRequest.objects.select_for_update().get(chat=chat, media_group_id=media_group_id)
        if file_id not in sorov.telegram_file_ids:
            sorov.telegram_file_ids.append(file_id)
            sorov.save(update_fields=["telegram_file_ids"])
    return sorov, False


def holatni_ozgartir(sorov_id: int, eski: list[str], yangi: str, kim: User | None = None) -> bool:
    """So'rov holati `eski` lardan biri bo'lsagina uni `yangi` ga o'tkazadi."""
    ozgarish = {"status": yangi, "decided_by": kim, "decided_at": timezone.now() if kim else None}
    return PhotoRequest.objects.filter(pk=sorov_id, status__in=eski).update(**ozgarish) == 1


def muddati_otganlarni_yop() -> list[PhotoRequest]:
    """Muddati o'tgan so'rovlarni "muddati o'tgan" qiladi va ularni (eski holati bilan) qaytaradi."""
    yopilganlar = []
    muddati_otgan = PhotoRequest.objects.filter(status__in=KUTILAYOTGAN, expires_at__lte=timezone.now())
    for sorov in muddati_otgan.select_related("chat"):
        if PhotoRequest.objects.filter(pk=sorov.pk, status=sorov.status).update(
            status=Holat.EXPIRED, decided_at=timezone.now()
        ):
            yopilganlar.append(sorov)
    return yopilganlar


def saqlanmaganlar(user: User, soni: int = 10) -> list[PhotoRequest]:
    """Rad etilgan va muddati o'tgan so'rovlar. Super admin hammanikini ko'radi."""
    qs = PhotoRequest.objects.filter(status__in=PhotoRequest.UNSAVED_STATUSES).select_related("chat", "sender")
    if not user.is_superadmin:
        qs = qs.filter(sender=user)
    return list(qs[:soni])


def super_adminlar() -> list[User]:
    return list(User.objects.filter(is_superadmin=True, is_active=True, telegram_id__isnull=False))
