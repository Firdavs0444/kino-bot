import json
import os
import logging
import telebot

logging.basicConfig(level=logging.INFO)
telebot.logger.setLevel(logging.DEBUG)

# ============ SOZLAMALAR ============
BOT_TOKEN = "8747524748:AAFCsY01ZOSRfunqYRWx6RJDAL0Y-ESxxQU"

USERS_FILE = "user.json"
MOVIES_FILE = "movie.json"

bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=8)

# Admin video yuborishini kutayotgan holatni RAM da saqlaymiz (tezlik uchun)
waiting_for_video = set()


# ============ JSON YORDAMCHI FUNKSIYALAR ============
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
            "role": "user",   # rolni siz o'zingiz qo'lda "admin" ga o'zgartirasiz
        }
        save_json(USERS_FILE, users)
    return users[uid]


def is_admin(user_id):
    user = get_user(user_id)
    return bool(user) and user.get("role") == "admin"


# ============ /start ============
@bot.message_handler(commands=["start"])
def start_handler(message):
    register_user(message)
    bot.send_message(
        message.chat.id,
        "Assalomu alaykum! 🎬\nKino kodini yuboring:"
    )


# ============ /add (faqat admin) ============
@bot.message_handler(commands=["add"])
def add_handler(message):
    if not is_admin(message.from_user.id):
        bot.send_message(message.chat.id, "❌ Bu buyruq faqat adminlar uchun.")
        return

    waiting_for_video.add(message.from_user.id)
    bot.send_message(
        message.chat.id,
        "🎥 Videoni yuboring.\n"
        "Video tagiga (caption) kino kodini yozing. Masalan: 101"
    )


# ============ Admin video yuboradi (caption = kino kodi) ============
@bot.message_handler(content_types=["video"])
def video_handler(message):
    user_id = message.from_user.id

    if user_id not in waiting_for_video or not is_admin(user_id):
        return  # kutilmagan video, e'tiborsiz qoldiramiz

    code = (message.caption or "").strip()
    if not code:
        bot.send_message(
            message.chat.id,
            "⚠️ Kino kodi yozilmadi. Video captioniga kodni yozib qayta yuboring."
        )
        return

    movies = load_json(MOVIES_FILE)
    movies[code] = message.video.file_id
    save_json(MOVIES_FILE, movies)

    waiting_for_video.discard(user_id)
    bot.send_message(message.chat.id, f"✅ Kino saqlandi. Kodi: {code}")


# ============ Foydalanuvchi kino kodini yuboradi ============
@bot.message_handler(content_types=["text"])
def code_handler(message):
    # /start va /add allaqachon yuqorida ushlangan, bu yerga faqat oddiy matn keladi
    register_user(message)  # ehtiyot uchun, agar avval /start bosmagan bo'lsa ham ro'yxatga oladi

    code = message.text.strip()
    movies = load_json(MOVIES_FILE)
    file_id = movies.get(code)

    if file_id:
        bot.send_video(message.chat.id, file_id, caption=f"🎬 Kod: {code}")
    else:
        bot.send_message(message.chat.id, "❌ Bunday kodli kino topilmadi. Kodni tekshirib qayta yuboring.")


# ============ BOTNI ISHGA TUSHIRISH ============
if __name__ == "__main__":
    print("Bot ishga tushdi...")
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)