from datetime import date
from decimal import Decimal

from django.test import TestCase

from catalog.models import Category, Product
from stores.models import Store
from users.models import User

from . import tasdiq
from .models import ExtractionJob, Invoice, InvoiceItem, Supplier
from .tasdiq import QiymatXatosi, TahrirXatosi
from .test_oqish import nakladnoy, qator

Holat = Invoice.Status


class TasdiqTest(TestCase):
    def setUp(self):
        self.store = Store.objects.get()
        self.ali = User.objects.create(username="ali", telegram_id=1, store=self.store)
        self.vali = User.objects.create(username="vali", telegram_id=2, store=self.store)
        self.admin = User.objects.create(username="admin", telegram_id=3, is_superadmin=True)
        self.invoice = Invoice.objects.create(
            store=self.store, created_by=self.ali, status=Holat.PENDING, total_amount=Decimal(300)
        )
        self.choy = InvoiceItem.objects.create(
            invoice=self.invoice,
            raw_name="Choy  ko'k",
            quantity=2,
            unit="dona",
            unit_price=100,
            total_price=200,
            category_suggestion="Ichimliklar",
            description="ko'k choy, 100 g",
        )
        self.un = InvoiceItem.objects.create(
            invoice=self.invoice, raw_name="Un", quantity=1, unit_price=100, total_price=100, category_suggestion="Un"
        )
        ExtractionJob.objects.create(
            invoice=self.invoice,
            model="haiku",
            result=nakladnoy(
                qator(1, 1, 1), supplier_name="Do'stlik MChJ", supplier_inn="123 456 789", supplier_phone="+998901"
            ).model_dump(mode="json"),
        )

    # --- Ruxsat va holat ---

    def test_begona_tahrirlay_olmaydi(self):
        with self.assertRaisesMessage(TahrirXatosi, "faqat uni yuborgan odam yoki super admin"):
            tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.vali, "raqam", "12")

    def test_super_admin_tahrirlaydi(self):
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.admin, "raqam", " A-12 ")
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.invoice_number, "A-12")

    def test_tasdiqlangan_ozgarmaydi(self):
        tasdiq.tasdiqla(self.invoice.pk, self.ali)
        with self.assertRaisesMessage(TahrirXatosi, "allaqachon tasdiqlangan"):
            tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "raqam", "12")
        with self.assertRaisesMessage(TahrirXatosi, "allaqachon tasdiqlangan"):
            tasdiq.tasdiqla(self.invoice.pk, self.admin)

    def test_oqib_bolmagan_tasdiqlanmaydi(self):
        Invoice.objects.filter(pk=self.invoice.pk).update(status=Holat.FAILED)
        with self.assertRaisesMessage(TahrirXatosi, "o'zgartirib bo'lmaydi"):
            tasdiq.tasdiqla(self.invoice.pk, self.ali)

    def test_qolda_yozilganni_tasdiqlasa_boladi(self):
        Invoice.objects.filter(pk=self.invoice.pk).update(status=Holat.REVIEW)
        self.assertEqual(tasdiq.tasdiqla(self.invoice.pk, self.admin).invoice.status, Holat.CONFIRMED)

    # --- Bosh qism ---

    def test_sana_va_summalar(self):
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "sana", "14.12.2026")
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "jami", "1 250 000,50")
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "tolov", "1.125.000")
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.invoice_date, date(2026, 12, 14))
        self.assertEqual(self.invoice.total_amount, Decimal("1250000.50"))
        self.assertEqual(self.invoice.payable_amount, Decimal("1125000"))
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "tolov", "-")
        self.invoice.refresh_from_db()
        self.assertIsNone(self.invoice.payable_amount)

    def test_notogri_qiymatlar(self):
        for maydon, qiymat in [
            ("sana", "kecha"),
            ("jami", "ko'p"),
            ("jami", "1-2"),
            ("jami", "-5"),
            ("jami", "99 999 999 999 999 999"),
        ]:
            with self.subTest(maydon=maydon, qiymat=qiymat), self.assertRaises(QiymatXatosi):
                tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, maydon, qiymat)

    def test_yetkazuvchi_nom_yoki_inn_boyicha(self):
        bor = Supplier.objects.create(store=self.store, name="Agro", inn="987654321")
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "yetkazuvchi", "agro")
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.supplier, bor)
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "yetkazuvchi", "-")
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "yetkazuvchi", "987654321")
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.supplier, bor)

    def test_yangi_yetkazuvchi_yaratiladi(self):
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "yetkazuvchi", "  Yangi   Savdo ")
        self.invoice.refresh_from_db()
        self.assertEqual((self.invoice.supplier.name, self.invoice.supplier.store), ("Yangi Savdo", self.store))

    def test_bazada_yoq_inn(self):
        with self.assertRaisesMessage(QiymatXatosi, "nomini yozing"):
            tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "yetkazuvchi", "111222333")
        with self.assertRaisesMessage(QiymatXatosi, "9 yoki 14"):
            tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "yetkazuvchi", "12345")

    # --- Qatorlar ---

    def test_qator_ozgartiriladi_va_arifmetika_qayta_tekshiriladi(self):
        self.assertEqual(tasdiq.arifmetika(self.invoice), [])
        tasdiq.qatorni_ozgartir(self.un.pk, self.ali, "summa", "150")
        self.assertEqual(len(tasdiq.arifmetika(self.invoice)), 2)  # qator ham, jami ham mos emas
        tasdiq.qatorni_ozgartir(self.un.pk, self.ali, "narx", "150")
        tasdiq.bosh_qismni_ozgartir(self.invoice.pk, self.ali, "jami", "350")
        self.invoice.refresh_from_db()
        self.assertEqual(tasdiq.arifmetika(self.invoice), [])

    def test_qator_nomi_bosh_bolmaydi(self):
        for qiymat in ["   ", "-"]:
            with self.subTest(qiymat=qiymat), self.assertRaises(QiymatXatosi):
                tasdiq.qatorni_ozgartir(self.un.pk, self.ali, "nom", qiymat)

    def test_nom_ozgarsa_tovar_bogi_uziladi(self):
        self.un.product = Product.objects.create(store=self.store, name="Un")
        self.un.save()
        tasdiq.qatorni_ozgartir(self.un.pk, self.ali, "nom", "Un 1-nav")
        self.un.refresh_from_db()
        self.assertEqual((self.un.raw_name, self.un.product), ("Un 1-nav", None))

    def test_qator_ochiriladi_oxirgisi_qoladi(self):
        tasdiq.qatorni_ochir(self.un.pk, self.ali)
        self.assertEqual(list(self.invoice.items.all()), [self.choy])
        with self.assertRaisesMessage(TahrirXatosi, "Oxirgi qatorni"):
            tasdiq.qatorni_ochir(self.choy.pk, self.ali)
        with self.assertRaisesMessage(TahrirXatosi, "Qator topilmadi"):
            tasdiq.qatorni_ochir(self.un.pk, self.ali)

    def test_begona_qatorni_ozgartira_olmaydi(self):
        with self.assertRaises(TahrirXatosi):
            tasdiq.qatorni_ozgartir(self.un.pk, self.vali, "narx", "1")

    # --- Tasdiqlash ---

    def test_tasdiqlash_tovar_kategoriya_va_yetkazuvchi_yaratadi(self):
        Category.objects.create(store=self.store, name="un")  # registr farq qilsa ham shu ishlatiladi
        natija = tasdiq.tasdiqla(self.invoice.pk, self.ali)
        self.assertEqual((natija.tovarlar, natija.yangi_tovarlar, natija.yangi_kategoriyalar), (2, 2, 1))

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, Holat.CONFIRMED)
        self.assertEqual(self.invoice.confirmed_by, self.ali)
        self.assertIsNotNone(self.invoice.confirmed_at)
        yetkazuvchi = self.invoice.supplier
        self.assertEqual(
            (yetkazuvchi.name, yetkazuvchi.inn, yetkazuvchi.phone), ("Do'stlik MChJ", "123456789", "+998901")
        )

        self.choy.refresh_from_db()
        choy = self.choy.product
        self.assertEqual((choy.name, choy.unit, choy.description), ("Choy ko'k", "dona", "ko'k choy, 100 g"))
        self.assertEqual(choy.category.name, "Ichimliklar")
        self.un.refresh_from_db()
        self.assertEqual(self.un.product.category.name, "un")

    def test_mavjud_tovar_va_yetkazuvchiga_boglanadi(self):
        bor = Supplier.objects.create(store=self.store, name="Boshqa nom", inn="123456789")
        tovar = Product.objects.create(store=self.store, name="CHOY KO'K")
        natija = tasdiq.tasdiqla(self.invoice.pk, self.ali)
        self.assertEqual(natija.yangi_tovarlar, 1)
        self.invoice.refresh_from_db()
        self.choy.refresh_from_db()
        self.assertEqual((self.invoice.supplier, self.choy.product), (bor, tovar))
        tovar.refresh_from_db()
        self.assertEqual(tovar.description, "ko'k choy, 100 g")  # bo'sh tavsif to'ldirildi
        self.assertEqual(Supplier.objects.count(), 1)

    def test_yetkazuvchi_ozgartirilgan_bolsa_tegilmaydi(self):
        bor = Supplier.objects.create(store=self.store, name="Agro")
        Invoice.objects.filter(pk=self.invoice.pk).update(supplier=bor)
        tasdiq.tasdiqla(self.invoice.pk, self.ali)
        self.assertEqual(Supplier.objects.count(), 1)

    def test_ai_javobi_yoq_bolsa_yetkazuvchi_bosh_qoladi(self):
        self.invoice.extraction_jobs.all().delete()
        tasdiq.tasdiqla(self.invoice.pk, self.ali)
        self.invoice.refresh_from_db()
        self.assertIsNone(self.invoice.supplier)

    def test_kategoriya_taklifi_bolmasa_kategoriyasiz(self):
        InvoiceItem.objects.update(category_suggestion="")
        natija = tasdiq.tasdiqla(self.invoice.pk, self.ali)
        self.assertEqual(natija.yangi_kategoriyalar, 0)
        self.assertFalse(Product.objects.exclude(category=None).exists())
