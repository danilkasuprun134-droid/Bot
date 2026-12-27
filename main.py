import os
import sys
import logging
import random
import asyncio
import sqlite3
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
    InlineKeyboardButton, ChatPermissions, LabeledPrice, PreCheckoutQuery
)

# ==========================================
# 0. ВЕБ-СЕРВЕР (RENDER / UPTIME 24/7)
# ==========================================
app = Flask("")


@app.route("/")
def home():
    return "Stars Manager Bot is active 24/7!"


@app.route("/healthz")
def healthz():
    return "OK", 200


def run_flask():
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port, use_reloader=False)


def keep_alive():
    Thread(target=run_flask, daemon=True).start()


keep_alive()

# ==========================================
# 1. НАСТРОЙКИ И БД
# ==========================================
logging.basicConfig(level=logging.INFO)

API_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not API_TOKEN:
    logging.error("BOT_TOKEN не задан в переменных окружения!")
    sys.exit(1)

MONOBANK_JAR = "https://send.monobank.ua/jar/8wVnXzoF3f"
OWNER_USERNAME = "nlyxx2686"

try:
    OWNER_ID = int(os.environ.get("OWNER_ID", "123456789").strip())
except ValueError:
    logging.error("OWNER_ID должен быть целым числом!")
    sys.exit(1)

bot = Bot(token=API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

conn = sqlite3.connect("stars_manager.db", check_same_thread=False)
cursor = conn.cursor()


def clean_username(u: str) -> str:
    return (u or "").replace("@", "").strip().lower()


def init_db():
    cursor.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        rank INTEGER DEFAULT 0,
        role TEXT DEFAULT 'User',
        coins INTEGER DEFAULT 100,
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
        warns INTEGER DEFAULT 0,
        gwarns INTEGER DEFAULT 0,
        zdkd INTEGER DEFAULT 0,
        total_donated_uah INTEGER DEFAULT 0,
        total_donated_stars INTEGER DEFAULT 0,
        assigned_date TEXT,
        assigned_by TEXT
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS connected_groups (
        owner_id INTEGER,
        chat_id INTEGER,
        chat_title TEXT,
        PRIMARY KEY (owner_id, chat_id)
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS custom_roles (
        role_id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER,
        creator_id INTEGER,
        name TEXT,
        color TEXT,
        price INTEGER
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS user_roles (
        user_id INTEGER,
        role_id INTEGER
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS marriages (
        user1_id INTEGER,
        user2_id INTEGER,
        wedding_date TEXT
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS promocodes (
        code TEXT PRIMARY KEY,
        coins INTEGER,
        uses_left INTEGER
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS used_promos (
        user_id INTEGER,
        code TEXT
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id INTEGER,
        user_id INTEGER,
        target_id INTEGER,
        text TEXT,
        status TEXT DEFAULT 'pending'
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS global_bans (
        user_id INTEGER PRIMARY KEY,
        reason TEXT,
        by_user TEXT
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS global_warns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        reason TEXT,
        by_user TEXT
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS donats_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        kind TEXT,
        amount TEXT,
        currency TEXT,
        date TEXT
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS blago_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        status TEXT DEFAULT 'pending',
        date TEXT
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS obgban_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        reason TEXT,
        date TEXT
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS obgwarn_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        reason TEXT,
        date TEXT
    )""")

    cursor.execute("""CREATE TABLE IF NOT EXISTS news_table (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        text TEXT
    )""")

    conn.commit()


init_db()


def get_user(user_id: int = None, username: str = ""):
    u_clean = clean_username(username)
    row = None
    if user_id:
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
    elif u_clean:
        cursor.execute("SELECT * FROM users WHERE LOWER(username) = ?", (u_clean,))
        row = cursor.fetchone()

    if not row and user_id:
        is_owner = user_id == OWNER_ID or (u_clean and u_clean == OWNER_USERNAME.lower())
        rank = 10 if is_owner else 0
        role = "Owner" if is_owner else "User"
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
    cols = ", ".join(f"{k} = ?" for k in kwargs)
    cursor.execute(f"UPDATE users SET {cols} WHERE user_id = ?", list(kwargs.values()) + [user_id])
    conn.commit()


def is_vip(u) -> bool:
    if not u or not u[12]:
        return False
    if u[12] == "forever":
        return True
    try:
        return datetime.now() < datetime.strptime(u[12], "%Y-%m-%d %H:%M:%S")
    except Exception:
        return False


def is_gban(user_id: int) -> bool:
    if user_id == OWNER_ID:
        return False
    cursor.execute("SELECT 1 FROM global_bans WHERE user_id = ?", (user_id,))
    return cursor.fetchone() is not None


async def resolve_target(message: Message, arg: str = ""):
    if message.reply_to_message and message.reply_to_message.from_user:
        u = message.reply_to_message.from_user
        get_user(u.id, u.username or "")
        return u.id, u.username or str(u.id)
    if arg:
        raw = arg.split()[0]
        if raw.isdigit():
            uid = int(raw)
            row = get_user(user_id=uid)
            return uid, (row[1] if row and row[1] else str(uid))
        row = get_user(username=clean_username(raw))
        if row:
            return row[0], row[1] or raw
    return None, None


def get_connected_groups(owner_id: int):
    cursor.execute("SELECT chat_id, chat_title FROM connected_groups WHERE owner_id = ?", (owner_id,))
    return cursor.fetchall()


# ==========================================
# 2. FSM СОСТОЯНИЯ
# ==========================================
class BlagoState(StatesGroup):
    waiting_username = State()


class ObgbanState(StatesGroup):
    waiting_reason = State()


class ObgwarnState(StatesGroup):
    waiting_reason = State()


# ==========================================
# 3. MIDDLEWARE (GBAN + СЧЁТЧИК СООБЩЕНИЙ)
# ==========================================
@dp.message.middleware()
async def mw(handler, event: Message, data):
    if not event.from_user:
        return await handler(event, data)
    uid = event.from_user.id
    uname = event.from_user.username or ""

    if uid != OWNER_ID and is_gban(uid) and event.chat:
        try:
            await bot.ban_chat_member(event.chat.id, uid)
            await event.answer(f"🚨 @{uname or uid} имеет <b>GBAN</b> и удалён из чата.", parse_mode="HTML")
        except Exception:
            pass
        return

    get_user(uid, uname)
    cursor.execute("UPDATE users SET msg_count = msg_count + 1 WHERE user_id = ?", (uid,))
    conn.commit()
    return await handler(event, data)


# ==========================================
# 4. СПРАВКА (/help)
# ==========================================
@dp.message(Command("help"))
async def cmd_help(message: Message):
    parts = [
        "📜 <b>СПИСОК КОМАНД БОТА (Часть 1/5)</b>\n\n"
        "• <code>/start</code> — Запуск бота | <i>0+</i>\n"
        "• <code>/id [@username]</code> — ID свой/чужой | <i>0+</i>\n"
        "• <code>/profile [@username]</code> — Профиль игрока | <i>0+</i>\n"
        "• <code>/stats</code> — Подробная статистика | <i>0+</i>\n"
        "• <code>/nlist</code> — Список кастомных ников | <i>0+</i>\n"
        "• <code>/nonick</code> — Без кастомного ника | <i>2+</i>\n"
        "• <code>/q</code> — Выйти из группы | <i>0+</i>\n"
        "• <code>/obgban</code> — Обжаловать GBAN (в ЛС) | <i>0+</i>\n"
        "• <code>/Obgwarn</code> — Обжаловать GWARN (в ЛС) | <i>0+</i>\n"
        "• <code>/vip</code> — VIP за ГРН / Stars | <i>0+</i>",
        "📜 <b>СПИСОК КОМАНД БОТА (Часть 2/5)</b>\n\n"
        "• <code>/buy_money</code> — Покупка монет | <i>0+</i>\n"
        "• <code>/givemevip</code> — VIP на 7 дней | <i>8+</i>\n"
        "• <code>/blago</code> — Поддержка проекта | <i>0+</i>\n"
        "• <code>/Donats</code> — История донатов | <i>0+</i>\n"
        "• <code>/rep [+/-]</code> — Репутация (реплай) | <i>0+</i>\n"
        "• <code>/bonus</code> — Ежедневный бонус | <i>0+</i>\n"
        "• <code>/top</code> — Топ-10 по монетам | <i>0+</i>\n"
        "• <code>/tops</code> — Глобальный топ-5 | <i>0+</i>\n"
        "• <code>/shop [exp]</code> — Обмен монет на EXP | <i>0+</i>\n"
        "• <code>/eshop</code> — Магазин привилегий | <i>0+</i>",
        "📜 <b>СПИСОК КОМАНД БОТА (Часть 3/5)</b>\n\n"
        "• <code>/role_shop</code> — Магазин ролей чата | <i>0+</i>\n"
        "• <code>/create_role [Текст] [#HEX] [Цена]</code> — Создать роль | <i>0+</i>\n"
        "• <code>/duel [ставка]</code> — Дуэль (реплай) | <i>0+</i>\n"
        "• <code>/transfer [сумма]</code> — Перевод монет (реплай) | <i>0+</i>\n"
        "• <code>/report [текст]</code> — Жалоба | <i>0+</i>\n"
        "• <code>/marry</code> — Брак (реплай) | <i>0+</i>\n"
        "• <code>/divorce</code> — Развод | <i>0+</i>\n"
        "• <code>/promo [код]</code> — Промокод | <i>0+</i>\n"
        "• <code>/kazino [ставка]</code> — Казино | <i>0+</i>\n"
        "• <code>/snick [ник]</code> — Задать ник | <i>2+</i>",
        "📜 <b>СПИСОК КОМАНД БОТА (Часть 4/5)</b>\n\n"
        "• <code>/rnick</code> — Сбросить ник | <i>2+</i>\n"
        "• <code>/gnick</code> — Узнать ники | <i>2+</i>\n"
        "• <code>/zov [причина]</code> — Оповещение | <i>3+</i>\n"
        "• <code>/news</code> — Правила бота | <i>0+</i>\n"
        "• <code>/staff</code> — Состав модерации | <i>1+</i>\n"
        "• <code>/warn</code> — Варн (3 = кик + мут 10м) | <i>4+</i>\n"
        "• <code>/unwarn</code> — Снять варн | <i>4+</i>\n"
        "• <code>/mute [мин]</code> — Мут | <i>4+</i>\n"
        "• <code>/unmute</code> — Снять мут | <i>4+</i>\n"
        "• <code>/kick</code> — Кик | <i>4+</i>",
        "📜 <b>СПИСОК КОМАНД БОТА (Часть 5/5)</b>\n\n"
        "• <code>/ban</code> / <code>/unban</code> — Бан/разбан | <i>4+\n"
        "• <code>/CG [add/del/list]</code> — Связка групп (до 5) | <i>6+ (ГА)</i>\n"
        "• <code>/skick</code> / <code>/sban</code> — Кик/бан по связке групп | <i>5+</i>\n"
        "• <code>/gwarn [причина]</code> — GWARN (3 = GBAN) | <i>8+</i>\n"
        "• <code>/gban [причина]</code> — GBAN | <i>9+</i>\n"
        "• <code>/zdkd [причина]</code> — ЗДКД | <i>9+</i>\n"
        "• <code>/setaccess</code> / <code>/unsetaccess</code> — ГА | <i>8+</i>\n"
        "• <code>/setadmin</code> — 8 ранг | <i>9+</i>\n"
        "• <code>/setzam [ОЗГР/ЗГР]</code> — 9 ранг | <i>10</i>\n"
        "• <code>/GB [#]</code> / <code>/GW [#]</code> — Обжалования | <i>9+/8+</i>\n"
        "• <code>/Repbook [@user/ID]</code> — История репортов | <i>8+</i>",
    ]
    for p in parts:
        await message.answer(p, parse_mode="HTML")


# ==========================================
# 5. СВЯЗКА ГРУПП (/CG) + /skick + /sban
# ==========================================
@dp.message(Command("CG"))
async def cmd_cg(message: Message, command: CommandObject):
    if not message.chat or message.chat.type not in ("group", "supergroup"):
        return await message.answer("⚠️ Команда <code>/CG</code> работает в группе.", parse_mode="HTML")
    u = get_user(message.from_user.id, message.from_user.username or "")
    if u[2] < 6:
        return await message.answer("❌ Нужно звание ГА (6+ ранг).")

    sub = (command.args.split()[0].lower() if (command and command.args) else "add")
    uid = message.from_user.id
    groups = get_connected_groups(uid)

    if sub == "list":
        if not groups:
            return await message.answer("🔗 У вас нет подключённых групп.")
        txt = "🔗 <b>Ваши группы (до 5):</b>\n" + "\n".join(f"• {t} (<code>{cid}</code>)" for cid, t in groups)
        return await message.answer(txt, parse_mode="HTML")

    if sub == "del":
        cursor.execute("DELETE FROM connected_groups WHERE owner_id = ? AND chat_id = ?", (uid, message.chat.id))
        conn.commit()
        return await message.answer("🗑 Эта группа отвязана от вашей связки.")

    if any(cid == message.chat.id for cid, _ in groups):
        return await message.answer("ℹ️ Эта группа уже в вашей связке.")
    if len(groups) >= 5:
        return await message.answer("❌ Лимит связки: максимум 5 групп. Используйте <code>/CG del</code>.", parse_mode="HTML")

    cursor.execute(
        "INSERT INTO connected_groups (owner_id, chat_id, chat_title) VALUES (?, ?, ?)",
        (uid, message.chat.id, message.chat.title or "Группа")
    )
    conn.commit()
    await message.answer(f"✅ Группа подключена ({len(groups) + 1}/5). Теперь <code>/skick</code> и <code>/sban</code> затронут её.", parse_mode="HTML")


@dp.message(Command("skick"))
async def cmd_skick(message: Message, command: CommandObject):
    u = get_user(message.from_user.id, message.from_user.username or "")
    if u[2] < 5:
        return await message.answer("❌ Доступно с 5+ ранга.")
    target_id, target_name = await resolve_target(message, command.args if command else "")
    if not target_id:
        return await message.answer("⚠️ Укажите цель реплаем или <code>/skick @user/ID</code>.", parse_mode="HTML")

    groups = get_connected_groups(message.from_user.id)
    if not groups and message.chat:
        groups = [(message.chat.id, message.chat.title or "Группа")]

    ok, fail = 0, 0
    for cid, _ in groups:
        try:
            await bot.ban_chat_member(cid, target_id)
            await bot.unban_chat_member(cid, target_id)
            ok += 1
        except Exception:
            fail += 1
    await message.answer(f"👢 <b>/skick</b> по @{target_name}: кикнуто в {ok} групп (ошибок: {fail}).", parse_mode="HTML")


@dp.message(Command("sban"))
async def cmd_sban(message: Message, command: CommandObject):
    u = get_user(message.from_user.id, message.from_user.username or "")
    if u[2] < 5:
        return await message.answer("❌ Доступно с 5+ ранга.")
    target_id, target_name = await resolve_target(message, command.args if command else "")
    if not target_id:
        return await message.answer("⚠️ Укажите цель реплаем или <code>/sban @user/ID</code>.", parse_mode="HTML")

    groups = get_connected_groups(message.from_user.id)
    if not groups and message.chat:
        groups = [(message.chat.id, message.chat.title or "Группа")]

    ok, fail = 0, 0
    for cid, _ in groups:
        try:
            await bot.ban_chat_member(cid, target_id)
            ok += 1
        except Exception:
            fail += 1
    await message.answer(f"🔨 <b>/sban</b> по @{target_name}: забанено в {ok} групп (ошибок: {fail}).", parse_mode="HTML")


# ==========================================
# 6. ПРОФИЛЬ, ЭКОНОМИКА, ИГРЫ И РОЛИ
# ==========================================
@dp.message(Command("start"))
async def cmd_start(message: Message, command: CommandObject):
    uid = message.from_user.id
    uname = message.from_user.username
    if message.chat and message.chat.type in ("group", "supergroup") and command and command.args == "owner":
        update_user(uid, rank=6, role="Главный Администратор (ГА)")
        return await message.answer("👑 Вы назначены ГА этой группы.")
    if not uname:
        return await message.answer("⚠️ Установите @username в настройках Telegram.")
    u = get_user(uid, uname)
    await message.answer(f"Привет, @{clean_username(uname)}! Баланс: <b>{u[4]}</b> монет.", parse_mode="HTML")


@dp.message(Command("id"))
async def cmd_id(message: Message, command: CommandObject):
    tid, tname = await resolve_target(message, command.args if command else "")
    if tid:
        return await message.answer(f"👤 @{tname}\n🆔 <code>{tid}</code>", parse_mode="HTML")
    await message.answer(f"👤 @{message.from_user.username or 'нет'}\n🆔 <code>{message.from_user.id}</code>", parse_mode="HTML")


@dp.message(Command("profile", "stats"))
async def cmd_profile(message: Message, command: CommandObject):
    tid, _ = await resolve_target(message, command.args if command else "")
    u = get_user(tid or message.from_user.id)
    vip_txt = f"до {u[12]}" if is_vip(u) else "нет"
    await message.answer(
        f"📊 <b>Профиль @{u[1] or u[0]}</b>\n"
        f"💰 Монеты: <b>{u[4]}</b> | 📈 Уровень: <b>{u[6]}</b> (EXP: {u[5]})\n"
        f"🛡 Роль: <b>{u[3]}</b> (ранг {u[2]}) | 🏷 Ник: <b>{u[15] or 'нет'}</b>\n"
        f"👑 VIP: <b>{vip_txt}</b> | 💖 Репутация: <b>{u[7]}</b>\n"
        f"⚠️ Варны: {u[16]} | GWARN: {u[17]}/3 | ⚔️ Дуэлей: {u[14]}",
        parse_mode="HTML"
    )


@dp.message(Command("q"))
async def cmd_q(message: Message):
    if not message.chat or message.chat.type not in ("group", "supergroup"):
        return await message.answer("❌ Только для групп.")
    try:
        await bot.ban_chat_member(message.chat.id, message.from_user.id)
        await bot.unban_chat_member(message.chat.id, message.from_user.id)
        await message.answer("👋 Вы вышли из группы.")
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}")


@dp.message(Command("bonus"))
async def cmd_bonus(message: Message):
    uid = message.from_user.id
    u = get_user(uid, message.from_user.username or "")
    today = datetime.now().strftime("%Y-%m-%d")
    if u[9] == today:
        return await message.answer("⏳ Бонус уже получен сегодня.")
    streak = u[8] + 1 if u[9] and (datetime.now() - datetime.strptime(u[9], "%Y-%m-%d")).days == 1 else 1
    coins = random.randint(2001, 15000) if random.random() < 0.00001 else random.randint(100, 2000)
    exp = random.randint(150, 5000)
    update_user(uid, coins=u[4] + coins, exp=u[5] + exp, streak=streak, last_bonus=today)
    await message.answer(f"🎁 +{coins} монет, +{exp} EXP | 🔥 Серия: {streak}")


@dp.message(Command("shop"))
async def cmd_shop(message: Message, command: CommandObject):
    if not (command and command.args and command.args.isdigit()):
        return await message.answer("🛍 1 EXP = 100 монет. Пример: <code>/shop 5</code>", parse_mode="HTML")
    exp_cnt = int(command.args)
    cost = exp_cnt * 100
    u = get_user(message.from_user.id)
    if u[4] < cost:
        return await message.answer(f"❌ Нужно {cost} монет.")
    new_exp = u[5] + exp_cnt
    lvl = u[6] + new_exp // 1000
    update_user(message.from_user.id, coins=u[4] - cost, exp=new_exp % 1000, level=lvl)
    await message.answer(f"✅ Куплено {exp_cnt} EXP.")


@dp.message(Command("transfer"))
async def cmd_transfer(message: Message, command: CommandObject):
    if not message.reply_to_message or not (command and command.args and command.args.isdigit()):
        return await message.answer("⚠️ Реплаем: <code>/transfer 100</code>", parse_mode="HTML")
    amt = int(command.args)
    s_id = message.from_user.id
    t_id = message.reply_to_message.from_user.id
    if amt <= 0 or s_id == t_id:
        return await message.answer("❌ Неверная сумма или цель.")
    s = get_user(s_id)
    t = get_user(t_id, message.reply_to_message.from_user.username or "")
    if s[4] < amt:
        return await message.answer("❌ Недостаточно монет.")
    update_user(s_id, coins=s[4] - amt)
    update_user(t_id, coins=t[4] + amt)
    await message.answer(f"💸 Переведено {amt} монет.")


@dp.message(Command("rep"))
async def cmd_rep(message: Message, command: CommandObject):
    if not message.reply_to_message:
        return await message.answer("⚠️ Ответьте на сообщение.")
    t_id = message.reply_to_message.from_user.id
    s_id = message.from_user.id
    if t_id == s_id:
        return await message.answer("❌ Нельзя менять себе.")
    s = get_user(s_id, message.from_user.username or "")
    today = datetime.now().strftime("%Y-%m-%d")
    limit = 3 if is_vip(s) else 1
    used = s[10] if s[11] == today else 0
    if used >= limit:
        return await message.answer(f"❌ Лимит репутации ({used}/{limit}).")
    delta = -1 if (command and command.args and command.args.strip() == "-") else 1
    t = get_user(t_id, message.reply_to_message.from_user.username or "")
    update_user(t_id, rep=t[7] + delta)
    update_user(s_id, rep_given_today=used + 1, last_rep_date=today)
    await message.answer(f"💖 Репутация изменена на {delta} (текущая: {t[7] + delta}).")


@dp.message(Command("duel"))
async def cmd_duel(message: Message, command: CommandObject):
    if not message.reply_to_message or not (command and command.args and command.args.isdigit()):
        return await message.answer("⚠️ Реплаем: <code>/duel 100</code>", parse_mode="HTML")
    bet = int(command.args)
    u1_id, u2_id = message.from_user.id, message.reply_to_message.from_user.id
    if u1_id == u2_id or bet < 10:
        return await message.answer("❌ Ставка от 10 монет.")
    u1, u2 = get_user(u1_id), get_user(u2_id)
    max_bet = 1000 if is_vip(u1) else 500
    if bet > max_bet or u1[4] < bet or u2[4] < bet:
        return await message.answer(f"❌ Недостаточно монет или лимит {max_bet}.")
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⚔️ Принять", callback_data=f"duel_{u1_id}_{u2_id}_{bet}")
    ]])
    await message.answer(f"⚔️ Дуэль на {bet} монет!", reply_markup=kb)


@dp.callback_query(F.data.startswith("duel_"))
async def cb_duel(callback: CallbackQuery):
    _, u1_s, u2_s, bet_s = callback.data.split("_")
    u1_id, u2_id, bet = int(u1_s), int(u2_s), int(bet_s)
    if callback.from_user.id not in (u1_id, u2_id):
        return await callback.answer("❌ Вы не участник.", show_alert=True)
    u1, u2 = get_user(u1_id), get_user(u2_id)
    if u1[4] < bet or u2[4] < bet:
        return await callback.answer("❌ Недостаточно монет.", show_alert=True)
    p1 = 55 if is_vip(u1) and not is_vip(u2) else (45 if is_vip(u2) and not is_vip(u1) else 50)
    win_id = random.choices([u1_id, u2_id], weights=[p1, 100 - p1], k=1)[0]
    lose_id = u2_id if win_id == u1_id else u1_id
    w, l = get_user(win_id), get_user(lose_id)
    update_user(win_id, coins=w[4] + bet, duel_wins=w[14] + 1)
    update_user(lose_id, coins=l[4] - bet)
    await callback.message.edit_text(f"🏆 Победил <a href='tg://user?id={win_id}'>игрок</a> (+{bet})!")


@dp.message(Command("kazino"))
async def cmd_kazino(message: Message, command: CommandObject):
    if not (command and command.args and command.args.isdigit()):
        return await message.answer("🎰 Пример: <code>/kazino 100</code>", parse_mode="HTML")
    bet = int(command.args)
    u = get_user(message.from_user.id)
    vip = is_vip(u)
    max_bet = 2000 if vip else 700
    if bet <= 0 or bet > max_bet or u[4] < bet:
        return await message.answer(f"❌ Лимит ставки: {max_bet} монет.")
    win = random.random() < (0.60 if vip else 0.40)
    update_user(message.from_user.id, coins=u[4] + (bet if win else -bet))
    await message.answer(f"🎰 {'ПОБЕДА +' if win else 'ПРОИГРЫШ -'}{bet} монет!")


@dp.message(Command("marry"))
async def cmd_marry(message: Message):
    if not message.reply_to_message:
        return await message.answer("⚠️ Ответьте на сообщение.")
    u1, u2 = message.from_user.id, message.reply_to_message.from_user.id
    if u1 == u2:
        return await message.answer("❌ Нельзя.")
    cursor.execute("INSERT INTO marriages VALUES (?, ?, ?)", (u1, u2, datetime.now().strftime("%Y-%m-%d")))
    conn.commit()
    await message.answer("💍 Брак зарегистрирован!")


@dp.message(Command("divorce"))
async def cmd_divorce(message: Message):
    uid = message.from_user.id
    cursor.execute("DELETE FROM marriages WHERE user1_id = ? OR user2_id = ?", (uid, uid))
    conn.commit()
    await message.answer("💔 Брак расторгнут.")


@dp.message(Command("promo"))
async def cmd_promo(message: Message, command: CommandObject):
    if not (command and command.args):
        return await message.answer("🎟 Пример: <code>/promo CODE</code>", parse_mode="HTML")
    code = command.args.strip().upper()
    uid = message.from_user.id
    cursor.execute("SELECT 1 FROM used_promos WHERE user_id = ? AND code = ?", (uid, code))
    if cursor.fetchone():
        return await message.answer("❌ Уже активирован.")
    cursor.execute("SELECT coins, uses_left FROM promocodes WHERE code = ?", (code,))
    row = cursor.fetchone()
    if not row or row[1] <= 0:
        return await message.answer("❌ Промокод недействителен.")
    u = get_user(uid)
    update_user(uid, coins=u[4] + row[0])
    cursor.execute("UPDATE promocodes SET uses_left = uses_left - 1 WHERE code = ?", (code,))
    cursor.execute("INSERT INTO used_promos VALUES (?, ?)", (uid, code))
    conn.commit()
    await message.answer(f"✅ +{row[0]} монет!")


@dp.message(Command("create_role"))
async def cmd_create_role(message: Message, command: CommandObject):
    parts = (command.args or "").split()
    if len(parts) < 3 or not parts[-1].isdigit():
        return await message.answer("🎨 <code>/create_role Текст #HEX Цена</code>", parse_mode="HTML")
    price = int(parts[-1])
    color = parts[-2]
    name = " ".join(parts[:-2])
    cid = message.chat.id if message.chat else 0
    cursor.execute("INSERT INTO custom_roles (chat_id, creator_id, name, color, price) VALUES (?, ?, ?, ?, ?)",
                   (cid, message.from_user.id, name, color, price))
    conn.commit()
    await message.answer(f"✅ Роль <b>{name}</b> ({color}) создана за {price} монет.", parse_mode="HTML")


@dp.message(Command("role_shop"))
async def cmd_role_shop(message: Message):
    cid = message.chat.id if message.chat else 0
    cursor.execute("SELECT role_id, name, color, price FROM custom_roles WHERE chat_id = ?", (cid,))
    rows = cursor.fetchall()
    if not rows:
        return await message.answer("🛍 Ролей в этом чате пока нет.")
    txt = "🛍 <b>Роли чата:</b>\n" + "\n".join(f"#{r[0]} {r[1]} ({r[2]}) — {r[3]} монет" for r in rows)
    await message.answer(txt, parse_mode="HTML")


@dp.message(Command("top"))
async def cmd_top(message: Message):
    cursor.execute("SELECT username, coins FROM users ORDER BY coins DESC LIMIT 10")
    rows = cursor.fetchall()
    txt = "🏆 <b>Топ-10 по монетам:</b>\n" + "\n".join(f"{i+1}. @{r[0] or 'нет'} — {r[1]}" for i, r in enumerate(rows))
    await message.answer(txt, parse_mode="HTML")


@dp.message(Command("tops"))
async def cmd_tops(message: Message):
    cursor.execute("SELECT username, level FROM users ORDER BY level DESC LIMIT 5")
    rows = cursor.fetchall()
    txt = "🌐 <b>Топ-5 по уровню:</b>\n" + "\n".join(f"{i+1}. @{r[0] or 'нет'} — {r[1]} ур." for i, r in enumerate(rows))
    await message.answer(txt, parse_mode="HTML")


@dp.message(Command("eshop"))
async def cmd_eshop(message: Message):
    await message.answer("🎁 Эксклюзивные привилегии: /vip, /buy_money, /Blago.")


# ==========================================
# 7. НИКИ, МОДЕРАЦИЯ, GWARN, GBAN, НАЗНАЧЕНИЯ
# ==========================================
@dp.message(Command("snick"))
async def cmd_snick(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 2:
        return await message.answer("❌ Нужен 2+ ранг.")
    tid, _ = await resolve_target(message, "")
    if not tid or not (command and command.args):
        return await message.answer("⚠️ Реплаем: <code>/snick Ник</code>", parse_mode="HTML")
    update_user(tid, custom_nickname=command.args)
    await message.answer("✅ Ник установлен.")


@dp.message(Command("rnick"))
async def cmd_rnick(message: Message):
    if get_user(message.from_user.id)[2] < 2:
        return await message.answer("❌ Нужен 2+ ранг.")
    tid, _ = await resolve_target(message, "")
    if not tid:
        return await message.answer("⚠️ Реплаем.")
    update_user(tid, custom_nickname=None)
    await message.answer("✅ Ник сброшен.")


@dp.message(Command("gnick"))
async def cmd_gnick(message: Message):
    if get_user(message.from_user.id)[2] < 2:
        return await message.answer("❌ Нужен 2+ ранг.")
    tid, _ = await resolve_target(message, "")
    t = get_user(tid or message.from_user.id)
    await message.answer(f"@{t[1] or 'нет'} | Кастомный: {t[15] or 'нет'}")


@dp.message(Command("nlist"))
async def cmd_nlist(message: Message):
    cursor.execute("SELECT username, custom_nickname FROM users WHERE custom_nickname IS NOT NULL LIMIT 30")
    rows = cursor.fetchall()
    await message.answer("🏷 " + (", ".join(f"@{r[0]}→{r[1]}" for r in rows) or "пусто"))


@dp.message(Command("nonick"))
async def cmd_nonick(message: Message):
    if get_user(message.from_user.id)[2] < 2:
        return await message.answer("❌ Нужен 2+ ранг.")
    cursor.execute("SELECT user_id, username FROM users WHERE custom_nickname IS NULL LIMIT 30")
    rows = cursor.fetchall()
    await message.answer("👤 " + (", ".join(f"@{r[1] or r[0]}" for r in rows) or "все с никами"))


@dp.message(Command("zov"))
async def cmd_zov(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 3:
        return await message.answer("❌ Нужен 3+ ранг.")
    reason = command.args if (command and command.args) else "Общий сбор!"
    await message.answer(f"📢 <b>ВНИМАНИЕ!</b> {reason}", parse_mode="HTML")


@dp.message(Command("warn"))
async def cmd_warn(message: Message):
    if get_user(message.from_user.id)[2] < 4:
        return await message.answer("❌ Нужен 4+ ранг.")
    tid, _ = await resolve_target(message, "")
    if not tid or not message.chat:
        return await message.answer("⚠️ Реплаем.")
    t = get_user(tid)
    w = t[16] + 1
    if w >= 3:
        update_user(tid, warns=0)
        try:
            await bot.ban_chat_member(message.chat.id, tid)
            await bot.unban_chat_member(message.chat.id, tid)
            await bot.restrict_chat_member(message.chat.id, tid, ChatPermissions(can_send_messages=False),
                                           until_date=datetime.now() + timedelta(minutes=10))
        except Exception:
            pass
        return await message.answer("🚨 3/3 варна: кик + мут 10 мин.")
    update_user(tid, warns=w)
    await message.answer(f"⚠️ Варн {w}/3.")


@dp.message(Command("unwarn"))
async def cmd_unwarn(message: Message):
    if get_user(message.from_user.id)[2] < 4:
        return await message.answer("❌ Нужен 4+ ранг.")
    tid, _ = await resolve_target(message, "")
    if not tid:
        return await message.answer("⚠️ Реплаем.")
    t = get_user(tid)
    update_user(tid, warns=max(0, t[16] - 1))
    await message.answer("✅ Варн снят.")


@dp.message(Command("mute"))
async def cmd_mute(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 4:
        return await message.answer("❌ Нужен 4+ ранг.")
    tid, _ = await resolve_target(message, "")
    mins = int(command.args) if (command and command.args and command.args.isdigit()) else 10
    if not tid or not message.chat:
        return await message.answer("⚠️ Реплаем.")
    await bot.restrict_chat_member(message.chat.id, tid, ChatPermissions(can_send_messages=False),
                                   until_date=datetime.now() + timedelta(minutes=mins))
    await message.answer(f"🔇 Мут на {mins} мин.")


@dp.message(Command("unmute"))
async def cmd_unmute(message: Message):
    if get_user(message.from_user.id)[2] < 4:
        return await message.answer("❌ Нужен 4+ ранг.")
    tid, _ = await resolve_target(message, "")
    if not tid or not message.chat:
        return await message.answer("⚠️ Реплаем.")
    await bot.restrict_chat_member(message.chat.id, tid, ChatPermissions(can_send_messages=True))
    await message.answer("🔊 Мут снят.")


@dp.message(Command("kick"))
async def cmd_kick(message: Message):
    if get_user(message.from_user.id)[2] < 4:
        return await message.answer("❌ Нужен 4+ ранг.")
    tid, _ = await resolve_target(message, "")
    if not tid or not message.chat:
        return await message.answer("⚠️ Реплаем.")
    await bot.ban_chat_member(message.chat.id, tid)
    await bot.unban_chat_member(message.chat.id, tid)
    await message.answer("👢 Кикнут.")


@dp.message(Command("ban"))
async def cmd_ban(message: Message):
    if get_user(message.from_user.id)[2] < 4:
        return await message.answer("❌ Нужен 4+ ранг.")
    tid, _ = await resolve_target(message, "")
    if not tid or not message.chat:
        return await message.answer("⚠️ Реплаем.")
    await bot.ban_chat_member(message.chat.id, tid)
    await message.answer("🔨 Забанен.")


@dp.message(Command("unban"))
async def cmd_unban(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 4:
        return await message.answer("❌ Нужен 4+ ранг.")
    tid, _ = await resolve_target(message, command.args if command else "")
    if not tid or not message.chat:
        return await message.answer("⚠️ Укажите ID/реплай.")
    await bot.unban_chat_member(message.chat.id, tid)
    await message.answer("✅ Разбанен.")


@dp.message(Command("staff"))
async def cmd_staff(message: Message):
    if get_user(message.from_user.id)[2] < 1:
        return await message.answer("❌ Нужен 1+ ранг.")
    cursor.execute("SELECT username, user_id, role, rank FROM users WHERE rank >= 4 ORDER BY rank DESC")
    rows = cursor.fetchall()
    await message.answer("🛡 " + ("\n".join(f"@{r[0] or r[1]} — {r[2]} ({r[3]})" for r in rows) or "пусто"))


@dp.message(Command("news"))
async def cmd_news(message: Message):
    cursor.execute("SELECT text FROM news_table ORDER BY id DESC LIMIT 1")
    row = cursor.fetchone()
    await message.answer(f"📜 <b>Правила:</b>\n{row[0] if row else 'Не заданы.'}", parse_mode="HTML")


@dp.message(Command("gwarn"))
async def cmd_gwarn(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 8:
        return await message.answer("❌ Нужен 8+ ранг.")
    args = (command.args or "").split(maxsplit=1)
    tid, tname = await resolve_target(message, args[0] if args else "")
    if not tid:
        return await message.answer("⚠️ Укажите цель.")
    reason = args[1] if len(args) > 1 else "Нарушение"
    t = get_user(tid)
    if t[19] >= 450:
        return await message.answer("🛡 GWARN снят (донат >= 450 грн).")
    cursor.execute("INSERT INTO global_warns (user_id, reason, by_user) VALUES (?, ?, ?)", (tid, reason, str(message.from_user.id)))
    conn.commit()
    cursor.execute("SELECT COUNT(*) FROM global_warns WHERE user_id = ?", (tid,))
    cnt = cursor.fetchone()[0]
    update_user(tid, gwarns=cnt)
    if cnt >= 3:
        cursor.execute("INSERT OR REPLACE INTO global_bans VALUES (?, ?, ?)", (tid, "3/3 GWARN", "System"))
        conn.commit()
        return await message.answer(f"🚨 @{tname} получил авто-GBAN (3/3).")
    await message.answer(f"⚠️ @{tname}: GWARN {cnt}/3 ({reason}).")


@dp.message(Command("gban"))
async def cmd_gban(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 9:
        return await message.answer("❌ Нужен 9+ ранг.")
    args = (command.args or "").split(maxsplit=1)
    tid, tname = await resolve_target(message, args[0] if args else "")
    if not tid:
        return await message.answer("⚠️ Укажите цель.")
    reason = args[1] if len(args) > 1 else "Нарушение"
    cursor.execute("INSERT OR REPLACE INTO global_bans VALUES (?, ?, ?)", (tid, reason, str(message.from_user.id)))
    conn.commit()
    await message.answer(f"🚨 @{tname} получил GBAN: {reason}")


@dp.message(Command("zdkd"))
async def cmd_zdkd(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 9:
        return await message.answer("❌ Нужен 9+ ранг.")
    tid, tname = await resolve_target(message, command.args if command else "")
    if not tid:
        return await message.answer("⚠️ Укажите цель.")
    update_user(tid, zdkd=1)
    await message.answer(f"⛔ @{tname} выдан ЗДКД.")


@dp.message(Command("setaccess"))
async def cmd_setaccess(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 8:
        return await message.answer("❌ Нужен 8+ ранг.")
    tid, tname = await resolve_target(message, command.args if command else "")
    if not tid:
        return await message.answer("⚠️ Укажите цель.")
    update_user(tid, rank=6, role="Главный Администратор (ГА)")
    await message.answer(f"👑 @{tname} выдан ГА.")


@dp.message(Command("unsetaccess"))
async def cmd_unsetaccess(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 8:
        return await message.answer("❌ Нужен 8+ ранг.")
    tid, tname = await resolve_target(message, command.args if command else "")
    if not tid:
        return await message.answer("⚠️ Укажите цель.")
    update_user(tid, rank=0, role="User")
    await message.answer(f"📉 @{tname} снят ГА.")


@dp.message(Command("setadmin"))
async def cmd_setadmin(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 9:
        return await message.answer("❌ Нужен 9+ ранг.")
    tid, tname = await resolve_target(message, command.args if command else "")
    if not tid:
        return await message.answer("⚠️ Укажите цель.")
    update_user(tid, rank=8, role="Администратор", assigned_date=datetime.now().strftime("%Y-%m-%d"), assigned_by=str(message.from_user.id))
    await message.answer(f"🛡 @{tname} назначен на 8 ранг.")


@dp.message(Command("setzam"))
async def cmd_setzam(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 10:
        return await message.answer("❌ Нужен 10 ранг.")
    parts = (command.args or "").split()
    role_tag = parts[0].upper() if parts and parts[0].upper() in ("ОЗГР", "ЗГР") else "ЗГР"
    arg = parts[1] if len(parts) > 1 else (parts[0] if parts else "")
    tid, tname = await resolve_target(message, arg)
    if not tid:
        return await message.answer("⚠️ <code>/setzam [ОЗГР/ЗГР] @user/ID</code>", parse_mode="HTML")
    update_user(tid, rank=9, role=role_tag)
    await message.answer(f"👑 @{tname} назначен {role_tag} (9 ранг).")


# ==========================================
# 8. РЕПОРТЫ, ОБЖАЛОВАНИЯ И ДОНАТЫ
# ==========================================
@dp.message(Command("report"))
async def cmd_report(message: Message, command: CommandObject):
    if not (command and command.args):
        return await message.answer("⚠️ <code>/report Текст</code>", parse_mode="HTML")
    tid = message.reply_to_message.from_user.id if message.reply_to_message else 0
    cursor.execute("INSERT INTO reports (chat_id, user_id, target_id, text) VALUES (?, ?, ?, ?)",
                   (message.chat.id if message.chat else 0, message.from_user.id, tid, command.args))
    conn.commit()
    await message.answer(f"🚨 Репорт #{cursor.lastrowid} отправлен.")


@dp.message(Command("Repbook"))
async def cmd_repbook(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 8:
        return await message.answer("❌ Нужен 8+ ранг.")
    tid, _ = await resolve_target(message, command.args if command else "")
    if not tid:
        return await message.answer("⚠️ Укажите ID/@user.")
    cursor.execute("SELECT id, text, status FROM reports WHERE user_id = ? ORDER BY id DESC LIMIT 10", (tid,))
    rows = cursor.fetchall()
    await message.answer("📋 " + ("\n".join(f"#{r[0]} [{r[2]}] {r[1]}" for r in rows) or "пусто"))


@dp.message(Command("obgban"))
async def cmd_obgban(message: Message, state: FSMContext):
    if not message.chat or message.chat.type != "private":
        return await message.answer("⚠️ Строго в ЛС.")
    if not is_gban(message.from_user.id):
        return await message.answer("❌ Нет активного GBAN.")
    await state.set_state(ObgbanState.waiting_reason)
    await message.answer("📝 Опишите причину обжалования GBAN:")


@dp.message(ObgbanState.waiting_reason)
async def fsm_obgban(message: Message, state: FSMContext):
    cursor.execute("INSERT INTO obgban_requests (user_id, username, reason, date) VALUES (?, ?, ?, ?)",
                   (message.from_user.id, message.from_user.username or "", message.text or "", datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    await state.clear()
    await message.answer("✅ Заявка отправлена.")


@dp.message(Command("Obgwarn"))
async def cmd_obgwarn(message: Message, state: FSMContext):
    if not message.chat or message.chat.type != "private":
        return await message.answer("⚠️ Строго в ЛС.")
    await state.set_state(ObgwarnState.waiting_reason)
    await message.answer("📝 Опишите причину обжалования GWARN:")


@dp.message(ObgwarnState.waiting_reason)
async def fsm_obgwarn(message: Message, state: FSMContext):
    cursor.execute("INSERT INTO obgwarn_requests (user_id, username, reason, date) VALUES (?, ?, ?, ?)",
                   (message.from_user.id, message.from_user.username or "", message.text or "", datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    await state.clear()
    await message.answer("✅ Заявка отправлена.")


@dp.message(Command("GB"))
async def cmd_gb(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 9:
        return await message.answer("❌ Нужен 9+ ранг.")
    if not (command and command.args and command.args.isdigit()):
        return await message.answer("⚠️ <code>/GB ID_пользователя</code>", parse_mode="HTML")
    cursor.execute("DELETE FROM global_bans WHERE user_id = ?", (int(command.args),))
    conn.commit()
    await message.answer("✅ GBAN снят.")


@dp.message(Command("GW"))
async def cmd_gw(message: Message, command: CommandObject):
    if get_user(message.from_user.id)[2] < 8:
        return await message.answer("❌ Нужен 8+ ранг.")
    if not (command and command.args and command.args.isdigit()):
        return await message.answer("⚠️ <code>/GW ID_пользователя</code>", parse_mode="HTML")
    uid = int(command.args)
    cursor.execute("DELETE FROM global_warns WHERE user_id = ?", (uid,))
    update_user(uid, gwarns=0)
    conn.commit()
    await message.answer("✅ GWARN очищены.")


@dp.message(Command("givemevip"))
async def cmd_givemevip(message: Message):
    if get_user(message.from_user.id)[2] < 8:
        return await message.answer("❌ Нужен 8+ ранг.")
    until = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
    update_user(message.from_user.id, vip_until=until)
    await message.answer("👑 VIP выдан на 7 дней.")


@dp.message(Command("vip", "buy_money", "blago", "Blago"))
async def cmd_donate_menu(message: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Monobank (ГРН)", callback_data="pay_uah")],
        [InlineKeyboardButton(text="⭐️ 50 Stars", callback_data="pay_stars_50"),
         InlineKeyboardButton(text="⭐️ 100 Stars", callback_data="pay_stars_100")],
    ])
    await message.answer(f"❤️ Поддержка проекта\nБанка: {MONOBANK_JAR}", reply_markup=kb)


@dp.callback_query(F.data == "pay_uah")
async def cb_pay_uah(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BlagoState.waiting_username)
    await callback.message.edit_text(f"💳 Переведите на {MONOBANK_JAR} и отправьте ваш @username/ID:")


@dp.message(BlagoState.waiting_username)
async def fsm_blago(message: Message, state: FSMContext):
    cursor.execute("INSERT INTO blago_requests (user_id, username, date) VALUES (?, ?, ?)",
                   (message.from_user.id, message.text or "", datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    await state.clear()
    await message.answer("✅ Заявка на проверку доната отправлена.")


@dp.callback_query(F.data.startswith("pay_stars_"))
async def cb_pay_stars(callback: CallbackQuery):
    stars = int(callback.data.split("_")[-1])
    await callback.message.answer_invoice(
        title="Поддержка Stars Manager",
        description=f"Донат {stars} Telegram Stars",
        payload=f"stars_{stars}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{stars} Stars", amount=stars)],
    )
    await callback.answer()


@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(q.id, ok=True)


@dp.message(F.successful_payment)
async def on_paid(message: Message):
    amt = message.successful_payment.total_amount
    u = get_user(message.from_user.id, message.from_user.username or "")
    update_user(message.from_user.id, total_donated_stars=u[20] + amt)
    cursor.execute("INSERT INTO donats_history (user_id, username, kind, amount, currency, date) VALUES (?, ?, ?, ?, ?, ?)",
                   (message.from_user.id, u[1] or "", "stars", str(amt), "XTR", datetime.now().strftime("%Y-%m-%d %H:%M")))
    conn.commit()
    await message.answer("✅ Спасибо за донат!")


@dp.message(Command("Donats"))
async def cmd_donats(message: Message):
    cursor.execute("SELECT kind, amount, currency, date FROM donats_history WHERE user_id = ? ORDER BY id DESC LIMIT 10",
                   (message.from_user.id,))
    rows = cursor.fetchall()
    await message.answer("🧾 " + ("\n".join(f"{r[0]}: {r[1]} {r[2]} ({r[3]})" for r in rows) or "история пуста"))


async def main():
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
