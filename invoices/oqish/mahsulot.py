"""Mahsulot rasmidan qidiruv so'zlarini olish (rasm bilan qidiruv).

Xodim tovar yoki qadoq rasmini yuboradi, Haiku undan nakladnoylarda qanday yozilishi mumkin
bo'lgan qisqa qidiruv so'zlarini chiqaradi. Qidiruvning o'zi oddiy matnli qidiruv (invoices.qidiruv).
Nakladnoylar ko'pincha ruscha kirillda yoziladi, qadoqda esa lotin yoki inglizcha bo'ladi:
shuning uchun model so'zlarni nakladnoydagi shaklda ham beradi ("Breakfast" -> "Брекфаст").
"""

import base64
import io

import anthropic
from PIL import Image, ImageOps
from pydantic import BaseModel, Field, ValidationError

from .claude import HAIKU
from .rasm import jpeg

MAX_TOMON = 1024  # mahsulotni tanish uchun yetarli, tokenni tejaydi
SOZLAR_SONI = 5

PROMPT = """Rasmda do'kondagi tovar yoki uning qadog'i bor. Do'kon bazasida tovarlar yetkazib
beruvchining nakladnoyidagidek yozilgan, odatda ruscha kirillda ("100гр Брекфаст", "Мука 1 сорт"),
ba'zan o'zbekcha.

- is_product: rasmda tanib bo'ladigan tovar bo'lsa true. Hujjat, odam, manzara bo'lsa false.
- description: tovar nima ekanini o'zbekcha (lotin) qisqa yoz: brend, turi, hajmi.
- search_terms: nakladnoydan shu tovarni topish uchun 1-5 ta qisqa qidiruv so'zi, eng aniqdan
  umumiyga. Har biri 1-2 so'z. Brendni nakladnoyda yoziladigan ruscha kirill shaklida ber
  (Breakfast -> Брекфаст, Coca-Cola -> Кока-кола), kerak bo'lsa asl yozuvida ham.
  Oxirida tovar turini ruscha yoz (чай, мука, сахар). Gramm va litrni qo'shma.
- category: tovar kategoriyasi o'zbekcha (lotin), masalan "Choy", "Un", "Ichimliklar"."""

KATEGORIYALAR = "\n- Do'kondagi kategoriyalar: {}. category ni avval shulardan tanla."


class MahsulotRasmi(BaseModel):
    is_product: bool
    description: str = ""
    search_terms: list[str] = Field(default_factory=list)
    category: str = ""


def kichraytir(xom: bytes) -> bytes:
    with Image.open(io.BytesIO(xom)) as asl:
        rasm = ImageOps.exif_transpose(asl).convert("RGB")
    rasm.thumbnail((MAX_TOMON, MAX_TOMON))
    return jpeg(rasm)


async def aniqla(
    client: anthropic.AsyncAnthropic, rasm: bytes, kategoriyalar: list[str] = (), izoh: str = ""
) -> MahsulotRasmi | None:
    """Kichraytirilgan JPEG dan qidiruv so'zlari. Javob olinmasa None; API xatolari tashqariga chiqadi."""
    prompt = PROMPT
    if kategoriyalar:
        prompt += KATEGORIYALAR.format(", ".join(kategoriyalar))
    if izoh:
        prompt += f"\n- Xodim rasmga yozgan izoh: {izoh}"
    try:
        javob = await client.messages.parse(
            model=HAIKU,
            max_tokens=1024,
            output_config={"effort": "low"},
            output_format=MahsulotRasmi,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": base64.standard_b64encode(rasm).decode(),
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
        )
    except ValidationError:
        return None
    natija = javob.parsed_output
    if natija is not None:
        sozlar = [" ".join(s.split()) for s in natija.search_terms]
        natija.search_terms = list(dict.fromkeys(s for s in sozlar if s))[:SOZLAR_SONI]
    return natija
