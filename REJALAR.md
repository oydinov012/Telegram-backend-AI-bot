# Rejalar: 2-versiya

Takliflar foydasiga qarab tartiblangan. Ular bazada allaqachon bor ma'lumotlarga tayanadi:
narxlar, yetkazib beruvchilar, sanalar va rasmlar.

## 1. Pul va narx nazorati (eng foydali)

- [ ] **Narx oshganda ogohlantirish.** Nakladnoy tasdiqlanganda har bir tovar narxi shu tovarning
  oldingi narxi bilan solishtiriladi: "Брекфаст 100гр: 28 000 → 31 000 (+11%)". Narx belgilangan
  foizdan ko'p oshsa, egasiga xabar boradi.
- [ ] **Narx tarixi.** "Брекфаст narxi" deb so'ralsa, oxirgi kirimlar sana, narx va yetkazib beruvchi
  bilan chiqadi.
- [ ] **Eng arzon yetkazib beruvchi.** Bir tovarni kim arzonroq olib kelayotgani ko'rsatiladi.
- [ ] **Qarz va to'lov nazorati.** Har bir nakladnoy uchun to'langan, qisman to'langan yoki qarz ekani,
  to'lov muddati va eslatma. Bot "Uzbegim'ga jami qarz: 4 200 000" kabi javob beradi.

## 2. Hisobotlar

- [ ] Haftalik va oylik xarid hisoboti: jami summa, yetkazib beruvchi va kategoriya bo'yicha.
- [ ] Hisobot har dushanba egasiga avtomatik yuboriladi.
- [ ] Excel'ga yuklab olish, buxgalter uchun.

## 3. Xatolardan himoya

- [ ] **Ikki marta kiritilgan nakladnoyni aniqlash.** Raqam, yetkazib beruvchi va summa bir xil bo'lsa,
  bot "Bu nakladnoy #8 sifatida allaqachon bor" deb ogohlantiradi.
- [ ] **Bonus nazorati.** Bonus va aksiya tovarlari haqiqatda kelganini tekshirish.

## 4. Qidiruvni kuchaytirish (7–8-bosqichlar)

- [ ] **Ma'no bo'yicha qidiruv:** `choy` so'rovi «Чай» ni, `shakar` so'rovi «Сахар» ni topadi.
- [ ] **Ovozli xabar bilan qidiruv:** "brekfast choy qancha" deb gapirilsa, ovoz matnga aylantirilib qidiriladi.
- [ ] **Inline rejim:** istalgan chatda `@invoysAIbot brekfast` deb yozib, natijani shu yerga yuborish.

## 5. Ishga chiqarish (texnik)

- [ ] Serverga joylash (Droplet).
- [ ] Polling o'rniga webhook.
- [ ] Bazaning kundalik zaxira nusxasi.
- [ ] Xatolar monitoringi.

Bu ishlar real foydalanishdan oldin baribir kerak bo'ladi.

## 6. Kattaroq yo'nalishlar

- [ ] **Ombor qoldig'i:** nakladnoy kirim bo'lib hisoblanadi, sotuv ham qo'shilsa qoldiq chiqadi.
  Kassa yoki sotuv ma'lumoti kerak bo'ladi.
- [ ] **Egasi uchun veb dashboard:** grafiklar va filtrlar bilan.
- [ ] **Rollar:** kassir faqat yuklaydi, menejer tasdiqlaydi, egasi hamma narsani ko'radi.

## Tavsiya etilgan tartib

1. 1-guruh: narx oshganda ogohlantirish, narx tarixi, qarz nazorati. Bu do'kon egasiga bevosita
   pul tejaydi, kerakli ma'lumot esa bazada allaqachon bor.
2. 5-guruh: serverga chiqarish, shunda bot doimiy ishlaydi.
3. Qolganlari ehtiyojga qarab.
