"""Bot interfeysi uchun tarjimalar."""

LANGUAGES = ("uz", "ru", "en")
LANG_NAMES = {"uz": "🇺🇿 O‘zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}

# Har bir qatorda o‘zbekcha, ruscha va inglizcha qiymatlar.
TEXT = {
    "your_id": ("Sizning Telegram ID raqamingiz", "Ваш Telegram ID", "Your Telegram ID"),
    "welcome": ("Anonim xabarlar uchun shaxsiy sahifangiz", "Ваше пространство анонимных сообщений", "Your anonymous messaging space"),
    "link_title": ("Shaxsiy havolangiz", "Ваша личная ссылка", "Your personal link"),
    "menu": ("Quyidagi menyudan foydalaning.", "Выберите действие в меню.", "Choose an action below."),
    "link": ("🔗 Havolam", "🔗 Моя ссылка", "🔗 My link"),
    "inbox": ("📥 Xabarlar", "📥 Сообщения", "📥 Inbox"),
    "settings": ("⚙️ Sozlamalar", "⚙️ Настройки", "⚙️ Settings"),
    "language": ("🌐 Til", "🌐 Язык", "🌐 Language"),
    "choose_language": ("Tilni tanlang", "Выберите язык", "Choose a language"),
    "language_saved": ("Til saqlandi.", "Язык сохранён.", "Language saved."),
    "blocks": ("🚫 Bloklanganlar", "🚫 Блокировки", "🚫 Blocked contacts"),
    "cancel": ("Bekor qilindi.", "Отменено.", "Cancelled."),
    "back": ("⬅️ Orqaga", "⬅️ Назад", "⬅️ Back"),
    "reply": ("↩️ Javob", "↩️ Ответить", "↩️ Reply"),
    "block": ("🚫 Bloklash", "🚫 Заблокировать", "🚫 Block"),
    "report": ("⚑ Shikoyat", "⚑ Пожаловаться", "⚑ Report"),
    "unblock": ("Blokdan chiqarish", "Разблокировать", "Unblock"),
    "history": ("📥 Xabarlar tarixi", "📥 История сообщений", "📥 Message history"),
    "empty": ("Hozircha xabarlar yo‘q.", "Сообщений пока нет.", "No messages yet."),
    "no_blocks": ("Bloklanganlar yo‘q.", "Список блокировок пуст.", "No blocked contacts."),
    "blocked_list": ("🚫 Bloklanganlar", "🚫 Заблокированные", "🚫 Blocked contacts"),
    "incoming": ("📩 Kelgan xabar", "📩 Входящее сообщение", "📩 Incoming message"),
    "outgoing": ("📤 Yuborilgan xabar", "📤 Отправленное сообщение", "📤 Sent message"),
    "anonymous": ("📩 Anonim xabar", "📩 Анонимное сообщение", "📩 Anonymous message"),
    "compose": ("✍️ Matn, rasm yoki video yuboring. /cancel — bekor qilish.", "✍️ Отправьте текст, фото или видео. /cancel — отмена.", "✍️ Send text, a photo, or a video. /cancel to cancel."),
    "compose_text": ("✍️ Matn yuboring. /cancel — bekor qilish.", "✍️ Отправьте текст. /cancel — отмена.", "✍️ Send a text message. /cancel to cancel."),
    "reply_prompt": ("✍️ Anonim javobingizni yuboring. /cancel — bekor qilish.", "✍️ Отправьте анонимный ответ. /cancel — отмена.", "✍️ Send your anonymous reply. /cancel to cancel."),
    "sent": ("✅ Xabar yuborildi.", "✅ Сообщение отправлено.", "✅ Message sent."),
    "saved": ("✅ Xabar saqlandi, bildirishnoma yetkazilmadi.", "✅ Сообщение сохранено, уведомление не доставлено.", "✅ Message saved, but notification could not be delivered."),
    "blocked": ("Bloklandi.", "Заблокировано.", "Blocked."),
    "unblocked": ("Blok olib tashlandi.", "Блокировка снята.", "Contact unblocked."),
    "reported": ("Shikoyat saqlandi.", "Жалоба сохранена.", "Report saved."),
    "media_photo": ("🖼 Rasm", "🖼 Фото", "🖼 Photo"),
    "media_video": ("🎬 Video", "🎬 Видео", "🎬 Video"),
    "unsupported": ("Faqat ruxsat etilgan matn, rasm yoki video yuboring.", "Отправьте разрешённый текст, фото или видео.", "Send supported text, a photo, or a video."),
    "fallback": ("Menyuni ochish uchun /start ni bosing.", "Откройте меню командой /start.", "Use /start to open the menu."),
    "settings_title": ("⚙️ Sozlamalar", "⚙️ Настройки", "⚙️ Settings"),
    "admin": ("🛠 Admin panel", "🛠 Панель администратора", "🛠 Admin panel"),
    "admin_title": ("🛠 Bot boshqaruvi", "🛠 Управление ботом", "🛠 Bot management"),
    "media_setting": ("Rasm va video", "Фото и видео", "Photos and videos"),
    "maintenance": ("Texnik rejim", "Режим обслуживания", "Maintenance mode"),
    "rate": ("Bir daqiqalik limit", "Лимит в минуту", "Messages per minute"),
    "on": ("Yoqilgan", "Включено", "On"),
    "off": ("O‘chirilgan", "Выключено", "Off"),
    "updated": ("Sozlama yangilandi.", "Настройка обновлена.", "Setting updated."),
    "err_link": ("Havola topilmadi.", "Ссылка не найдена.", "Link not found."),
    "err_self": ("O‘zingizga xabar yubora olmaysiz.", "Нельзя отправить сообщение себе.", "You cannot message yourself."),
    "err_user": ("Foydalanuvchi topilmadi. /start ni bosing.", "Пользователь не найден. Нажмите /start.", "User not found. Use /start."),
    "err_message": ("Xabar topilmadi.", "Сообщение не найдено.", "Message not found."),
    "err_blocked": ("Bu foydalanuvchiga xabar yuborib bo‘lmaydi.", "Нельзя отправить сообщение этому пользователю.", "You cannot message this contact."),
    "err_text": ("Matn 1–2000 belgi bo‘lsin.", "Текст должен содержать 1–2000 символов.", "Text must contain 1–2,000 characters."),
    "err_caption": ("Media izohi juda uzun.", "Подпись к медиа слишком длинная.", "The media caption is too long."),
    "err_rate": ("Juda tez yuboryapsiz. Bir daqiqadan keyin urinib ko‘ring.", "Слишком много сообщений. Повторите через минуту.", "Rate limit reached. Try again in a minute."),
    "err_duplicate": ("Bu xabar yaqinda yuborilgan.", "Это сообщение недавно отправлено.", "This message was sent recently."),
    "err_page": ("Sahifa topilmadi.", "Страница не найдена.", "Page not found."),
    "err_block": ("Blok topilmadi.", "Блокировка не найдена.", "Block not found."),
    "err_report": ("Faqat kelgan xabarni shikoyat qilish mumkin.", "Можно пожаловаться только на входящее сообщение.", "Only incoming messages can be reported."),
    "err_report_exists": ("Bu xabar allaqachon shikoyat qilingan.", "Жалоба уже сохранена.", "This message has already been reported."),
    "err_admin": ("Ruxsat yo‘q.", "Нет доступа.", "Access denied."),
    "err_maintenance": ("Bot vaqtincha texnik rejimda.", "Бот временно на обслуживании.", "The bot is temporarily in maintenance mode."),
    "err_media": ("Rasm va video yuborish o‘chirilgan.", "Отправка фото и видео отключена.", "Photo and video sending is disabled."),
    "err_state": ("Yozish seansi tugadi. Havolani qayta oching.", "Сессия завершена. Откройте ссылку снова.", "Your compose session expired. Open the link again."),
    "err_generic": ("Xatolik yuz berdi. Keyinroq urinib ko‘ring.", "Произошла ошибка. Попробуйте позже.", "Something went wrong. Please try again later."),
}


def normalize(code: str | None) -> str:
    base = (code or "").lower().split("-")[0]
    return base if base in LANGUAGES else "en"


def tr(key: str, lang: str = "uz") -> str:
    return TEXT[key][LANGUAGES.index(lang if lang in LANGUAGES else "uz")]
