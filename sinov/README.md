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

Skript botning o'zi ishlatadigan `invoices/oqish` kodini chaqiradi, shuning uchun bu yerdagi natija
botdagi aniqlikni ko'rsatadi. Uning testlari: `invoices/test_oqish.py`.

## Natija (2026-12-15, 22 ta rasm)

| | 1-sinov | 5-bosqich kodi bilan |
| --- | --- | --- |
| Haiku birinchi urinishda to'g'ri o'qidi | 17 | 17 |
| Sonnet qayta o'qib tuzatdi | 1 | 2 |
| Arifmetika mos kelmadi (qo'lda tekshirish kerak) | 4 | 3 |

Bosma nakladnoy va cheklarning hammasi (17 ta) to'g'ri o'qildi. 5-bosqichda Haiku har bir rasm
qanchaga burilganini ham aytadi (22 tadan 18 tasi yon yoki teskari suratga olingan) va Sonnet'ga
to'g'rilangan rasm beriladi: teskari olingan `y01` shu bilan o'qildi.

Mos kelmagan 3 tasi qo'lda yozilgan qog'oz (`3`, `4`, `5`): qatorlari aniq o'qilmaydi yoki
jamiga eski qarz qo'shilgan. Bunday hujjatlarni bot foydalanuvchiga "tekshirib tasdiqlang" deb ko'rsatadi.

Narx: bitta rasmga o'rtacha $0.0064 (Sonnet qayta o'qisa, shu rasmga ~$0.02).

**2026-12-16 dan Sonnet bilan qayta o'qish olib tashlandi.** U 22 tadan faqat 2 tasini tuzatdi,
qo'lda yozilganlarni tuzata olmadi, lekin bitta nakladnoyni ~$0.03 ga chiqardi. Endi faqat Haiku
o'qiydi; arifmetikasi mos kelmagan nakladnoy super adminga tavsif so'rovi bilan yuboriladi.
Haiku'ning o'zida to'g'ri o'qilganlar: 17/22, bitta rasmga ~$0.002.

**Qo'lda yozilgan nakladnoy filtri (2026-12-16, $0.037).** Haiku har bir hujjat qo'lda yozilganmi
yoki yo'qligini aytadi. 22 tadan qo'lda yozilgan 5 tasi (`3`, `4`, `5`, `y01`, `y12`) to'g'ri aniqlandi,
bosma 17 tadan birortasi adashtirilmadi. Bunday nakladnoylar super adminga tavsif uchun yuboriladi.
