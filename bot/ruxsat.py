"""Guruhdagi rasm uchun ruxsat oqimi.

1. Ro'yxatdagi guruhga rasm kelsa, bot uning tagida "Bu rasmni qayta ishlaymi?" deb so'raydi.
2. "Ha" ni faqat yuboruvchi bosa oladi: rasm qabul qilinadi, so'rov xabari jimgina o'chiriladi.
3. "Yo'q": so'rov super adminning shaxsiy chatiga boradi, u qabul qiladi yoki rad etadi.
4. Rad etilgan va muddati o'tgan so'rovni tarixdan qayta qo'shish mumkin.

Guruhga botning so'rov xabaridan boshqa hech narsa yozilmaydi: barcha javoblar
tugma ustidagi qisqa oyna (callback answer) yoki shaxsiy chat orqali beriladi.
Yagona istisno: qo'lda yozilgan nakladnoy tagida "qayta ishlanmoqda" xabari (invoices.tasks).
"""

import logging

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InputMediaPhoto, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from asgiref.sync import sync_to_async
from django.utils import timezone

from chats import services
from chats.models import Chat, PhotoRequest
from users.models import User

from .callbacks import HA, QABUL, QAYTA, QAYTA_HA, QAYTA_YOQ, RAD, YOQ, SorovCB
from .matn import escape
from .qayta_ishlash import qayta_ishlashga_yubor

logger = logging.getLogger(__name__)
router = Router()
Holat = PhotoRequest.Status

HAL_QILINGAN = "Bu so'rov allaqachon hal qilingan."


def tugmalar(sorov_id: int, *juftlar: tuple[str, str]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for matn, amal in juftlar:
        kb.button(text=matn, callback_data=SorovCB(amal=amal, id=sorov_id))
    return kb.as_markup()


def vaqt(sorov: PhotoRequest) -> str:
    return timezone.localtime(sorov.created_at).strftime("%d.%m.%Y %H:%M")


async def sorovni_ol(sorov_id: int) -> PhotoRequest | None:
    return await PhotoRequest.objects.select_related("chat", "sender").filter(pk=sorov_id).afirst()


async def rasmlarni_yubor(bot: Bot, chat_id: int, sorov: PhotoRequest, matn: str, markup: InlineKeyboardMarkup) -> None:
    """Rasm(lar) nusxasini tugmalar bilan yuboradi. Albomga tugma qo'yib bo'lmaydi, ular alohida xabarda."""
    fayllar = sorov.telegram_file_ids
    if len(fayllar) == 1:
        await bot.send_photo(chat_id, fayllar[0], caption=matn, reply_markup=markup)
        return
    await bot.send_media_group(chat_id, [InputMediaPhoto(media=f) for f in fayllar[:10]])
    await bot.send_message(chat_id, matn, reply_markup=markup)


async def sorov_xabarini_ochir(bot: Bot, sorov: PhotoRequest) -> None:
    if not sorov.prompt_message_id:
        return
    try:
        await bot.delete_message(sorov.chat.telegram_id, sorov.prompt_message_id)
    except TelegramBadRequest:
        # Xabarni kimdir o'chirib yuborgan yoki 48 soatdan oshgan: guruhga baribir yozmaymiz.
        logger.info("So'rov #%s xabarini o'chirib bo'lmadi", sorov.pk)


# --- Guruh -------------------------------------------------------------------


@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}), F.photo)
async def guruhdagi_rasm(message: Message, user: User, bot: Bot) -> None:
    chat = await Chat.objects.filter(telegram_id=message.chat.id, is_active=True).afirst()
    if chat is None:
        logger.info("Ro'yxatda yo'q guruh: %s", message.chat.id)
        return
    sorov, yangi = await sync_to_async(services.sorov_yarat)(
        chat, user, message.message_id, message.photo[-1].file_id, message.media_group_id or ""
    )
    if not yangi:
        return  # Albomning keyingi rasmi: so'rov bitta.
    javob = await message.reply("Bu rasmni qayta ishlaymi?", reply_markup=tugmalar(sorov.pk, ("Ha", HA), ("Yo'q", YOQ)))
    await PhotoRequest.objects.filter(pk=sorov.pk).aupdate(prompt_message_id=javob.message_id)


@router.callback_query(SorovCB.filter(F.amal.in_({HA, YOQ})))
async def yuboruvchi_javobi(query: CallbackQuery, callback_data: SorovCB, user: User, bot: Bot) -> None:
    sorov = await sorovni_ol(callback_data.id)
    if sorov is None or sorov.status != Holat.WAITING_SENDER:
        await query.answer(HAL_QILINGAN)
        return
    if sorov.sender_id != user.pk:
        await query.answer("Bu savolga faqat rasmni yuborgan odam javob beradi.", show_alert=True)
        return
    if callback_data.amal == HA:
        await ha_bosildi(query, sorov, user, bot)
    else:
        await yoq_bosildi(query, sorov, bot)


async def ha_bosildi(query: CallbackQuery, sorov: PhotoRequest, user: User, bot: Bot) -> None:
    if not await sync_to_async(services.holatni_ozgartir)(sorov.pk, [Holat.WAITING_SENDER], Holat.APPROVED, user):
        await query.answer(HAL_QILINGAN)
        return
    try:
        await bot.send_message(
            user.telegram_id,
            f'"{escape(sorov.chat.title)}" guruhiga yuborgan rasmingiz qabul qilindi. Natija shu yerga keladi.',
        )
    except TelegramForbiddenError:
        # Foydalanuvchi botni Start qilmagan: shaxsiy chatga yozib bo'lmaydi. So'rov kutishda qoladi.
        await sync_to_async(services.holatni_ozgartir)(sorov.pk, [Holat.APPROVED], Holat.WAITING_SENDER)
        me = await bot.me()
        await query.answer(
            f'Avval botni ishga tushiring: @{me.username} ni ochib Start bosing, keyin yana "Ha" ni bosing.',
            show_alert=True,
        )
        return
    await query.answer()
    await sorov_xabarini_ochir(bot, sorov)
    await qayta_ishlashga_yubor(bot, sorov)


async def yoq_bosildi(query: CallbackQuery, sorov: PhotoRequest, bot: Bot) -> None:
    if not await sync_to_async(services.holatni_ozgartir)(sorov.pk, [Holat.WAITING_SENDER], Holat.WAITING_SUPERADMIN):
        await query.answer(HAL_QILINGAN)
        return
    await query.answer("So'rov super adminga yuborildi.")
    await sorov_xabarini_ochir(bot, sorov)

    matn = (
        "<b>Rasmni qayta ishlash so'rovi</b>\n"
        f"Yuboruvchi: {escape(str(sorov.sender))}\n"
        f"Guruh: {escape(sorov.chat.title)}\n"
        f"Yuborilgan: {vaqt(sorov)}\n\n"
        'Yuboruvchi "Yo\'q" ni tanladi.'
    )
    markup = tugmalar(sorov.pk, ("Qayta ishlash", QABUL), ("Rad etish", RAD))
    adminlar = await sync_to_async(services.super_adminlar)()
    yetkazildi = False
    for admin in adminlar:
        try:
            await rasmlarni_yubor(bot, admin.telegram_id, sorov, matn, markup)
            yetkazildi = True
        except (TelegramForbiddenError, TelegramBadRequest):
            logger.warning("Super admin %s ga so'rov #%s yetmadi (botni Start qilmagan)", admin.pk, sorov.pk)
    if not yetkazildi:
        logger.warning("So'rov #%s hech bir super adminga yetmadi, muddati o'tib yopiladi", sorov.pk)


# --- Super admin -------------------------------------------------------------


@router.callback_query(SorovCB.filter(F.amal.in_({QABUL, RAD})))
async def super_admin_qarori(query: CallbackQuery, callback_data: SorovCB, user: User, bot: Bot) -> None:
    if not user.is_superadmin:
        await query.answer("Bu tugma faqat super admin uchun.", show_alert=True)
        return
    sorov = await sorovni_ol(callback_data.id)
    if sorov is None:
        await query.answer(HAL_QILINGAN)
        return
    qabul = callback_data.amal == QABUL
    yangi = Holat.APPROVED if qabul else Holat.REJECTED
    if not await sync_to_async(services.holatni_ozgartir)(sorov.pk, [Holat.WAITING_SUPERADMIN], yangi, user):
        await sorovni_ol_va_hal_qilinganini_ayt(query, sorov.pk)
        return

    await query.answer()
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.reply("Qayta ishlashga qabul qilindi." if qabul else "Rad etildi.")

    ruxsat = (
        "qayta ishlashga qabul qilindi. Natija shu yerga keladi."
        if qabul
        else ("rad etildi va saqlanmadi. Uni \"Tarix\" dagi saqlanmaganlar ro'yxatidan qayta qo'shishingiz mumkin.")
    )
    try:
        await bot.send_message(
            sorov.sender.telegram_id,
            f'"{escape(sorov.chat.title)}" guruhiga {vaqt(sorov)} da yuborgan rasmingiz {ruxsat}',
        )
    except TelegramForbiddenError:
        logger.info("Yuboruvchi %s botni Start qilmagan, qaror haqida xabar yetmadi", sorov.sender_id)
    if qabul:
        await qayta_ishlashga_yubor(bot, sorov)


async def sorovni_ol_va_hal_qilinganini_ayt(query: CallbackQuery, sorov_id: int) -> None:
    sorov = await sorovni_ol(sorov_id)
    await query.answer(f"{HAL_QILINGAN} Holati: {sorov.get_status_display()}.", show_alert=True)
    await query.message.edit_reply_markup(reply_markup=None)


# --- Tarixdan qayta qo'shish -------------------------------------------------


@router.callback_query(SorovCB.filter(F.amal == QAYTA))
async def qayta_qoshish(query: CallbackQuery, callback_data: SorovCB, user: User, bot: Bot) -> None:
    """Saqlanmagan so'rovni yuboruvchining o'ziga "Qayta ishlaymi?" deb qayta so'raydi."""
    sorov = await sorovni_ol(callback_data.id)
    if sorov is None or (sorov.sender_id != user.pk and not user.is_superadmin):
        await query.answer("Bu so'rov topilmadi.")
        return
    if sorov.status not in PhotoRequest.UNSAVED_STATUSES:
        await query.answer(HAL_QILINGAN)
        return
    matn = (
        f'"{escape(sorov.chat.title)}" guruhiga {vaqt(sorov)} da yuborilgan rasm '
        f"({sorov.get_status_display()}).\n\nBu rasmni qayta ishlaymi?"
    )
    try:
        await rasmlarni_yubor(
            bot, sorov.sender.telegram_id, sorov, matn, tugmalar(sorov.pk, ("Ha", QAYTA_HA), ("Yo'q", QAYTA_YOQ))
        )
    except TelegramForbiddenError:
        await query.answer("Yuboruvchi botni ishga tushirmagan, unga so'rov yuborib bo'lmadi.", show_alert=True)
        return
    await query.answer("So'rov yuboruvchiga yuborildi." if sorov.sender_id != user.pk else None)


@router.callback_query(SorovCB.filter(F.amal.in_({QAYTA_HA, QAYTA_YOQ})))
async def qayta_javob(query: CallbackQuery, callback_data: SorovCB, user: User, bot: Bot) -> None:
    sorov = await sorovni_ol(callback_data.id)
    if sorov is None or sorov.sender_id != user.pk:
        await query.answer("Bu so'rov topilmadi.")
        return
    await query.message.edit_reply_markup(reply_markup=None)
    if callback_data.amal == QAYTA_YOQ:
        # Super adminga hech narsa bormaydi, yozuv tarixda qoladi.
        await query.answer("Rasm tarixda qoldi.")
        return
    if not await sync_to_async(services.holatni_ozgartir)(
        sorov.pk, PhotoRequest.UNSAVED_STATUSES, Holat.APPROVED, user
    ):
        await query.answer(HAL_QILINGAN)
        return
    await query.answer()
    await query.message.answer("Rasm qayta ishlashga qabul qilindi. Natija shu yerga keladi.")
    await qayta_ishlashga_yubor(bot, sorov)
