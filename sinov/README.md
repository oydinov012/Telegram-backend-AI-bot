# Haiku 5.5 aniqligini sinash

1. `.env.example` ni `.env` nomi bilan nusxalab, `ANTHROPIC_API_KEY` ni yozing.
2. 20 ta haqiqiy nakladnoy rasmini `sinov/rasmlar/` papkasiga soling. Turli yetkazib beruvchilar,
   burilgan va xiraroq rasmlar ham bo'lsin. HEIC emas, JPG, PNG yoki WEBP.
3. Repo papkasida ishga tushiring:

   ```bash
   uv run --env-file .env sinov/haiku_sinov.py
   ```

Har bir rasm natijasi `sinov/natijalar/` ga JSON bo'lib yoziladi. Rasmlar va natijalar GitHub'ga yuklanmaydi,
lekin rasmlar o'qish uchun Claude API ga yuboriladi.

Skript faqat arifmetikani tekshiradi. Tovar nomlari, sana va yetkazib beruvchi to'g'ri o'qilganini
JSON bilan rasmni solishtirib, qo'lda ko'rish kerak.

Testlar: `uv run --no-project --with pytest --with pydantic pytest -q sinov`

## Natija (2026-12-15, 22 ta rasm)

| | Soni |
| --- | --- |
| Haiku birinchi urinishda to'g'ri o'qidi | 17 |
| Sonnet qayta o'qib tuzatdi | 1 |
| Arifmetika mos kelmadi (qo'lda tekshirish kerak) | 4 |

Bosma nakladnoy va cheklarning hammasi (17 ta) Haiku bilan to'g'ri o'qildi. Mos kelmagan
4 tasining hammasi qo'lda yozilgan qog'oz: teskari suratga olingan, qatorlari aniq
o'qilmaydi yoki jamiga eski qarz qo'shilgan. Bunday hujjatlarni bot foydalanuvchiga
"tekshirib tasdiqlang" deb ko'rsatadi.

Narx: bitta rasmga o'rtacha $0.007 (Sonnet qayta o'qisa, shu rasmga ~$0.02).
