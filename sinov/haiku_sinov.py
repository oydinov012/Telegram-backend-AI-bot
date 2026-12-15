# /// script
# requires-python = ">=3.12"
# dependencies = ["anthropic>=1", "pillow", "pydantic>=2"]
# ///
"""Claude Haiku 5.5 nakladnoylarni qanchalik aniq o'qishini sinaydi.

Arifmetika to'g'ri chiqmagan nakladnoy bir marta Sonnet 5.5 bilan qayta o'qiladi.
Ishlatish: uv run --env-file .env sinov/haiku_sinov.py
"""

import argparse
import base64
import io
import json
import sys
from pathlib import Path

import anthropic
from PIL import Image, ImageOps
from pydantic import ValidationError

from tekshiruv import Nakladnoy, narxni_tikla, tekshir

PAPKA = Path(__file__).parent
HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"
NARX = {HAIKU: (0.10, 0.50), SONNET: (2.00, 10.00)}  # 1M token uchun $, kirish va chiqish
MAX_TOMON = 2576  # modellar ko'radigan eng katta o'lcham

PROMPT = """Rasmda do'konga kelgan tovar hujjati bor: nakladnoy, yuk xati yoki kassa cheki.
Yozuvlar rus, o'zbek (lotin yoki kirill) tilida bo'lishi mumkin. Rasm yon tomonga burilgan bo'lishi mumkin.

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


def rasmni_tayyorla(yol: Path) -> str:
    with Image.open(yol) as asl:
        rasm = ImageOps.exif_transpose(asl).convert("RGB")
    rasm.thumbnail((MAX_TOMON, MAX_TOMON))
    bufer = io.BytesIO()
    rasm.save(bufer, "JPEG", quality=90)
    return base64.standard_b64encode(bufer.getvalue()).decode()


def oqi(client: anthropic.Anthropic, model: str, rasm: str) -> dict:
    natija = {"model": model, "malumot": None, "xatolar": [], "narx_usd": 0.0}
    try:
        javob = client.messages.parse(
            model=model,
            max_tokens=16000,
            output_config={"effort": "medium"},
            output_format=Nakladnoy,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": rasm}},
                    {"type": "text", "text": PROMPT},
                ],
            }],
        )
    except ValidationError:
        natija["xatolar"] = ["javob sxemaga mos kelmadi yoki oxirigacha yozilmadi"]
        return natija

    kirish, chiqish = javob.usage.input_tokens, javob.usage.output_tokens
    narx_kirish, narx_chiqish = NARX[model]
    natija["tokenlar"] = {"kirish": kirish, "chiqish": chiqish}
    natija["narx_usd"] = (kirish * narx_kirish + chiqish * narx_chiqish) / 1_000_000
    if javob.parsed_output is None:
        natija["xatolar"] = [f"javob olinmadi (stop_reason: {javob.stop_reason})"]
        return natija
    malumot = narxni_tikla(javob.parsed_output)
    natija["malumot"] = malumot.model_dump()
    natija["xatolar"] = tekshir(malumot)
    return natija


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("papka", nargs="?", type=Path, default=PAPKA / "rasmlar")
    args = p.parse_args()

    rasmlar = sorted(
        f for f in args.papka.glob("*") if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )
    if not rasmlar:
        sys.exit(f"{args.papka} papkasida rasm topilmadi")

    chiqish = PAPKA / "natijalar"
    chiqish.mkdir(exist_ok=True)
    client = anthropic.Anthropic()
    haiku_togri = sonnet_togri = 0
    jami_narx = 0.0

    for yol in rasmlar:
        try:
            rasm = rasmni_tayyorla(yol)
            urinishlar = [oqi(client, HAIKU, rasm)]
            if urinishlar[0]["xatolar"]:
                urinishlar.append(oqi(client, SONNET, rasm))
        except anthropic.AuthenticationError:
            sys.exit("API kaliti noto'g'ri. .env dagi ANTHROPIC_API_KEY ni tekshiring.")
        except anthropic.APIStatusError as e:
            sys.exit(f"{yol.name}: API xatosi {e.status_code}: {e.message}")
        except anthropic.APIConnectionError:
            sys.exit("Claude API ga ulanib bo'lmadi. Internetni tekshiring.")

        (chiqish / f"{yol.name}.json").write_text(
            json.dumps(urinishlar, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        jami_narx += sum(u["narx_usd"] for u in urinishlar)
        if not urinishlar[0]["xatolar"]:
            haiku_togri += 1
            holat = "HAIKU OK"
        elif not urinishlar[-1]["xatolar"]:
            sonnet_togri += 1
            holat = "SONNET OK"
        else:
            holat = "XATO"
        print(f"{holat:10} {yol.name}")
        for xato in urinishlar[-1]["xatolar"]:
            print(f"           - {xato}")

    n = len(rasmlar)
    print(f"\nJami: {n} ta rasm")
    print(f"Haiku arifmetikasi to'g'ri: {haiku_togri}/{n}")
    print(f"Sonnet tuzatgani: {sonnet_togri}, xato qolgani: {n - haiku_togri - sonnet_togri}")
    print(f"Narx: ${jami_narx:.4f} (bitta rasmga o'rtacha ${jami_narx / n:.4f})")
    print(f"Batafsil: {chiqish}")


if __name__ == "__main__":
    main()
