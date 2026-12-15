from datetime import datetime, timezone
from unittest.mock import patch

from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerInlineQuery, SendMessage
from aiogram.types import Chat, InlineQuery, Message, Update
from aiogram.types import User as TgUser
from django.test import TestCase

from users.models import User

from .dispatcher import create_bot, dp


class SoxtaSession(BaseSession):
    """Telegram'ga yubormaydi, so'rovlarni yig'ib boradi."""

    def __init__(self):
        super().__init__()
        self.sorovlar = []

    async def make_request(self, bot, method, timeout=None):
        self.sorovlar.append(method)

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield b""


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
