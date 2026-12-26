import os
import sys
import logging
import random
import asyncio
import sqlite3
import aiohttp
from datetime import datetime, timedelta
from threading import Thread
from flask import Flask

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup,
    InlineKeyboardButton, LabeledPrice, PreCheckoutQuery
)

# ==========================================
# 0. ВЕБ-СЕРВЕР ДЛЯ РАЗВЕРТЫВАНИЯ (24/7)
# ==========================================
app = Flask('')


@app.route('/')
def home():
    return "Stars Manager Bot is active 24/7!"


@app.route('/healthz')
def healthz():
    return "OK", 200


def run_flask():
    port = int(os.environ.get("PORT", "8080"))
    app.run(host='0.0.0.0', port=port, use_reloader=False)


def keep_alive():
    t = Thread(target=run_flask, daemon=True)
    t.start()


keep_alive()

# ==========================================
# 1. НАСТРОЙКИ И БАЗА ДАННЫХ
# ==========================================
logging.basicConfig(level=logging.INFO)

API_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not API_TOKEN:
    logging.error("BOT_TOKEN не задан в переменных окружения!")
    sys.exit(1)

MONOBANK_JAR = "https://send.monobank.ua/jar/8wVnXzoF3f"
CARD_DETAILS = "4441 0000 0000 0000"
OWNER_USERNAME = "nlyxx2686"

try:
    OWNER_ID = int(os.environ.get("OWNER_ID", "123456789").strip())
except ValueError:
    logging.error("OWNER_ID должен быть целым числом!")
    sys.exit(1)

ADMIN_IDS = [OWNER_ID]

bot = Bot(token=API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

conn = sqlite3.connect("bot_database.db", check_same_thread=False)
cursor = conn.cursor()


def clean_username(username: str) -> str:
    if not username:
        return ""
    return username.replace("@", "").strip().lower()


def init_db():
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT UNIQUE,
        lang TEXT DEFAULT 'ru',
        rank INTEGER DEFAULT 0,
        roles TEXT DEFAULT '',
        coins INTEGER DEFAULT 0,
        exp INTEGER DEFAULT 0,
        level INTEGER DEFAULT 1,
        rep INTEGER DEFAULT 0,
        streak INTEGER DEFAULT 0,
        last_bonus TEXT,
        rep_given_today INTEGER DEFAULT 0,
        last_rep_date TEXT,
        vip_until TEXT,
        msg_count INTEGER DEFAULT 0,
        duel_wins INTEGER DEFAULT 0,
        custom_nickname TEXT,
        muted_until TEXT,
        rep_muted_until TEXT,
        warns INTEGER DEFAULT 0,
        gwarns INTEGER DEFAULT 0,
        role TEXT DEFAULT 'User',
        zdkd INTEGER DEFAULT 0,
        last_active TEXT,
        last_command TEXT,
        total_donated_uah INTEGER DEFAULT 0,
        total_donated_stars INTEGER DEFAULT 0
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS global_bans (
        user_id INTEGER PRIMARY KEY,
        reason TEXT,
        by_user TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS global_warns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        reason TEXT,
        by_user TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS custom_roles (
        role_id INTEGER PRIMARY KEY AUTOINCREMENT,
        creator_id INTEGER,
        chat_id INTEGER,
        text TEXT,
        color_code TEXT,
        price INTEGER DEFAULT 0,
        monthly_income INTEGER DEFAULT 0
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS user_roles_owned (
        user_id INTEGER,
        role_id INTEGER
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER,
        user_id INTEGER,
        target_id INTEGER,
        text TEXT,
        status TEXT DEFAULT 'pending',
        assigned_role INTEGER DEFAULT 0
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS chat_settings (
        chat_id INTEGER PRIMARY KEY,
        rules TEXT DEFAULT '',
        shop_exp_rate INTEGER DEFAULT 10
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS logs_access (
        user_id INTEGER PRIMARY KEY,
        level INTEGER DEFAULT 0
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS known_chats (
        chat_id INTEGER PRIMARY KEY,
        chat_title TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS pending_vip_orders (
        order_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        period TEXT,
        price TEXT,
        currency TEXT,
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS pending_money_orders (
        order_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        coins INTEGER,
        price TEXT,
        currency TEXT,
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS vip_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        price TEXT,
        currency TEXT,
        period TEXT,
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS donats_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        type TEXT,
        amount TEXT,
        currency TEXT,
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS blago_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        amount TEXT,
        currency TEXT,
        status TEXT DEFAULT 'pending',
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS tex_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS obgban_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        reason TEXT,
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS obgwarn_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        reason TEXT,
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS obnyl_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        old_coins INTEGER,
        old_exp INTEGER,
        old_level INTEGER,
        old_rep INTEGER,
        old_rank INTEGER,
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS marriages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user1_id INTEGER,
        user2_id INTEGER,
        wedding_date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS promocodes (
        code TEXT PRIMARY KEY,
        coins INTEGER,
        activations_left INTEGER,
        created_at TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS used_promos (
        user_id INTEGER,
        code TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS admin_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        admin_id INTEGER,
        admin_username TEXT,
        target_id INTEGER,
        target_username TEXT,
        action TEXT,
        reason TEXT,
        date TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS ungban_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        applicant_id INTEGER,
        applicant_username TEXT,
        target_id INTEGER,
        target_username TEXT,
        reason TEXT,
        date TEXT
    )''')

    for alter_sql in [
        "ALTER TABLE users ADD COLUMN last_active TEXT",
        "ALTER TABLE users ADD COLUMN last_command TEXT",
        "ALTER TABLE users ADD COLUMN total_donated_uah INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN total_donated_stars INTEGER DEFAULT 0",
        "ALTER TABLE promocodes ADD COLUMN created_at TEXT",
    ]:
        try:
            cursor.execute(alter_sql)
        except sqlite3.OperationalError:
            pass

    conn.commit()


init_db()

# ==========================================
# 2. ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ БАЗЫ ДАННЫХ
# ==========================================
def get_user(user_id: int = None, username: str = ""):
    row = None
    u_clean = clean_username(username)

    if user_id:
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
    elif u_clean:
        cursor.execute("SELECT * FROM users WHERE LOWER(username) = ?", (u_clean,))
        row = cursor.fetchone()

    if not row and user_id:
        rank = 10 if user_id == OWNER_ID or (u_clean and u_clean == OWNER_USERNAME.lower()) else 0
        role = "Owner" if rank == 10 else "User"
        cursor.execute(
            "INSERT INTO users (user_id, username, rank, role, coins) VALUES (?, ?, ?, ?, ?)",
            (user_id, u_clean, rank, role, 100)
        )
        conn.commit()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
    elif row and u_clean and row[1] != u_clean:
        cursor.execute("UPDATE users SET username = ? WHERE user_id = ?", (u_clean, row[0]))
        conn.commit()

    return row


def update_user(user_id: int, **kwargs):
    if not kwargs:
        return
    fields = ", ".join([f"{k} = ?" for k in kwargs.keys()])
    values = list(kwargs.values()) + [user_id]
    cursor.execute(f"UPDATE users SET {fields} WHERE user_id = ?", values)
    conn.commit()


def set_role(username_or_id, new_role: str, new_rank: int = None):
    if str(username_or_id).isdigit():
        if new_rank is not None:
            cursor.execute(
                "UPDATE users SET role = ?, rank = ? WHERE user_id = ?",
                (new_role, new_rank, int(username_or_id))
            )
        else:
            cursor.execute(
                "UPDATE users SET role = ? WHERE user_id = ?",
                (new_role, int(username_or_id))
            )
    else:
        u_clean = clean_username(str(username_or_id))
        if new_rank is not None:
            cursor.execute(
                "UPDATE users SET role = ?, rank = ? WHERE LOWER(username) = ?",
                (new_role, new_rank, u_clean)
            )
        else:
            cursor.execute(
                "UPDATE users SET role = ? WHERE LOWER(username) = ?",
                (new_role, u_clean)
            )
    conn.commit()
    return cursor.rowcount > 0


def is_vip(user_row) -> bool:
    if not user_row or not user_row[13]:
        return False
    if user_row[13] == 'forever':
        return True
    try:
        until = datetime.strptime(user_row[13], "%Y-%m-%d %H:%M:%S")
        return datetime.now() < until
    except Exception:
        return False


def add_vip_time(user_id: int, period: str):
    user = get_user(user_id=user_id)
    if period.lower() in ["forever", "навсегда"]:
        update_user(user_id, vip_until="forever")
        return

    days_to_add = int(period) * 30 if period.isdigit() else 7
    now = datetime.now()

    if is_vip(user) and user[13] != 'forever':
        current_until = datetime.strptime(user[13], "%Y-%m-%d %H:%M:%S")
        new_until = current_until + timedelta(days=days_to_add)
    else:
        new_until = now + timedelta(days=days_to_add)

    update_user(user_id, vip_until=new_until.strftime("%Y-%m-%d %H:%M:%S"))


def check_gban(user_id: int) -> bool:
    if user_id == OWNER_ID:
        return False
    cursor.execute("SELECT 1 FROM global_bans WHERE user_id = ?", (user_id,))
    return cursor.fetchone() is not None


def add_gwarn(user_id: int, reason: str, by_user: str):
    user = get_user(user_id=user_id)
    donated_uah = user[25] if user and len(user) > 25 and user[25] else 0
    if donated_uah >= 450:
        return False, "Автоматически снят gwarn (пользователь пожертвовал >= 450 грн)!"

    cursor.execute(
        "INSERT INTO global_warns (user_id, reason, by_user) VALUES (?, ?, ?)",
        (user_id, reason, by_user)
    )
    conn.commit()
    cursor.execute("SELECT COUNT(*) FROM global_warns WHERE user_id = ?", (user_id,))
    cnt = cursor.fetchone()[0]
    update_user(user_id, gwarns=cnt)

    if cnt >= 3:
        cursor.execute(
            "INSERT OR REPLACE INTO global_bans (user_id, reason, by_user) VALUES (?, ?, ?)",
            (user_id, "Авто-GBAN за 3/3 GWARN", "System")
        )
        conn.commit()
        return True, "3/3 GWARN! Автоматический GBAN."
    return False, f"GWARN выдан! ({cnt}/3)"


def add_donat_record(user_id: int, username: str, type_str: str, amount_str: str, currency: str, numeric_uah: int = 0):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    cursor.execute(
        "INSERT INTO donats_history (user_id, username, type, amount, currency, date) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, clean_username(username), type_str, amount_str, currency, now_str)
    )
    if numeric_uah > 0:
        user = get_user(user_id=user_id)
        current_donated = user[25] if user and len(user) > 25 and user[25] else 0
        update_user(user_id, total_donated_uah=current_donated + numeric_uah)
    conn.commit()

# ==========================================
# 3. FSM СОСТОЯНИЯ И ПРАЙС-ЛИСТЫ
# ==========================================
class AdminProcessOrder(StatesGroup):
    waiting_for_details = State()


class AdminRejectOrder(StatesGroup):
    waiting_for_reason = State()
    order_type = State()
    order_id = State()


class BlagoState(StatesGroup):
    waiting_for_username = State()


class ObgbanState(StatesGroup):
    waiting_for_reason = State()


class ObgwarnState(StatesGroup):
    waiting_for_reason = State()


PRICES_UAH = {
    "1": {"price": 30, "text": "1 месяц — 30 грн"},
    "3": {"price": 75, "text": "3 месяца — 75 грн"},
    "6": {"price": 130, "text": "6 месяцев — 130 грн"},
    "12": {"price": 210, "text": "12 месяцев — 210 грн"},
    "forever": {"price": 500, "text": "Навсегда — 500 грн"},
}

STARS_PACKS = [1, 5, 10, 20, 25, 50, 100, 150, 200, 250, 300, 500, 1000]

MONEY_PACKS_UAH = {
    "1000": {"coins": 1000, "price": 15, "text": "1,000 монет — 15 грн"},
    "5000": {"coins": 5000, "price": 70, "text": "5,000 монет — 70 грн"},
    "10000": {"coins": 10000, "price": 110, "text": "10,000 монет — 110 грн"},
    "15000": {"coins": 15000, "price": 140, "text": "15,000 монет — 140 грн"},
    "20000": {"coins": 20000, "price": 180, "text": "20,000 монет — 180 грн"},
}

# ==========================================
# 4. МИДДЛВАРИ И ОТСЛЕЖИВАНИЕ ДОБАВЛЕНИЯ БОТА
# ==========================================
@dp.message.middleware()
async def global_middleware(handler, event: Message, data):
    if not event.from_user:
        return await handler(event, data)

    user_id = event.from_user.id
    username = event.from_user.username or ""

    if event.chat and event.chat.type in ['group', 'supergroup']:
        cursor.execute(
            "INSERT OR REPLACE INTO known_chats (chat_id, chat_title) VALUES (?, ?)",
            (event.chat.id, event.chat.title or "Group")
        )
        conn.commit()

    if event.new_chat_members:
        me = await bot.me()
        for member in event.new_chat_members:
            if member.id == me.id:
                update_user(user_id, rank=6, role="Главный Администратор (ГА)")
                await event.answer(
                    f"👑 Пользователь @{username or user_id} пригласил бота в группу и автоматически получил права <b>Главного Администратора (ГА, 6 уровень)</b>!",
                    parse_mode="HTML"
                )

    if user_id != OWNER_ID and check_gban(user_id):
        try:
            if event.chat:
                await bot.ban_chat_member(event.chat.id, user_id)
            await event.answer(
                f"🚨 Пользователь @{username or user_id} имеет <b>GBAN</b> и был удалён из чата!",
                parse_mode="HTML"
            )
        except Exception:
            pass
        return

    user = get_user(user_id=user_id, username=username)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    last_cmd = event.text if event.text else "Сообщение/Медиа"

    cursor.execute(
        "UPDATE users SET msg_count = msg_count + 1, last_active = ?, last_command = ? WHERE user_id = ?",
        (now_str, last_cmd[:200], user_id)
    )
    conn.commit()

    return await handler(event, data)

# ==========================================
# 5. ОСНОВНЫЕ КОМАНДЫ, ПРОФИЛЬ И СПРАВКА
# ==========================================
@dp.message(Command("start"))
async def cmd_start(message: Message, command: CommandObject):
    user_id = message.from_user.id
    username = message.from_user.username

    if message.chat and message.chat.type in ['group', 'supergroup'] and command and command.args == "owner":
        update_user(user_id, rank=6, role="Главный Администратор (ГА)")
        await message.answer("👑 Вы назначены Главным Администратором (ГА) этой группы за приглашение бота!")
        return

    if not username:
        await message.answer("⚠️ У вас не установлен Username в Настройках Telegram! Установите его, чтобы пользоваться ботом.")
        return

    user = get_user(user_id=user_id, username=username)
    await message.answer(
        f"Привет снова, @{clean_username(username)}! Ваш баланс: <b>{user[5]}</b> монет.",
        parse_mode="HTML"
    )


@dp.message(Command("ip"))
async def cmd_ip(message: Message, command: CommandObject):
    user = get_user(user_id=message.from_user.id)
    if user[3] < 7:
        return await message.answer("❌ Команда <code>/ip</code> доступна с 7+ ранга управления!", parse_mode="HTML")

    if not (command and command.args):
        return await message.answer("⚠️ Укажите IP-адрес: <code>/ip 8.8.8.8</code>", parse_mode="HTML")

    ip_address = command.args.split()[0]
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(f"http://ip-api.com/json/{ip_address}?lang=ru") as resp:
                if resp.status != 200:
                    return await message.answer("❌ Не удалось получить данные по данному IP.")
                data = await resp.json()
                if data.get("status") == "fail":
                    return await message.answer(f"❌ Ошибка: {data.get('message', 'Неверный IP')}")

                text = (
                    f"🌐 <b>Информация по IP:</b> <code>{ip_address}</code>\n\n"
                    f"🌍 Страна: <b>{data.get('country', '-')} ({data.get('countryCode', '-')})</b>\n"
                    f"🏙 Регион/Город: <b>{data.get('regionName', '-')}, {data.get('city', '-')}</b>\n"
                    f"📮 Почтовый индекс: <b>{data.get('zip', '-')}</b>\n"
                    f"📡 Провайдер (ISP): <b>{data.get('isp', '-')}</b>\n"
                    f"🏢 Организация: <b>{data.get('org', '-')}</b>\n"
                    f"📌 Координаты: <code>{data.get('lat', '-')}, {data.get('lon', '-')}</code>"
                )
                await message.answer(text, parse_mode="HTML")
        except Exception as e:
            await message.answer(f"❌ Произошла ошибка при запросе к API: {e}")


@dp.message(Command("zov"))
async def cmd_zov(message: Message, command: CommandObject):
    user = get_user(user_id=message.from_user.id)
    if user[3] < 3:
        return await message.answer("❌ Команда <code>/zov</code> доступна с 3+ ранга!", parse_mode="HTML")

    reason = command.args if (command and command.args) else "Общий сбор!"
    await message.answer(f"📢 <b>ВНИМАНИЕ ВСЕМ!</b> @everyone\nПричина: <b>{reason}</b>", parse_mode="HTML")

    for _ in range(5):
        await message.answer(reason)
        await asyncio.sleep(0.5)


@dp.message(Command("id"))
async def cmd_id(message: Message, command: CommandObject):
    if message.reply_to_message:
        target_user = message.reply_to_message.from_user
        return await message.answer(
            f"👤 <b>Пользователь:</b> @{target_user.username or 'без_юзернейма'}\n"
            f"🆔 <b>ID:</b> <code>{target_user.id}</code>",
            parse_mode="HTML"
        )
    await message.answer(
        f"👤 <b>Ваш профиль:</b> @{message.from_user.username or 'без_юзернейма'}\n"
        f"🆔 <b>Ваш ID:</b> <code>{message.from_user.id}</code>",
        parse_mode="HTML"
    )


@dp.message(Command("q"))
async def cmd_q(message: Message):
    if not message.chat or message.chat.type not in ['group', 'supergroup']:
        return await message.answer("❌ Команда работает только в групповых чатах.")
    try:
        await bot.ban_chat_member(message.chat.id, message.from_user.id)
        await bot.unban_chat_member(message.chat.id, message.from_user.id)
        await message.answer("👋 Вы успешно вышли из группы по собственному желанию.")
    except Exception as e:
        await message.answer(f"❌ Не удалось выйти из чата: {e}")


@dp.message(Command("obgban"))
async def cmd_obgban(message: Message, state: FSMContext):
    if not message.chat or message.chat.type != 'private':
        return await message.answer("⚠️ Команду <code>/obgban</code> нужно писать строго в ЛС бота!", parse_mode="HTML")
    uid = message.from_user.id
    if not check_gban(uid):
        return await message.answer("❌ У вас нет активного GBAN, обжаловать нечего.")

    await message.answer("📝 <b>Обжалование GBAN</b>\n\nОпишите подробно причину обжалования:", parse_mode="HTML")
    await state.set_state(ObgbanState.waiting_for_reason)


@dp.message(ObgbanState.waiting_for_reason)
async def process_obgban_text(message: Message, state: FSMContext):
    uid = message.from_user.id
    uname = message.from_user.username or f"ID:{uid}"
    reason = message.text or ""
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    cursor.execute(
        "INSERT INTO obgban_requests (user_id, username, reason, date) VALUES (?, ?, ?, ?)",
        (uid, uname, reason, date_str)
    )
    conn.commit()
    await state.clear()
    await message.answer("✅ Заявка на обжалование GBAN отправлена 9+ рангам!")


@dp.message(Command("Obgwarn"))
async def cmd_obgwarn(message: Message, state: FSMContext):
    if not message.chat or message.chat.type != 'private':
        return await message.answer("⚠️ Команду <code>/Obgwarn</code> нужно писать строго в ЛС бота!", parse_mode="HTML")
    uid = message.from_user.id
    cursor.execute("SELECT COUNT(*) FROM global_warns WHERE user_id = ?", (uid,))
    if cursor.fetchone()[0] == 0:
        return await message.answer("❌ У вас нет активных GWARN.")

    await message.answer("📝 <b>Обжалование GWARN</b>\n\nОпишите причину:", parse_mode="HTML")
    await state.set_state(ObgwarnState.waiting_for_reason)


@dp.message(ObgwarnState.waiting_for_reason)
async def process_obgwarn_text(message: Message, state: FSMContext):
    uid = message.from_user.id
    uname = message.from_user.username or f"ID:{uid}"
    reason = message.text or ""
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    cursor.execute(
        "INSERT INTO obgwarn_requests (user_id, username, reason, date) VALUES (?, ?, ?, ?)",
        (uid, uname, reason, date_str)
    )
    conn.commit()
    await state.clear()
    await message.answer("✅ Заявка на обжалование GWARN отправлена 8+ рангам!")


@dp.message(Command("help"))
async def cmd_help(message: Message):
    parts = [
        (
            "📜 <b>СПИСОК КОМАНД БОТА (Часть 1/5)</b>\n\n"
            "• <code>/start</code> — Запуск бота и приветствие | <i>Для всех (0+)</i>\n"
            "• <code>/id [@username]</code> — Узнать Telegram ID свой или чужой | <i>Для всех (0+)</i>\n"
            "• <code>/q</code> — Выйти из группового чата по собственному желанию | <i>Для всех (0+)</i>\n"
            "• <code>/obgban</code> — Подать заявку на обжалование GBAN (строго в ЛС) | <i>Для всех (0+)</i>\n"
            "• <code>/Obgwarn</code> — Подать заявку на обжалование GWARN (строго в ЛС) | <i>Для всех (0+)</i>\n"
            "• <code>/Blago</code> — Поддержка проекта и донат | <i>Для всех (0+)</i>\n"
        ),
        (
            "📜 <b>СПИСОК КОМАНД БОТА (Часть 2/5)</b>\n\n"
            "• <code>/rep [+/-]</code> — Изменить репутацию игроку (ответом на сообщение) | <i>Для всех (0+)</i>\n"
            "• <code>/rrep [ID] [текст]</code> — Ответить на репорт и закрыть его | <i>8+ ранг</i>\n"
            "• <code>/duel [ставка]</code> — Сыграть дуэль на монеты (ответом) | <i>Для всех (0+)</i>\n"
            "• <code>/kazino [ставка]</code> — Сыграть в казино (макс. 700 / 2000 с VIP) | <i>Для всех (0+)</i>\n"
            "• <code>/report [текст]</code> — Отправить жалобу администрации чата | <i>Для всех (0+)</i>\n"
            "• <code>/Repbook [@user/ID]</code> — История обращений в репорт | <i>8+ ранг</i>\n"
        ),
        (
            "📜 <b>СПИСОК КОМАНД БОТА (Часть 3/5)</b>\n\n"
            "• <code>/zov [причина]</code> — Глобальное оповещение участников (@everyone) | <i>3+ ранг</i>\n"
            "• <code>/ip [адрес]</code> — Гео-информация по IP | <i>7+ ранг</i>\n"
        ),
    ]
    for p in parts:
        await message.answer(p, parse_mode="HTML")

# ==========================================
# 6. ЭКОНОМИКА, МАГАЗИНЫ И ИГРОВЫЕ КОМАНДЫ
# ==========================================
@dp.message(Command("rep"))
async def cmd_rep(message: Message, command: CommandObject):
    if not message.reply_to_message:
        return await message.answer("⚠️ Команду нужно вызывать ответом на сообщение!")
    target_id = message.reply_to_message.from_user.id
    sender_id = message.from_user.id
    if target_id == sender_id:
        return await message.answer("❌ Нельзя изменять репутацию самому себе!")

    sender = get_user(user_id=sender_id, username=message.from_user.username or "")
    now_str = datetime.now().strftime("%Y-%m-%d")
    max_rep_count = 3 if is_vip(sender) else 1
    today_count = sender[11] if sender[12] == now_str else 0

    if today_count >= max_rep_count:
        return await message.answer(f"❌ Лимит изменений репутации на сегодня исчерпан ({today_count}/{max_rep_count})!")

    sign = command.args.strip() if (command and command.args) else "+"
    delta = 1 if sign != "-" else -1
    target = get_user(user_id=target_id, username=message.reply_to_message.from_user.username or "")
    new_rep = target[8] + delta
    update_user(target_id, rep=new_rep)
    update_user(sender_id, rep_given_today=today_count + 1, last_rep_date=now_str)
    await message.answer(f"✅ Репутация изменена на {delta}! (Текущая: {new_rep})")


@dp.message(Command("duel"))
async def cmd_duel(message: Message, command: CommandObject):
    if not message.reply_to_message or not (command and command.args) or not command.args.isdigit():
        return await message.answer("⚠️ Использование: ответьте на сообщение и укажите ставку <code>/duel 100</code>", parse_mode="HTML")

    bet = int(command.args)
    user1_id = message.from_user.id
    user2_id = message.reply_to_message.from_user.id

    if user1_id == user2_id:
        return await message.answer("❌ Нельзя играть в дуэль самому с собой!")
    if bet <= 0:
        return await message.answer("❌ Ставка должна быть больше 0!")

    u1 = get_user(user_id=user1_id)
    u2 = get_user(user_id=user2_id)

    if u1[5] < bet or u2[5] < bet:
        return await message.answer("❌ У кого-то из игроков недостаточно монет для ставки!")

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⚔️ Сыграть дуэль", callback_data=f"duel_play_{user1_id}_{user2_id}_{bet}")
    ]])
    await message.answer(
        f"⚔️ <b>Дуэль на монеты!</b>\nСтавка: <b>{bet} монет</b>\nНажмите кнопку ниже для старта:",
        reply_markup=kb, parse_mode="HTML"
    )


@dp.callback_query(F.data.startswith("duel_play_"))
async def callback_duel_play(callback: CallbackQuery):
    parts = callback.data.split("_")
    if len(parts) != 5:
        return await callback.answer("❌ Некорректные данные дуэли.", show_alert=True)
    _, _, u1_str, u2_str, bet_str = parts
    u1_id, u2_id, bet = int(u1_str), int(u2_str), int(bet_str)

    if callback.from_user.id not in [u1_id, u2_id]:
        return await callback.answer("❌ Вы не участник этой дуэли!", show_alert=True)

    u1 = get_user(user_id=u1_id)
    u2 = get_user(user_id=u2_id)
    if u1[5] < bet or u2[5] < bet:
        return await callback.answer("❌ У кого-то недостаточно монет!", show_alert=True)

    v1, v2 = is_vip(u1), is_vip(u2)
    if v1 and not v2:
        p1, p2 = 55, 45
    elif v2 and not v1:
        p1, p2 = 45, 55
    else:
        p1, p2 = 50, 50

    winner_id = random.choices([u1_id, u2_id], weights=[p1, p2], k=1)[0]
    loser_id = u2_id if winner_id == u1_id else u1_id

    w_user = get_user(user_id=winner_id)
    l_user = get_user(user_id=loser_id)

    update_user(winner_id, coins=w_user[5] + bet, duel_wins=w_user[15] + 1)
    update_user(loser_id, coins=l_user[5] - bet)

    await callback.message.edit_text(
        f"⚔️ <b>Результаты дуэли (ставка {bet}):</b>\n"
        f"🏆 Победитель: <a href='tg://user?id={winner_id}'>Игрок</a> (+{bet})\n"
        f"💀 Проигравший: <a href='tg://user?id={loser_id}'>Игрок</a> (-{bet})",
        parse_mode="HTML"
    )


@dp.message(Command("kazino"))
async def cmd_kazino(message: Message, command: CommandObject):
    if not (command and command.args) or not command.args.isdigit():
        return await message.answer("⚠️ Укажите ставку: <code>/kazino 100</code>", parse_mode="HTML")

    bet = int(command.args)
    user = get_user(user_id=message.from_user.id)
    vip = is_vip(user)
    max_bet = 2000 if vip else 700

    if bet <= 0 or bet > max_bet:
        return await message.answer(f"❌ Максимальная ставка для вас: <b>{max_bet} монет</b>.", parse_mode="HTML")
    if user[5] < bet:
        return await message.answer("❌ Недостаточно монет!")

    win_chance = 60 if vip else 40
    is_win = random.choices([True, False], weights=[win_chance, 100 - win_chance], k=1)[0]

    if is_win:
        update_user(message.from_user.id, coins=user[5] + bet)
        await message.answer(f"🎰 <b>ПОБЕДА!</b> Выиграно +{bet} монет! 💰", parse_mode="HTML")
    else:
        update_user(message.from_user.id, coins=user[5] - bet)
        await message.answer(f"🎰 <b>ПРОИГРЫШ!</b> Потеряно -{bet} монет. 💸", parse_mode="HTML")


@dp.message(Command("report"))
async def cmd_report(message: Message, command: CommandObject):
    if not (command and command.args):
        return await message.answer("⚠️ Укажите суть жалобы: <code>/report Текст</code>", parse_mode="HTML")
    target_id = message.reply_to_message.from_user.id if message.reply_to_message else 0
    cursor.execute(
        "INSERT INTO reports (chat_id, user_id, target_id, text, status) VALUES (?, ?, ?, ?, 'pending')",
        (message.chat.id if message.chat else 0, message.from_user.id, target_id, command.args)
    )
    conn.commit()
    r_id = cursor.lastrowid
    await message.answer(f"🚨 Репорт отправлен администрации! (ID: #{r_id})")

    cursor.execute("SELECT user_id FROM users WHERE rank >= 8")
    for row in cursor.fetchall():
        try:
            await bot.send_message(
                row[0],
                f"🚨 <b>Новый репорт (#{r_id})!</b>\n{command.args}\nОтвет: <code>/rrep {r_id} ответ</code>",
                parse_mode="HTML"
            )
        except Exception:
            pass


@dp.message(Command("rrep"))
async def cmd_rep_answer(message: Message, command: CommandObject):
    user = get_user(user_id=message.from_user.id)
    if user[3] < 8:
        return await message.answer("❌ Доступно с 8+ ранга.")
    if not (command and command.args):
        return await message.answer("⚠️ Использование: <code>/rrep [ID] [Текст]</code>", parse_mode="HTML")

    parts = command.args.split(maxsplit=1)
    if not parts[0].isdigit():
        return await message.answer("⚠️ Укажите числовой ID репорта.")
    r_id = int(parts[0])
    answer_text = parts[1] if len(parts) > 1 else "Без ответа"

    cursor.execute("SELECT user_id, text FROM reports WHERE id = ? AND status = 'pending'", (r_id,))
    row = cursor.fetchone()
    if not row:
        return await message.answer("❌ Репорт не найден или закрыт.")

    author_id, _ = row
    cursor.execute("UPDATE reports SET status = 'resolved' WHERE id = ?", (r_id,))
    conn.commit()

    await message.answer(f"✅ Репорт #{r_id} закрыт.")
    try:
        await bot.send_message(author_id, f"📬 <b>Ответ на репорт #{r_id}:</b>\n{answer_text}", parse_mode="HTML")
    except Exception:
        pass


@dp.message(Command("Repbook"))
async def cmd_repbook(message: Message, command: CommandObject):
    user = get_user(user_id=message.from_user.id)
    if user[3] < 8:
        return await message.answer("❌ Доступно с 8+ ранга.")
    if not (command and command.args):
        return await message.answer("⚠️ Укажите @username или ID.")
    target_raw = command.args.split()[0]
    target_row = get_user(user_id=int(target_raw)) if target_raw.isdigit() else get_user(username=clean_username(target_raw))
    target_uid = target_row[0] if target_row else 0

    cursor.execute("SELECT id, text, status FROM reports WHERE user_id = ? ORDER BY id DESC LIMIT 10", (target_uid,))
    rows = cursor.fetchall()
    if not rows:
        return await message.answer("📋 Обращений нет.")

    text = f"📋 <b>История репортов ({target_raw}):</b>\n\n"
    for r in rows:
        text += f"• #{r[0]} | Статус: {r[2]} | {r[1]}\n"
    await message.answer(text, parse_mode="HTML")

# ==========================================
# 7. ДОНАТЫ И ПОКУПКИ (/Blago, Stars)
# ==========================================
@dp.message(Command("Blago"))
async def cmd_blago(message: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Донат в ГРН", callback_data="blago_uah")],
        [InlineKeyboardButton(text="⭐️ Донат в Stars", callback_data="blago_stars")]
    ])
    await message.answer(
        "❤️ <b>Поддержка проекта и разработчика</b>\nВыберите валюту для доната:",
        reply_markup=kb, parse_mode="HTML"
    )


@dp.callback_query(F.data == "blago_uah")
async def blago_uah_callback(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        f"💳 <b>Оплата в ГРН</b>\n\nБанка Monobank:\n🔗 {MONOBANK_JAR}\n\n"
        f"⚠️ <b>Обязательно</b> укажите ваш @Username или User ID в комментарии к платежу!\n\n"
        f"Отправьте ваш @username или user_id ответным сообщением сюда для подтверждения:",
        parse_mode="HTML"
    )
    await state.set_state(BlagoState.waiting_for_username)


@dp.message(BlagoState.waiting_for_username)
async def process_blago_username(message: Message, state: FSMContext):
    uname_or_id = (message.text or "").strip()
    uid = message.from_user.id
    date_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    cursor.execute(
        "INSERT INTO blago_requests (user_id, username, amount, currency, status, date) VALUES (?, ?, ?, ?, 'pending', ?)",
        (uid, uname_or_id, "ГРН (на банку)", "грн", date_str)
    )
    conn.commit()
    req_id = cursor.lastrowid
    await state.clear()
    await message.answer("✅ Ваша заявка отправлена на проверку администрации (10+ ранг). Спасибо за поддержку!")

    cursor.execute("SELECT user_id FROM users WHERE rank >= 10")
    for row in cursor.fetchall():
        try:
            await bot.send_message(
                row[0],
                f"❤️ <b>Новый донат (ГРН) (#{req_id})!</b>\nОт: {uname_or_id} (ID: {uid})\nПроверьте банку Monobank.",
                parse_mode="HTML"
            )
        except Exception:
            pass


@dp.callback_query(F.data == "blago_stars")
async def blago_stars_callback(callback: CallbackQuery):
    buttons = []
    row = []
    for stars in STARS_PACKS:
        row.append(InlineKeyboardButton(text=f"⭐️ {stars}", callback_data=f"buy_star_invoice_{stars}"))
        if len(row) == 3:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    await callback.message.edit_text(
        "⭐️ <b>Выберите количество Звезд для доната:</b>\n\n"
        "<i>При нажатии откроется официальное окно оплаты Telegram.</i>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML"
    )


@dp.callback_query(F.data.startswith("buy_star_invoice_"))
async def process_buy_star_invoice(callback: CallbackQuery):
    stars_count = int(callback.data.split("_")[3])
    prices = [LabeledPrice(label=f"Донат {stars_count} Звезд⭐️", amount=stars_count)]

    try:
        await callback.message.answer_invoice(
            title="Поддержка проекта⭐️",
            description=f"Добровольное пожертвование разработчику в размере {stars_count} Telegram Stars.",
            payload=f"donate_stars_{stars_count}",
            currency="XTR",
            prices=prices
        )
        await callback.answer()
    except Exception as e:
        await callback.answer(f"❌ Ошибка создания счета: {e}", show_alert=True)


@dp.pre_checkout_query()
async def process_pre_checkout_query(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    payment = message.successful_payment
    stars_paid = payment.total_amount if payment and payment.currency == "XTR" else 0
    uid = message.from_user.id
    uname = clean_username(message.from_user.username or "")

    if stars_paid > 0:
        user = get_user(user_id=uid, username=uname)
        current_stars = user[26] if user and len(user) > 26 and user[26] else 0
        update_user(uid, total_donated_stars=current_stars + stars_paid)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cursor.execute(
            "INSERT INTO donats_history (user_id, username, type, amount, currency, date) VALUES (?, ?, ?, ?, ?, ?)",
            (uid, uname, "stars", str(stars_paid), "XTR", now_str)
        )
        conn.commit()

    await message.answer("✅ Спасибо за успешную оплату через Telegram Stars! Донат зачислен.")


async def main():
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
