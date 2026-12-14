from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from stores.models import Store

from .models import User


class UserModelTest(TestCase):
    def test_login_telegram_id_dan_yaratiladi(self):
        user = User.objects.create(telegram_id=12345, full_name="Ali")
        self.assertEqual(user.username, "tg_12345")
        self.assertEqual(str(user), "Ali")

    def test_telegram_id_yoki_login_shart(self):
        with self.assertRaises(ValidationError):
            User(full_name="Ali").clean()

    def test_super_adminga_telegram_id_shart(self):
        with self.assertRaises(ValidationError):
            User(username="ali", is_superadmin=True).clean()

    def test_telegram_id_takrorlanmaydi(self):
        User.objects.create(telegram_id=1)
        with self.assertRaises(ValidationError):
            User(username="boshqa", telegram_id=1).validate_unique()


class UserAdminTest(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("admin", password="x"))
        self.store = Store.objects.create(name="Markaziy")

    def test_xodim_faqat_telegram_id_bilan_qoshiladi(self):
        javob = self.client.post(
            reverse("admin:users_user_add"),
            {"full_name": "Vali", "telegram_id": "777", "store": self.store.pk, "username": "", "usable_password": "false"},
        )
        self.assertEqual(javob.status_code, 302, getattr(javob, "context", None) and javob.context["errors"])
        user = User.objects.get(telegram_id=777)
        self.assertEqual((user.username, user.store), ("tg_777", self.store))
        self.assertFalse(user.has_usable_password())

    def test_sahifalar_ochiladi(self):
        for url in [
            reverse("admin:users_user_changelist") + "?q=ali",
            reverse("admin:users_user_add"),
            reverse("admin:users_user_change", args=[User.objects.get().pk]),
            reverse("admin:stores_store_changelist"),
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
