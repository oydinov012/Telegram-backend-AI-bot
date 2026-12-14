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
