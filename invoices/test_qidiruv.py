from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from catalog.models import Category, Product
from stores.models import Store
from users.models import User

from . import qidiruv
from .models import Invoice, InvoiceItem, Supplier
from .qidiruv import SanaXatosi, qidir, sana_oraligi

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
            nom, kategoriya = nom if isinstance(nom, tuple) else (nom, "")
            InvoiceItem.objects.create(
                invoice=invoice, raw_name=nom, unit_price=Decimal("1000"), category_suggestion=kategoriya
            )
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

    # --- Kirill va lotin ---

    def test_lotinda_yozsa_kirilldagini_topadi(self):
        self.nakladnoy("100гр Брекфаст", "Пакетик 25x2 Жасмин")
        self.assertEqual(self.nomlar(self.ali, "Brekfast"), ["100гр Брекфаст"])
        self.assertEqual(self.nomlar(self.ali, "jasmin 25x2"), ["Пакетик 25x2 Жасмин"])

    def test_kirillda_yozsa_lotindagini_topadi(self):
        self.nakladnoy("Shokolad Alpen Gold")
        self.assertEqual(self.nomlar(self.ali, "шоколад"), ["Shokolad Alpen Gold"])

    def test_yetkazuvchi_va_raqam_boshqa_yozuvda(self):
        self.nakladnoy("Choy", supplier=Supplier.objects.create(name="Узбегим"), raqam="СО54070")
        self.assertEqual(self.nomlar(self.ali, "uzbegim"), ["Choy"])
        self.assertEqual(self.nomlar(self.ali, "SO54070"), ["Choy"])

    def test_kategoriya_boyicha_ham(self):
        self.nakladnoy(("Брекфаст", "Choy"), ("Сахар", "Shirinliklar"))
        self.assertEqual(self.nomlar(self.ali, "choy"), ["Брекфаст"])

    # --- Turlar bo'yicha ---

    def test_nom_boyicha_kategoriyaga_qaramaydi(self):
        self.nakladnoy(("Брекфаст", "Choy"), "Choy idish")
        self.assertEqual([q.raw_name for q in qidiruv.nom_boyicha(self.ali, "choy")], ["Choy idish"])

    def test_kategoriya_taklif_yoki_boglangan_tovar(self):
        ichimlik = Category.objects.create(name="Ичимликлар")
        invoice = self.nakladnoy(("Брекфаст", "Choy"), "Кола")
        kola = invoice.items.get(raw_name="Кола")
        kola.product = Product.objects.create(name="Кола", category=ichimlik)
        kola.save()
        self.assertEqual([q.raw_name for q in qidiruv.kategoriya_boyicha(self.ali, "ichimlik")], ["Кола"])
        self.assertEqual([q.raw_name for q in qidiruv.kategoriya_boyicha(self.ali, "чой")], ["Брекфаст"])

    def test_yetkazuvchi_boyicha_nakladnoylar(self):
        uzbegim = Supplier.objects.create(name="Uzbegim Choy")
        birinchi = self.nakladnoy("A", "B", supplier=uzbegim, sana=date(2026, 12, 1))
        ikkinchi = self.nakladnoy("C", supplier=uzbegim, sana=date(2026, 12, 16))
        self.nakladnoy("D", supplier=self.dostlik)
        topildi = qidiruv.yetkazuvchi_boyicha(self.ali, "узбегим")
        self.assertEqual(topildi, [ikkinchi, birinchi])
        self.assertEqual([n.qatorlar_soni for n in topildi], [1, 2])

    def test_raqam_qismi_boyicha(self):
        bor = self.nakladnoy("A", raqam="SO54070")
        self.nakladnoy("B", raqam="56577")
        self.assertEqual(qidiruv.raqam_boyicha(self.ali, "4070"), [bor])
        self.assertEqual(qidiruv.raqam_boyicha(self.ali, "со 54070"), [bor])

    def test_sana_boyicha(self):
        bor = self.nakladnoy("A", sana=date(2026, 12, 14))
        self.nakladnoy("B", sana=date(2026, 11, 30))
        sanasiz = self.nakladnoy("C")  # sana o'qilmagan: yuklangan kuni hisoblanadi
        _, _, topildi = qidiruv.sana_boyicha(self.ali, "12.2026")
        self.assertEqual(topildi[0], bor)
        bugun = timezone.localdate(sanasiz.created_at)  # qidiruv Toshkent vaqti bilan ishlaydi
        _, _, topildi = qidiruv.sana_boyicha(self.ali, "bugun", bugun=bugun)
        self.assertIn(sanasiz, topildi)

    def test_turlar_ham_dokonni_ajratadi(self):
        self.nakladnoy("A", raqam="777", dokon=self.boshqa)
        self.assertEqual(qidiruv.raqam_boyicha(self.ali, "777"), [])
        self.assertEqual(len(qidiruv.raqam_boyicha(self.super, "777")), 1)

    def test_kategoriya_variantlari_kopi_birinchi_yozuvi_birlashadi(self):
        choy = Category.objects.create(name="Choy")
        self.nakladnoy(("Чой А", "Чой"), ("Чой Б", "Choy"), ("Сахар", "Shakar"))
        n = self.nakladnoy("Чой В")
        n.items.update(product=Product.objects.create(name="Чой В", category=choy))
        self.nakladnoy(("Un", "Un"), dokon=self.boshqa)
        self.assertEqual(qidiruv.kategoriya_variantlari(self.ali), [("choi", "Чой"), ("shakar", "Shakar")])
        self.assertEqual(len(qidiruv.kategoriya_variantlari(self.super)), 3)
        self.assertEqual(len(qidiruv.kategoriya_boyicha(self.ali, "choi")), 3)

    def test_yetkazuvchi_va_raqam_variantlari(self):
        uzbegim = Supplier.objects.create(name="Uzbegim")
        self.nakladnoy("A", supplier=self.dostlik, raqam="1")
        eski = self.nakladnoy("B", supplier=uzbegim, raqam="2")
        yangi = self.nakladnoy("C", supplier=uzbegim, raqam="")
        self.nakladnoy("D", supplier=self.dostlik, holat=Holat.FAILED)
        self.assertEqual(
            qidiruv.yetkazuvchi_variantlari(self.ali), [(uzbegim.pk, "Uzbegim"), (self.dostlik.pk, "Do'stlik MChJ")]
        )
        self.assertEqual([n.pk for n in qidiruv.yetkazuvchi_id_boyicha(self.ali, uzbegim.pk)], [yangi.pk, eski.pk])
        self.assertEqual([r for _, r in qidiruv.raqam_variantlari(self.ali)], ["2", "1"])

    def test_rasm_boyicha_birinchi_topilgan_soz(self):
        self.nakladnoy(("100гр Брекфаст", "Choy"), ("Чай зелёный", "Choy"))
        soz, tur, topildi = qidiruv.rasm_boyicha(self.ali, ["Breakfast", "Брекфаст", "чай"], "Choy")
        self.assertEqual((soz, tur, [q.raw_name for q in topildi]), ("Брекфаст", "nom", ["100гр Брекфаст"]))
        soz, tur, topildi = qidiruv.rasm_boyicha(self.ali, ["Lipton"], "Choy")
        self.assertEqual((soz, tur, len(topildi)), ("Choy", "kategoriya", 2))
        self.assertEqual(qidiruv.rasm_boyicha(self.ali, ["Lipton"], "Un"), ("", "", []))


class SanaOraligiTest(TestCase):
    bugun = date(2026, 12, 16)

    def test_shakllar(self):
        for matn, kutilgan in [
            ("14.12.2026", (date(2026, 12, 14), date(2026, 12, 14))),
            ("14.12", (date(2026, 12, 14), date(2026, 12, 14))),
            ("02.2026", (date(2026, 2, 1), date(2026, 2, 28))),
            ("bugun", (self.bugun, self.bugun)),
            ("Kecha", (date(2026, 12, 15), date(2026, 12, 15))),
            ("1.12 - 14.12", (date(2026, 12, 1), date(2026, 12, 14))),
            ("14.12 — 1.12", (date(2026, 12, 1), date(2026, 12, 14))),
            ("11.2026 - 12.2026", (date(2026, 11, 1), date(2026, 12, 31))),
            ("shu hafta", (date(2026, 12, 14), self.bugun)),  # 16.12.2026 — chorshanba
            ("O’tgan  hafta", (date(2026, 12, 7), date(2026, 12, 13))),
            ("shu oy", (date(2026, 12, 1), self.bugun)),
            ("o'tgan oy", (date(2026, 11, 1), date(2026, 11, 30))),
        ]:
            with self.subTest(matn=matn):
                self.assertEqual(sana_oraligi(matn, self.bugun), kutilgan)

    def test_notogri(self):
        for matn in ["ertaga", "31.02", "13.2026", "", "1 - 2 - 3"]:
            with self.subTest(matn=matn), self.assertRaises(SanaXatosi):
                sana_oraligi(matn, self.bugun)
