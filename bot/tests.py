from datetime import datetime, timezone
from unittest.mock import patch

from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import AnswerInlineQuery, GetFile, GetMe, SendMediaGroup, SendMessage, SendPhoto
from aiogram.types import Chat, File, InlineQuery, Message, Update
from aiogram.types import User as TgUser
from django.test import TestCase

from invoices.models import Invoice, InvoiceItem
from stores.models import Store
from users.models import User

from .dispatcher import dp
from .klient import create_bot


class SoxtaSession(BaseSession):
    """Telegram'ga yubormaydi, so'rovlarni yig'ib boradi.

    `yopiq` dagi chatlarga yozish botni Start qilmagan odamdagidek Forbidden xatosini beradi.
    Yuklab olingan har qanday fayl `fayl` baytlarini qaytaradi.
    """

    def __init__(self):
        super().__init__()
        self.sorovlar = []
        self.yopiq = set()
        self.oxirgi_id = 100
        self.fayl = b"rasm"

    def xabar(self, chat_id):
        self.oxirgi_id += 1
        return Message(
            message_id=self.oxirgi_id, date=datetime.now(timezone.utc), chat=Chat(id=chat_id, type="private")
        )

    async def make_request(self, bot, method, timeout=None):
        self.sorovlar.append(method)
        chat_id = getattr(method, "chat_id", None)
        if chat_id in self.yopiq:
            raise TelegramForbiddenError(
                method=method, message="Forbidden: bot can't initiate conversation with a user"
            )
        if isinstance(method, GetMe):
            return TgUser(id=42, is_bot=True, first_name="Bot", username="invoysAIbot")
        if isinstance(method, (SendMessage, SendPhoto)):
            return self.xabar(chat_id)
        if isinstance(method, GetFile):
            return File(file_id=method.file_id, file_unique_id="u", file_path=f"photos/{method.file_id}.jpg")
        if isinstance(method, SendMediaGroup):
            return [self.xabar(chat_id) for _ in method.media]
        return True

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield self.fayl


class BotTest(TestCase):
    def setUp(self):
        # Test tranzaksiyasi ochiq turganda ulanishni yopib bo'lmaydi.
        yamoq = patch("bot.middlewares.close_old_connections")
        yamoq.start()
        self.addCleanup(yamoq.stop)
        self.session = SoxtaSession()
        self.bot = create_bot("1:test", session=self.session)
        User.objects.create(telegram_id=1, full_name="Ali <b>")
        User.objects.create(telegram_id=2, is_active=False)
        User.objects.create(telegram_id=3, is_superadmin=True)

    async def yubor(self, telegram_id, matn="/start", chat_type="private"):
        chat = Chat(id=telegram_id if chat_type == "private" else -100, type=chat_type)
        kimdan = TgUser(id=telegram_id, is_bot=False, first_name="Test")
        xabar = Message(message_id=1, date=datetime.now(timezone.utc), chat=chat, from_user=kimdan, text=matn)
        await dp.feed_update(self.bot, Update(update_id=1, message=xabar))
        return self.session.sorovlar

    async def inline(self, telegram_id):
        kimdan = TgUser(id=telegram_id, is_bot=False, first_name="Test")
        sorov = InlineQuery(id="1", from_user=kimdan, query="un", offset="")
        await dp.feed_update(self.bot, Update(update_id=1, inline_query=sorov))
        return self.session.sorovlar

    async def test_royxatdagi_odam_javob_oladi(self):
        [javob] = await self.yubor(1)
        self.assertIsInstance(javob, SendMessage)
        self.assertIn("Ali &lt;b&gt;", javob.text)
        self.assertNotIn("super admin", javob.text)

    async def test_super_admin_xabari(self):
        [javob] = await self.yubor(3)
        self.assertIn("super admin", javob.text)

    async def test_begona_va_faolsizga_jim(self):
        for telegram_id in (2, 999):
            self.assertEqual(await self.yubor(telegram_id), [])
            self.assertEqual(await self.inline(telegram_id), [])

    async def test_guruhda_start_ga_jim(self):
        self.assertEqual(await self.yubor(1, chat_type="supergroup"), [])

    async def test_inline_faqat_botni_ochish_tugmasi(self):
        [javob] = await self.inline(1)
        self.assertIsInstance(javob, AnswerInlineQuery)
        self.assertEqual((javob.results, javob.button.text), ([], "Botni ochish"))

    async def test_menyuda_qidiruv_va_tarix(self):
        [javob] = await self.yubor(1)
        tugmalar = [t.text for t in javob.reply_markup.keyboard[0]]
        self.assertEqual(tugmalar, ["Qidiruv", "Tarix"])

    async def test_qidiruv_tugmasi_turlarni_korsatadi(self):
        [javob] = await self.yubor(1, "Qidiruv")
        self.assertIn("Nima bo'yicha qidiramiz?", javob.text)
        tugmalar = [t.text for qator in javob.reply_markup.inline_keyboard for t in qator]
        self.assertEqual(
            tugmalar, ["Mahsulot nomi", "Kategoriya", "Yetkazib beruvchi", "Kelgan sana", "Nakladnoy raqami"]
        )

    async def test_matn_yozilsa_qidiradi(self):
        await self.nakladnoy_yarat()
        [javob] = await self.yubor(1, "мука")
        self.assertIn("1 ta natija", javob.text)
        self.assertIn("<b>Мука &lt;1&gt;</b> — 1 250 / qop", javob.text)
        self.assertIn("sanasiz · nakladnoy #", javob.text)

    async def test_qidir_buyrugi(self):
        await self.nakladnoy_yarat()
        [javob] = await self.yubor(1, "/qidir мука")
        self.assertIn("1 ta natija", javob.text)
        [_, yordam] = await self.yubor(1, "/qidir")
        self.assertIn("Nima bo'yicha qidiramiz?", yordam.text)

    async def test_topilmasa_aytadi(self):
        [javob] = await self.yubor(1, "yo'q narsa")
        self.assertIn("hech narsa topilmadi", javob.text)

    async def test_guruhdagi_matnga_jim(self):
        self.assertEqual(await self.yubor(1, "мука", chat_type="supergroup"), [])

    async def nakladnoy_yarat(self):
        ali = await User.objects.aget(telegram_id=1)
        ali.store = await Store.objects.aget()
        await ali.asave()
        invoice = await Invoice.objects.acreate(created_by=ali, status=Invoice.Status.PENDING)
        await InvoiceItem.objects.acreate(invoice=invoice, raw_name="Мука <1>", unit="qop", unit_price=1250)
