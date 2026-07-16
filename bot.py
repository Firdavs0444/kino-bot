import json
import os
import logging
import threading
import telebot
from telebot import types
from flask import Flask

logging.basicConfig(level=logging.INFO)
telebot.logger.setLevel(logging.DEBUG)

# ============ SOZLAMALAR ============
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8747524748:AAFCsY01ZOSRfunqYRWx6RJDAL0Y-ESxxQU")

REQUIRED_CHANNELS = [
    "@new2026kdramma",
    "@kdramaN1_2026",
    "@abadiy_yoz1",
]

USERS_FILE = "user.json"
MOVIES_FILE = "movie.json"

bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=8)

waiting_for_video = set()


def load_json(path):
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {}


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_user(user_id):
    users = load_json(USERS_FILE)
    return users.get(str(user_id))


def register_user(message):
    users = load_json(USERS_FILE)
    uid = str(message.from_user.id)
    if uid not in users:
        users[uid] = {
            "name": message.from_user.first_name or "",
            "username": message.from_user.username or "",
            "role": "user",
        }
        save_json(USERS_FILE, users)
    return users[uid]


def is_admin(user_id):
    user = get_user(user_id)
    return bool(user) and user.get("role") == "admin"


def build_caption(code, movie):
    if isinstance(movie, dict):
        return (
            f"🎬 Nomi: {movie.get('name', '-')}\n"
            f"🌐 Davlati: {movie.get('country', '-')}\n"
            f"🚩 Tili: {movie.get('language', '-')}\n"
            f"💿 Sifati: {movie.get('quality', '-')}\n"
            f"📆 Yili: {movie.get('year', '-')}\n"
            f"🔑 Kod: {code}"
        )
    return f"🎬 Kod: {code}"


def get_file_id(movie):
    if isinstance(movie, dict):
        return movie.get("file_id")
    return movie


def is_subscribed(user_id):
    for channel in REQUIRED_CHANNELS:
        try:
            member = bot.get_chat_member(channel, user_id)
            if member.status in ("left", "kicked"):
                return False
        except Exception as e:
            logging.warning(f"Obuna tekshirishda xato ({channel}): {e}")
            return False
    return True


def send_subscribe_prompt(chat_id):
    markup = types.InlineKeyboardMarkup()
    for channel in REQUIRED_CHANNELS:
        username = channel.lstrip("@")
        markup.add(types.InlineKeyboardButton(text=f"➕ {channel}", url=f"https://t.me/{username}"))
    markup.add(types.InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_subscription"))
    bot.send_message(
        chat_id,
        "🔒 Botdan foydalanish uchun quyidagi kanal(lar)ga a'zo bo'ling, so'ng \"✅ Tekshirish\" tugmasini bosing:",
        reply_markup=markup
    )


@bot.callback_query_handler(func=lambda call: call.data == "check_subscription")
def check_subscription_callback(call):
    if is_subscribed(call.from_user.id):
        bot.answer_callback_query(call.id, "✅ Rahmat! Endi botdan foydalanishingiz mumkin.")
        bot.send_message(call.message.chat.id, "Kino kodini yuboring:")
    else:
        bot.answer_callback_query(call.id, "❌ Siz hali barcha kanallarga a'zo bo'lmadingiz.", show_alert=True)


@bot.message_handler(commands=["start"])
def start_handler(message):
    register_user(message)

    if not is_subscribed(message.from_user.id):
        send_subscribe_prompt(message.chat.id)
        return

    bot.send_message(
        message.chat.id,
        "Assalomu alaykum! 🎬\nKino kodini yuboring:"
    )


@bot.message_handler(commands=["list"])
def list_handler(message):
    if not is_admin(message.from_user.id):
        bot.send_message(message.chat.id, "❌ Bu buyruq faqat adminlar uchun.")
        return

    movies = load_json(MOVIES_FILE)
    if not movies:
        bot.send_message(message.chat.id, "📭 Hozircha hech qanday kino saqlanmagan.")
        return

    lines = [f"• {code}" for code in movies.keys()]
    text = "🎬 Saqlangan kino kodlari:\n\n" + "\n".join(lines)
    bot.send_message(message.chat.id, text)


@bot.message_handler(commands=["add"])
def add_handler(message):
    if not is_admin(message.from_user.id):
        bot.send_message(message.chat.id, "❌ Bu buyruq faqat adminlar uchun.")
        return

    waiting_for_video.add(message.from_user.id)
    bot.send_message(
        message.chat.id,
        "🎥 Videoni yuboring.\n"
        "Video tagiga (caption) shu formatda yozing:\n\n"
        "<code>kod | nomi | davlati | tili | sifati | yili</code>\n\n"
        "Masalan:\n"
        "<code>101 | Qasoskorlar | AQSH | Ingliz tilida | HD | 2024</code>",
        parse_mode="HTML"
    )


@bot.message_handler(content_types=["video"])
def video_handler(message):
    user_id = message.from_user.id

    if not is_admin(user_id):
        return

    caption = (message.caption or "").strip()
    if caption.lower().startswith("/add"):
        caption = caption[4:].strip()

    if not caption:
        bot.send_message(
            message.chat.id,
            "⚠️ Caption bo'sh. Format: kod | nomi | davlati | tili | sifati | yili"
        )
        return

    parts = [p.strip() for p in caption.split("|")]

    if len(parts) < 6:
        bot.send_message(
            message.chat.id,
            "⚠️ Format noto'g'ri. Shunday yozing:\n"
            "kod | nomi | davlati | tili | sifati | yili\n\n"
            "Masalan:\n"
            "101 | Qasoskorlar | AQSH | Ingliz tilida | HD | 2024"
        )
        return

    code, name, country, language, quality, year = parts[:6]

    movies = load_json(MOVIES_FILE)
    movies[code] = {
        "file_id": message.video.file_id,
        "name": name,
        "country": country,
        "language": language,
        "quality": quality,
        "year": year,
    }
    save_json(MOVIES_FILE, movies)

    waiting_for_video.discard(user_id)
    bot.send_message(message.chat.id, f"✅ Kino saqlandi. Kodi: {code}")


@bot.message_handler(content_types=["text"])
def code_handler(message):
    register_user(message)

    if not is_subscribed(message.from_user.id):
        send_subscribe_prompt(message.chat.id)
        return

    code = message.text.strip()
    movies = load_json(MOVIES_FILE)
    movie = movies.get(code)

    if not movie:
        bot.send_message(message.chat.id, "❌ Bunday kodli kino topilmadi. Kodni tekshirib qayta yuboring.")
        return

    file_id = get_file_id(movie)
    if not file_id:
        bot.send_message(message.chat.id, "❌ Bunday kodli kino topilmadi.")
        return

    bot.send_video(message.chat.id, file_id, caption=build_caption(code, movie))


web_app = Flask(__name__)


@web_app.route("/")
def health_check():
    return "Bot ishlayapti ✅"


def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    web_app.run(host="0.0.0.0", port=port)


if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()

    print("Bot ishga tushdi...")
    while True:
        try:
            bot.infinity_polling(timeout=30, long_polling_timeout=30)
        except Exception as e:
            logging.error(f"Botda kutilmagan xato, 5 soniyadan keyin qayta urinamiz: {e}")
            import time
            time.sleep(5)