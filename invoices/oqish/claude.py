"""Nakladnoyni Claude bilan o'qish: avval Haiku, arifmetika mos kelmasa bir marta Sonnet."""

import base64
from collections.abc import Sequence
from dataclasses import dataclass, field

import anthropic
from pydantic import ValidationError

from .rasm import burish
from .sxema import Nakladnoy
from .tekshiruv import narxni_tikla, tekshir

HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"
NARX = {HAIKU: (0.10, 0.50), SONNET: (2.00, 10.00)}  # 1M token uchun $: kirish, chiqish

PROMPT = """Rasmda do'konga kelgan tovar hujjati bor: nakladnoy, yuk xati yoki kassa cheki.
Bir nechta rasm bo'lsa, ular bitta hujjatning sahifalari.
Yozuvlar rus, o'zbek (lotin yoki kirill) tilida bo'lishi mumkin. Rasm burilgan bo'lishi mumkin:
rotations ga har bir rasm uchun matn to'g'ri turishi uchun soat mili bo'yicha burish burchagini yoz.

- Faqat rasmda yozilganini ko'chir. O'qib bo'lmagan yoki yo'q maydonga null yoz, taxmin qilma.
- Sonlarda bo'sh joy minglik ajratgich, vergul kasr belgisi: "5 416,66" bu 5416.66.
- line_total ni qatordan ko'chir, o'zing hisoblama.
- total: chegirmadan oldingi jami ("Всего", "Итого"). payable: to'lanadigan summa ("К оплате").
  Hujjatda bitta jami bo'lsa, uni total ga yoz va payable ni null qoldir.
- Qarz va qoldiq summalarini jami deb olma. Jamiga eski qarz ("ост.", "долг", "qarz") qo'shilgan
  bo'lsa, total ga qarz qo'shilmagan summani yoz.
- Qo'lda yozilgan ro'yxatlarda "10 x 12500" miqdor va narx: quantity=10, unit_price=12500,
  line_total=null. Miqdordan keyin bitta son bo'lsa, u narxmi yoki summami, jami bilan
  solishtirib aniqla: miqdor x son yig'indisi jamiga teng bo'lsa, u narx (unit_price).
- Har bir tovar qatorini alohida yoz, birortasini tashlab ketma.
- "Бонус", "акция", "bonus" bo'limidagi tekin tovarlarga is_bonus=true yoz.
- category_suggestion va description ni tovar nomiga qarab o'zbekcha (lotin) yoz."""

KATEGORIYALAR = """
- Do'kondagi kategoriyalar: {}. category_suggestion ni avval shulardan tanla,
  hech biri mos kelmasa yangisini yoz."""


@dataclass
class Urinish:
    """Bitta modelning bitta o'qishi."""

    model: str
    malumot: Nakladnoy | None = None
    xatolar: list[str] = field(default_factory=list)
    kirish_tokenlari: int = 0
    chiqish_tokenlari: int = 0

    @property
    def narx_usd(self) -> float:
        kirish, chiqish = NARX[self.model]
        return (self.kirish_tokenlari * kirish + self.chiqish_tokenlari * chiqish) / 1_000_000

    @property
    def togri(self) -> bool:
        return self.malumot is not None and not self.xatolar


def oqi(client: anthropic.Anthropic, rasmlar: list[bytes], kategoriyalar: Sequence[str] = ()) -> list[Urinish]:
    """Tayyorlangan JPEG rasmlarni o'qiydi va barcha urinishlarni qaytaradi; oxirgisi natija.

    Haiku arifmetikasi to'g'ri chiqsa, bitta urinish yetadi. Aks holda Sonnet bir marta
    qayta o'qiydi. Haiku rasm burilgan deb aytgan bo'lsa, Sonnet'ga to'g'rilangan rasm beriladi.
    API xatolari (tarmoq, limit) tashqariga chiqadi: ularni Celery qayta urinib ko'radi.
    """
    prompt = PROMPT
    if kategoriyalar:
        prompt += KATEGORIYALAR.format(", ".join(kategoriyalar))

    birinchi = _oqi(client, HAIKU, rasmlar, prompt)
    if birinchi.togri:
        return [birinchi]
    if birinchi.malumot and any(birinchi.malumot.rotations):
        burchaklar = birinchi.malumot.rotations + [0] * len(rasmlar)
        rasmlar = [burish(r, g) for r, g in zip(rasmlar, burchaklar)]
    return [birinchi, _oqi(client, SONNET, rasmlar, prompt)]


def _oqi(client: anthropic.Anthropic, model: str, rasmlar: list[bytes], prompt: str) -> Urinish:
    urinish = Urinish(model)
    kontent = [
        {
            "type": "image",
            "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.standard_b64encode(r).decode()},
        }
        for r in rasmlar
    ]
    try:
        javob = client.messages.parse(
            model=model,
            max_tokens=16000,
            output_config={"effort": "medium"},
            output_format=Nakladnoy,
            messages=[{"role": "user", "content": [*kontent, {"type": "text", "text": prompt}]}],
        )
    except ValidationError:
        urinish.xatolar = ["javob sxemaga mos kelmadi yoki oxirigacha yozilmadi"]
        return urinish

    urinish.kirish_tokenlari = javob.usage.input_tokens
    urinish.chiqish_tokenlari = javob.usage.output_tokens
    if javob.parsed_output is None:
        urinish.xatolar = [f"javob olinmadi (stop_reason: {javob.stop_reason})"]
        return urinish
    urinish.malumot = narxni_tikla(javob.parsed_output)
    urinish.xatolar = tekshir(urinish.malumot)
    return urinish
