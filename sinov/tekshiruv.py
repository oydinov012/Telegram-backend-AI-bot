"""O'qilgan nakladnoyning arifmetik tekshiruvi."""

from decimal import Decimal

from pydantic import BaseModel, Field

ANIQLIK = Decimal("1")  # so'm


class Qator(BaseModel):
    code: str | None
    raw_name: str = Field(description="Tovar nomi, rasmda qanday yozilgan bo'lsa shunday")
    quantity: float | None
    unit: str | None
    unit_price: float | None
    discount_percent: float | None
    discount_amount: float | None
    line_total: float | None = Field(description="Qatorda yozilgan summa, hisoblab topilmagan")
    category_suggestion: str | None
    description: str | None = Field(description="Turi, brendi, ta'mi/rangi, hajmi, uz/ru sinonimlari")
    is_bonus: bool = Field(False, description="Bonus/aksiya sifatida tekin berilgan tovar")


class Nakladnoy(BaseModel):
    supplier_name: str | None
    supplier_inn: str | None
    supplier_phone: str | None
    buyer_name: str | None
    buyer_inn: str | None
    invoice_number: str | None
    invoice_date: str | None = Field(description="YYYY-MM-DD")
    items: list[Qator]
    total: float | None
    discount: float | None
    vat: float | None
    payable: float | None


def _d(qiymat: float | None) -> Decimal:
    return Decimal(str(qiymat or 0))


def _teng(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= ANIQLIK


def narxni_tikla(n: Nakladnoy) -> Nakladnoy:
    """Qo'lda yozilgan "6 x 24.000" da 24.000 summa deb o'qilgan bo'lsa, uni narxga o'tkazadi.

    Faqat hamma qatorda narx yo'q bo'lib, miqdor x son yig'indisi jamiga teng chiqsa
    (oddiy yig'indi esa teng chiqmasa) o'zgartiradi. Boshqa holatda nakladnoy o'zgarmaydi.
    """
    qatorlar = [q for q in n.items if not q.is_bonus]
    if not qatorlar or any(
        q.unit_price is not None or q.quantity is None or q.line_total is None for q in qatorlar
    ):
        return n
    jamilar = [_d(x) for x in (n.total, n.payable) if x is not None]
    oddiy = sum((_d(q.line_total) for q in qatorlar), Decimal(0))
    kopaytma = sum((_d(q.quantity) * _d(q.line_total) for q in qatorlar), Decimal(0))
    if any(_teng(oddiy, j) for j in jamilar) or not any(_teng(kopaytma, j) for j in jamilar):
        return n
    for q in qatorlar:
        q.unit_price, q.line_total = q.line_total, None
    return n


def tekshir(n: Nakladnoy) -> list[str]:
    """Topilgan xatolar ro'yxatini qaytaradi. Bo'sh ro'yxat: arifmetika to'g'ri."""
    if not n.items:
        return ["birorta ham qator o'qilmadi"]

    xatolar = []
    summalar = []
    for i, q in enumerate(n.items, 1):
        if q.is_bonus:
            continue  # Bonus tovar tekin: jamiga kirmaydi, faqat omborga qo'shiladi.
        nom = f"{i}-qator ({q.raw_name})"
        if q.quantity is None:
            xatolar.append(f"{nom}: miqdor yo'q")
            continue
        if q.line_total is None and q.unit_price is None:
            xatolar.append(f"{nom}: narx ham, summa ham yo'q")
            continue
        if q.unit_price is None:
            # Narx yozilmagan: summa bor, tekshiradigan narsa yo'q.
            summalar.append(_d(q.line_total))
            continue

        yalpi = _d(q.quantity) * _d(q.unit_price)
        # Ba'zi nakladnoylarda summa chegirmadan oldin, ba'zilarida keyin yoziladi.
        mumkin = [
            yalpi,
            yalpi - _d(q.discount_amount),
            yalpi * (1 - _d(q.discount_percent) / 100),
        ]
        if q.line_total is None:
            # Qo'lda yozilgan qog'ozlarda ko'pincha faqat "10 x 12500" bo'ladi:
            # qator summasini o'zimiz hisoblaymiz, uni jami bilan solishtirish tekshiradi.
            summalar.append(mumkin[-1] if q.discount_percent else mumkin[1])
            continue
        if not any(_teng(m, _d(q.line_total)) for m in mumkin):
            xatolar.append(f"{nom}: {q.quantity} x {q.unit_price} = {yalpi}, yozilgani {q.line_total}")
        summalar.append(_d(q.line_total))

    yigindi = sum(summalar, Decimal(0))
    jamilar = [_d(x) for x in (n.total, n.payable) if x is not None]
    if not jamilar:
        xatolar.append("jami summa o'qilmadi")
    elif not any(_teng(yigindi, j) for j in jamilar):
        xatolar.append(f"qatorlar yig'indisi {yigindi}, jami {n.total}, to'lov {n.payable}")
    return xatolar
