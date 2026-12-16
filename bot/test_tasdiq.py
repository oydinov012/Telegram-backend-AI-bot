from datetime import datetime
from datetime import timezone as tz
from decimal import Decimal
from unittest.mock import patch

from aiogram.methods import AnswerCallbackQuery, EditMessageReplyMarkup, EditMessageText, SendMessage
from aiogram.types import CallbackQuery, Message, Update
from aiogram.types import Chat as TgChat
from aiogram.types import User as TgUser
from django.test import TestCase

from chats.models import Chat, PhotoRequest
from invoices.models import Invoice, InvoiceItem
from stores.models import Store
from users.models import User

from .callbacks import OCHIR, OCHIR_HA, QATOR_MENYU, QATORLAR, TAHRIR, TASDIQ, MaydonCB, NakladnoyCB, QatorCB
from .dispatcher import dp
from .klient import create_bot
from .tests import SoxtaSession

YUBORUVCHI, BEGONA, ADMIN = 1, 2, 3
Holat = Invoice.Status


class TasdiqBotTest(TestCase):
    def setUp(self):
        yamoq = patch("bot.middlewares.close_old_connections")
        yamoq.start()
        self.addCleanup(yamoq.stop)
        self.session = SoxtaSession()
        self.bot = create_bot("1:test", session=self.session)
        store = Store.objects.get()
        self.ali = User.objects.create(telegram_id=YUBORUVCHI, full_name="Ali", store=store)
        User.objects.create(telegram_id=BEGONA, full_name="Vali", store=store)
        User.objects.create(telegram_id=ADMIN, full_name="Admin", is_superadmin=True)
        self.invoice = Invoice.objects.create(
            store=store, created_by=self.ali, status=Holat.PENDING, total_amount=Decimal(300)
        )
        self.choy = InvoiceItem.objects.create(
            invoice=self.invoice, raw_name="Choy", quantity=2, unit_price=100, total_price=200
        )
        self.un = InvoiceItem.objects.create(
            invoice=self.invoice, raw_name="Un", quantity=1, unit_price=100, total_price=100, category_suggestion="Un"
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

    def sorovlar(self, turi):
        return [s for s in self.session.sorovlar if isinstance(s, turi)]

    def xabarlar(self, chat_id):
        return [s for s in self.sorovlar(SendMessage) if s.chat_id == chat_id]

    def ogohlantirish(self):
        return self.sorovlar(AnswerCallbackQuery)[-1].text

    def tugmalar(self, markup):
        return [t.text for qator in markup.inline_keyboard for t in qator]

    def nakl(self, amal):
        return NakladnoyCB(amal=amal, id=self.invoice.pk)

    # --- Tasdiqlash ---

    async def test_yuboruvchi_tasdiqlaydi(self):
        await self.bos(YUBORUVCHI, self.nakl(TASDIQ))
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.status, Holat.CONFIRMED)
        [javob] = self.xabarlar(YUBORUVCHI)
        self.assertIn(f"Nakladnoy #{self.invoice.pk} tasdiqlandi", javob.text)
        self.assertIn("2 ta qator bazaga bog'landi, shundan 2 tasi yangi tovar", javob.text)
        self.assertIn("Yangi kategoriyalar: 1 ta", javob.text)
        # Eski xabar tugmalari olindi.
        [tahrir] = self.sorovlar(EditMessageReplyMarkup)
        self.assertEqual((tahrir.message_id, tahrir.reply_markup), (500, None))

    async def test_qayta_bosilsa_ogohlantiradi(self):
        await self.bos(YUBORUVCHI, self.nakl(TASDIQ))
        await self.bos(YUBORUVCHI, self.nakl(TASDIQ))
        self.assertIn("allaqachon tasdiqlangan", self.ogohlantirish())
        self.assertEqual(len(self.xabarlar(YUBORUVCHI)), 1)

    async def test_begona_tasdiqlay_olmaydi(self):
        await self.bos(BEGONA, self.nakl(TASDIQ))
        self.assertIn("faqat uni yuborgan odam yoki super admin", self.ogohlantirish())
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.status, Holat.PENDING)

    async def test_super_admin_tasdiqlasa_yuboruvchiga_va_guruhga_xabar(self):
        chat = await Chat.objects.acreate(telegram_id=-100, title="Guruh")
        sorov = await PhotoRequest.objects.acreate(
            chat=chat, message_id=10, telegram_file_ids=["f"], sender=self.ali, status="approved"
        )
        await Invoice.objects.filter(pk=self.invoice.pk).aupdate(
            photo_request=sorov, group_message_id=555, status=Holat.REVIEW
        )
        await self.bos(ADMIN, self.nakl(TASDIQ))
        [egasiga] = self.xabarlar(YUBORUVCHI)
        self.assertIn("Super admin nakladnoy", egasiga.text)
        [guruh] = self.sorovlar(EditMessageText)
        self.assertEqual((guruh.chat_id, guruh.message_id), (-100, 555))
        self.assertIn("tasdiqlandi", guruh.text)

    # --- Menyular ---

    async def test_tahrir_menyusi_va_orqaga(self):
        await self.bos(YUBORUVCHI, self.nakl(TAHRIR))
        menyu = self.sorovlar(EditMessageReplyMarkup)[-1].reply_markup
        self.assertEqual(
            self.tugmalar(menyu), ["Yetkazib beruvchi", "Raqami", "Sanasi", "Jami", "To'lov", "Qatorlar", "⬅️ Orqaga"]
        )
        await self.bos(YUBORUVCHI, self.nakl(QATORLAR))
        menyu = self.sorovlar(EditMessageReplyMarkup)[-1].reply_markup
        self.assertEqual(self.tugmalar(menyu), ["1. Choy", "2. Un", "⬅️ Orqaga"])
        await self.bos(YUBORUVCHI, QatorCB(amal=QATOR_MENYU, id=self.un.pk))
        menyu = self.sorovlar(EditMessageReplyMarkup)[-1].reply_markup
        self.assertEqual(self.tugmalar(menyu), ["Nomi", "Miqdori", "Narxi", "Summasi", "🗑 O'chirish", "⬅️ Orqaga"])

    async def test_begona_menyuni_ocholmaydi(self):
        await self.bos(BEGONA, self.nakl(TAHRIR))
        self.assertIn("faqat uni yuborgan odam", self.ogohlantirish())
        self.assertEqual(self.sorovlar(EditMessageReplyMarkup), [])

    # --- Qiymat kiritish ---

    async def test_jami_tahrirlanadi_va_yangi_natija_keladi(self):
        await self.bos(YUBORUVCHI, MaydonCB(maydon="jami", id=self.invoice.pk))
        sorov = self.xabarlar(YUBORUVCHI)[-1].text
        self.assertIn("Hozir: 300", sorov)
        await self.yoz(YUBORUVCHI, "ko'p")
        self.assertIn("Son yozing", self.xabarlar(YUBORUVCHI)[-1].text)
        await self.yoz(YUBORUVCHI, "350")
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.total_amount, Decimal(350))

        natija = self.xabarlar(YUBORUVCHI)[-1]
        self.assertIn(f"Nakladnoy #{self.invoice.pk} tahrirlandi", natija.text)
        self.assertIn("Arifmetika mos kelmadi", natija.text)
        self.assertEqual(self.tugmalar(natija.reply_markup), ["✅ Tasdiqlash", "✏️ Tahrirlash"])
        # Menyu turgan eski xabar tugmalari olindi, holat tozalandi: keyingi matn qidiruvga ketadi.
        self.assertEqual(self.sorovlar(EditMessageReplyMarkup)[-1].message_id, 500)
        await self.yoz(YUBORUVCHI, "400")
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.total_amount, Decimal(350))

    async def test_qator_narxi_tahrirlanadi(self):
        await self.bos(YUBORUVCHI, QatorCB(amal="narx", id=self.un.pk))
        self.assertIn("«Un»: narxi", self.xabarlar(YUBORUVCHI)[-1].text)
        await self.yoz(YUBORUVCHI, "120")
        await self.un.arefresh_from_db()
        self.assertEqual(self.un.unit_price, Decimal(120))
        self.assertIn("Un: 1 × 120 = 100", self.xabarlar(YUBORUVCHI)[-1].text)

    async def test_super_adminga_tavsif_tugmasi_ham(self):
        await self.bos(ADMIN, MaydonCB(maydon="raqam", id=self.invoice.pk))
        await self.yoz(ADMIN, "A-7")
        natija = self.xabarlar(ADMIN)[-1]
        self.assertIn("Raqami: A-7", natija.text)
        self.assertIn("Tavsif yozish", self.tugmalar(natija.reply_markup))

    async def test_bekor_qilish(self):
        await self.bos(YUBORUVCHI, MaydonCB(maydon="raqam", id=self.invoice.pk))
        await self.yoz(YUBORUVCHI, "/bekor")
        self.assertIn("bekor qilindi", self.xabarlar(YUBORUVCHI)[-1].text)
        await self.yoz(YUBORUVCHI, "A-7")
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.invoice_number, "")

    async def test_kutayotganda_tasdiqlansa_qiymat_yozilmaydi(self):
        await self.bos(YUBORUVCHI, MaydonCB(maydon="raqam", id=self.invoice.pk))
        await self.bos(ADMIN, self.nakl(TASDIQ))
        await self.yoz(YUBORUVCHI, "A-7")
        self.assertIn("allaqachon tasdiqlangan", self.xabarlar(YUBORUVCHI)[-1].text)
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.invoice_number, "")

    # --- Qatorni o'chirish ---

    async def test_qator_ochirish_tasdiq_bilan(self):
        await self.bos(YUBORUVCHI, QatorCB(amal=OCHIR, id=self.un.pk))
        menyu = self.sorovlar(EditMessageReplyMarkup)[-1].reply_markup
        self.assertEqual(self.tugmalar(menyu), ["Ha, o'chirilsin", "Yo'q"])
        self.assertTrue(await InvoiceItem.objects.filter(pk=self.un.pk).aexists())
        await self.bos(YUBORUVCHI, QatorCB(amal=OCHIR_HA, id=self.un.pk))
        self.assertFalse(await InvoiceItem.objects.filter(pk=self.un.pk).aexists())
        natija = self.xabarlar(YUBORUVCHI)[-1].text
        self.assertNotIn("Un:", natija)
        self.assertIn("Choy", natija)
