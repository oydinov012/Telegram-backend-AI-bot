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
