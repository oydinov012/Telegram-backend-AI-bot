import shutil
import tempfile
from datetime import datetime, timedelta
from datetime import timezone as tz
from unittest.mock import patch

from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import AnswerCallbackQuery, DeleteMessage, SendMessage, SendPhoto
from aiogram.types import CallbackQuery, Message, PhotoSize, Update
from aiogram.types import Chat as TgChat
from aiogram.types import User as TgUser
from asgiref.sync import sync_to_async
from django.test import TestCase, override_settings
from django.utils import timezone

from chats.models import Chat, PhotoRequest
from invoices.models import Invoice
from users.models import User

from .callbacks import HA, QABUL, QAYTA, QAYTA_HA, QAYTA_YOQ, RAD, YOQ, SorovCB
from .dispatcher import dp
from .klient import create_bot
from .muddat import muddati_otganlarni_yop
from .tests import SoxtaSession

Holat = PhotoRequest.Status
GURUH = -100
YUBORUVCHI, BOSHQA, ADMIN = 1, 5, 3
MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class RuxsatTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        yamoq = patch("bot.middlewares.close_old_connections")
        yamoq.start()
        self.addCleanup(yamoq.stop)
        # O'qish navbatiga (Redis) ulanilmaydi; test tranzaksiyasida on_commit darhol bajariladi.
        navbat = patch("bot.qayta_ishlash.nakladnoyni_oqi")
        self.navbat = navbat.start()
        self.addCleanup(navbat.stop)
        on_commit = patch("bot.qayta_ishlash.transaction.on_commit", side_effect=lambda f: f())
        on_commit.start()
        self.addCleanup(on_commit.stop)
        self.session = SoxtaSession()
        self.bot = create_bot("1:test", session=self.session)
        self.ali = User.objects.create(telegram_id=YUBORUVCHI, full_name="Ali")
        self.vali = User.objects.create(telegram_id=BOSHQA, full_name="Vali")
        self.admin = User.objects.create(telegram_id=ADMIN, full_name="Admin", is_superadmin=True)
        self.chat = Chat.objects.create(telegram_id=GURUH, title="Do'kon guruhi")
        self.update_id = 0

    # --- yordamchilar ---

    async def feed(self, **kwargs):
        self.update_id += 1
        await dp.feed_update(self.bot, Update(update_id=self.update_id, **kwargs))

    async def rasm(self, kim=YUBORUVCHI, message_id=10, albom=None, chat_id=GURUH):
        xabar = Message(
            message_id=message_id,
            date=datetime.now(tz.utc),
            chat=TgChat(id=chat_id, type="supergroup", title="Guruh"),
            from_user=TgUser(id=kim, is_bot=False, first_name="T"),
            photo=[PhotoSize(file_id=f"f{message_id}", file_unique_id=f"u{message_id}", width=1, height=1)],
            media_group_id=albom,
        )
        await self.feed(message=xabar)

    async def bos(self, kim, amal, sorov_id, chat_id=GURUH):
        xabar = Message(
            message_id=500,
            date=datetime.now(tz.utc),
            chat=TgChat(id=chat_id, type="private" if chat_id > 0 else "supergroup"),
        )
        query = CallbackQuery(
            id="1",
            from_user=TgUser(id=kim, is_bot=False, first_name="T"),
            chat_instance="c",
            data=SorovCB(amal=amal, id=sorov_id).pack(),
            message=xabar,
        )
        await self.feed(callback_query=query)

    async def matn(self, kim, matn):
        xabar = Message(
            message_id=1,
            date=datetime.now(tz.utc),
            chat=TgChat(id=kim, type="private"),
            from_user=TgUser(id=kim, is_bot=False, first_name="T"),
            text=matn,
        )
        await self.feed(message=xabar)

    async def sorov(self, holat=Holat.WAITING_SENDER, sender=None, **kwargs):
        return await PhotoRequest.objects.acreate(
            chat=self.chat,
            sender=sender or self.ali,
            message_id=kwargs.pop("message_id", 10),
            prompt_message_id=77,
            telegram_file_ids=kwargs.pop("telegram_file_ids", ["f10"]),
            status=holat,
            **kwargs,
        )

    def turi(self, klass):
        return [m for m in self.session.sorovlar if isinstance(m, klass)]

    def alert(self):
        [javob] = self.turi(AnswerCallbackQuery)
        return javob

    def guruhga_yozilmadi(self):
        yozilgan = [m for m in self.session.sorovlar if getattr(m, "chat_id", None) == GURUH]
        self.assertTrue(all(isinstance(m, DeleteMessage) for m in yozilgan), yozilgan)

    async def holat(self, sorov):
        await sorov.arefresh_from_db()
        return sorov.status

    # --- guruhdagi rasm ---

    async def test_rasmga_sorov_chiqadi(self):
        await self.rasm()
        sorov = await PhotoRequest.objects.aget()
        [sorov_xabari] = self.turi(SendMessage)
        self.assertEqual((sorov_xabari.chat_id, sorov_xabari.text), (GURUH, "Bu rasmni qayta ishlaymi?"))
        self.assertEqual(sorov_xabari.reply_parameters.message_id, 10)
        self.assertEqual(
            (sorov.status, sorov.telegram_file_ids, sorov.sender_id), (Holat.WAITING_SENDER, ["f10"], self.ali.pk)
        )
        self.assertEqual(sorov.prompt_message_id, self.session.oxirgi_id)

    async def test_royxatda_yoq_guruhda_jim(self):
        await self.rasm(chat_id=-200)
        self.assertEqual(self.session.sorovlar, [])
        self.assertFalse(await PhotoRequest.objects.aexists())

    async def test_begona_odam_rasmiga_jim(self):
        await self.rasm(kim=999)
        self.assertEqual(self.session.sorovlar, [])

    async def test_albomga_bitta_sorov(self):
        await self.rasm(message_id=10, albom="a1")
        await self.rasm(message_id=11, albom="a1")
        sorov = await PhotoRequest.objects.aget()
        self.assertEqual(sorov.telegram_file_ids, ["f10", "f11"])
        self.assertEqual(len(self.turi(SendMessage)), 1)

    # --- Ha / Yo'q ---

    async def test_ha_qabul_qiladi_va_sorovni_ochiradi(self):
        sorov = await self.sorov()
        await self.bos(YUBORUVCHI, HA, sorov.pk)
        self.assertEqual(await self.holat(sorov), Holat.APPROVED)
        self.assertEqual(sorov.decided_by_id, self.ali.pk)
        [shaxsiy] = self.turi(SendMessage)
        self.assertEqual(shaxsiy.chat_id, YUBORUVCHI)
        [ochirish] = self.turi(DeleteMessage)
        self.assertEqual((ochirish.chat_id, ochirish.message_id), (GURUH, 77))
        self.guruhga_yozilmadi()

    async def test_faqat_yuboruvchi_javob_beradi(self):
        sorov = await self.sorov()
        await self.bos(BOSHQA, HA, sorov.pk)
        self.assertEqual(await self.holat(sorov), Holat.WAITING_SENDER)
        self.assertTrue(self.alert().show_alert)
        self.assertFalse(self.turi(DeleteMessage))

    async def test_start_qilmagan_yuboruvchiga_ogohlantirish(self):
        self.session.yopiq.add(YUBORUVCHI)
        sorov = await self.sorov()
        await self.bos(YUBORUVCHI, HA, sorov.pk)
        self.assertEqual(await self.holat(sorov), Holat.WAITING_SENDER)
        self.assertIsNone(sorov.decided_by_id)
        javob = self.alert()
        self.assertTrue(javob.show_alert)
        self.assertIn("@invoysAIbot", javob.text)
        self.assertFalse(self.turi(DeleteMessage))
        self.guruhga_yozilmadi()

    async def test_ikkinchi_bosish_hal_qilingan(self):
        sorov = await self.sorov(Holat.APPROVED)
        await self.bos(YUBORUVCHI, HA, sorov.pk)
        self.assertIn("allaqachon", self.alert().text)
        self.assertFalse(self.turi(SendMessage))

    async def test_yoq_super_adminga_yuboradi(self):
        sorov = await self.sorov()
        await self.bos(YUBORUVCHI, YOQ, sorov.pk)
        self.assertEqual(await self.holat(sorov), Holat.WAITING_SUPERADMIN)
        [nusxa] = self.turi(SendPhoto)
        self.assertEqual((nusxa.chat_id, nusxa.photo), (ADMIN, "f10"))
        self.assertIn("Do'kon guruhi", nusxa.caption)
        tugmalar = [t.text for t in nusxa.reply_markup.inline_keyboard[0]]
        self.assertEqual(tugmalar, ["Qayta ishlash", "Rad etish"])
        self.assertEqual(len(self.turi(DeleteMessage)), 1)
        self.guruhga_yozilmadi()

    # --- super admin ---

    async def test_super_admin_qabul_qiladi(self):
        sorov = await self.sorov(Holat.WAITING_SUPERADMIN)
        await self.bos(ADMIN, QABUL, sorov.pk, chat_id=ADMIN)
        self.assertEqual(await self.holat(sorov), Holat.APPROVED)
        self.assertEqual(sorov.decided_by_id, self.admin.pk)
        xabar = next(m for m in self.turi(SendMessage) if m.chat_id == YUBORUVCHI)
        self.assertIn("qabul qilindi", xabar.text)

    async def test_super_admin_rad_etadi(self):
        sorov = await self.sorov(Holat.WAITING_SUPERADMIN)
        await self.bos(ADMIN, RAD, sorov.pk, chat_id=ADMIN)
        self.assertEqual(await self.holat(sorov), Holat.REJECTED)
        xabar = next(m for m in self.turi(SendMessage) if m.chat_id == YUBORUVCHI)
        self.assertIn("rad etildi", xabar.text)

    async def test_oddiy_odam_super_admin_tugmasini_bosa_olmaydi(self):
        sorov = await self.sorov(Holat.WAITING_SUPERADMIN)
        await self.bos(YUBORUVCHI, QABUL, sorov.pk, chat_id=YUBORUVCHI)
        self.assertEqual(await self.holat(sorov), Holat.WAITING_SUPERADMIN)

    async def test_muddati_otgan_sorovni_super_admin_hal_qila_olmaydi(self):
        sorov = await self.sorov(Holat.EXPIRED)
        await self.bos(ADMIN, QABUL, sorov.pk, chat_id=ADMIN)
        self.assertEqual(await self.holat(sorov), Holat.EXPIRED)
        self.assertIn("muddati o'tgan", self.alert().text)

    # --- muddat ---

    async def test_muddati_otgan_sorov_yopiladi(self):
        otgan = timezone.now() - timedelta(minutes=1)
        kutgan = await self.sorov(expires_at=otgan)
        adminda = await self.sorov(Holat.WAITING_SUPERADMIN, message_id=11, expires_at=otgan)
        yangi = await self.sorov(message_id=12)
        self.assertEqual(await muddati_otganlarni_yop(self.bot), 2)
        self.assertEqual(await self.holat(kutgan), Holat.EXPIRED)
        self.assertEqual(await self.holat(adminda), Holat.EXPIRED)
        self.assertEqual(await self.holat(yangi), Holat.WAITING_SENDER)
        # Guruhdagi xabar faqat yuboruvchi javobini kutgan so'rovda bor edi.
        [ochirish] = self.turi(DeleteMessage)
        self.assertEqual((ochirish.chat_id, ochirish.message_id), (GURUH, 77))
        self.guruhga_yozilmadi()

    # --- tarix ---

    async def test_tarix_faqat_oziniki_super_admin_hammaniki(self):
        await self.sorov(Holat.REJECTED, message_id=1)
        await self.sorov(Holat.EXPIRED, message_id=2)
        await self.sorov(Holat.APPROVED, message_id=3)
        await self.sorov(Holat.REJECTED, sender=self.vali, message_id=4)

        await self.matn(YUBORUVCHI, "Tarix")
        [javob] = self.turi(SendMessage)
        self.assertEqual(len(javob.reply_markup.inline_keyboard), 2)

        self.session.sorovlar.clear()
        await self.matn(ADMIN, "/tarix")
        [javob] = self.turi(SendMessage)
        self.assertEqual(len(javob.reply_markup.inline_keyboard), 3)
        self.assertIn("Vali", javob.text)

    async def test_bosh_tarix(self):
        await self.matn(YUBORUVCHI, "Tarix")
        [javob] = self.turi(SendMessage)
        self.assertIn("yo'q", javob.text)

    async def test_qayta_qoshish_ha(self):
        sorov = await self.sorov(Holat.REJECTED)
        await self.bos(YUBORUVCHI, QAYTA, sorov.pk, chat_id=YUBORUVCHI)
        [savol] = self.turi(SendPhoto)
        self.assertEqual(savol.chat_id, YUBORUVCHI)
        self.assertIn("qayta ishlaymi", savol.caption)

        await self.bos(YUBORUVCHI, QAYTA_HA, sorov.pk, chat_id=YUBORUVCHI)
        self.assertEqual(await self.holat(sorov), Holat.APPROVED)
        self.assertEqual(sorov.decided_by_id, self.ali.pk)

    async def test_qayta_qoshish_yoq_tarixda_qoldiradi(self):
        sorov = await self.sorov(Holat.EXPIRED)
        await self.bos(YUBORUVCHI, QAYTA_YOQ, sorov.pk, chat_id=YUBORUVCHI)
        self.assertEqual(await self.holat(sorov), Holat.EXPIRED)
        # Super adminga hech narsa bormaydi.
        self.assertFalse([m for m in self.session.sorovlar if getattr(m, "chat_id", None) == ADMIN])

    async def test_super_admin_qayta_qoshsa_yuboruvchidan_soraladi(self):
        sorov = await self.sorov(Holat.REJECTED)
        await self.bos(ADMIN, QAYTA, sorov.pk, chat_id=ADMIN)
        [savol] = self.turi(SendPhoto)
        self.assertEqual(savol.chat_id, YUBORUVCHI)
        # Javobni faqat yuboruvchi bera oladi.
        await self.bos(ADMIN, QAYTA_HA, sorov.pk, chat_id=ADMIN)
        self.assertEqual(await self.holat(sorov), Holat.REJECTED)

    async def test_begona_sorovni_qayta_qosha_olmaydi(self):
        sorov = await self.sorov(Holat.REJECTED)
        await self.bos(BOSHQA, QAYTA, sorov.pk, chat_id=BOSHQA)
        self.assertFalse(self.turi(SendPhoto))

    # --- qayta ishlashga yuborish ---

    async def nakladnoy(self):
        return await Invoice.objects.select_related("created_by").prefetch_related("files").aget()

    async def test_ha_rasmni_saqlab_navbatga_qoyadi(self):
        self.session.fayl = b"jpeg baytlari"
        sorov = await self.sorov()
        await self.bos(YUBORUVCHI, HA, sorov.pk)
        invoice = await self.nakladnoy()
        self.assertEqual(invoice.status, Invoice.Status.PROCESSING)
        self.assertEqual((invoice.created_by, invoice.photo_request_id), (self.ali, sorov.pk))
        [fayl] = invoice.files.all()
        self.assertEqual(fayl.telegram_file_id, "f10")
        self.assertEqual(await sync_to_async(fayl.file.read)(), b"jpeg baytlari")
        self.navbat.delay.assert_called_once_with(invoice.pk)

    async def test_albomning_hamma_rasmi_saqlanadi(self):
        sorov = await self.sorov(telegram_file_ids=["f1", "f2", "f3"])
        await self.bos(YUBORUVCHI, HA, sorov.pk)
        invoice = await self.nakladnoy()
        self.assertEqual([f.telegram_file_id for f in invoice.files.all()], ["f1", "f2", "f3"])

    async def test_super_admin_qabul_qilsa_nakladnoy_yuboruvchiniki(self):
        sorov = await self.sorov(Holat.WAITING_SUPERADMIN)
        await self.bos(ADMIN, QABUL, sorov.pk, chat_id=ADMIN)
        invoice = await self.nakladnoy()
        self.assertEqual(invoice.created_by, self.ali)
        self.navbat.delay.assert_called_once()

    async def test_rad_etilsa_rasm_saqlanmaydi(self):
        sorov = await self.sorov(Holat.WAITING_SUPERADMIN)
        await self.bos(ADMIN, RAD, sorov.pk, chat_id=ADMIN)
        self.assertFalse(await Invoice.objects.aexists())
        self.navbat.delay.assert_not_called()

    async def test_yuklab_bolmasa_yuboruvchiga_aytiladi(self):
        sorov = await self.sorov()
        with patch("bot.qayta_ishlash.rasmni_yukla", side_effect=TelegramNetworkError(method=None, message="timeout")):
            await self.bos(YUBORUVCHI, HA, sorov.pk)
        self.assertFalse(await Invoice.objects.aexists())
        oxirgi = self.turi(SendMessage)[-1]
        self.assertEqual(oxirgi.chat_id, YUBORUVCHI)
        self.assertIn("yuklab bo'lmadi", oxirgi.text)
        self.guruhga_yozilmadi()
