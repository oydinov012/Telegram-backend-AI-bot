"""Claude qaytaradigan JSON sxemasi. Maydon nomlari inglizcha: model ularni yaxshiroq tushunadi."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field


def raqam(qiymat):
    """Matn ko'rinishidagi sonni songa aylantiradi: "1 250 000,50 сум" -> 1250000.5.

    Strukturali javobda sonlar odatda son bo'lib keladi, lekin model ba'zan rasmdagi
    yozuvni aynan ko'chiradi. Minglik ajratgich bo'sh joy yoki nuqta, kasr belgisi vergul bo'ladi.
    """
    if not isinstance(qiymat, str):
        return qiymat
    matn = re.sub(r"[^\d,.\-]", "", qiymat)  # bo'sh joy, "сум", "so'm" va h.k. tashlanadi
    if not re.search(r"\d", matn):
        return None
    if "," in matn and "." in matn:
        # Qaysi belgi oxirida kelsa, o'sha kasr belgisi: "1.250,50" yoki "1,250.50".
        kasr = "," if matn.rfind(",") > matn.rfind(".") else "."
        minglik = "." if kasr == "," else ","
        matn = matn.replace(minglik, "").replace(kasr, ".")
    elif matn.count(".") > 1:
        matn = matn.replace(".", "")  # "1.250.000"
    elif matn.count(",") > 1:
        matn = matn.replace(",", "")  # "1,250,000"
    else:
        matn = matn.replace(",", ".")
    return float(matn)


Son = Annotated[float | None, BeforeValidator(raqam)]


class Qator(BaseModel):
    code: str | None
    raw_name: str = Field(description="Tovar nomi, rasmda qanday yozilgan bo'lsa shunday")
    quantity: Son
    unit: str | None
    unit_price: Son
    discount_percent: Son
    discount_amount: Son
    line_total: Son = Field(description="Qatorda yozilgan summa, hisoblab topilmagan")
    category_suggestion: str | None
    description: str | None = Field(description="Turi, brendi, ta'mi/rangi, hajmi, uz/ru sinonimlari")
    is_bonus: bool = Field(False, description="Bonus/aksiya sifatida tekin berilgan tovar")


class Nakladnoy(BaseModel):
    rotations: list[Literal[0, 90, 180, 270]] = Field(
        default_factory=list,
        description="Har bir rasm uchun: matn to'g'ri turishi uchun soat mili bo'yicha burish burchagi",
    )
    supplier_name: str | None
    supplier_inn: str | None
    supplier_phone: str | None
    buyer_name: str | None
    buyer_inn: str | None
    invoice_number: str | None
    invoice_date: str | None = Field(description="YYYY-MM-DD")
    items: list[Qator]
    total: Son
    discount: Son
    vat: Son
    payable: Son
