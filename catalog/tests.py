from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from import_export.formats.base_formats import CSV
from tablib import Dataset

from stores.models import Store
from users.models import User

from .admin import ProductResource
from .models import Category, Product, normalize_name


class ProductTest(TestCase):
    def test_nom_normallashadi(self):
        self.assertEqual(normalize_name("  Oʻrik   SHARBATI "), "o'rik sharbati")
        self.assertEqual(normalize_name("МУКА  Высший"), "мука высший")

    def test_takroriy_nom_adminda_tushunarli_xato_beradi(self):
        Product.objects.create(name="Un Makiz")
        self.client.force_login(User.objects.create_superuser("admin", password="x"))
        javob = self.client.post(
            reverse("admin:catalog_product_add"),
            {
                "store": Store.objects.get().pk,
                "name": "UN  makiz",
                "images-TOTAL_FORMS": 0,
                "images-INITIAL_FORMS": 0,
            },
        )
        self.assertContains(javob, "Bu nomdagi tovar allaqachon bor.")

    def test_boshqa_dokonda_shu_nom_mumkin(self):
        Product.objects.create(name="Un")
        Product(name="Un", store=Store.objects.create(name="Ikkinchi")).full_clean()

    def test_boshqa_dokon_kategoriyasi_rad_etiladi(self):
        begona = Category.objects.create(name="Un", store=Store.objects.create(name="Ikkinchi"))
        with self.assertRaises(ValidationError) as xato:
            Product(name="Un", category=begona).full_clean()
        self.assertIn("category", xato.exception.message_dict)

    def test_import_va_eksport(self):
        natija = ProductResource().import_data(Dataset(["", "Guruch", "kg"], headers=["id", "name", "unit"]))
        self.assertFalse(natija.has_errors() or natija.has_validation_errors())
        self.assertIn("Guruch", CSV().export_data(ProductResource().export()))
