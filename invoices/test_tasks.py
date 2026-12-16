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
from .oqish.claude import HAIKU, Urinish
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
        User.objects.create(username="super", telegram_id=9, is_superadmin=True)
        User.objects.create(username="faolsiz", telegram_id=10, is_superadmin=True, is_active=False)
        chat = Chat.objects.create(telegram_id=-100, title="Guruh")
        sorov = PhotoRequest.objects.create(
            chat=chat, message_id=10, telegram_file_ids=["f1"], sender=ali, status="approved"
        )
        self.invoice = services.nakladnoy_yarat(sorov, [("f1", rasm_baytlari())])
        for nom in ["oqi", "xabar_yubor", "guruhga_yoz", "anthropic.Anthropic"]:
            yamoq = patch(f"invoices.tasks.{nom}")
            setattr(self, nom.split(".")[-1].lower(), yamoq.start())
            self.addCleanup(yamoq.stop)

    def ishga_tushir(self):
        nakladnoyni_oqi.apply(args=[self.invoice.pk])
        self.invoice.refresh_from_db()

    def yuborilgan_matn(self):
        """Yuboruvchiga (telegram_id=7) borgan oxirgi xabar."""
        [matn, *_] = [c.args[1] for c in self.xabar_yubor.call_args_list if c.args[0] == 7][-1:]
        return matn

    def super_admin_xabarlari(self):
        return [c for c in self.xabar_yubor.call_args_list if c.args[0] != 7]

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
        self.assertIn("Yetkazib beruvchi: Chocotash &lt;MChJ&gt; (bazada yo'q, tasdiqlanganda qo'shiladi)", matn)
        self.assertIn("1. Choy: 2 dona × 1 500 = 3 000, chegirma 300", matn)
        self.assertIn("2. Kalit: 1 × 0 = 0 (bonus)", matn)
        self.assertIn("<b>To'lov:</b> 2 700", matn)
        self.assertNotIn("mos kelmadi", matn)
        markup = self.xabar_yubor.call_args.kwargs["markup"]
        self.assertEqual([t.text for t in markup.inline_keyboard[0]], ["✅ Tasdiqlash", "✏️ Tahrirlash"])
        # Claude'ga tayyorlangan JPEG rasm yuborildi.
        rasmlar = self.oqi.call_args.args[1]
        self.assertEqual(len(rasmlar), 1)
        self.assertTrue(rasmlar[0].startswith(b"\xff\xd8"))

    def test_mos_kelmagan_qatorlar_korsatiladi(self):
        n = nakladnoy(qator(2, 100, 300), total=300)
        self.oqi.return_value = [Urinish(HAIKU, n, ["1-qator: <b>"])]
        self.ishga_tushir()
        self.assertEqual(self.invoice.status, Holat.PENDING)
        matn = self.yuborilgan_matn()
        self.assertIn("Arifmetika mos kelmadi", matn)
        self.assertIn("1-qator: &lt;b&gt;", matn)
        self.assertIn("super adminga ham tekshirish uchun yuborildi", matn)

        # Faqat faol super admin rasm, natija, tasdiqlash/tahrirlash va "Tavsif yozish" tugmalarini oladi.
        [xabar] = self.super_admin_xabarlari()
        chat_id, admin_matni, rasmlar, markup = xabar.args
        self.assertEqual((chat_id, rasmlar), (9, ["f1"]))
        self.assertIn(f"Nakladnoy #{self.invoice.pk}: Haiku to'g'ri o'qiy olmadi", admin_matni)
        self.assertIn("Yuboruvchi: ali · guruh: Guruh", admin_matni)
        self.assertIn("1-qator: &lt;b&gt;", admin_matni)
        self.assertNotIn("super adminga ham", admin_matni)
        tugmalar = {t.text: t.callback_data for qator in markup.inline_keyboard for t in qator}
        self.assertEqual(
            tugmalar,
            {
                "✅ Tasdiqlash": f"nakl:tasdiq:{self.invoice.pk}",
                "✏️ Tahrirlash": f"nakl:tahrir:{self.invoice.pk}",
                "Tavsif yozish": f"nakl:tavsif:{self.invoice.pk}",
            },
        )
        # Yuboruvchi ham tasdiqlash va tahrirlash tugmalarini oladi.
        [yuboruvchiga] = [c for c in self.xabar_yubor.call_args_list if c.args[0] == 7]
        self.assertEqual(len(yuboruvchiga.kwargs["markup"].inline_keyboard[0]), 2)

    def test_qolda_yozilgan_super_adminga_va_guruhga(self):
        n = nakladnoy(qator(2, 100, 300, raw_name="Пиво"), total=300, handwritten=True)
        self.oqi.return_value = [Urinish(HAIKU, n, ["1-qator: xato"])]
        self.guruhga_yoz.return_value = 555
        self.ishga_tushir()
        self.assertEqual((self.invoice.status, self.invoice.group_message_id), (Holat.REVIEW, 555))

        # Yuboruvchiga natija emas, qisqa xabar boradi.
        matn = self.yuborilgan_matn()
        self.assertIn("qo'lda yozilgan", matn)
        self.assertNotIn("Пиво", matn)
        # Guruhda rasm (message_id=10) tagida "qayta ishlanmoqda".
        self.guruhga_yoz.assert_called_once()
        chat_id, guruh_matni, javob_xabari = self.guruhga_yoz.call_args.args
        self.assertEqual((chat_id, javob_xabari), (-100, 10))
        self.assertIn("Qayta ishlanmoqda", guruh_matni)
        # Super admin Haiku o'qiganini rasm va tugma bilan oladi.
        [xabar] = self.super_admin_xabarlari()
        self.assertIn("qo'lda yozilgan, tavsif kerak", xabar.args[1])
        self.assertIn("Пиво", xabar.args[1])
        self.assertEqual(xabar.args[2], ["f1"])

    def test_bosma_nakladnoy_guruhga_yozilmaydi(self):
        n = nakladnoy(qator(2, 100, 300), total=300)
        self.oqi.return_value = [Urinish(HAIKU, n, ["1-qator: xato"])]
        self.ishga_tushir()
        self.assertEqual(self.invoice.status, Holat.PENDING)
        self.guruhga_yoz.assert_not_called()

    def test_togri_oqilsa_super_adminga_bormaydi(self):
        self.oqi.return_value = [Urinish(HAIKU, nakladnoy(qator(1, 100, 100), total=100))]
        self.ishga_tushir()
        self.assertEqual(self.super_admin_xabarlari(), [])

    def test_javob_kelmasa_super_adminga_sabab_boradi(self):
        self.oqi.return_value = [Urinish(HAIKU, None, ["javob olinmadi (stop_reason: refusal)"])]
        self.ishga_tushir()
        self.assertEqual(self.invoice.status, Holat.FAILED)
        [xabar] = self.super_admin_xabarlari()
        self.assertIn("Sabab: javob olinmadi (stop_reason: refusal)", xabar.args[1])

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
        [xabar] = self.super_admin_xabarlari()
        self.assertIn("Sabab: Claude API xatosi", xabar.args[1])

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
