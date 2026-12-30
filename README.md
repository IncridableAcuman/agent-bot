# Telegram avto-javob va avtomatlashtirish boti

Python + aiogram 3 + Groq AI.

## Imkoniyatlar

| | |
|---|---|
| 🤖 **Avto-javob** | Avval `content/faq.json` dagi kalit so'zlar bo'yicha tayyor javob (bepul), topilmasa AI (Groq) `content/knowledge.txt` asosida javob beradi (o'zbek/rus/ingliz). Javob bera olmasa, savolni adminga yuboradi. |
| 📝 **Arizalar** | Ism → telefon → tafsilot → tasdiqlash. Adminga darhol keladi, "✅ Bajarildi" tugmasi bor, `/export` bilan CSV (Excel) yuklab olinadi. |
| 💬 **Admin bilan yozishma** | Mijoz xabari adminga keladi. Admin shu xabarga **reply** qilsa, javob bot nomidan mijozga boradi. |
| 🗓 **Rejali postlar** | `/schedule` — kanal/guruhga belgilangan vaqtda yoki har kuni post (matn, rasm, video). |
| 📣 **Ommaviy xabar** | `/broadcast` — botning barcha foydalanuvchilariga. |
| 👤 **Shaxsiy akkaunt** | Telegram Business orqali shaxsiy akkauntingizga yozganlarga siz band bo'lganingizda yordamchi sifatida javob beradi (`content/personal.txt` asosida). Siz chatda yozsangiz, 15 daqiqa jim turadi. |
| 🛡 **Guruh moderatsiyasi** | Havola/reklama, forward va taqiqlangan so'zlarni o'chiradi, ogohlantiradi, limitdan keyin mute qiladi, yangi a'zolarni kutib oladi. |

## O'rnatish

1. **Bot yarating:** Telegramda [@BotFather](https://t.me/BotFather) → `/newbot` → tokenni oling.
2. **ID'ingizni bilib oling:** [@userinfobot](https://t.me/userinfobot) ga yozing.
3. `.env` faylini to'ldiring: `BOT_TOKEN` va `ADMIN_IDS`.
4. **AI uchun:** https://console.groq.com/keys dan kalit olib, `.env` dagi `GROQ_API_KEY=` ga yozing.
   AI kerak bo'lmasa `AI_ENABLED=0` qiling: unda FAQ'da yo'q savollar to'g'ridan-to'g'ri adminga boradi.
5. **Ishga tushirish:**
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/python -m bot.main
   ```
6. Har bir admin botga bir marta `/start` yuborishi shart (aks holda bot ularga yoza olmaydi).

## Biznes ma'lumotlarini kiritish (`content/` papkasi)

| Fayl | Nima uchun |
|---|---|
| `knowledge.txt` | AI biladigan hamma narsa: xizmatlar, narxlar, manzil, shartlar. **Eng muhim fayl.** |
| `faq.json` | Kalit so'z → tayyor javob (AI'siz, tez va bepul) |
| `welcome.txt`, `services.txt`, `contacts.txt` | `/start` va menyu tugmalari matnlari |
| `banned_words.txt` | Guruhda taqiqlangan so'zlar |

O'zgartirgandan keyin botga `/reload` yuboring — qayta ishga tushirish shart emas.

## Guruh va kanal

- **Moderatsiya uchun:** botni guruhga qo'shib, **admin** qiling (xabarlarni o'chirish va a'zolarni cheklash huquqi bilan).
- **Rejali postlar uchun:** botni kanalga admin qilib qo'shing ("post yuborish" huquqi bilan).
- Sozlamalar `.env` da: `MOD_DELETE_LINKS`, `MOD_DELETE_FORWARDS`, `WARN_LIMIT`, `MUTE_MINUTES`, `WELCOME_TEXT`.

## Admin buyruqlari

`/admin` — ro'yxat · `/stats` · `/orders` (`/orders new`) · `/export` · `/broadcast` · `/schedule` · `/posts` · `/delpost ID` · `/reload` · `/cancel`

## Shaxsiy akkauntga ulash (Telegram Business)

Telegram Premium kerak.
1. @BotFather → `/mybots` → bot → **Bot Settings → Business Mode → Turn on**.
2. Telegram → **Sozlamalar → Telegram Business → Chat-botlar** → bot username'ini kiriting → "Xabarlarga javob berish" huquqini yoqing.
3. Bot "✅ ulandi" deb xabar yuboradi. Kimlarga javob berishini (kontaktlar, yangi chatlar...) shu sozlamada tanlaysiz.

## Doimiy ishlatish (systemd, sudo kerak emas)

```bash
cp telegram-bot.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now telegram-bot
loginctl enable-linger $USER          # tizimga kirmasangiz ham ishlashi uchun

systemctl --user restart telegram-bot  # .env yoki kod o'zgarsa
systemctl --user status telegram-bot
journalctl --user -u telegram-bot -f   # loglar
```

## AI modeli

Standart: `openai/gpt-oss-120b` (Groq), `AI_EFFORT=low`. Boshqa model uchun `.env` dagi `AI_MODEL` ni o'zgartiring
(masalan `openai/gpt-oss-20b` — tezroq va limiti kengroq).

## Eslatmalar

- Ma'lumotlar `data/bot.db` (SQLite) da saqlanadi.
- Suhbat tarixi (AI uchun) xotirada, bot qayta ishga tushsa tozalanadi; arizalar va postlar saqlanib qoladi.
- Rejali post uchun yuborgan xabaringizni bot bilan chatdan o'chirmang — bot aynan o'shani nusxalaydi.
