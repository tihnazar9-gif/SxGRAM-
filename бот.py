import telebot
from telebot import types
import sqlite3
from datetime import datetime
import random
import string

TOKEN = "8950802981:AAEYxMcSrD5aFGj6dq6LJ0-sqXO1PYyYLds"
ADMIN_USER_ID = 8191787127

bot = telebot.TeleBot(TOKEN)

conn = sqlite3.connect('sxgram.db', check_same_thread=False)
cursor = conn.cursor()

cursor.executescript('''
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        grams REAL DEFAULT 500.0,
        is_admin INTEGER DEFAULT 0,
        blocked INTEGER DEFAULT 0,
        block_reason TEXT
    );
    CREATE TABLE IF NOT EXISTS campaigns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_id INTEGER,
        channel_id INTEGER,
        channel_name TEXT,
        price_per_sub REAL,
        total_needed INTEGER,
        current_subs INTEGER DEFAULT 0,
        status TEXT DEFAULT 'active',
        created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS user_earnings (
        user_id INTEGER,
        campaign_id INTEGER,
        PRIMARY KEY (user_id, campaign_id)
    );
    CREATE TABLE IF NOT EXISTS cheques (
        code TEXT PRIMARY KEY,
        amount REAL,
        creator_id INTEGER,
        is_used INTEGER DEFAULT 0,
        created_at TEXT
    );
''')
conn.commit()


def main_keyboard(is_admin=False):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add("📢 Создать кампанию", "💰 Баланс GRAM")
    markup.add("📋 Мои кампании", "💸 Заработать")
    markup.add("👤 Личный кабинет", "💸 Создать чек")
    if is_admin:
        markup.add("👑 Админ панель")
    return markup


def is_blocked(user_id):
    cursor.execute("SELECT blocked FROM users WHERE user_id = ?", (user_id,))
    r = cursor.fetchone()
    return r and r[0] == 1


# ==================== СТАРТ ====================
@bot.message_handler(commands=['start'])
def start(message):
    if is_blocked(message.from_user.id):
        return bot.send_message(message.chat.id, "⛔ Вы заблокированы.")
    
    cursor.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (message.from_user.id, message.from_user.username))
    if message.from_user.id == ADMIN_USER_ID:
        cursor.execute("UPDATE users SET is_admin = 1 WHERE user_id = ?", (message.from_user.id,))
    conn.commit()

    if len(message.text.split()) > 1 and "check_" in message.text:
        activate_check(message, message.text.split("check_")[1])
        return

    bot.send_message(message.chat.id, "<b>Добро пожаловать в SxGram</b>", parse_mode='HTML', reply_markup=main_keyboard(message.from_user.id == ADMIN_USER_ID))


# ==================== БАЛАНС ====================
@bot.message_handler(func=lambda m: m.text == "💰 Баланс GRAM")
def balance(message):
    if is_blocked(message.from_user.id): return bot.send_message(message.chat.id, "⛔ Вы заблокированы.")
    cursor.execute("SELECT grams FROM users WHERE user_id = ?", (message.from_user.id,))
    r = cursor.fetchone()
    grams = r[0] if r else 0.0
    bot.send_message(message.chat.id, f"💰 Баланс: <b>{grams:.2f} GRAM</b>", parse_mode='HTML')


# ==================== ЛИЧНЫЙ КАБИНЕТ ====================
@bot.message_handler(func=lambda m: m.text == "👤 Личный кабинет")
def profile(message):
    if is_blocked(message.from_user.id): return bot.send_message(message.chat.id, "⛔ Вы заблокированы.")
    cursor.execute("SELECT grams, is_admin FROM users WHERE user_id = ?", (message.from_user.id,))
    r = cursor.fetchone()
    grams = r[0] if r else 0.0
    status = "👑 Администратор" if r and r[1] else "👤 Пользователь"
    bot.send_message(message.chat.id, f"<b>👤 Личный кабинет</b>\n🆔 ID: <code>{message.from_user.id}</code>\n🔰 Статус: <b>{status}</b>\n💰 Баланс: <b>{grams:.2f} GRAM</b>", parse_mode='HTML')


# ==================== СОЗДАТЬ КАМПАНИЮ ====================
@bot.message_handler(func=lambda m: m.text == "📢 Создать кампанию")
def create_campaign_start(message):
    if is_blocked(message.from_user.id): return bot.send_message(message.chat.id, "⛔ Вы заблокированы.")
    bot.send_message(message.chat.id, "🔗 Отправь ссылку на канал или ID:")
    bot.register_next_step_handler(message, process_channel)

def process_channel(message):
    try:
        if message.text.startswith('@'):
            chat = bot.get_chat(message.text)
            ch_id = chat.id
            name = chat.title
        else:
            ch_id = int(message.text)
            chat = bot.get_chat(ch_id)
            name = chat.title or f"Канал {ch_id}"
        bot.send_message(message.chat.id, "👥 Сколько нужно подписчиков?")
        bot.register_next_step_handler(message, process_needed, ch_id, name)
    except:
        bot.send_message(message.chat.id, "❌ Канал не найден.")

def process_needed(message, ch_id, name):
    try:
        needed = int(message.text)
        bot.send_message(message.chat.id, "💵 Цена за 1 подписку (мин. 750)?")
        bot.register_next_step_handler(message, process_price, ch_id, name, needed)
    except:
        bot.send_message(message.chat.id, "❌ Введите число.")

def process_price(message, ch_id, name, needed):
    try:
        price = float(message.text)
        if price < 750: return bot.send_message(message.chat.id, "❌ Минимум 750 GRAM")
        total = price * needed
        cursor.execute("SELECT grams FROM users WHERE user_id = ?", (message.from_user.id,))
        if cursor.fetchone()[0] < total:
            return bot.send_message(message.chat.id, "❌ Недостаточно GRAM")
        cursor.execute("INSERT INTO campaigns (owner_id, channel_id, channel_name, price_per_sub, total_needed, created_at) VALUES (?,?,?,?,?,?)",
                       (message.from_user.id, ch_id, name, price, needed, datetime.now().isoformat()))
        cursor.execute("UPDATE users SET grams = grams - ? WHERE user_id = ?", (total, message.from_user.id))
        conn.commit()
        bot.send_message(message.chat.id, f"✅ Кампания создана!\nКанал: {name}")
    except:
        bot.send_message(message.chat.id, "❌ Ошибка создания.")


# ==================== МОИ КАМПАНИИ ====================
@bot.message_handler(func=lambda m: m.text == "📋 Мои кампании")
def my_campaigns(message):
    if is_blocked(message.from_user.id): return bot.send_message(message.chat.id, "⛔ Вы заблокированы.")
    cursor.execute("SELECT id, channel_name, price_per_sub, total_needed, current_subs, status FROM campaigns WHERE owner_id = ? ORDER BY id DESC", (message.from_user.id,))
    camps = cursor.fetchall()
    if not camps:
        return bot.send_message(message.chat.id, "У вас нет кампаний.")
    text = "<b>Ваши кампании:</b>\n\n"
    for c in camps:
        text += f"ID: {c[0]} | {c[1]}\nПрогресс: {c[4]}/{c[3]} | {c[2]} GRAM | {'🟢 Активна' if c[5]=='active' else '🔴 Завершена'}\n\n"
    bot.send_message(message.chat.id, text, parse_mode='HTML')


# ==================== ЗАРАБОТАТЬ ====================
@bot.message_handler(func=lambda m: m.text == "💸 Заработать")
def earn(message):
    if is_blocked(message.from_user.id): return bot.send_message(message.chat.id, "⛔ Вы заблокированы.")
    cursor.execute("SELECT id, channel_name, price_per_sub, channel_id FROM campaigns WHERE status = 'active'")
    camps = cursor.fetchall()
    if not camps:
        return bot.send_message(message.chat.id, "Нет активных заданий.")
    markup = types.InlineKeyboardMarkup(row_width=1)
    for c in camps:
        markup.add(types.InlineKeyboardButton(f"{c[1]} — {c[2]} GRAM", callback_data=f"task_{c[0]}"))
    bot.send_message(message.chat.id, "<b>💸 Активные задания</b>", parse_mode='HTML', reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("task_"))
def show_task(call):
    camp_id = int(call.data.split("_")[1])
    if cursor.execute("SELECT 1 FROM user_earnings WHERE user_id=? AND campaign_id=?", (call.from_user.id, camp_id)).fetchone():
        return bot.answer_callback_query(call.id, "Уже выполнено", show_alert=True)
    
    cursor.execute("SELECT channel_name, price_per_sub, channel_id FROM campaigns WHERE id=?", (camp_id,))
    camp = cursor.fetchone()
    link = f"https://t.me/c/{str(camp[2]).replace('-100','')}"
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📢 Перейти в канал", url=link))
    markup.add(types.InlineKeyboardButton("✅ Проверить подписку", callback_data=f"check_{camp_id}"))
    
    bot.edit_message_text(f"<b>{camp[0]}</b>\nНаграда: <b>{camp[1]} GRAM</b>", call.message.chat.id, call.message.message_id, parse_mode='HTML', reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("check_"))
def check_subscription(call):
    camp_id = int(call.data.split("_")[1])
    cursor.execute("SELECT channel_id, price_per_sub FROM campaigns WHERE id=?", (camp_id,))
    camp = cursor.fetchone()
    try:
        member = bot.get_chat_member(camp[0], call.from_user.id)
        if member.status in ["member", "administrator", "creator"]:
            cursor.execute("UPDATE users SET grams = grams + ? WHERE user_id = ?", (camp[1], call.from_user.id))
            cursor.execute("INSERT INTO user_earnings (user_id, campaign_id) VALUES (?,?)", (call.from_user.id, camp_id))
            cursor.execute("UPDATE campaigns SET current_subs = current_subs + 1 WHERE id = ?", (camp_id,))
            conn.commit()
            bot.answer_callback_query(call.id, f"✅ +{camp[1]} GRAM", show_alert=True)
            bot.edit_message_text("✅ Задание выполнено! Награда начислена.", call.message.chat.id, call.message.message_id)
        else:
            bot.answer_callback_query(call.id, "❌ Сначала подпишись!", show_alert=True)
    except:
        bot.answer_callback_query(call.id, "Ошибка проверки", show_alert=True)


# ==================== СОЗДАТЬ ЧЕК ====================
@bot.message_handler(func=lambda m: m.text == "💸 Создать чек")
def create_check_start(message):
    if is_blocked(message.from_user.id): return bot.send_message(message.chat.id, "⛔ Вы заблокированы.")
    bot.send_message(message.chat.id, "Введите сумму чека:")
    bot.register_next_step_handler(message, process_check_amount)

def process_check_amount(message):
    try:
        amount = float(message.text)
        cursor.execute("SELECT grams FROM users WHERE user_id = ?", (message.from_user.id,))
        if cursor.fetchone()[0] < amount:
            return bot.send_message(message.chat.id, "❌ Недостаточно GRAM")
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=10))
        cursor.execute("UPDATE users SET grams = grams - ? WHERE user_id = ?", (amount, message.from_user.id))
        cursor.execute("INSERT INTO cheques (code, amount, creator_id, created_at) VALUES (?,?,?,?)", (code, amount, message.from_user.id, datetime.now().isoformat()))
        conn.commit()
        link = f"https://t.me/{bot.get_me().username}?start=check_{code}"
        bot.send_message(message.chat.id, f"✅ Чек создан!\nСумма: {amount}\nСсылка: {link}", disable_web_page_preview=True)
    except:
        bot.send_message(message.chat.id, "❌ Неверная сумма.")


def activate_check(message, code):
    cursor.execute("SELECT amount, is_used FROM cheques WHERE code = ?", (code,))
    check = cursor.fetchone()
    if not check or check[1]:
        return bot.send_message(message.chat.id, "❌ Чек недействителен.")
    cursor.execute("UPDATE users SET grams = grams + ? WHERE user_id = ?", (check[0], message.from_user.id))
    cursor.execute("UPDATE cheques SET is_used = 1 WHERE code = ?", (code,))
    conn.commit()
    bot.send_message(message.chat.id, f"✅ +{check[0]} GRAM")


# ==================== АДМИН ПАНЕЛЬ ====================
@bot.message_handler(func=lambda m: m.text == "👑 Админ панель")
def admin_panel(message):
    if message.from_user.id != ADMIN_USER_ID: return bot.send_message(message.chat.id, "⛔ Нет доступа.")
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(types.InlineKeyboardButton("💰 Выдать GRAM", callback_data="admin_give"))
    markup.add(types.InlineKeyboardButton("🚫 Заблокировать", callback_data="admin_block"))
    markup.add(types.InlineKeyboardButton("✅ Разблокировать", callback_data="admin_unblock"))
    bot.send_message(message.chat.id, "<b>👑 Админ Панель</b>", parse_mode='HTML', reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_"))
def admin_callback(call):
    if call.from_user.id != ADMIN_USER_ID: return
    action = call.data.split("_")[1]
    if action == "give":
        bot.send_message(call.message.chat.id, "Введите: `@username сумма`")
        bot.register_next_step_handler(call.message, process_give)
    elif action == "block":
        bot.send_message(call.message.chat.id, "Введите: `@username причина`")
        bot.register_next_step_handler(call.message, process_block)
    elif action == "unblock":
        bot.send_message(call.message.chat.id, "Введите `@username`")
        bot.register_next_step_handler(call.message, process_unblock)


def process_give(message):
    try:
        username, amount = message.text.replace('@','').split()
        amount = float(amount)
        cursor.execute("SELECT user_id FROM users WHERE LOWER(username) = ?", (username.lower(),))
        res = cursor.fetchone()
        if not res: return bot.send_message(message.chat.id, "Пользователь не найден.")
        cursor.execute("UPDATE users SET grams = grams + ? WHERE user_id = ?", (amount, res[0]))
        conn.commit()
        bot.send_message(message.chat.id, f"✅ Выдано {amount} GRAM @{username}")
    except:
        bot.send_message(message.chat.id, "Неверный формат.")


def process_block(message):
    try:
        parts = message.text.replace('@','').split(maxsplit=1)
        username = parts[0].lower()
        reason = parts[1] if len(parts) > 1 else "Без причины"
        cursor.execute("SELECT user_id FROM users WHERE LOWER(username) = ?", (username,))
        res = cursor.fetchone()
        if not res: return bot.send_message(message.chat.id, "Пользователь не найден.")
        cursor.execute("UPDATE users SET blocked=1, block_reason=? WHERE user_id=?", (reason, res[0]))
        conn.commit()
        bot.send_message(message.chat.id, f"🚫 @{username} заблокирован.")
    except:
        bot.send_message(message.chat.id, "Неверный формат.")


def process_unblock(message):
    try:
        username = message.text.replace('@','').strip().lower()
        cursor.execute("SELECT user_id FROM users WHERE LOWER(username) = ?", (username,))
        res = cursor.fetchone()
        if not res: return bot.send_message(message.chat.id, "Пользователь не найден.")
        cursor.execute("UPDATE users SET blocked=0, block_reason=NULL WHERE user_id=?", (res[0],))
        conn.commit()
        bot.send_message(message.chat.id, f"✅ @{username} разблокирован.")
    except:
        bot.send_message(message.chat.id, "Ошибка.")


if __name__ == "__main__":
    print("SxGram бот запущен успешно!")
    bot.infinity_polling()