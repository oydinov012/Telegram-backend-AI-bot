"""Kirill va lotin yozuvini qidiruv uchun bitta ko'rinishga keltirish.

Rasmdagi nom ko'pincha ruscha kirillda ("Брекфаст"), xodim esa lotinda ("Brekfast") qidiradi,
yoki aksincha. skelet() ikkalasini ham bir xil lotin "skelet"ga aylantiradi: harflar
o'girilgandan keyin bir xil talaffuzning turli yozilishlari birlashtiriladi
(x/h/kh, s/ts/c, y/i/j, q/k, o'/o, qo'sh harflar). Natija faqat solishtirish uchun,
foydalanuvchiga ko'rsatilmaydi.
"""

import re

KIRILL = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z",
    "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h", "і": "i", "ї": "i", "є": "e",
}  # fmt: skip

# "ch" va "sh" keyingi almashtirishlarda buzilmasligi uchun vaqtincha shu belgilarga o'tadi.
_CH, _SH = "", ""
_ALMASHTIRISH = [
    ("kh", "x"), ("zh", "j"), ("ts", "s"), ("ph", "f"),
    ("h", "x"), ("q", "k"), ("w", "v"), ("y", "i"),
]  # fmt: skip


def skelet(matn: str) -> str:
    s = "".join(KIRILL.get(harf, harf) for harf in matn.casefold())
    s = re.sub(r"[ʻʼ‘’`´']", "", s)  # o'/g' -> o/g
    s = s.replace("ch", _CH).replace("sh", _SH)
    s = re.sub(r"c(?=[eiy])", "s", s).replace("c", "k")  # ceylon -> seylon, cola -> kola
    for eski, yangi in _ALMASHTIRISH:
        s = s.replace(eski, yangi)
    s = re.sub(r"(?<![a-z])ie", "e", s)  # so'z boshidagi "ye": yevro / евро
    s = re.sub(r"([a-z])\1+", r"\1", s)  # qo'sh harflar: "kassa" / "каса"; raqamlarga tegilmaydi
    s = s.replace(_CH, "ch").replace(_SH, "sh")
    return " ".join(s.split())


def skelet_maydonlari(obj, update_fields, juftlar: dict[str, str]):
    """save() ichida chaqiriladi: {manba maydon: skelet maydon} bo'yicha skeletni yangilaydi.

    update_fields berilgan bo'lsa va unda manba maydon bo'lsa, skelet maydon ham qo'shiladi.
    Yangilangan update_fields ni qaytaradi.
    """
    for manba, maqsad in juftlar.items():
        setattr(obj, maqsad, skelet(getattr(obj, manba) or ""))
        if update_fields is not None and manba in update_fields:
            update_fields = {*update_fields, maqsad}
    return update_fields
