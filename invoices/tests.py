import shutil
import tempfile
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from catalog.models import Product
from stores.models import Store
from users.models import User

from .models import ExtractionJob, Invoice, InvoiceFile, InvoiceItem, Supplier

MEDIA = tempfile.mkdtemp()


def rasm():
    bufer = BytesIO()
    Image.new("RGB", (2, 2)).save(bufer, "JPEG")
    return SimpleUploadedFile("Mijoz Aliyev.JPG", bufer.getvalue(), "image/jpeg")


@override_settings(MEDIA_ROOT=MEDIA)
class InvoiceTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.admin = User.objects.create_superuser("admin", password="x")
        self.invoice = Invoice.objects.create(created_by=self.admin)

    def test_yetkazib_beruvchisiz_qabul_qilinadi(self):
        self.invoice.full_clean()
        self.assertIsNone(self.invoice.supplier)
        self.assertIsNone(self.invoice.total_amount)

    def test_inn_bosh_bolsa_takrorlanishi_mumkin(self):
        Supplier.objects.create(name="A")
        Supplier.objects.create(name="B")
        Supplier.objects.create(name="C", inn="123456789")
        with self.assertRaises(ValidationError):
            Supplier(name="D", inn="123456789").full_clean()

    def test_boshqa_dokon_yozuvlari_rad_etiladi(self):
        ikkinchi = Store.objects.create(name="Ikkinchi")
        self.invoice.supplier = Supplier.objects.create(name="Begona", store=ikkinchi)
        with self.assertRaises(ValidationError):
            self.invoice.full_clean()
        tovar = Product.objects.create(name="Un", store=ikkinchi)
        with self.assertRaises(ValidationError):
            InvoiceItem(invoice=self.invoice, raw_name="Un", product=tovar).full_clean()

    def test_rasmni_faqat_admin_xodimi_koradi(self):
        fayl = InvoiceFile.objects.create(invoice=self.invoice, file=rasm())
        self.assertNotIn("Aliyev", fayl.file.name)
        self.assertEqual(self.client.get(fayl.file.url).status_code, 302)
        self.client.force_login(User.objects.create(telegram_id=5))
        self.assertEqual(self.client.get(fayl.file.url).status_code, 302)
        self.client.force_login(self.admin)
        javob = self.client.get(fayl.file.url)
        self.assertEqual((javob.status_code, javob["Content-Type"]), (200, "image/jpeg"))
        self.assertTrue(b"".join(javob.streaming_content))

    def test_admin_sahifalari_ochiladi(self):
        self.client.force_login(self.admin)
        InvoiceItem.objects.create(invoice=self.invoice, raw_name="Un")
        job = ExtractionJob.objects.create(invoice=self.invoice, model="claude-haiku-5-5")
        for url in [
            reverse("admin:invoices_invoice_changelist") + "?q=un",
            reverse("admin:invoices_invoice_add"),
            reverse("admin:invoices_invoice_change", args=[self.invoice.pk]),
            reverse("admin:invoices_supplier_changelist"),
            reverse("admin:invoices_supplier_import"),
            reverse("admin:invoices_extractionjob_change", args=[job.pk]),
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_adminda_yaratilganda_yuklagan_odam_yoziladi(self):
        self.client.force_login(self.admin)
        forma = {"store": Store.objects.get().pk, "status": "pending", "invoice_number": "77"}
        for prefiks in ("files", "items", "extraction_jobs"):
            forma |= {f"{prefiks}-TOTAL_FORMS": 0, f"{prefiks}-INITIAL_FORMS": 0}
        self.assertEqual(self.client.post(reverse("admin:invoices_invoice_add"), forma).status_code, 302)
        self.assertEqual(Invoice.objects.get(invoice_number="77").created_by, self.admin)
