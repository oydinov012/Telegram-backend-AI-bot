# Telegram-backend-AI-bot

Do'kon uchun nakladnoy boti. Xodimlar Telegram guruhga nakladnoy rasmini yuboradi,
bot uni Claude yordamida o'qib bazaga saqlaydi. Keyin tovarni rasm, nom, kategoriya,
sana, narx va yetkazib beruvchi bo'yicha topish mumkin.

## Texnologiyalar

Python, aiogram 3, Django, Celery + Redis, PostgreSQL (pgvector, pg_trgm), Docker Compose, Caddy (HTTPS).

## Ish tartibi

- Har bir bosqich alohida branchda olib boriladi (`bosqich-0-tayyorgarlik`, `bosqich-1-poydevor`, ...)
  va tugagach `main` ga merge qilinadi.
- Commit xabarlari o'zbek tilida yoziladi.

## 0-bosqich: tayyorgarlik

- [x] GitHub repo ulangan
- [ ] BotFather'da bot ochilgan va inline rejim yoqilgan (`/setinline`)
- [ ] Claude API kaliti olingan
- [ ] DigitalOcean Droplet tayyor
- [ ] Haiku 5.5 aniqligi 20 ta haqiqiy nakladnoyda sinalgan ([yo'riqnoma](sinov/README.md))

## 1-bosqich: poydevor

- [x] Docker Compose: Django, PostgreSQL (pgvector, pg_trgm), Redis, Caddy (HTTPS)
- [x] Maxsus `User` modeli (`AbstractUser` vorisi) birinchi migratsiyadan
- [x] `stores` jadvali va foydalanuvchining do'konga bog'lanishi (2-versiya uchun)

## 2-bosqich: ma'lumotlar modellari va admin

| Ilova | Jadvallar |
| --- | --- |
| `stores` | `stores` |
| `users` | `users` |
| `chats` | `chats`, `photo_requests` |
| `catalog` | `categories`, `products`, `product_images` |
| `invoices` | `suppliers`, `invoices`, `invoice_files`, `invoice_items`, `extraction_jobs` |

- [x] Barcha jadvallar va ularning admin sahifalari
- [x] Yetkazib beruvchi, kategoriya va tovarlar uchun import va eksport
- [x] Do'konlar ma'lumoti aralashmasligi tekshiruvi (2-versiya uchun)

## 3-bosqich: bot asosi

- [x] Kirish nazorati: adminda qo'shilmagan yoki faol bo'lmagan odamga bot jim turadi
- [x] Shaxsiy chatda `/start`
- [x] Inline rejimda faqat "Botni ochish" tugmasi
- [ ] Haqiqiy Telegram'da sinalgan
- [ ] Webhook (hozir polling, webhook serverga joylashda yoqiladi)

## 4-bosqich: guruhdagi ruxsat oqimi

- [x] Ro'yxatdagi guruhga rasm kelsa, tagida "Bu rasmni qayta ishlaymi?" (Ha / Yo'q), albomga bitta so'rov
- [x] Faqat yuboruvchining bosishi hisoblanadi, guruhga so'rovdan boshqa hech narsa yozilmaydi
- [x] "Ha": qabul qilinadi, so'rov xabari jimgina o'chiriladi. Botni Start qilmagan bo'lsa, ogohlantirish oynasi
- [x] "Yo'q": rasm nusxasi super adminga, u "Qayta ishlash" yoki "Rad etish" ni tanlaydi
- [x] 4 soatda javob bo'lmasa, so'rov "muddati o'tgan" bo'ladi (bot har daqiqada tekshiradi)
- [x] Shaxsiy chatda "Tarix": saqlanmaganlar va "Qayta qo'shish"
- [ ] Haqiqiy guruhda sinalgan
- [x] Rasmni saqlash va o'qish (5-bosqich)

Bot guruhdagi rasmlarni ko'rishi uchun u guruhda admin bo'lishi kerak. Guruhni adminda
"Guruhlar" bo'limiga Telegram ID si bilan qo'shing (masalan `-1001234567890`).
Hozircha faqat rasm sifatida yuborilganlar qabul qilinadi, fayl sifatida yuborilgan rasm e'tiborsiz qoladi.

## 5-bosqich: nakladnoyni o'qish

- [x] Celery navbati va alohida `worker` konteyneri: o'qish botni to'xtatmaydi
- [x] Qabul qilingan rasm shu paytda Telegram'dan yuklab olinadi va nakladnoy sifatida saqlanadi
- [x] Rasm tayyorlash: EXIF bo'yicha burish, kichraytirish, sifat tekshiruvi (kichik, qorong'i, xira)
- [x] Faqat Claude Haiku 5.5: arifmetika mos kelmasa qayta o'qilmaydi, natija super adminga yuboriladi
- [x] Raqamlarni normallashtirish, sana, INN, foizli chegirma, bonus tovarlar
- [x] Natija bazaga "tasdiq kutilmoqda" holatida yoziladi, har bir urinish (token, narx, xatolar) jurnalda
- [x] Yuboruvchining shaxsiy chatiga qisqa natija va mos kelmagan qatorlar
- [x] Mos kelmagan yoki o'qib bo'lmagan nakladnoy rasm bilan super adminga boradi, u botda tavsif yozadi
- [x] Qo'lda yozilgan nakladnoy filtri: natija o'rniga super adminga tavsif uchun boradi, guruhda "qayta ishlanmoqda"
- [x] 22 ta haqiqiy rasmda: 19 tasi to'g'ri, bosma nakladnoylarning hammasi ([natija](sinov/README.md))
- [ ] Haqiqiy guruhda sinalgan

O'qish kodi `invoices/oqish/` da, u Django'ga bog'lanmagan va sinov skripti ham shuni ishlatadi.
Vaqtinchalik API xatosida vazifa 1, 2, 4 daqiqadan keyin qayta uriniladi.

Worker logi: `docker compose logs -f worker`.

## 6-bosqich: tahrirlash va tasdiqlash

- [x] Natija xabarida "Tasdiqlash" va "Tahrirlash" tugmalari: yuboruvchiga ham, super adminga ham
- [x] Tasdiqlay va tahrirlay oladiganlar: nakladnoyni yuborgan odam va super admin (qo'lda yozilganni ham)
- [x] Bosh qism: yetkazib beruvchi (nom yoki INN, bazada bo'lmasa qo'shiladi), raqam, sana, jami, to'lov
- [x] Qatorlar: nom, miqdor, narx, summa, qatorni o'chirish (tasdiq so'raladi). Yangi qator qo'shish adminda
- [x] Har tahrirdan keyin arifmetika qayta tekshiriladi va yangilangan natija keladi
- [x] Tasdiqlanganda: yetkazib beruvchi rasmdagi nom/INN bo'yicha topiladi yoki yaratiladi, har bir qator
  tovarga bog'lanadi (nomi bo'yicha topiladi yoki AI tavsifi bilan yaratiladi), AI taklif qilgan kategoriya
  bazada bo'lmasa u ham yaratiladi
- [x] Super admin tasdiqlasa, yuboruvchiga xabar boradi; qo'lda yozilganning guruhdagi xabari "tasdiqlandi" bo'ladi
- [ ] Haqiqiy guruhda sinalgan

Mantiq `invoices/tasdiq.py` da (botga bog'lanmagan), bot tomoni `bot/tasdiq.py` da.
Ruxsat va holat har bosishda bazadan tekshiriladi: eski xabardagi tugma tasdiqlangan nakladnoyni o'zgartirmaydi.

## Qidiruv

- [x] Oddiy matn hamma bo'yicha qidiriladi: mahsulot nomi, kategoriya, yetkazib beruvchi, nakladnoy raqami
- [x] "Qidiruv" tugmasi turlarni ko'rsatadi: mahsulot nomi, kategoriya, yetkazib beruvchi, kelgan sana, raqam
- [x] Mahsulot nomi yoziladi; qolgan turlarda tayyor variant tugmalari ham bor: eng ko'p uchraydigan
  kategoriya va yetkazib beruvchilar, sana (bugun, kecha, shu/o'tgan hafta, shu/o'tgan oy), eng yangi raqamlar
- [x] Sana: `14.12.2026`, `14.12`, butun oy `12.2026`, `bugun`, `kecha`, oraliq `1.12 - 14.12`
- [x] Kirill va lotin farqsiz: `brekfast` «Брекфаст» ni, `SO54070` «СО54070» ni topadi
- [x] Rasm bilan qidiruv: botga shaxsiy chatda tovar yoki qadoq rasmi yuboriladi, Haiku undan qidiruv
  so'zlarini nakladnoydagi shaklda oladi (`Breakfast` qadog'i -> `Брекфаст`, `чай`) va shular bo'yicha
  qidiriladi; nomda topilmasa kategoriya bo'yicha (`invoices/oqish/mahsulot.py`, rasm 1024px gacha kichraytiriladi)
- [x] Mahsulot topilganda nakladnoylarning birinchi rasmi albom bo'lib keladi; nakladnoy raqami guruhdagi
  rasm xabariga havola (`t.me/c/...`, faqat supergroup da, guruh a'zolariga ochiladi)
- [x] Natijadagi nakladnoyni tugma bilan ochish; tasdiqlanmagan bo'lsa, tasdiqlash va tahrirlash tugmalari ham

Kirill-lotin moslik `catalog/translit.py` da: ikkala yozuv bitta lotin "skelet"ga keltiriladi va
`search_*` ustunlarida saqlanadi. Bu yozuvni o'giradi, tarjima qilmaydi: `choy` «Чай» ni topmaydi
(u kategoriya orqali topilishi mumkin). Tarjima va ma'no bo'yicha qidiruv 8-bosqichda.

## Ishga tushirish

```bash
cp .env.example .env      # DJANGO_SECRET_KEY va POSTGRES_PASSWORD ni to'ldiring
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```

Admin panel: https://DOMEN/admin/ (lokal: DOMAIN=localhost, sertifikat ogohlantirishi chiqishi mumkin)

Testlar: `docker compose exec web python manage.py test`

Bot logi: `docker compose logs -f bot`. Xodim botdan foydalanishi uchun uni adminda Telegram ID bilan qo'shing.
