from datetime import datetime
from datetime import timezone as tz
from unittest.mock import patch

from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage
from aiogram.types import CallbackQuery, Message, Update
from aiogram.types import Chat as TgChat
from aiogram.types import User as TgUser
from django.test import TestCase

from chats.models import Chat, PhotoRequest
from invoices.models import Invoice
from users.models import User

from .callbacks import TAVSIF, NakladnoyCB
from .dispatcher import dp
from .klient import create_bot
from .tests import SoxtaSession

YUBORUVCHI, ADMIN = 1, 3


class TavsifTest(TestCase):
    def setUp(self):
        yamoq = patch("bot.middlewares.close_old_connections")
        yamoq.start()
        self.addCleanup(yamoq.stop)
        self.session = SoxtaSession()
        self.bot = create_bot("1:test", session=self.session)
        self.ali = User.objects.create(telegram_id=YUBORUVCHI, full_name="Ali")
        User.objects.create(telegram_id=ADMIN, full_name="Admin", is_superadmin=True)
        self.invoice = Invoice.objects.create(created_by=self.ali, status=Invoice.Status.PENDING)
        self.update_id = 0
        # FSM holati umumiy dispatcher xotirasida: keyingi testlarga o'tib ketmasin.
        self.addCleanup(dp.storage.storage.clear)

    async def feed(self, **kwargs):
        self.update_id += 1
        await dp.feed_update(self.bot, Update(update_id=self.update_id, **kwargs))

    async def bos(self, kim, invoice_id=None):
        query = CallbackQuery(
            id="1",
            from_user=TgUser(id=kim, is_bot=False, first_name="T"),
            chat_instance="c",
            data=NakladnoyCB(amal=TAVSIF, id=invoice_id or self.invoice.pk).pack(),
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

    def xabarlar(self, chat_id):
        return [s.text for s in self.session.sorovlar if isinstance(s, SendMessage) and s.chat_id == chat_id]

    async def test_tavsif_saqlanadi_va_yuboruvchiga_boradi(self):
        await self.bos(ADMIN)
        self.assertIn(f"Nakladnoy #{self.invoice.pk} uchun tavsifni yozing", self.xabarlar(ADMIN)[-1])
        await self.yoz(ADMIN, "  Jamiga eski qarz <50 000> qo'shilgan  ")
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.admin_note, "Jamiga eski qarz <50 000> qo'shilgan")
        self.assertIn("tavsifi saqlandi", self.xabarlar(ADMIN)[-1])
        [yuboruvchiga] = self.xabarlar(YUBORUVCHI)
        self.assertIn(f"Super admin nakladnoy #{self.invoice.pk} haqida yozdi", yuboruvchiga)
        self.assertIn("&lt;50 000&gt;", yuboruvchiga)

        # Holat tozalandi: keyingi matn endi qidiruvga ketadi, tavsif o'zgarmaydi.
        await self.yoz(ADMIN, "boshqa matn")
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.admin_note, "Jamiga eski qarz <50 000> qo'shilgan")
        self.assertIn("hech narsa topilmadi", self.xabarlar(ADMIN)[-1])

    async def test_oddiy_foydalanuvchi_bosa_olmaydi(self):
        await self.bos(YUBORUVCHI)
        [javob] = [s for s in self.session.sorovlar if isinstance(s, AnswerCallbackQuery)]
        self.assertEqual((javob.text, javob.show_alert), ("Tavsifni faqat super admin yozadi.", True))
        await self.yoz(YUBORUVCHI, "tavsif emas")
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.admin_note, "")

    async def test_bekor_qilish(self):
        await self.bos(ADMIN)
        await self.yoz(ADMIN, "/bekor")
        self.assertIn("bekor qilindi", self.xabarlar(ADMIN)[-1])
        await self.yoz(ADMIN, "kech yozilgan")
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.admin_note, "")

    async def test_menyu_tugmasi_tavsif_bolib_saqlanmaydi(self):
        await self.bos(ADMIN)
        await self.yoz(ADMIN, "Tarix")
        await self.invoice.arefresh_from_db()
        self.assertEqual(self.invoice.admin_note, "")

    async def test_yoq_nakladnoy(self):
        await self.bos(ADMIN, invoice_id=999)
        [javob] = [s for s in self.session.sorovlar if isinstance(s, AnswerCallbackQuery)]
        self.assertEqual(javob.text, "Nakladnoy topilmadi.")

    async def test_guruhdagi_xabar_korib_chiqildiga_almashadi(self):
        chat = await Chat.objects.acreate(telegram_id=-100, title="Guruh")
        sorov = await PhotoRequest.objects.acreate(
            chat=chat, message_id=10, telegram_file_ids=["f"], sender=self.ali, status="approved"
        )
        await Invoice.objects.filter(pk=self.invoice.pk).aupdate(
            photo_request=sorov, group_message_id=555, status=Invoice.Status.REVIEW
        )
        await self.bos(ADMIN)
        await self.yoz(ADMIN, "Pivo 150 ta, jami 1 250 000")
        [tahrir] = [s for s in self.session.sorovlar if isinstance(s, EditMessageText)]
        self.assertEqual((tahrir.chat_id, tahrir.message_id), (-100, 555))
        self.assertIn("ko'rib chiqildi", tahrir.text)
