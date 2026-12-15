from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from users.models import User

from .models import Chat, PhotoRequest


class PhotoRequestTest(TestCase):
    def setUp(self):
        self.user = User.objects.create(telegram_id=1)
        self.chat = Chat.objects.create(telegram_id=-100, title="Nakladnoylar")

    def sorov(self, message_id, **q):
        return PhotoRequest.objects.create(
            chat=self.chat, message_id=message_id, sender=self.user, telegram_file_ids=["f"], **q
        )

    def test_standart_qiymatlar(self):
        sorov = self.sorov(1)
        self.assertEqual(sorov.status, PhotoRequest.Status.WAITING_SENDER)
        self.assertEqual(sorov.store.name, "Asosiy do'kon")
        self.assertAlmostEqual(sorov.expires_at, timezone.now() + timedelta(hours=4), delta=timedelta(seconds=10))

    def test_albomga_bitta_sorov(self):
        self.sorov(1, media_group_id="a")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.sorov(2, media_group_id="a")

    def test_albomsiz_rasmlar_cheklanmaydi(self):
        self.sorov(1)
        self.sorov(2)
        self.assertEqual(PhotoRequest.objects.count(), 2)

    def test_adminda_faqat_koriladi(self):
        self.client.force_login(User.objects.create_superuser("admin", password="x"))
        sorov = self.sorov(1)
        self.assertEqual(self.client.get(reverse("admin:chats_photorequest_changelist")).status_code, 200)
        url = reverse("admin:chats_photorequest_change", args=[sorov.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {"status": "approved"}).status_code, 403)


class ChatTest(TestCase):
    def test_musbat_id_rad_etiladi(self):
        # Guruh o'rniga odamning ID sini yozib qo'yish oson: forma buni saqlamasligi kerak.
        with self.assertRaisesMessage(ValidationError, "foydalanuvchi ID siga o'xshaydi"):
            Chat(telegram_id=1776074115, title="Lulu").full_clean()

    def test_manfiy_id_qabul_qilinadi(self):
        Chat(telegram_id=-1005828100939, title="Lulu").full_clean()

    def test_adminda_xato_korsatiladi(self):
        self.client.force_login(User.objects.create_superuser("admin", password="x"))
        javob = self.client.post(
            reverse("admin:chats_chat_add"), {"telegram_id": 1776074115, "title": "Lulu", "is_active": "on"}
        )
        self.assertContains(javob, "foydalanuvchi ID siga o")
        self.assertFalse(Chat.objects.exists())
