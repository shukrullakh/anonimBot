# AnonimBot

Telegram anonim xabar botining 1-bosqich tuzilmasi. Hozircha kirish nuqtasi va konfiguratsiya mavjud. /start handleri va baza amallari keyingi bosqichlarda qo‘shiladi.

## O‘rnatish

Python 3.12 yoki yangiroq versiyani ishlating.

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

Mavjud .env bo‘lsa, uni nusxalash buyrug‘i bilan almashtirmang. .env ichiga BotFather bergan tokenni yozing. Tokenni Git yoki chat orqali ulashmang.

## Tekshirish

```bash
python -m compileall -q bot.py config.py handlers keyboards database services
python -c 'from config import load_settings; load_settings(); print("Konfiguratsiya tayyor")'
python bot.py
```

Oxirgi buyruq Telegram bilan polling ulanishini boshlaydi. Ctrl+C bilan to‘xtating. Hozircha /start javob bermaydi.

## Konfiguratsiya

BOT_TOKEN majburiy. DATABASE_URL ixtiyoriy, standart qiymat SQLite va aiosqlite drayveridan foydalanadi. PostgreSQL bosqichida mos asinxron drayver alohida o‘rnatiladi. Muhitdagi qiymatlar .env qiymatlaridan ustun turadi.
