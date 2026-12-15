import shutil
import tempfile
from unittest.mock import patch

import anthropic
import httpx2 as httpx  # anthropic 2.x HTTP kutubxonasi
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings

from chats.models import Chat, PhotoRequest
from users.models import User

from . import services
from .models import Invoice
from .oqish.claude import HAIKU, SONNET, Urinish
from .tasks import nakladnoyni_oqi
from .test_oqish import nakladnoy, qator, rasm_baytlari

MEDIA = tempfile.mkdtemp()
Holat = Invoice.Status


def ulanish_xatosi():
    return anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))


@override_settings(MEDIA_ROOT=MEDIA, ANTHROPIC_API_KEY="test")
class VazifaTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        ali = User.objects.create(username="ali", telegram_id=7)
        chat = Chat.objects.create(telegram_id=-100, title="Guruh")
        sorov = PhotoRequest.objects.create(
            chat=chat, message_id=10, telegram_file_ids=["f1"], sender=ali, status="approved"
        )
        self.invoice = services.nakladnoy_yarat(sorov, [("f1", rasm_baytlari())])
        for nom in ["oqi", "xabar_yubor", "anthropic.Anthropic"]:
            yamoq = patch(f"invoices.tasks.{nom}")
            setattr(self, nom.split(".")[-1].lower(), yamoq.start())
            self.addCleanup(yamoq.stop)

    def ishga_tushir(self):
        nakladnoyni_oqi.apply(args=[self.invoice.pk])
        self.invoice.refresh_from_db()

    def yuborilgan_matn(self):
        chat_id, matn = self.xabar_yubor.call_args.args
        self.assertEqual(chat_id, 7)
        return matn

    def test_togri_oqilgan_nakladnoy(self):
        n = nakladnoy(
            qator(2, 1500, 3000, raw_name="Choy", unit="dona", discount_percent=10),
            qator(1, 0, 0, raw_name="Kalit", is_bonus=True),
            total=3000,
            payable=2700,
            supplier_name="Chocotash <MChJ>",
        )
        self.oqi.return_value = [Urinish(HAIKU, n)]
        self.ishga_tushir()
        self.assertEqual(self.invoice.status, Holat.PENDING)
        matn = self.yuborilgan_matn()
        self.assertIn(f"Nakladnoy #{self.invoice.pk} o'qildi", matn)
        self.assertIn("Yetkazib beruvchi: Chocotash &lt;MChJ&gt; (bazada yo'q)", matn)
        self.assertIn("1. Choy: 2 dona × 1 500 = 3 000, chegirma 300", matn)
        self.assertIn("2. Kalit: 1 × 0 = 0 (bonus)", matn)
        self.assertIn("<b>To'lov:</b> 2 700", matn)
        self.assertNotIn("mos kelmadi", matn)
        # Claude'ga tayyorlangan JPEG rasm yuborildi.
        rasmlar = self.oqi.call_args.args[1]
        self.assertEqual(len(rasmlar), 1)
        self.assertTrue(rasmlar[0].startswith(b"\xff\xd8"))

    def test_mos_kelmagan_qatorlar_korsatiladi(self):
        n = nakladnoy(qator(2, 100, 300), total=300)
        self.oqi.return_value = [Urinish(HAIKU, n, ["1-qator: xato"]), Urinish(SONNET, n, ["1-qator: <b>"])]
        self.ishga_tushir()
        self.assertEqual(self.invoice.status, Holat.PENDING)
        matn = self.yuborilgan_matn()
        self.assertIn("Arifmetika mos kelmadi", matn)
        self.assertIn("1-qator: &lt;b&gt;", matn)

    def test_vaqtinchalik_xatoda_qayta_urinadi(self):
        n = nakladnoy(qator(1, 100, 100), total=100)
        self.oqi.side_effect = [ulanish_xatosi(), [Urinish(HAIKU, n)]]
        self.ishga_tushir()
        self.assertEqual(self.oqi.call_count, 2)
        self.assertEqual(self.invoice.status, Holat.PENDING)

    def test_urinishlar_tugasa_xato_holati(self):
        self.oqi.side_effect = ulanish_xatosi()
        self.ishga_tushir()
        self.assertEqual(self.oqi.call_count, 4)  # 1 + 3 ta qayta urinish
        self.assertEqual(self.invoice.status, Holat.FAILED)
        self.assertIn("o'qib bo'lmadi", self.yuborilgan_matn())

    def test_kalit_xatosida_qayta_urinmaydi(self):
        javob = httpx.Response(401, request=httpx.Request("POST", "https://api.anthropic.com"))
        self.oqi.side_effect = anthropic.AuthenticationError("invalid x-api-key", response=javob, body=None)
        self.ishga_tushir()
        self.assertEqual(self.oqi.call_count, 1)
        self.assertEqual(self.invoice.status, Holat.FAILED)

    @override_settings(ANTHROPIC_API_KEY="")
    def test_kalit_yoq(self):
        self.ishga_tushir()
        self.oqi.assert_not_called()
        self.assertEqual(self.invoice.status, Holat.FAILED)
        self.assertIn("ANTHROPIC_API_KEY", self.invoice.extraction_jobs.get().errors[0])

    def test_buzuq_rasm(self):
        fayl = self.invoice.files.get()
        fayl.file.save("buzuq.jpg", ContentFile(b"rasm emas"))
        self.ishga_tushir()
        self.oqi.assert_not_called()
        self.assertEqual(self.invoice.status, Holat.FAILED)

    def test_oqilgan_nakladnoy_qayta_oqilmaydi(self):
        Invoice.objects.filter(pk=self.invoice.pk).update(status=Holat.PENDING)
        self.ishga_tushir()
        self.oqi.assert_not_called()
        self.xabar_yubor.assert_not_called()
