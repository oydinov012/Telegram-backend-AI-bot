# Telegram-backend-AI-bot

Do'kon uchun nakladnoy boti. Xodimlar Telegram guruhga nakladnoy rasmini yuboradi,
bot uni Claude yordamida o'qib bazaga saqlaydi. Keyin tovarni rasm, nom, kategoriya,
sana, narx va yetkazib beruvchi bo'yicha topish mumkin.

## Texnologiyalar

Python, aiogram 3, Django, Celery + Redis, PostgreSQL (pgvector, pg_trgm), Docker Compose, Nginx.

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

- [x] Docker Compose: Django, PostgreSQL (pgvector, pg_trgm), Redis, Nginx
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

## Ishga tushirish

```bash
cp .env.example .env      # DJANGO_SECRET_KEY va POSTGRES_PASSWORD ni to'ldiring
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```

Admin panel: http://localhost:8080/admin/

Testlar: `docker compose exec web python manage.py test`

Bot logi: `docker compose logs -f bot`. Xodim botdan foydalanishi uchun uni adminda Telegram ID bilan qo'shing.
