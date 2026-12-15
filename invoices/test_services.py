import shutil
import tempfile
from datetime import date
from decimal import Decimal

from django.test import TestCase, override_settings

from chats.models import Chat, PhotoRequest
from stores.models import Store
from users.models import User

from . import services
from .models import ExtractionJob, Invoice, Supplier
from .oqish.claude import HAIKU, SONNET, Urinish
from .test_oqish import nakladnoy, qator

MEDIA = tempfile.mkdtemp()
Holat = Invoice.Status


@override_settings(MEDIA_ROOT=MEDIA)
class XizmatTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.store = Store.objects.get()  # migratsiya yaratgan "Asosiy do'kon"
        self.ali = User.objects.create(username="ali", telegram_id=1)
        chat = Chat.objects.create(telegram_id=-100, title="Guruh")
        self.sorov = PhotoRequest.objects.create(
            chat=chat, message_id=10, telegram_file_ids=["f1", "f2"], sender=self.ali, status="approved"
        )

    def yarat(self):
        return services.nakladnoy_yarat(self.sorov, [("f1", b"jpeg1"), ("f2", b"jpeg2")])

    def test_nakladnoy_va_rasmlar_yaratiladi(self):
        invoice = self.yarat()
        self.assertEqual(invoice.status, Holat.PROCESSING)
        self.assertEqual(invoice.created_by, self.ali)
        self.assertEqual(invoice.store, self.store)
        self.assertEqual([f.telegram_file_id for f in invoice.files.all()], ["f1", "f2"])
        self.assertEqual(invoice.files.first().file.read(), b"jpeg1")

    def test_ikkinchi_marta_yaratilmaydi(self):
        self.yarat()
        self.assertIsNone(self.yarat())
        self.assertEqual(Invoice.objects.count(), 1)

    def test_natija_yoziladi(self):
        invoice = self.yarat()
        n = nakladnoy(
            qator(2, 1250.5, 2501, code="A1", unit="dona"),
            qator(1, 0, 0, is_bonus=True),
            total=2501,
            invoice_number="56577",
            invoice_date="14.12.2026",
            buyer_inn="ИНН 305 123 456",
        )
        services.natijani_yoz(invoice.pk, [Urinish(HAIKU, n, [], 1000, 500)])

        invoice.refresh_from_db()
        self.assertEqual(invoice.status, Holat.PENDING)
        self.assertEqual(invoice.invoice_number, "56577")
        self.assertEqual(invoice.invoice_date, date(2026, 12, 14))
        self.assertEqual(invoice.total_amount, Decimal("2501.00"))
        self.assertIsNone(invoice.payable_amount)
        self.assertEqual(invoice.buyer_inn, "305123456")
        birinchi, bonus = invoice.items.all()
        self.assertEqual((birinchi.quantity, birinchi.unit_price, birinchi.item_code), (2, Decimal("1250.50"), "A1"))
        self.assertTrue(bonus.is_bonus)

        job = invoice.extraction_jobs.get()
        self.assertEqual((job.status, job.input_tokens, job.cost_usd), ("succeeded", 1000, Decimal("0.000350")))
        self.assertEqual(job.result["items"][0]["raw_name"], "tovar")

    def test_mos_kelmasa_ham_tasdiqqa_yuboriladi(self):
        invoice = self.yarat()
        notogri = nakladnoy(qator(2, 100, 300), total=300)
        urinishlar = [Urinish(HAIKU, notogri, ["1-qator"]), Urinish(SONNET, notogri, ["1-qator"])]
        services.natijani_yoz(invoice.pk, urinishlar)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, Holat.PENDING)
        self.assertEqual(
            list(invoice.extraction_jobs.order_by("pk").values_list("model", "status")),
            [(HAIKU, "mismatch"), (SONNET, "mismatch")],
        )

    def test_sonnet_javob_bermasa_haiku_natijasi_olinadi(self):
        invoice = self.yarat()
        haiku = nakladnoy(qator(2, 100, 300), total=300, invoice_number="7")
        services.natijani_yoz(invoice.pk, [Urinish(HAIKU, haiku, ["x"]), Urinish(SONNET, None, ["javob olinmadi"])])
        invoice.refresh_from_db()
        self.assertEqual((invoice.status, invoice.invoice_number), (Holat.PENDING, "7"))

    def test_hech_narsa_oqilmasa_xato_holati(self):
        invoice = self.yarat()
        services.natijani_yoz(invoice.pk, [Urinish(HAIKU, None, ["javob olinmadi"])])
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, Holat.FAILED)

    def test_takror_yozilmaydi(self):
        invoice = self.yarat()
        n = nakladnoy(qator(2, 100, 200), total=200)
        services.natijani_yoz(invoice.pk, [Urinish(HAIKU, n)])
        self.assertIsNone(services.natijani_yoz(invoice.pk, [Urinish(HAIKU, n)]))
        self.assertEqual(invoice.items.count(), 1)
        self.assertEqual(ExtractionJob.objects.count(), 1)

    def test_yetkazib_beruvchi_inn_va_nom_boyicha_topiladi(self):
        firma = Supplier.objects.create(name="Chocotash MChJ", inn="123456789")

        def top(**maydonlar):
            return services.yetkazib_beruvchini_top(self.store.pk, nakladnoy(**maydonlar))

        self.assertEqual(top(supplier_inn="123 456 789"), firma)
        self.assertEqual(top(supplier_name="chocotash mchj"), firma)
        self.assertIsNone(top(supplier_name="Boshqa"))

    def test_muvaffaqiyatsiz(self):
        invoice = self.yarat()
        self.assertTrue(services.muvaffaqiyatsiz(invoice.pk, "API ishlamadi"))
        self.assertFalse(services.muvaffaqiyatsiz(invoice.pk, "yana"))
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, Holat.FAILED)
        self.assertEqual(invoice.extraction_jobs.get().errors, ["API ishlamadi"])

    def test_chegirma_foizdan_hisoblanadi(self):
        self.assertEqual(services.chegirma(qator(4, 59000, 236000, discount_percent=10)), Decimal("23600.00"))
        self.assertEqual(services.chegirma(qator(4, 59000, 236000, discount_amount=500)), Decimal("500.00"))
        self.assertIsNone(services.chegirma(qator(4, None, 236000, discount_percent=10)))
        self.assertIsNone(services.chegirma(qator(4, 59000, 236000)))

    def test_yordamchilar(self):
        self.assertEqual(services.sana("2026-12-14"), date(2026, 12, 14))
        self.assertIsNone(services.sana("14 dekabr"))
        self.assertEqual(services.inn("12345"), "")
        self.assertIsNone(services.pul(1e20))
        self.assertEqual(services.pul(5416.666), Decimal("5416.67"))
