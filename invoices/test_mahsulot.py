import io
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from PIL import Image
from pydantic import ValidationError

from .oqish import mahsulot
from .oqish.mahsulot import MahsulotRasmi


def rasm(olcham=(3000, 2000)) -> bytes:
    bufer = io.BytesIO()
    Image.new("RGB", olcham, "white").save(bufer, "PNG")
    return bufer.getvalue()


def klient(natija):
    javob = SimpleNamespace(parsed_output=natija)
    return SimpleNamespace(messages=SimpleNamespace(parse=AsyncMock(return_value=javob)))


class MahsulotRasmiTest(IsolatedAsyncioTestCase):
    def test_kichraytir(self):
        with Image.open(io.BytesIO(mahsulot.kichraytir(rasm()))) as natija:
            self.assertEqual((natija.format, natija.size), ("JPEG", (1024, 683)))

    async def test_sozlar_tozalanadi_va_prompt(self):
        k = klient(MahsulotRasmi(is_product=True, search_terms=[" Брекфаст ", "", "Брекфаст", "чай  чёрный"]))
        natija = await mahsulot.aniqla(k, b"jpeg", ["Choy", "Un"], izoh="qora choy")
        self.assertEqual(natija.search_terms, ["Брекфаст", "чай чёрный"])
        prompt = k.messages.parse.call_args.kwargs["messages"][0]["content"][1]["text"]
        self.assertIn("Do'kondagi kategoriyalar: Choy, Un", prompt)
        self.assertIn("izoh: qora choy", prompt)

    async def test_javob_sxemaga_mos_kelmasa_none(self):
        k = klient(None)
        k.messages.parse.side_effect = ValidationError.from_exception_data("x", [])
        self.assertIsNone(await mahsulot.aniqla(k, b"jpeg"))
