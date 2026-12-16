from datetime import date
from decimal import Decimal

from django.test import TestCase

from stores.models import Store
from users.models import User

from .models import Invoice, InvoiceItem, Supplier
from .qidiruv import qidir

Holat = Invoice.Status


class QidiruvTest(TestCase):
    def setUp(self):
        self.dokon = Store.objects.get()  # migratsiya yaratgan "Asosiy do'kon"
        self.boshqa = Store.objects.create(name="Boshqa do'kon")
        self.ali = User.objects.create(username="ali", store=self.dokon)
        self.super = User.objects.create(username="super", is_superadmin=True, telegram_id=9)
        self.dostlik = Supplier.objects.create(name="Do'stlik MChJ")

    def nakladnoy(self, *nomlar, sana=None, holat=Holat.PENDING, dokon=None, raqam="", supplier=None):
        invoice = Invoice.objects.create(
            store=dokon or self.dokon,
            created_by=self.ali,
            status=holat,
            invoice_date=sana,
            invoice_number=raqam,
            supplier=supplier,
        )
        for nom in nomlar:
            InvoiceItem.objects.create(invoice=invoice, raw_name=nom, unit_price=Decimal("1000"))
        return invoice

    def nomlar(self, user, matn):
        return [q.raw_name for q in qidir(user, matn)]

    def test_nom_boyicha_katta_kichik_harf_farqsiz(self):
        self.nakladnoy("Мука 1 сорт 50кг", "Сахар")
        self.assertEqual(self.nomlar(self.ali, "мука"), ["Мука 1 сорт 50кг"])

    def test_hamma_sozlar_uchrashi_kerak(self):
        self.nakladnoy("Un 1-nav 50kg", "Un 2-nav 25kg")
        self.assertEqual(self.nomlar(self.ali, "un 50"), ["Un 1-nav 50kg"])

    def test_yetkazib_beruvchi_va_raqam_boyicha(self):
        self.nakladnoy("Shakar", supplier=self.dostlik)
        self.nakladnoy("Guruch", raqam="56577")
        self.assertEqual(self.nomlar(self.ali, "do'stlik"), ["Shakar"])
        self.assertEqual(self.nomlar(self.ali, "56577"), ["Guruch"])
        self.assertEqual(self.nomlar(self.ali, "5657"), [])  # raqam to'liq mos kelishi kerak

    def test_eng_yangi_sana_birinchi(self):
        self.nakladnoy("Un eski", sana=date(2026, 1, 1))
        self.nakladnoy("Un sanasiz")
        self.nakladnoy("Un yangi", sana=date(2026, 12, 1))
        self.assertEqual(self.nomlar(self.ali, "un"), ["Un yangi", "Un eski", "Un sanasiz"])

    def test_oqilmagan_nakladnoylar_chiqmaydi(self):
        self.nakladnoy("Un o'qilmoqda", holat=Holat.PROCESSING)
        self.nakladnoy("Un xato", holat=Holat.FAILED)
        self.nakladnoy("Un qo'lda", holat=Holat.REVIEW)
        self.nakladnoy("Un tasdiqlangan", holat=Holat.CONFIRMED)
        self.assertEqual(self.nomlar(self.ali, "un"), ["Un tasdiqlangan"])

    def test_boshqa_dokon_faqat_super_adminga(self):
        self.nakladnoy("Un boshqa", dokon=self.boshqa)
        self.assertEqual(self.nomlar(self.ali, "un"), [])
        self.assertEqual(self.nomlar(self.super, "un"), ["Un boshqa"])

    def test_juda_qisqa_sorov_va_soni(self):
        self.nakladnoy(*[f"Un {i}" for i in range(15)])
        self.assertEqual(self.nomlar(self.ali, " u "), [])
        self.assertEqual(len(qidir(self.ali, "un")), 10)
