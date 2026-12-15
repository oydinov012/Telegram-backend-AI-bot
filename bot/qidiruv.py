"""Shaxsiy chatdagi "Qidiruv": nakladnoylardan mahsulot, yetkazib beruvchi yoki raqam bo'yicha topish.

"Qidiruv" tugmasi faqat nimani yozish kerakligini aytadi. Shaxsiy chatga yozilgan boshqa har qanday
oddiy matn qidiruv so'rovi deb olinadi, shuning uchun bu router eng oxirida ulanadi.
"""

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.types import Message
from asgiref.sync import sync_to_async

from invoices import qidiruv
from invoices.models import InvoiceItem
from users.models import User

from .matn import escape
from .natija import summa

router = Router()
router.message.filter(F.chat.type == ChatType.PRIVATE)

QIDIRUV = "Qidiruv"
YORDAM = (
    "Mahsulot nomi, yetkazib beruvchi yoki nakladnoy raqamini yozing.\n"
    "Masalan: <i>un</i>, <i>shakar 50</i> yoki <i>56577</i>.\n\n"
    "Nom rasmda qanday yozilgan bo'lsa, shunday qidiriladi (kirill yoki lotin)."
)


@router.message(F.text == QIDIRUV)
async def qidiruv_tugmasi(message: Message) -> None:
    await message.answer(YORDAM)


@router.message(Command("qidir"))
async def qidir_buyrugi(message: Message, user: User, command: CommandObject) -> None:
    """/qidir un — tugmasiz, bitta xabarda qidirish. So'zsiz /qidir yordamni ko'rsatadi."""
    if not command.args:
        await message.answer(YORDAM)
        return
    await natijani_yubor(message, user, command.args)


# StateFilter(None): keyinchalik tahrirlash kabi biror qiymat kutilayotganda matn qidiruvga ketmaydi.
@router.message(F.text, ~F.text.startswith("/"), StateFilter(None))
async def matnli_qidiruv(message: Message, user: User) -> None:
    await natijani_yubor(message, user, message.text)


async def natijani_yubor(message: Message, user: User, matn: str) -> None:
    topilganlar = await sync_to_async(qidiruv.qidir)(user, matn)
    if not topilganlar:
        await message.answer(f"«{escape(matn)}» bo'yicha hech narsa topilmadi.\n\n{YORDAM}")
        return
    sarlavha = f"<b>«{escape(matn)}» bo'yicha {len(topilganlar)} ta natija</b> (eng yangilari)"
    qatorlar = [f"{i}. {natija_qatori(q)}" for i, q in enumerate(topilganlar, 1)]
    await message.answer("\n\n".join([sarlavha, *qatorlar]))


def natija_qatori(q: InvoiceItem) -> str:
    """Un 1-nav — 350 000 / qop (bonus)
    Do'stlik MChJ · 14.12.2026 · nakladnoy #12, tasdiq kutilmoqda"""
    narx = summa(q.unit_price) + (f" / {escape(q.unit)}" if q.unit else "")
    nom = f"<b>{escape(q.raw_name)}</b> — {narx}" + (" (bonus)" if q.is_bonus else "")
    n = q.invoice
    yetkazuvchi = escape(n.supplier.name) if n.supplier else "yetkazib beruvchi noma'lum"
    sana = n.invoice_date.strftime("%d.%m.%Y") if n.invoice_date else "sanasiz"
    return f"{nom}\n{yetkazuvchi} · {sana} · nakladnoy #{n.pk}, {n.get_status_display()}"
