from datetime import date, datetime
from datetime import timezone as tz
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from aiogram.methods import AnswerCallbackQuery, SendMediaGroup, SendMessage, SendPhoto
from aiogram.types import CallbackQuery, Message, PhotoSize, Update
from aiogram.types import Chat as TgChat
from aiogram.types import User as TgUser
from django.test import TestCase, override_settings

from chats.models import Chat, PhotoRequest
from invoices.models import Invoice, InvoiceFile, InvoiceItem, Supplier
from invoices.oqish.mahsulot import MahsulotRasmi
from invoices.test_mahsulot import rasm
from stores.models import Store
from users.models import User

from .callbacks import KORISH, NakladnoyCB, QidiruvCB, VariantCB
from .dispatcher import dp
from .klient import create_bot
from .tests import SoxtaSession

ALI, BOSHQA = 1, 2


class QidiruvAsosi(TestCase):
    def setUp(self):
        yamoq = patch("bot.middlewares.close_old_connections")
        yamoq.start()
        self.addCleanup(yamoq.stop)
        self.session = SoxtaSession()
        self.bot = create_bot("1:test", session=self.session)
        dokon = Store.objects.get()
        self.ali = User.objects.create(telegram_id=ALI, full_name="Ali", store=dokon)
        User.objects.create(telegram_id=BOSHQA, store=Store.objects.create(name="Boshqa"))
        self.invoice = Invoice.objects.create(
            store=dokon,
            created_by=self.ali,
            status=Invoice.Status.PENDING,
            supplier=Supplier.objects.create(name="Узбегим"),
            invoice_number="СО54070",
            invoice_date=date(2026, 12, 16),
            total_amount=Decimal(84000),
        )
        InvoiceItem.objects.create(
            invoice=self.invoice,
            raw_name="100гр Брекфаст",
            quantity=3,
            unit_price=28000,
            total_price=84000,
            category_suggestion="Choy",
        )
        self.update_id = 0
        self.addCleanup(dp.storage.storage.clear)

    async def feed(self, **kwargs):
        self.update_id += 1
        await dp.feed_update(self.bot, Update(update_id=self.update_id, **kwargs))

    async def bos(self, kim, data):
        query = CallbackQuery(
            id="1",
            from_user=TgUser(id=kim, is_bot=False, first_name="T"),
            chat_instance="c",
            data=data.pack(),
            message=Message(message_id=500, date=datetime.now(tz.utc), chat=TgChat(id=kim, type="private")),
        )
        await self.feed(callback_query=query)

    async def yoz(self, kim, matn):
        xabar = Message(
            message_id=1,
            date=datetime.now(tz.utc),
            chat=TgChat(id=kim, type="private"),
            from_user=TgUser(id=kim, is_bot=False, first_name="T"),
            text=matn,
        )
        await self.feed(message=xabar)

    def oxirgi(self, kim=ALI):
        return [s for s in self.session.sorovlar if isinstance(s, SendMessage) and s.chat_id == kim][-1]

    def tugmalar(self, xabar):
        return [t.text for qator in xabar.reply_markup.inline_keyboard for t in qator]


class QidiruvBotTest(QidiruvAsosi):
    async def test_lotinda_matn_yozsa_kirilldagini_topadi(self):
        await self.yoz(ALI, "Brekfast")
        javob = self.oxirgi()
        self.assertIn("1 ta natija", javob.text)
        self.assertIn("<b>100гр Брекфаст</b> — 28 000", javob.text)
        self.assertEqual(self.tugmalar(javob), [f"📄 #{self.invoice.pk}"])

    async def test_nom_boyicha_bir_marta(self):
        await self.bos(ALI, QidiruvCB(tur="nom"))
        self.assertIn("Mahsulot nomi bo'yicha", self.oxirgi().text)
        await self.yoz(ALI, "брекфаст")
        self.assertIn("(mahsulot nomi) bo'yicha 1 ta natija", self.oxirgi().text)
        # Holat tozalandi: keyingi matn yana hamma bo'yicha qidiriladi.
        await self.yoz(ALI, "choy")
        self.assertIn("«choy» bo'yicha 1 ta natija", self.oxirgi().text)

    async def test_nom_uchun_variant_yoq(self):
        await self.bos(ALI, QidiruvCB(tur="nom"))
        self.assertIsNone(self.oxirgi().reply_markup)

    async def test_kategoriya_variantini_tanlash(self):
        await self.bos(ALI, QidiruvCB(tur="kategoriya"))
        javob = self.oxirgi()
        self.assertIn("tugmalardan tanlang", javob.text)
        self.assertEqual(self.tugmalar(javob), ["Choy"])
        await self.bos(ALI, VariantCB.unpack(javob.reply_markup.inline_keyboard[0][0].callback_data))
        self.assertIn("«Choy» (kategoriya) bo'yicha 1 ta natija", self.oxirgi().text)
        # Variant tanlangach holat tozalangan.
        await self.yoz(ALI, "uzbegim")
        self.assertIn("«uzbegim» bo'yicha 1 ta natija", self.oxirgi().text)

    async def test_yetkazuvchi_variantini_tanlash(self):
        await self.bos(ALI, QidiruvCB(tur="yetkazuvchi"))
        javob = self.oxirgi()
        self.assertEqual(self.tugmalar(javob), ["Узбегим"])
        await self.bos(ALI, VariantCB.unpack(javob.reply_markup.inline_keyboard[0][0].callback_data))
        self.assertIn("«Узбегим» (yetkazib beruvchi) bo'yicha 1 ta nakladnoy", self.oxirgi().text)

    async def test_sana_variantlari(self):
        await self.bos(ALI, QidiruvCB(tur="sana"))
        self.assertEqual(
            self.tugmalar(self.oxirgi()), ["Bugun", "Kecha", "Shu hafta", "O'tgan hafta", "Shu oy", "O'tgan oy"]
        )
        await self.bos(ALI, VariantCB(tur="sana", qiymat="shu oy"))
        self.assertIn("(kelgan sana) bo'yicha", self.oxirgi().text)

    async def test_raqam_variantlari_nakladnoyni_ochadi(self):
        await self.bos(ALI, QidiruvCB(tur="raqam"))
        tugma = self.oxirgi().reply_markup.inline_keyboard[0][0]
        self.assertEqual(tugma.text, "№СО54070")
        self.assertEqual(tugma.callback_data, NakladnoyCB(amal=KORISH, id=self.invoice.pk).pack())

    async def test_variant_yoq_bolsa_tugmasiz(self):
        await self.bos(BOSHQA, QidiruvCB(tur="kategoriya"))
        javob = self.oxirgi(BOSHQA)
        self.assertIsNone(javob.reply_markup)
        self.assertNotIn("tanlang", javob.text)

    def test_uzun_kategoriya_callback_ga_sigadi(self):
        from .qidiruv import _variant

        cb = _variant("kategoriya", "ш:" * 80)
        self.assertLessEqual(len(cb.pack().encode()), 64)

    async def test_yetkazuvchi_boyicha_nakladnoylar(self):
        await self.bos(ALI, QidiruvCB(tur="yetkazuvchi"))
        await self.yoz(ALI, "uzbegim")
        javob = self.oxirgi().text
        self.assertIn("(yetkazib beruvchi) bo'yicha 1 ta nakladnoy", javob)
        self.assertIn(f"<b>#{self.invoice.pk}</b> · 16.12.2026 · Узбегим · №СО54070", javob)
        self.assertIn("1 ta qator, jami 84 000 · tasdiq kutilmoqda", javob)

    async def test_sana_notogri_bolsa_qayta_soraydi(self):
        await self.bos(ALI, QidiruvCB(tur="sana"))
        await self.yoz(ALI, "ertaga")
        self.assertIn("Sanani tushunmadim", self.oxirgi().text)
        await self.yoz(ALI, "16.12.2026")
        self.assertIn("16.12.2026 (kelgan sana) bo'yicha 1 ta nakladnoy", self.oxirgi().text)

    async def test_topilmasa_turlar_qayta_chiqadi(self):
        await self.bos(ALI, QidiruvCB(tur="raqam"))
        await self.yoz(ALI, "99999")
        javob = self.oxirgi()
        self.assertIn("nakladnoy topilmadi", javob.text)
        self.assertIn("Kelgan sana", self.tugmalar(javob))

    async def test_nakladnoyni_ochish_tasdiqlash_tugmalari_bilan(self):
        await self.bos(ALI, NakladnoyCB(amal=KORISH, id=self.invoice.pk))
        javob = self.oxirgi()
        self.assertIn(f"Nakladnoy #{self.invoice.pk} · tasdiq kutilmoqda", javob.text)
        self.assertIn("1. 100гр Брекфаст: 3 × 28 000 = 84 000", javob.text)
        self.assertEqual(self.tugmalar(javob), ["✅ Tasdiqlash", "✏️ Tahrirlash"])

    async def test_tasdiqlangan_nakladnoy_tugmasiz_ochiladi(self):
        await Invoice.objects.filter(pk=self.invoice.pk).aupdate(status=Invoice.Status.CONFIRMED)
        await self.bos(ALI, NakladnoyCB(amal=KORISH, id=self.invoice.pk))
        self.assertIsNone(self.oxirgi().reply_markup)

    async def test_boshqa_dokon_ocholmaydi(self):
        await self.bos(BOSHQA, NakladnoyCB(amal=KORISH, id=self.invoice.pk))
        javob = [s for s in self.session.sorovlar if isinstance(s, AnswerCallbackQuery)][-1]
        self.assertEqual(javob.text, "Nakladnoy topilmadi.")


class RasmVaHavolaTest(QidiruvAsosi):
    HAVOLA = "https://t.me/c/5828100939/45"

    def setUp(self):
        super().setUp()
        dokon = self.invoice.store
        chat = Chat.objects.create(store=dokon, telegram_id=-1005828100939, title="Lulu")
        self.invoice.photo_request = PhotoRequest.objects.create(
            store=dokon, chat=chat, message_id=45, telegram_file_ids=["f1"], sender=self.ali
        )
        self.invoice.save()
        InvoiceFile.objects.create(invoice=self.invoice, file="a.jpg", telegram_file_id="f1")
        InvoiceFile.objects.create(invoice=self.invoice, file="b.jpg", telegram_file_id="f2")

    def yuborilgan(self, turi):
        return [s for s in self.session.sorovlar if isinstance(s, turi)]

    async def test_natijada_rasm_va_guruh_havolasi(self):
        await self.yoz(ALI, "brekfast")
        rasm = self.yuborilgan(SendPhoto)[-1]
        self.assertEqual(rasm.photo, "f1")  # birinchi rasm
        self.assertIn(f'<a href="{self.HAVOLA}">guruhda ko\'rish</a>', rasm.caption)
        javob = self.oxirgi()
        self.assertIn(f'nakladnoy <a href="{self.HAVOLA}">#{self.invoice.pk}</a>', javob.text)
        self.assertTrue(javob.link_preview_options.is_disabled)

    async def test_bir_nechta_nakladnoy_albom(self):
        boshqa = await Invoice.objects.acreate(
            store=self.invoice.store, created_by=self.ali, status=Invoice.Status.PENDING
        )
        await InvoiceItem.objects.acreate(invoice=boshqa, raw_name="Брекфаст 25x2", unit_price=1)
        await InvoiceFile.objects.acreate(invoice=boshqa, file="c.jpg", telegram_file_id="f3")
        await self.yoz(ALI, "brekfast")
        albom = self.yuborilgan(SendMediaGroup)[-1]
        self.assertEqual(sorted(m.media for m in albom.media), ["f1", "f3"])
        self.assertIn(f"Nakladnoy #{boshqa.pk}", [m.caption for m in albom.media])  # guruhsiz: havolasiz

    async def test_oddiy_guruhda_havola_yoq(self):
        await Chat.objects.filter(title="Lulu").aupdate(telegram_id=-12345)
        await self.yoz(ALI, "brekfast")
        self.assertIn(f"nakladnoy #{self.invoice.pk},", self.oxirgi().text)

    async def test_nakladnoyni_ochganda_rasm(self):
        await self.bos(ALI, NakladnoyCB(amal=KORISH, id=self.invoice.pk))
        self.assertEqual(self.yuborilgan(SendPhoto)[-1].photo, "f1")
        self.assertIn(f"Nakladnoy #{self.invoice.pk} · tasdiq kutilmoqda", self.oxirgi().text)

    async def test_yetkazuvchi_royxatida_havola(self):
        await self.bos(ALI, QidiruvCB(tur="yetkazuvchi"))
        await self.yoz(ALI, "uzbegim")
        self.assertIn(f'<b><a href="{self.HAVOLA}">#{self.invoice.pk}</a></b>', self.oxirgi().text)


@override_settings(ANTHROPIC_API_KEY="test")
class RasmQidiruvTest(QidiruvAsosi):
    async def rasm_yubor(self, natija):
        xabar = Message(
            message_id=2,
            date=datetime.now(tz.utc),
            chat=TgChat(id=ALI, type="private"),
            from_user=TgUser(id=ALI, is_bot=False, first_name="T"),
            photo=[PhotoSize(file_id="f", file_unique_id="u", width=10, height=10)],
        )
        with (
            patch("bot.qidiruv._rasm_baytlari", AsyncMock(return_value=rasm((50, 50)))),
            patch("bot.qidiruv.mahsulot.aniqla", AsyncMock(return_value=natija)) as aniqla,
        ):
            await self.feed(message=xabar)
        return aniqla

    async def test_rasmdagi_tovar_topiladi(self):
        aniqla = await self.rasm_yubor(
            MahsulotRasmi(is_product=True, description="Breakfast choyi", search_terms=["Lipton", "Брекфаст"])
        )
        self.assertEqual(aniqla.call_args.args[2], ["Choy"])  # kategoriyalar promptga
        xabarlar = [s.text for s in self.session.sorovlar if isinstance(s, SendMessage)]
        self.assertIn("Rasmda: <i>Breakfast choyi</i>", xabarlar)
        self.assertIn("«Брекфаст» (mahsulot nomi) bo'yicha 1 ta natija", self.oxirgi().text)

    async def test_topilmasa_sozlar_korsatiladi(self):
        await self.rasm_yubor(MahsulotRasmi(is_product=True, search_terms=["Lipton"], category="Un"))
        self.assertIn("Nakladnoylarda topilmadi. Qidirilgan so'zlar: <i>Lipton</i>, <i>Un</i>.", self.oxirgi().text)

    async def test_tovar_emas(self):
        await self.rasm_yubor(MahsulotRasmi(is_product=False))
        self.assertIn("tovarni taniy olmadim", self.oxirgi().text)

    async def test_javob_yoq(self):
        await self.rasm_yubor(None)
        self.assertIn("aniqlab bo'lmadi", self.oxirgi().text)
