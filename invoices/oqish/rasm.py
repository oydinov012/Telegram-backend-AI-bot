"""Rasmni Claude'ga yuborishdan oldin tayyorlash: yo'nalish, o'lcham va sifat."""

import io

from PIL import Image, ImageFilter, ImageOps, ImageStat

MAX_TOMON = 2576  # Claude ko'radigan eng katta o'lcham, kattasi baribir kichraytiriladi
MIN_TOMON = 600  # bundan kichik rasmda mayda raqamlar o'qilmaydi
MIN_YORUGLIK = 45  # 0-255, o'rtacha yorug'lik shundan past bo'lsa rasm juda qorong'i
MIN_KESKINLIK = 10.0  # chegaralar kuchi; 22 ta namunada 26-65, kuchli xiralashtirilganda 5-10


def tayyorla(xom: bytes) -> tuple[bytes, list[str]]:
    """JPEG baytlari va sifat haqidagi ogohlantirishlarni qaytaradi.

    Telefon rasmni yon tomonga saqlab, burilishni EXIF'ga yozishi mumkin: rasm shu bo'yicha
    to'g'rilanadi. Hujjatning o'zi qiyshiq suratga olingan bo'lsa, buni model aytadi (rotations).
    """
    with Image.open(io.BytesIO(xom)) as asl:
        rasm = ImageOps.exif_transpose(asl).convert("RGB")
    ogohlantirishlar = sifatni_tekshir(rasm)
    rasm.thumbnail((MAX_TOMON, MAX_TOMON))
    return jpeg(rasm), ogohlantirishlar


def sifatni_tekshir(rasm: Image.Image) -> list[str]:
    ogohlantirishlar = []
    if min(rasm.size) < MIN_TOMON:
        ogohlantirishlar.append("rasm juda kichik")
    kulrang = rasm.convert("L")
    kulrang.thumbnail((1000, 1000))
    if ImageStat.Stat(kulrang).mean[0] < MIN_YORUGLIK:
        ogohlantirishlar.append("rasm juda qorong'i")
    if ImageStat.Stat(kulrang.filter(ImageFilter.FIND_EDGES)).stddev[0] < MIN_KESKINLIK:
        ogohlantirishlar.append("rasm xira")
    return ogohlantirishlar


def burish(jpeg_baytlar: bytes, gradus: int) -> bytes:
    """Rasmni soat mili bo'yicha buradi. Pillow'da musbat burchak soat miliga teskari."""
    if gradus % 360 == 0:
        return jpeg_baytlar
    with Image.open(io.BytesIO(jpeg_baytlar)) as rasm:
        return jpeg(rasm.rotate(-gradus, expand=True))


def jpeg(rasm: Image.Image) -> bytes:
    bufer = io.BytesIO()
    rasm.save(bufer, "JPEG", quality=90)
    return bufer.getvalue()
