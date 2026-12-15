# /// script
# requires-python = ">=3.12"
# dependencies = ["anthropic>=1", "pillow", "pydantic>=2"]
# ///
"""Nakladnoylar qanchalik aniq o'qilishini haqiqiy rasmlarda sinaydi.

Bot ishlatadigan kodning o'zi (invoices/oqish) chaqiriladi: Haiku, arifmetika mos kelmasa Sonnet.
Ishlatish: uv run --env-file .env sinov/haiku_sinov.py [papka]
"""

import argparse
import json
import sys
from pathlib import Path

import anthropic

PAPKA = Path(__file__).parent
sys.path.insert(0, str(PAPKA.parent))  # invoices.oqish Django'siz import qilinadi

from invoices.oqish.claude import oqi  # noqa: E402
from invoices.oqish.rasm import tayyorla  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("papka", nargs="?", type=Path, default=PAPKA / "rasmlar")
    args = p.parse_args()

    rasmlar = sorted(f for f in args.papka.glob("*") if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
    if not rasmlar:
        sys.exit(f"{args.papka} papkasida rasm topilmadi")

    chiqish = PAPKA / "natijalar"
    chiqish.mkdir(exist_ok=True)
    client = anthropic.Anthropic()
    haiku_togri = sonnet_togri = 0
    jami_narx = 0.0

    for yol in rasmlar:
        rasm, ogohlantirishlar = tayyorla(yol.read_bytes())
        try:
            urinishlar = oqi(client, [rasm])
        except anthropic.AuthenticationError:
            sys.exit("API kaliti noto'g'ri. .env dagi ANTHROPIC_API_KEY ni tekshiring.")
        except anthropic.APIStatusError as e:
            sys.exit(f"{yol.name}: API xatosi {e.status_code}: {e.message}")
        except anthropic.APIConnectionError:
            sys.exit("Claude API ga ulanib bo'lmadi. Internetni tekshiring.")

        natija = [
            {
                "model": u.model,
                "malumot": u.malumot and u.malumot.model_dump(),
                "xatolar": u.xatolar,
                "narx_usd": u.narx_usd,
            }
            for u in urinishlar
        ]
        (chiqish / f"{yol.name}.json").write_text(json.dumps(natija, ensure_ascii=False, indent=2), encoding="utf-8")
        jami_narx += sum(u.narx_usd for u in urinishlar)
        if urinishlar[0].togri:
            haiku_togri += 1
            holat = "HAIKU OK"
        elif urinishlar[-1].togri:
            sonnet_togri += 1
            holat = "SONNET OK"
        else:
            holat = "XATO"
        burilish = urinishlar[0].malumot.rotations if urinishlar[0].malumot else []
        qoshimcha = ", ".join(ogohlantirishlar + ([f"burilgan {burilish}"] if any(burilish) else []))
        print(f"{holat:10} {yol.name}" + (f"  ({qoshimcha})" if qoshimcha else ""))
        for xato in urinishlar[-1].xatolar:
            print(f"           - {xato}")

    n = len(rasmlar)
    print(f"\nJami: {n} ta rasm")
    print(f"Haiku arifmetikasi to'g'ri: {haiku_togri}/{n}")
    print(f"Sonnet tuzatgani: {sonnet_togri}, xato qolgani: {n - haiku_togri - sonnet_togri}")
    print(f"Narx: ${jami_narx:.4f} (bitta rasmga o'rtacha ${jami_narx / n:.4f})")
    print(f"Batafsil: {chiqish}")


if __name__ == "__main__":
    main()
