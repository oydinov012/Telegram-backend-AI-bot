"""invoices.oqish paketi testlari: Claude'ga haqiqiy so'rov yuborilmaydi."""

import io
from types import SimpleNamespace

from django.test import SimpleTestCase
from PIL import Image

from .oqish.claude import HAIKU, SONNET, oqi
from .oqish.rasm import burish, tayyorla
from .oqish.sxema import Nakladnoy, Qator, raqam
from .oqish.tekshiruv import narxni_tikla, tekshir


def qator(miqdor, narx, summa, **q):
    asos = {**dict.fromkeys(Qator.model_fields), "is_bonus": False}
    return Qator(**{**asos, "raw_name": "tovar", "quantity": miqdor, "unit_price": narx, "line_total": summa, **q})


def nakladnoy(*qatorlar, **q):
    asos = {**dict.fromkeys(Nakladnoy.model_fields), "rotations": []}
    return Nakladnoy(**{**asos, "items": list(qatorlar), **q})


class TekshiruvTest(SimpleTestCase):
    def test_togri_nakladnoy(self):
        self.assertEqual(tekshir(nakladnoy(qator(2, 400000, 800000), total=800000)), [])

    def test_kasr_narx_yaxlitlanadi(self):
        self.assertEqual(tekshir(nakladnoy(qator(12, 5416.66, 65000), total=65000)), [])

    def test_foizli_chegirma(self):
        self.assertEqual(tekshir(nakladnoy(qator(10, 1000, 9000, discount_percent=10), total=9000)), [])

    def test_yigindi_chegirmadan_keyingi_tolovga_teng(self):
        self.assertEqual(tekshir(nakladnoy(qator(12, 10013, 120156), total=130000, payable=120156)), [])

    def test_notogri_qator_topiladi(self):
        xatolar = tekshir(nakladnoy(qator(2, 400000, 300000), total=300000))
        self.assertEqual(len(xatolar), 1)
        self.assertIn("1-qator", xatolar[0])

    def test_notogri_yigindi_topiladi(self):
        self.assertIn("yig'indisi", tekshir(nakladnoy(qator(1, 5000, 5000), total=7000))[0])

    def test_bosh_natija_xato(self):
        self.assertTrue(tekshir(nakladnoy(total=100)))
        self.assertTrue(tekshir(nakladnoy(qator(None, 100, 100), total=100)))
        self.assertTrue(tekshir(nakladnoy(qator(1, None, None), total=100)))
        self.assertTrue(tekshir(nakladnoy(qator(1, 100, 100))))

    def test_summasiz_qator_hisoblanadi(self):
        # Qo'lda yozilgan "10 x 12500" ko'rinishidagi qatorlar.
        n = nakladnoy(qator(10, 12500, None), qator(5, 21000, None), total=230000)
        self.assertEqual(tekshir(n), [])

    def test_summasiz_qator_jamiga_mos_kelmasa_xato(self):
        self.assertIn("yig'indisi", tekshir(nakladnoy(qator(10, 12500, None), total=999))[0])

    def test_narxsiz_qator_summasi_olinadi(self):
        self.assertEqual(tekshir(nakladnoy(qator(3, None, 45000), total=45000)), [])

    def test_bonus_qator_jamiga_kirmaydi(self):
        n = nakladnoy(qator(2, 100, 200), qator(1, 50, 50, is_bonus=True), total=200)
        self.assertEqual(tekshir(n), [])

    def test_summa_deb_oqilgan_narx_tiklanadi(self):
        # "6 x 24.000" va "4 x 45.000": jami 324.000
        n = narxni_tikla(nakladnoy(qator(6, None, 24000), qator(4, None, 45000), total=324000))
        self.assertEqual([q.unit_price for q in n.items], [24000, 45000])
        self.assertEqual(tekshir(n), [])

    def test_haqiqiy_summa_tegilmaydi(self):
        n = narxni_tikla(nakladnoy(qator(6, None, 24000), qator(4, None, 45000), total=69000))
        self.assertEqual([q.line_total for q in n.items], [24000, 45000])


class RaqamTest(SimpleTestCase):
    def test_matndagi_sonlar(self):
        holatlar = {
            "1 250 000,50 сум": 1250000.5,
            "5 416,66": 5416.66,
            "1.250.000": 1250000,
            "1,250,000": 1250000,
            "1.250,50": 1250.5,
            "1,250.50": 1250.5,
            "12500 so'm": 12500,
            "—": None,
        }
        for matn, kutilgan in holatlar.items():
            with self.subTest(matn=matn):
                self.assertEqual(raqam(matn), kutilgan)

    def test_son_ozgarmaydi(self):
        self.assertEqual(raqam(12.5), 12.5)
        self.assertIsNone(raqam(None))

    def test_sxema_matnni_qabul_qiladi(self):
        self.assertEqual(qator("2", "1 000", "2 000").unit_price, 1000)


def rasm_baytlari(olcham=(800, 1200), rang="white", exif_burilish=None) -> bytes:
    rasm = Image.new("RGB", olcham, rang)
    rasm.paste("black", (0, 0, 100, 50))  # chap yuqori burchakdagi belgi
    bufer = io.BytesIO()
    exif = Image.Exif()
    if exif_burilish:
        exif[0x0112] = exif_burilish
    rasm.save(bufer, "JPEG", exif=exif)
    return bufer.getvalue()


def ochish(baytlar: bytes) -> Image.Image:
    return Image.open(io.BytesIO(baytlar))


class RasmTest(SimpleTestCase):
    def test_exif_burilishi_togrilanadi(self):
        # Orientation=6: telefon rasmni yotiq saqlagan, ko'rsatishda 90° buriladi.
        jpeg, _ = tayyorla(rasm_baytlari((1200, 800), exif_burilish=6))
        self.assertEqual(ochish(jpeg).size, (800, 1200))

    def test_katta_rasm_kichraytiriladi(self):
        jpeg, _ = tayyorla(rasm_baytlari((4000, 3000)))
        self.assertEqual(max(ochish(jpeg).size), 2576)

    def test_soat_mili_boyicha_burish(self):
        burilgan = ochish(burish(rasm_baytlari((800, 1200)), 90))
        self.assertEqual(burilgan.size, (1200, 800))
        # Chap yuqoridagi qora belgi soat mili bo'yicha burilganda o'ng yuqoriga o'tadi.
        self.assertLess(burilgan.getpixel((1190, 10))[0], 60)
        self.assertGreater(burilgan.getpixel((10, 10))[0], 200)

    def test_nol_gradus_ozgartirmaydi(self):
        baytlar = rasm_baytlari()
        self.assertIs(burish(baytlar, 0), baytlar)

    def test_yaxshi_rasm_ogohlantirishsiz(self):
        rasm = Image.new("RGB", (800, 1200), "white")
        for y in range(0, 1200, 20):  # matn qatorlariga o'xshash chiziqlar
            rasm.paste("black", (50, y, 750, y + 4))
        bufer = io.BytesIO()
        rasm.save(bufer, "JPEG")
        self.assertEqual(tayyorla(bufer.getvalue())[1], [])

    def test_yomon_rasm_ogohlantiriladi(self):
        _, ogohlantirishlar = tayyorla(rasm_baytlari((300, 400), rang="black"))
        self.assertEqual(ogohlantirishlar, ["rasm juda kichik", "rasm juda qorong'i", "rasm xira"])


class SoxtaClient:
    """messages.parse ga beriladigan javoblarni navbat bilan qaytaradi va so'rovlarni eslab qoladi."""

    def __init__(self, *javoblar):
        self.javoblar = list(javoblar)
        self.sorovlar = []
        self.messages = self

    def parse(self, **kwargs):
        self.sorovlar.append(kwargs)
        malumot = self.javoblar.pop(0)
        return SimpleNamespace(
            parsed_output=malumot,
            stop_reason="end_turn" if malumot else "refusal",
            usage=SimpleNamespace(input_tokens=1000, output_tokens=500),
        )


TOGRI = nakladnoy(qator(2, 100, 200), total=200)
NOTOGRI = nakladnoy(qator(2, 100, 300), total=300)


class ClaudeTest(SimpleTestCase):
    def setUp(self):
        self.rasm = rasm_baytlari()

    def test_haiku_togri_oqisa_sonnet_chaqirilmaydi(self):
        client = SoxtaClient(TOGRI)
        urinishlar = oqi(client, [self.rasm])
        self.assertEqual([u.model for u in urinishlar], [HAIKU])
        self.assertTrue(urinishlar[-1].togri)
        self.assertAlmostEqual(urinishlar[0].narx_usd, (1000 * 0.10 + 500 * 0.50) / 1e6)

    def test_arifmetika_mos_kelmasa_sonnet_qayta_oqiydi(self):
        urinishlar = oqi(SoxtaClient(NOTOGRI, TOGRI), [self.rasm])
        self.assertEqual([u.model for u in urinishlar], [HAIKU, SONNET])
        self.assertFalse(urinishlar[0].togri)
        self.assertTrue(urinishlar[-1].togri)

    def test_sonnetga_togrilangan_rasm_beriladi(self):
        burilgan = nakladnoy(qator(2, 100, 300), total=300, rotations=[90])
        client = SoxtaClient(burilgan, TOGRI)
        oqi(client, [self.rasm])
        haiku_rasmi, sonnet_rasmi = (s["messages"][0]["content"][0]["source"]["data"] for s in client.sorovlar)
        self.assertNotEqual(haiku_rasmi, sonnet_rasmi)

    def test_javob_kelmasa_xato_yoziladi(self):
        urinishlar = oqi(SoxtaClient(None, None), [self.rasm])
        self.assertIn("javob olinmadi", urinishlar[-1].xatolar[0])
        self.assertFalse(urinishlar[-1].togri)

    def test_albom_rasmlari_bitta_sorovda(self):
        client = SoxtaClient(TOGRI)
        oqi(client, [self.rasm, self.rasm], kategoriyalar=["Ichimliklar"])
        kontent = client.sorovlar[0]["messages"][0]["content"]
        self.assertEqual([k["type"] for k in kontent], ["image", "image", "text"])
        self.assertIn("Ichimliklar", kontent[-1]["text"])
