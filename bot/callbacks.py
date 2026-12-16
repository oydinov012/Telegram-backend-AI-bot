from aiogram.filters.callback_data import CallbackData


class SorovCB(CallbackData, prefix="sorov"):
    """Rasm so'rovi tugmalari. `amal` qaysi tugma bosilganini bildiradi."""

    amal: str
    id: int


# Guruhdagi so'rov (faqat yuboruvchi bosadi)
HA, YOQ = "ha", "yoq"
# Super admin qarori
QABUL, RAD = "qabul", "rad"
# Tarixdan qayta qo'shish: tugma, so'ng yuboruvchining javobi
QAYTA, QAYTA_HA, QAYTA_YOQ = "qayta", "qayta_ha", "qayta_yoq"


class NakladnoyCB(CallbackData, prefix="nakl"):
    """O'qilgan nakladnoy tugmalari."""

    amal: str
    id: int


# Super admin: Haiku to'g'ri o'qiy olmagan nakladnoyga tavsif yozish
TAVSIF = "tavsif"
# Yuboruvchi va super admin: o'qilgan nakladnoyni tasdiqlash va tahrirlash menyusi
TASDIQ, TAHRIR, QATORLAR, ORQAGA = "tasdiq", "tahrir", "qatorlar", "orqaga"


class MaydonCB(CallbackData, prefix="maydon"):
    """Nakladnoy bosh qismidagi maydonni o'zgartirish (invoices.tasdiq.BOSH_MAYDONLAR)."""

    maydon: str
    id: int


class QatorCB(CallbackData, prefix="qator"):
    """Nakladnoy qatori: `amal` menyu, maydon nomi (QATOR_MAYDONLAR) yoki o'chirish. `id` qator ID si."""

    amal: str
    id: int


QATOR_MENYU, OCHIR, OCHIR_HA = "menyu", "ochir", "ochir_ha"
# Qidiruv natijasidagi nakladnoyni ochish
KORISH = "korish"


class QidiruvCB(CallbackData, prefix="qid"):
    """Qidiruv turi (invoices.qidiruv.TURLAR)."""

    tur: str


class VariantCB(CallbackData, prefix="qv"):
    """Qidiruv turi ostidagi tayyor variant: kategoriya skeleti, yetkazib beruvchi ID si yoki sana."""

    tur: str
    qiymat: str
