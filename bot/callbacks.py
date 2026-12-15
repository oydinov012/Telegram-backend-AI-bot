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
