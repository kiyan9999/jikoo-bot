import os
import sqlite3
import random
import logging
from datetime import datetime, timedelta

from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# =========================
# تنظیمات اصلی
# =========================

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

DB_NAME = "jikoo.sqlite3"
COOLDOWN = 240

START_BALANCE = 100_000_000
START_LEVEL = 1
ADMIN_LEVEL = 50

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

log = logging.getLogger("Jikoo")


# =========================
# اتصال به دیتابیس
# =========================

def db():
    con = sqlite3.connect(DB_NAME)
    con.row_factory = sqlite3.Row
    return con


def create_database():
    with db() as con:

        con.execute("""
        CREATE TABLE IF NOT EXISTS players (
            uid INTEGER PRIMARY KEY,
            name TEXT,
            balance INTEGER DEFAULT 100000000,
            bank INTEGER DEFAULT 0,
            level INTEGER DEFAULT 1,
            xp INTEGER DEFAULT 0,
            last_jik INTEGER DEFAULT 0,
            last_daily TEXT DEFAULT '',
            created TEXT DEFAULT ''
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS gifts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid INTEGER,
            gift_name TEXT,
            amount INTEGER DEFAULT 0,
            value INTEGER DEFAULT 0,
            UNIQUE(uid, gift_name)
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS unique_gifts (
            gift_name TEXT PRIMARY KEY,
            owner_uid INTEGER
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS friends (
            uid INTEGER,
            friend_uid INTEGER,
            UNIQUE(uid, friend_uid)
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS bank_interest (
            uid INTEGER PRIMARY KEY,
            last_interest TEXT DEFAULT ''
        )
        """)


# =========================
# بازیکن
# =========================

def ensure_player(user):
    if not user:
        return

    with db() as con:
        con.execute("""
        INSERT OR IGNORE INTO players
        (uid, name, balance, bank, level, xp, created)
        VALUES (?, ?, ?, 0, ?, 0, ?)
        """, (
            user.id,
            user.full_name,
            START_BALANCE,
            START_LEVEL,
            datetime.now().isoformat()
        ))

        con.execute(
            "UPDATE players SET name=? WHERE uid=?",
            (user.full_name, user.id)
        )


def get_player(uid):
    with db() as con:
        return con.execute(
            "SELECT * FROM players WHERE uid=?",
            (uid,)
        ).fetchone()


def is_admin(uid):
    return uid == ADMIN_ID and ADMIN_ID != 0


def change_balance(uid, amount):
    if is_admin(uid):
        return True

    with db() as con:
        player = con.execute(
            "SELECT balance FROM players WHERE uid=?",
            (uid,)
        ).fetchone()

        if not player:
            return False

        if player["balance"] + amount < 0:
            return False

        con.execute(
            "UPDATE players SET balance=balance+? WHERE uid=?",
            (amount, uid)
        )

    return True


def add_xp(uid, amount):
    with db() as con:
        con.execute(
            "UPDATE players SET xp=xp+? WHERE uid=?",
            (amount, uid)
        )

        player = con.execute(
            "SELECT xp, level FROM players WHERE uid=?",
            (uid,)
        ).fetchone()

        if not player:
            return

        level = player["level"]
        xp = player["xp"]

        while xp >= level * 100:
            xp -= level * 100
            level += 1

        con.execute("""
        UPDATE players
        SET xp=?, level=?
        WHERE uid=?
        """, (xp, level, uid))


# =========================
# صفحه اصلی
# =========================

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        [KeyboardButton("🐣 جیک"), KeyboardButton("👤 پروفایل")],
        [KeyboardButton("🏦 بانک"), KeyboardButton("🎁 گیفت‌ها")],
        [KeyboardButton("🎒 کوله‌پشتی"), KeyboardButton("🏆 رتبه‌بندی")],
        [KeyboardButton("📅 مأموریت روزانه"), KeyboardButton("📚 راهنما")]
    ],
    resize_keyboard=True
)


# =========================
# شروع ربات
# =========================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    await update.message.reply_text(
        f"🐣 سلام {user.first_name}!\n\n"
        "به دنیای جیکویی خوش اومدی!\n"
        "اینجا می‌تونی جیک جمع کنی، سطح بالا ببری و گیفت داشته باشی.\n\n"
        "💰 موجودی اولیه: ۱۰۰٬۰۰۰٬۰۰۰ جیکو",
        reply_markup=MAIN_KEYBOARD
    )


# =========================
# پروفایل
# =========================

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    player = get_player(user.id)

    level = ADMIN_LEVEL if is_admin(user.id) else player["level"]
    balance = "نامحدود" if is_admin(user.id) else f'{player["balance"]:,}'

    await update.message.reply_text(
        "👤 پروفایل جیکویی\n\n"
        f"📝 نام: {player['name']}\n"
        f"🆔 شناسه: {user.id}\n"
        f"⭐ سطح: {level}\n"
        f"✨ تجربه: {player['xp']}\n"
        f"💰 جیکو: {balance}\n"
        f"🏦 موجودی بانک: {player['bank']:,}"
    )


# =========================
# جیک کردن
# =========================

async def jik(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    now = int(datetime.now().timestamp())
    player = get_player(user.id)

    if not is_admin(user.id):
        remaining = COOLDOWN - (now - player["last_jik"])

        if remaining > 0:
            minutes = remaining // 60
            seconds = remaining % 60

            await update.message.reply_text(
                f"⏳ هنوز باید صبر کنی!\n"
                f"زمان باقی‌مانده: {minutes} دقیقه و {seconds} ثانیه"
            )
            return

    reward = random.randint(12, 40)

    if not is_admin(user.id):
        with db() as con:
            con.execute("""
            UPDATE players
            SET balance=balance+?,
                last_jik=?
            WHERE uid=?
            """, (reward, now, user.id))

    add_xp(user.id, 5)

    await update.message.reply_text(
        f"🐣 جیک جیک!\n\n"
        f"💰 جایزه: {reward:,} جیکو\n"
        f"✨ تجربه: ۵ امتیاز"
    )


# =========================
# راهنما
# =========================

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📚 راهنمای جیکویی\n\n"
        "🐣 جیک — دریافت جیکو\n"
        "👤 پروفایل — اطلاعات حساب\n"
        "🏦 بانک — مدیریت پول\n"
        "🎁 گیفت‌ها — فروشگاه گیفت\n"
        "🎒 کوله‌پشتی — دیدن وسایل\n"
        "🏆 رتبه‌بندی — برترین بازیکنان\n"
        "📅 مأموریت روزانه — جایزه روزانه"
    )


# =========================
# اجرای ربات
# =========================

def main():
    if not TOKEN:
        raise RuntimeError("متغیر BOT_TOKEN تنظیم نشده است.")

    create_database()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("profile", profile))
    app.add_handler(CommandHandler("jik", jik))
    app.add_handler(CommandHandler("help", help_cmd))

    app.add_handler(MessageHandler(
        filters.Regex("^🐣 جیک$"), jik
    ))

    app.add_handler(MessageHandler(
        filters.Regex("^👤 پروفایل$"), profile
    ))

    app.add_handler(MessageHandler(
        filters.Regex("^📚 راهنما$"), help_cmd
    ))

    log.info("Jikoo is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
  # =========================
# بانک جیکویی
# =========================

async def bank(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)
    player = get_player(user.id)

    await update.message.reply_text(
        "🏦 بانک جیکویی\n\n"
        f"💰 پول داخل بانک: {player['bank']:,} جیکو\n"
        f"👛 پول داخل کیف: {player['balance']:,} جیکو\n\n"
        "برای واریز:\n"
        "واریز 1000\n\n"
        "برای برداشت:\n"
        "برداشت 1000\n\n"
        "📈 سود بانک: هفته‌ای ۳٪"
    )


async def deposit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    parts = (update.message.text or "").split()

    try:
        amount = int(parts[-1])
    except (ValueError, IndexError):
        await update.message.reply_text("❌ مقدار واریز را بنویس.")
        return

    if amount <= 0:
        await update.message.reply_text("❌ مقدار باید بیشتر از صفر باشد.")
        return

    if is_admin(user.id):
        await update.message.reply_text("👑 مدیر نیازی به واریز پول ندارد.")
        return

    with db() as con:
        player = con.execute(
            "SELECT balance FROM players WHERE uid=?",
            (user.id,)
        ).fetchone()

        if not player or player["balance"] < amount:
            await update.message.reply_text("❌ جیکوی کافی نداری.")
            return

        con.execute("""
        UPDATE players
        SET balance=balance-?,
            bank=bank+?
        WHERE uid=?
        """, (amount, amount, user.id))

    await update.message.reply_text(
        f"✅ {amount:,} جیکو به بانک واریز شد."
    )


async def withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    parts = (update.message.text or "").split()

    try:
        amount = int(parts[-1])
    except (ValueError, IndexError):
        await update.message.reply_text("❌ مقدار برداشت را بنویس.")
        return

    if amount <= 0:
        await update.message.reply_text("❌ مقدار باید بیشتر از صفر باشد.")
        return

    if is_admin(user.id):
        await update.message.reply_text("👑 موجودی مدیر نامحدود است.")
        return

    with db() as con:
        player = con.execute(
            "SELECT bank FROM players WHERE uid=?",
            (user.id,)
        ).fetchone()

        if not player or player["bank"] < amount:
            await update.message.reply_text("❌ موجودی بانک کافی نیست.")
            return

        con.execute("""
        UPDATE players
        SET bank=bank-?,
            balance=balance+?
        WHERE uid=?
        """, (amount, amount, user.id))

    await update.message.reply_text(
        f"✅ {amount:,} جیکو از بانک برداشت شد."
    )


# =========================
# سود هفتگی بانک
# =========================

def apply_weekly_interest():
    today = datetime.now().date()

    with db() as con:
        players = con.execute(
            "SELECT uid, bank FROM players WHERE bank > 0"
        ).fetchall()

        for player in players:
            uid = player["uid"]

            row = con.execute(
                "SELECT last_interest FROM bank_interest WHERE uid=?",
                (uid,)
            ).fetchone()

            if row and row["last_interest"]:
                last = datetime.fromisoformat(
                    row["last_interest"]
                ).date()
            else:
                last = today

            if (today - last).days >= 7:
                weeks = (today - last).days // 7
                interest = int(
                    player["bank"] * ((1.03 ** weeks) - 1)
                )

                con.execute("""
                UPDATE players
                SET bank=bank+?
                WHERE uid=?
                """, (interest, uid))

                con.execute("""
                INSERT INTO bank_interest(uid, last_interest)
                VALUES(?, ?)
                ON CONFLICT(uid)
                DO UPDATE SET last_interest=excluded.last_interest
                """, (uid, (last + timedelta(days=weeks * 7)).isoformat()))


# =========================
# انتقال جیکو
# =========================

async def transfer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    target_message = update.message.reply_to_message

    if not target_message:
        await update.message.reply_text(
            "❌ برای انتقال باید روی پیام شخص موردنظر ریپلای کنی.\n\n"
            "مثال: انتقال 2000"
        )
        return

    target = target_message.from_user

    if not target or target.is_bot or target.id == user.id:
        await update.message.reply_text("❌ گیرنده معتبر نیست.")
        return

    ensure_player(target)

    parts = (update.message.text or "").split()

    try:
        amount = int(parts[-1])
    except (ValueError, IndexError):
        await update.message.reply_text("❌ مقدار انتقال را بنویس.")
        return

    if amount <= 0:
        await update.message.reply_text("❌ مقدار باید بیشتر از صفر باشد.")
        return

    if is_admin(user.id):
        await update.message.reply_text(
            "👑 موجودی مدیر نامحدود است."
        )
        return

    with db() as con:
        sender = con.execute(
            "SELECT balance FROM players WHERE uid=?",
            (user.id,)
        ).fetchone()

        if not sender or sender["balance"] < amount:
            await update.message.reply_text("❌ جیکوی کافی نداری.")
            return

        con.execute(
            "UPDATE players SET balance=balance-? WHERE uid=?",
            (amount, user.id)
        )

        con.execute(
            "UPDATE players SET balance=balance+? WHERE uid=?",
            (amount, target.id)
        )

    await update.message.reply_text(
        f"✅ انتقال انجام شد!\n\n"
        f"👤 گیرنده: {target.full_name}\n"
        f"💰 مقدار: {amount:,} جیکو"
    )

    try:
        await context.bot.send_message(
            target.id,
            f"🎁 {user.full_name} برایت {amount:,} جیکو فرستاد!"
        )
    except Exception:
        pass
      app.add_handler(CommandHandler("bank", bank))
app.add_handler(CommandHandler("deposit", deposit))
app.add_handler(CommandHandler("withdraw", withdraw))
app.add_handler(CommandHandler("transfer", transfer))

app.add_handler(MessageHandler(filters.Regex("^🏦 بانک$"), bank))
app.add_handler(MessageHandler(filters.Regex("^واریز "), deposit))
app.add_handler(MessageHandler(filters.Regex("^برداشت "), withdraw))
app.add_handler(MessageHandler(filters.Regex("^انتقال "), transfer))
# =========================
# مأموریت روزانه
# =========================

async def daily(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    today = datetime.now().date().isoformat()
    player = get_player(user.id)

    if player["last_daily"] == today:
        await update.message.reply_text(
            "⏳ امروز جایزه روزانه‌ات را گرفتی!\n"
            "فردا دوباره برگرد."
        )
        return

    reward = random.randint(5000, 15000)

    with db() as con:
        con.execute("""
        UPDATE players
        SET balance=balance+?,
            last_daily=?
        WHERE uid=?
        """, (reward, today, user.id))

    add_xp(user.id, 20)

    await update.message.reply_text(
        "🎁 مأموریت روزانه انجام شد!\n\n"
        f"💰 جایزه: {reward:,} جیکو\n"
        "✨ تجربه دریافتی: ۲۰"
    )


# =========================
# رتبه‌بندی
# =========================

async def leaderboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as con:
        players = con.execute("""
        SELECT name, balance, level
        FROM players
        ORDER BY balance DESC
        LIMIT 10
        """).fetchall()

    if not players:
        await update.message.reply_text(
            "هنوز بازیکنی ثبت نشده است."
        )
        return

    medals = ["🥇", "🥈", "🥉"]

    lines = ["🏆 برترین بازیکنان جیکویی\n"]

    for index, player in enumerate(players):
        medal = medals[index] if index < 3 else "▫️"

        lines.append(
            f"{medal} {index + 1}. {player['name']}\n"
            f"⭐ سطح: {player['level']}\n"
            f"💰 موجودی: {player['balance']:,} جیکو\n"
        )

    await update.message.reply_text("\n".join(lines))


# =========================
# ثبت دستورات بخش سوم
# =========================
# =========================
# فروشگاه گیفت جیکویی
# =========================

# قیمت‌ها را بعداً با فهرست دقیق گیفت‌های خودت تکمیل می‌کنیم.
NORMAL_GIFTS = {
    # "نام گیفت": {"price": قیمت خرید, "sell": قیمت فروش},
}

VIP_GIFTS = [
    "Puss in Boots",
    "Torracat",
    "Cathulhu",
    "Caustic",
    "Voodoo",
    "Celestia",
    "Nyan Cat",
    "Garfield",
]

MANAGER_GIFTS = [
    "OBELISK",
    "ENDERCAT",
    "تیرام میس میره",
    "بپیچون",
    "تیرامیسو پوخ",
    "قر قری سیا سوخته",
    "قر قری",
]


async def gift_shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = ["🎁 فروشگاه گیفت جیکویی\n"]

    lines.append("🛍 گیفت‌های معمولی:")
    if NORMAL_GIFTS:
        for name, info in NORMAL_GIFTS.items():
            lines.append(
                f"🎁 {name} — خرید: {info['price']:,} جیکو"
            )
    else:
        lines.append("⏳ فهرست گیفت‌های معمولی در حال تکمیل است.")

    lines.append("\n💎 گیفت‌های VIP:")
    lines.extend([f"⭐ {name}" for name in VIP_GIFTS])
    lines.append("🔒 گیفت‌های VIP خریدوفروش ندارند.")

    lines.append("\n👑 گیفت‌های اختصاصی مدیر:")
    lines.append("🔐 فقط مدیر امکان ارسال این گیفت‌ها را دارد.")

    await update.message.reply_text("\n".join(lines))


# =========================
# خرید گیفت معمولی
# =========================

async def buy_gift(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    name = " ".join(context.args).strip()

    if not name:
        await update.message.reply_text(
            "مثال:\nخرید گیفت توپ کاموایی"
        )
        return

    if name not in NORMAL_GIFTS:
        await update.message.reply_text(
            "❌ این گیفت در فهرست خرید گیفت‌های معمولی نیست."
        )
        return

    price = NORMAL_GIFTS[name]["price"]

    if is_admin(user.id):
        with db() as con:
            con.execute("""
            INSERT INTO gifts(uid, gift_name, amount, value)
            VALUES (?, ?, 1, ?)
            ON CONFLICT(uid, gift_name)
            DO UPDATE SET amount=amount+1
            """, (user.id, name, price))
    else:
        with db() as con:
            player = con.execute(
                "SELECT balance FROM players WHERE uid=?",
                (user.id,)
            ).fetchone()

            if not player or player["balance"] < price:
                await update.message.reply_text(
                    "❌ جیکوی کافی برای خرید این گیفت نداری."
                )
                return

            con.execute(
                "UPDATE players SET balance=balance-? WHERE uid=?",
                (price, user.id)
            )

            con.execute("""
            INSERT INTO gifts(uid, gift_name, amount, value)
            VALUES (?, ?, 1, ?)
            ON CONFLICT(uid, gift_name)
            DO UPDATE SET amount=amount+1
            """, (user.id, name, price))

    await update.message.reply_text(
        f"✅ گیفت «{name}» خریداری شد!"
    )


# =========================
# فروش گیفت معمولی
# =========================

async def sell_gift(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    name = " ".join(context.args).strip()

    if not name:
        await update.message.reply_text(
            "مثال:\nفروش گیفت توپ کاموایی"
        )
        return

    if name not in NORMAL_GIFTS:
        await update.message.reply_text(
            "❌ فقط گیفت‌های معمولی قابل فروش هستند."
        )
        return

    if is_admin(user.id):
        await update.message.reply_text(
            "👑 مدیر نیازی به فروش گیفت ندارد."
        )
        return

    sell_price = NORMAL_GIFTS[name]["sell"]

    with db() as con:
        gift = con.execute("""
        SELECT amount FROM gifts
        WHERE uid=? AND gift_name=?
        """, (user.id, name)).fetchone()

        if not gift or gift["amount"] < 1:
            await update.message.reply_text(
                "❌ این گیفت را در کوله‌پشتی نداری."
            )
            return

        con.execute("""
        UPDATE gifts
        SET amount=amount-1
        WHERE uid=? AND gift_name=?
        """, (user.id, name))

        con.execute("""
        UPDATE players
        SET balance=balance+?
        WHERE uid=?
        """, (sell_price, user.id))

    await update.message.reply_text(
        f"💰 گیفت «{name}» فروخته شد.\n"
        f"دریافتی: {sell_price:,} جیکو"
    )


# =========================
# ارسال گیفت به بازیکن
# =========================

async def send_gift(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    target_message = update.message.reply_to_message

    if not target_message:
        await update.message.reply_text(
            "❌ روی پیام گیرنده ریپلای کن.\n"
            "مثال:\nارسال گیفت توپ کاموایی"
        )
        return

    target = target_message.from_user

    if not target or target.is_bot or target.id == user.id:
        await update.message.reply_text("❌ گیرنده معتبر نیست.")
        return

    ensure_player(target)

    name = " ".join(context.args).strip()

    if not name:
        await update.message.reply_text(
            "نام گیفت را هم بنویس."
        )
        return

    manager_gift = name in MANAGER_GIFTS

    if manager_gift and not is_admin(user.id):
        await update.message.reply_text(
            "🔒 این گیفت اختصاصی مدیر است."
        )
        return

    if name not in NORMAL_GIFTS and name not in VIP_GIFTS and not manager_gift:
        await update.message.reply_text(
            "❌ چنین گیفتی در فهرست جیکویی ثبت نشده است."
        )
        return

    if not manager_gift:
        with db() as con:
            gift = con.execute("""
            SELECT amount FROM gifts
            WHERE uid=? AND gift_name=?
            """, (user.id, name)).fetchone()

            if not gift or gift["amount"] < 1:
                await update.message.reply_text(
                    "❌ این گیفت را در کوله‌پشتی نداری."
                )
                return

            con.execute("""
            UPDATE gifts SET amount=amount-1
            WHERE uid=? AND gift_name=?
            """, (user.id, name))

            con.execute("""
            INSERT INTO gifts(uid, gift_name, amount, value)
            VALUES (?, ?, 1, 0)
            ON CONFLICT(uid, gift_name)
            DO UPDATE SET amount=amount+1
            """, (target.id, name))

    else:
        with db() as con:
            con.execute("""
            INSERT INTO gifts(uid, gift_name, amount, value)
            VALUES (?, ?, 1, 0)
            ON CONFLICT(uid, gift_name)
            DO UPDATE SET amount=amount+1
            """, (target.id, name))

    await update.message.reply_text(
        f"🎁 گیفت «{name}» برای {target.full_name} ارسال شد!"
    )

    try:
        await context.bot.send_message(
            target.id,
            f"🎁 یک گیفت از طرف {user.full_name} دریافت کردی!\n"
            f"گیفت: {name}"
        )
    except Exception:
        pass
      # =========================
# فروشگاه جیکویی
# =========================

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

VIP_PRICE = 250_000

JIKOO_PACKAGES = {
    "1 میلیارد جیکو": (50_000, 1_000_000_000),
    "10 میلیارد جیکو": (500_000, 10_000_000_000),
}

# اطلاعات کارت را در متغیرهای امن هاست تنظیم کن.
CARD_NUMBER = os.getenv("CARD_NUMBER", "")
CARD_OWNER = os.getenv("CARD_OWNER", "")


def create_shop_table():
    with db() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS shop_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid INTEGER,
            product TEXT,
            price INTEGER,
            reward INTEGER DEFAULT 0,
            status TEXT DEFAULT 'waiting',
            receipt_file TEXT DEFAULT ''
        )
        """)


# =========================
# منوی فروشگاه
# =========================

async def shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton(
            "💎 خرید VIP - ۲۵۰ هزار تومان",
            callback_data="shop_vip"
        )],
        [InlineKeyboardButton(
            "💰 خرید ۱ میلیارد جیکو - ۵۰ هزار تومان",
            callback_data="shop_1b"
        )],
        [InlineKeyboardButton(
            "💰 خرید ۱۰ میلیارد جیکو - ۵۰۰ هزار تومان",
            callback_data="shop_10b"
        )],
    ]

    await update.message.reply_text(
        "🛒 فروشگاه جیکویی\n\n"
        "💎 خرید VIP: ۲۵۰٬۰۰۰ تومان\n"
        "💰 یک میلیارد جیکو: ۵۰٬۰۰۰ تومان\n"
        "💰 ده میلیارد جیکو: ۵۰۰٬۰۰۰ تومان\n\n"
        "محصول موردنظرت را انتخاب کن:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# =========================
# ثبت سفارش
# =========================

async def shop_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    products = {
        "shop_vip": ("VIP", VIP_PRICE, 0),
        "shop_1b": ("۱ میلیارد جیکو", 50_000, 1_000_000_000),
        "shop_10b": ("۱۰ میلیارد جیکو", 500_000, 10_000_000_000),
    }

    if query.data not in products:
        return

    product, price, reward = products[query.data]

    with db() as con:
        cursor = con.execute("""
        INSERT INTO shop_orders(uid, product, price, reward)
        VALUES (?, ?, ?, ?)
        """, (query.from_user.id, product, price, reward))

        order_id = cursor.lastrowid

    if not CARD_NUMBER:
        await query.message.reply_text(
            "⚠️ اطلاعات پرداخت هنوز در تنظیمات هاست ثبت نشده است."
        )
        return

    await query.message.reply_text(
        f"🧾 سفارش شماره {order_id}\n\n"
        f"🎁 محصول: {product}\n"
        f"💰 مبلغ: {price:,} تومان\n\n"
        f"💳 شماره کارت: {CARD_NUMBER}\n"
        f"👤 صاحب حساب: {CARD_OWNER}\n\n"
        "پس از پرداخت، تصویر رسید را همین‌جا ارسال کن.\n"
        "سفارش پس از بررسی مدیر فعال می‌شود."
    )


# =========================
# دریافت رسید پرداخت
# =========================

async def receive_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    with db() as con:
        order = con.execute("""
        SELECT * FROM shop_orders
        WHERE uid=? AND status='waiting'
        ORDER BY id DESC LIMIT 1
        """, (user.id,)).fetchone()

        if not order:
            return

        file_id = update.message.photo[-1].file_id

        con.execute("""
        UPDATE shop_orders
        SET receipt_file=?
        WHERE id=?
        """, (file_id, order["id"]))

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ تأیید پرداخت",
                callback_data=f"approve_{order['id']}"
            ),
            InlineKeyboardButton(
                "❌ رد پرداخت",
                callback_data=f"reject_{order['id']}"
            )
        ]
    ])

    if ADMIN_ID:
        await context.bot.send_photo(
            chat_id=ADMIN_ID,
            photo=file_id,
            caption=(
                f"🧾 سفارش جدید شماره {order['id']}\n"
                f"👤 شناسه خریدار: {user.id}\n"
                f"🎁 محصول: {order['product']}\n"
                f"💰 مبلغ: {order['price']:,} تومان"
            ),
            reply_markup=keyboard
        )

    await update.message.reply_text(
        "✅ رسید دریافت شد.\n"
        "پس از بررسی مدیر نتیجه به تو اعلام می‌شود."
    )


# =========================
# تأیید یا رد سفارش
# =========================

async def shop_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if not is_admin(query.from_user.id):
        await query.answer("فقط مدیر اجازه این کار را دارد.", show_alert=True)
        return

    action, order_id = query.data.split("_")
    order_id = int(order_id)

    with db() as con:
        order = con.execute(
            "SELECT * FROM shop_orders WHERE id=?",
            (order_id,)
        ).fetchone()

        if not order or order["status"] != "waiting":
            await query.answer("این سفارش قبلاً بررسی شده است.")
            return

        if not order["receipt_file"]:
            await query.answer("رسید سفارش ثبت نشده است.")
            return

        if action == "approve":
            con.execute(
                "UPDATE shop_orders SET status='approved' WHERE id=?",
                (order_id,)
            )

            if order["reward"] > 0:
                con.execute("""
                UPDATE players
                SET balance=balance+?
                WHERE uid=?
                """, (order["reward"], order["uid"]))

            else:
                con.execute("""
                INSERT INTO gifts(uid, gift_name, amount, value)
                VALUES (?, 'VIP', 1, 0)
                ON CONFLICT(uid, gift_name)
                DO UPDATE SET amount=amount+1
                """, (order["uid"],))

        else:
            con.execute(
                "UPDATE shop_orders SET status='rejected' WHERE id=?",
                (order_id,)
            )

    await query.edit_message_caption(
        caption=f"سفارش شماره {order_id} بررسی شد: "
        + ("✅ تأیید شد" if action == "approve" else "❌ رد شد")
    )

    await context.bot.send_message(
        chat_id=order["uid"],
        text=(
            "✅ پرداختت تأیید شد و محصول به حسابت اضافه شد."
            if action == "approve"
            else "❌ سفارش پرداختت تأیید نشد. با مدیر صحبت کن."
        )
    # =========================
# فروشگاه جیکویی
# =========================

VIP_PRICE = 250_000

CARD_NUMBER = "6219861488724906"
CARD_OWNER = "مرتضی خسروی"

JIKOO_PACKAGES = {
    "shop_1b": {
        "name": "۱ میلیارد جیکو",
        "price": 50_000,
        "reward": 1_000_000_000
    },
    "shop_10b": {
        "name": "۱۰ میلیارد جیکو",
        "price": 500_000,
        "reward": 10_000_000_000
    }
}


def create_shop_table():
    with db() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS shop_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid INTEGER,
            product TEXT,
            price INTEGER,
            reward INTEGER DEFAULT 0,
            status TEXT DEFAULT 'waiting',
            receipt_file TEXT DEFAULT ''
        )
        """)


async def shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton(
            "💎 خرید VIP | ۲۵۰ هزار تومان",
            callback_data="shop_vip"
        )],
        [InlineKeyboardButton(
            "💰 یک میلیارد جیکو | ۵۰ هزار تومان",
            callback_data="shop_1b"
        )],
        [InlineKeyboardButton(
            "💰 ده میلیارد جیکو | ۵۰۰ هزار تومان",
            callback_data="shop_10b"
        )]
    ]

    await update.message.reply_text(
        "🛒 فروشگاه جیکویی\n\n"
        "💎 VIP: ۲۵۰٬۰۰۰ تومان\n"
        "💰 ۱ میلیارد جیکو: ۵۰٬۰۰۰ تومان\n"
        "💰 ۱۰ میلیارد جیکو: ۵۰۰٬۰۰۰ تومان\n\n"
        "محصول موردنظرت را انتخاب کن:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def shop_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    products = {
        "shop_vip": ("VIP", VIP_PRICE, 0),
        "shop_1b": ("۱ میلیارد جیکو", 50_000, 1_000_000_000),
        "shop_10b": ("۱۰ میلیارد جیکو", 500_000, 10_000_000_000)
    }

    product, price, reward = products[query.data]

    with db() as con:
        cursor = con.execute("""
        INSERT INTO shop_orders(uid, product, price, reward)
        VALUES (?, ?, ?, ?)
        """, (query.from_user.id, product, price, reward))
        order_id = cursor.lastrowid

    await query.message.reply_text(
        f"🧾 سفارش شماره {order_id}\n\n"
        f"🎁 محصول: {product}\n"
        f"💰 مبلغ: {price:,} تومان\n\n"
        f"💳 شماره کارت: {CARD_NUMBER}\n"
        f"👤 صاحب کارت: {CARD_OWNER}\n\n"
        "پس از پرداخت، عکس رسید را ارسال کن."
    )


async def receive_receipt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    with db() as con:
        order = con.execute("""
        SELECT * FROM shop_orders
        WHERE uid=? AND status='waiting'
        ORDER BY id DESC LIMIT 1
        """, (user.id,)).fetchone()

        if not order:
            return

        file_id = update.message.photo[-1].file_id

        con.execute("""
        UPDATE shop_orders
        SET receipt_file=?
        WHERE id=?
        """, (file_id, order["id"]))

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ تأیید",
                callback_data=f"approve_{order['id']}"
            ),
            InlineKeyboardButton(
                "❌ رد",
                callback_data=f"reject_{order['id']}"
            )
        ]
    ])

    await context.bot.send_photo(
        chat_id=ADMIN_ID,
        photo=file_id,
        caption=(
            f"🧾 سفارش {order['id']}\n"
            f"👤 خریدار: {user.id}\n"
            f"🎁 محصول: {order['product']}\n"
            f"💰 مبلغ: {order['price']:,} تومان"
        ),
        reply_markup=keyboard
    )

    await update.message.reply_text("✅ رسید برای مدیر ارسال شد.")


async def shop_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if not is_admin(query.from_user.id):
        await query.answer("فقط مدیر اجازه دارد.", show_alert=True)
        return

    action, order_id = query.data.split("_")
    order_id = int(order_id)

    with db() as con:
        order = con.execute(
            "SELECT * FROM shop_orders WHERE id=?",
            (order_id,)
        ).fetchone()

        if not order or order["status"] != "waiting":
            await query.answer("سفارش قبلاً بررسی شده است.")
            return

        if action == "approve":
            con.execute(
                "UPDATE shop_orders SET status='approved' WHERE id=?",
                (order_id,)
            )

            if order["reward"] > 0:
                con.execute("""
                UPDATE players
                SET balance=balance+?
                WHERE uid=?
                """, (order["reward"], order["uid"]))
            else:
                con.execute("""
                INSERT INTO gifts(uid, gift_name, amount, value)
                VALUES (?, 'VIP', 1, 0)
                ON CONFLICT(uid, gift_name)
                DO UPDATE SET amount=amount+1
                """, (order["uid"],))

        else:
            con.execute(
                "UPDATE shop_orders SET status='rejected' WHERE id=?",
                (order_id,)
            )

    await query.edit_message_caption(
        f"سفارش {order_id}: "
        + ("✅ تأیید شد" if action == "approve" else "❌ رد شد")
    )

    await context.bot.send_message(
        order["uid"],
        "✅ سفارشت تأیید شد."
        if action == "approve"
        else "❌ سفارشت رد شد."
    )
  # =========================
# گیفت‌های جیکویی
# =========================

async def my_gifts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    with db() as con:
        gifts = con.execute("""
        SELECT gift_name, amount
        FROM gifts
        WHERE uid=? AND amount > 0
        ORDER BY gift_name
        """, (user.id,)).fetchall()

    lines = ["🎁 گیفت‌های جیکویی\n"]

    if not gifts:
        lines.append("هنوز هیچ گیفتی نداری!")
    else:
        normal = []
        vip = []
        manager = []

        for gift in gifts:
            name = gift["gift_name"]
            amount = gift["amount"]
            item = f"🎁 {name} × {amount}"

            if name in VIP_GIFTS:
                vip.append(item)
            elif name in MANAGER_GIFTS:
                manager.append(item)
            else:
                normal.append(item)

        lines.append("🛍 گیفت‌های معمولی:")
        lines.extend(normal or ["نداری"])

        lines.append("\n💎 گیفت‌های VIP:")
        lines.extend(vip or ["نداری"])

        lines.append("\n👑 گیفت‌های اختصاصی:")
        lines.extend(manager or ["نداری"])

    await update.message.reply_text("\n".join(lines))
  app.add_handler(CommandHandler("mygifts", my_gifts))

app.add_handler(MessageHandler(
    filters.Regex("^(🎁 گیفت‌های جیکویی|🎁 گیفت هام)$"),
    my_gifts
))
# =========================
# سیستم دوستان
# =========================

async def add_friend(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    replied = update.message.reply_to_message

    if not replied:
        await update.message.reply_text(
            "برای افزودن دوست، روی پیامش ریپلای کن و بنویس:\n"
            "افزودن دوست"
        )
        return

    target = replied.from_user

    if not target or target.is_bot or target.id == user.id:
        await update.message.reply_text("❌ این شخص قابل افزودن نیست.")
        return

    ensure_player(target)

    with db() as con:
        con.execute("""
        INSERT OR IGNORE INTO friends(uid, friend_uid)
        VALUES (?, ?)
        """, (user.id, target.id))

    await update.message.reply_text(
        f"👥 {target.full_name} به فهرست دوستانت اضافه شد!"
    )


async def friends_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    with db() as con:
        friends = con.execute("""
        SELECT players.name
        FROM friends
        JOIN players ON players.uid = friends.friend_uid
        WHERE friends.uid=?
        """, (user.id,)).fetchall()

    lines = ["👥 دوستان جیکویی\n"]

    if not friends:
        lines.append("هنوز دوستی اضافه نکردی.")
    else:
        for index, friend in enumerate(friends, 1):
            lines.append(f"{index}. {friend['name']}")

    await update.message.reply_text("\n".join(lines))


# =========================
# پایان سیستم دوستان
# =========================
app.add_handler(CommandHandler("friends", friends_list))

app.add_handler(MessageHandler(
    filters.Regex("^افزودن دوست$"), add_friend
))

app.add_handler(MessageHandler(
    filters.Regex("^👥 دوستان$"), friends_list
))
# =========================
# شهرهای جیکویی
# =========================

CITIES = {
    "تهران": "🏙️",
    "پاریس": "🗼",
    "توکیو": "🏯",
    "لندن": "🎡",
    "نیویورک": "🌆",
    "سئول": "🌃",
    "استانبول": "🕌",
    "دبی": "🏙️"
}


def create_city_table():
    with db() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS player_cities (
            uid INTEGER PRIMARY KEY,
            city TEXT
        )
        """)


async def city_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []

    for city, emoji in CITIES.items():
        keyboard.append([
            InlineKeyboardButton(
                f"{emoji} {city}",
                callback_data=f"city_{city}"
            )
        ])

    await update.message.reply_text(
        "🏙️ به شهرهای جیکویی خوش اومدی!\n\n"
        "شهر موردعلاقه‌ات رو انتخاب کن:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def city_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    city = query.data.replace("city_", "", 1)

    if city not in CITIES:
        return

    with db() as con:
        con.execute("""
        INSERT INTO player_cities(uid, city)
        VALUES (?, ?)
        ON CONFLICT(uid)
        DO UPDATE SET city=excluded.city
        """, (query.from_user.id, city))

    await query.edit_message_text(
        f"✅ شهر تو با موفقیت انتخاب شد!\n\n"
        f"{CITIES[city]} شهر تو: {city}"
    )


async def my_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    with db() as con:
        row = con.execute(
            "SELECT city FROM player_cities WHERE uid=?",
            (user.id,)
        ).fetchone()

    if not row:
        await update.message.reply_text(
            "🏙️ هنوز شهری انتخاب نکردی."
        )
        return

    city = row["city"]

    await update.message.reply_text(
        f"🏙️ شهر تو: {CITIES[city]} {city}"
    )
  # =========================
# آکادمی جیکویی
# =========================

ACADEMY_LESSONS = {
    "شروع بازی": (
        "🐣 به جیکویی خوش اومدی!\n\n"
        "با زدن دکمه جیک می‌تونی جیکو جمع کنی."
    ),

    "اقتصاد": (
        "💰 آموزش اقتصاد جیکویی\n\n"
        "با جیکو می‌تونی گیفت‌های معمولی بخری.\n"
        "می‌تونی پولت رو به بانک منتقل کنی."
    ),

    "بانک": (
        "🏦 آموزش بانک\n\n"
        "با دستور واریز می‌تونی پولت رو به بانک ببری.\n"
        "بانک هر هفته ۳٪ سود می‌ده."
    ),

    "گیفت‌ها": (
        "🎁 آموزش گیفت‌ها\n\n"
        "گیفت‌های معمولی قابل خرید و فروش هستند.\n"
        "گیفت‌های VIP طبق قوانین فروشگاه معامله می‌شوند."
    ),

    "دوستان": (
        "👥 آموزش دوستان\n\n"
        "روی پیام بازیکن ریپلای کن و بنویس:\n"
        "افزودن دوست"
    ),

    "شهرها": (
        "🏙️ آموزش شهرها\n\n"
        "از قسمت شهرهای جیکویی می‌تونی شهر خودت رو انتخاب کنی."
    )
}


async def academy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []

    for lesson in ACADEMY_LESSONS:
        keyboard.append([
            InlineKeyboardButton(
                f"📖 {lesson}",
                callback_data=f"lesson_{lesson}"
            )
        ])

    await update.message.reply_text(
        "🎓 آکادمی جیکویی\n\n"
        "یکی از درس‌ها رو انتخاب کن:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def academy_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    lesson = query.data.replace("lesson_", "", 1)

    if lesson not in ACADEMY_LESSONS:
        return

    await query.edit_message_text(
        f"🎓 آکادمی جیکویی\n\n"
        f"{ACADEMY_LESSONS[lesson]}"
    )
  app.add_handler(CommandHandler("academy", academy))

app.add_handler(MessageHandler(
    filters.Regex("^🎓 آکادمی جیکویی$"), academy
))

app.add_handler(CallbackQueryHandler(
    academy_callback, pattern="^lesson_"
))
# =========================
# مینی گیم های جیکویی
# =========================

WORDS = [
    "گربه",
    "جوجه",
    "سیب",
    "ستاره",
    "باران",
    "دریا"
]

QUESTIONS = [
    ("پایتخت ایران کجاست؟", "تهران"),
    ("بزرگ‌ترین سیاره منظومه شمسی چیست؟", "مشتری"),
    ("چند روز در هفته داریم؟", "هفت"),
    ("پایتخت ژاپن کجاست؟", "توکیو"),
]


async def guess_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    number = random.randint(1, 10)

    context.user_data["guess_number"] = number

    await update.message.reply_text(
        "🔢 یک عدد بین ۱ تا ۱۰ انتخاب کردم!\n"
        "حدست رو بفرست."
    )


async def guess_word(update: Update, context: ContextTypes.DEFAULT_TYPE):
    word = random.choice(WORDS)

    context.user_data["guess_word"] = word

    await update.message.reply_text(
        f"🔤 کلمه رو حدس بزن!\n"
        f"حرف اول: {word[0]}\n"
        f"تعداد حروف: {len(word)}"
    )


async def quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    question, answer = random.choice(QUESTIONS)

    context.user_data["quiz_answer"] = answer

    await update.message.reply_text(
        f"🧠 سؤال:\n\n{question}"
    )


async def game_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = (update.message.text or "").strip()

    if "guess_number" in context.user_data:
        answer = context.user_data.pop("guess_number")

        try:
            guess = int(text)
        except ValueError:
            await update.message.reply_text("فقط عدد بفرست!")
            context.user_data["guess_number"] = answer
            return

        if guess == answer:
            reward = 5000
            change_balance(user.id, reward)
            await update.message.reply_text(
                f"🎉 آفرین! درست حدس زدی.\n"
                f"💰 جایزه: {reward:,} جیکو"
            )
        else:
            await update.message.reply_text(
                f"جواب درست {answer} بود. دوباره تلاش کن!"
            )
        return

    if "guess_word" in context.user_data:
        answer = context.user_data.pop("guess_word")

        if text == answer:
            reward = 5000
            change_balance(user.id, reward)
            await update.message.reply_text(
                f"🎉 درست گفتی!\n"
                f"💰 جایزه: {reward:,} جیکو"
            )
        else:
            await update.message.reply_text(
                f"جواب درست: {answer}"
            )
        return

    if "quiz_answer" in context.user_data:
        answer = context.user_data.pop("quiz_answer")

        if text.casefold() == answer.casefold():
            reward = 5000
            change_balance(user.id, reward)
            await update.message.reply_text(
                f"🌟 پاسخ درست بود!\n"
                f"💰 جایزه: {reward:,} جیکو"
            )
        else:
            await update.message.reply_text(
                f"پاسخ درست: {answer}"
            )
          app.add_handler(CommandHandler("guess", guess_number))
app.add_handler(CommandHandler("word", guess_word))
app.add_handler(CommandHandler("quiz", quiz))

app.add_handler(MessageHandler(
    filters.Regex("^🎮 بازی‌ها$"),
    lambda update, context: update.message.reply_text(
        "🎮 بازی‌های جیکویی\n\n"
        "/guess - حدس عدد\n"
        "/word - حدس کلمه\n"
        "/quiz - اطلاعات عمومی"
    )
))

app.add_handler(MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    game_answer
))
# =========================
# سیستم سطح و تجربه
# =========================

async def level_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    player = get_player(user.id)

    level = ADMIN_LEVEL if is_admin(user.id) else player["level"]
    xp = player["xp"]

    if is_admin(user.id):
        needed = "نامحدود"
    else:
        needed = level * 100

    await update.message.reply_text(
        "⭐ اطلاعات سطح جیکویی\n\n"
        f"👤 بازیکن: {player['name']}\n"
        f"⭐ سطح فعلی: {level}\n"
        f"✨ تجربه فعلی: {xp}\n"
        f"🎯 تجربه لازم برای سطح بعد: {needed}\n\n"
        "با فعالیت در جیکویی تجربه جمع کن!"
    )


async def give_xp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text(
            "⛔ این دستور فقط برای مدیر است."
        )
        return

    if len(context.args) != 2:
        await update.message.reply_text(
            "روش استفاده:\n/givexp شناسه مقدار"
        )
        return

    try:
        target_id = int(context.args[0])
        amount = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ اطلاعات اشتباه است.")
        return

    if amount <= 0:
        await update.message.reply_text("❌ مقدار باید مثبت باشد.")
        return

    player = get_player(target_id)

    if not player:
        await update.message.reply_text("❌ بازیکن پیدا نشد.")
        return

    add_xp(target_id, amount)

    await update.message.reply_text(
        f"✅ {amount:,} تجربه به بازیکن اضافه شد."
    )


async def set_level(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text(
            "⛔ فقط مدیر اجازه دارد."
        )
        return

    if len(context.args) != 2:
        await update.message.reply_text(
            "روش استفاده:\n/setlevel شناسه سطح"
        )
        return

    try:
        target_id = int(context.args[0])
        level = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ اطلاعات اشتباه است.")
        return

    if level < 1 or level > 100:
        await update.message.reply_text(
            "سطح باید بین ۱ تا ۱۰۰ باشد."
        )
        return

    with db() as con:
        con.execute(
            "UPDATE players SET level=?, xp=0 WHERE uid=?",
            (level, target_id)
        )

    await update.message.reply_text(
        f"✅ سطح بازیکن به {level} تغییر کرد."
    )
  app.add_handler(CommandHandler("level", level_info))
app.add_handler(CommandHandler("givexp", give_xp))
app.add_handler(CommandHandler("setlevel", set_level))

app.add_handler(MessageHandler(
    filters.Regex("^⭐ سطح من$"),
    level_info
))
# =========================
# پنل مدیریت جیکویی
# =========================

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text("⛔ دسترسی مخصوص مدیر است.")
        return

    keyboard = [
        [InlineKeyboardButton("👥 تعداد بازیکنان", callback_data="admin_count")],
        [InlineKeyboardButton("💰 افزایش موجودی", callback_data="admin_add")],
        [InlineKeyboardButton("➖ کاهش موجودی", callback_data="admin_remove")],
        [InlineKeyboardButton("👤 جستجوی بازیکن", callback_data="admin_search")]
    ]

    await update.message.reply_text(
        "👑 پنل مدیریت جیکویی",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if not is_admin(query.from_user.id):
        await query.answer("دسترسی ندارید.", show_alert=True)
        return

    await query.answer()

    if query.data == "admin_count":
        with db() as con:
            count = con.execute(
                "SELECT COUNT(*) FROM players"
            ).fetchone()[0]

        await query.message.reply_text(
            f"👥 تعداد بازیکنان: {count}"
        )

    elif query.data == "admin_add":
        context.user_data["admin_action"] = "add"
        await query.message.reply_text(
            "شناسه بازیکن و مقدار را بفرست:\n"
            "مثال: 123456789 50000"
        )

    elif query.data == "admin_remove":
        context.user_data["admin_action"] = "remove"
        await query.message.reply_text(
            "شناسه بازیکن و مقدار را بفرست:\n"
            "مثال: 123456789 50000"
        )

    elif query.data == "admin_search":
        context.user_data["admin_action"] = "search"
        await query.message.reply_text(
            "شناسه عددی بازیکن را بفرست."
        )


async def admin_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not is_admin(user.id):
        return

    action = context.user_data.get("admin_action")

    if not action:
        return

    parts = (update.message.text or "").split()

    if action == "search":
        try:
            target_id = int(parts[0])
        except (ValueError, IndexError):
            await update.message.reply_text("شناسه نامعتبر است.")
            return

        player = get_player(target_id)

        if not player:
            await update.message.reply_text("بازیکن پیدا نشد.")
        else:
            await update.message.reply_text(
                f"👤 {player['name']}\n"
                f"🆔 {target_id}\n"
                f"💰 موجودی: {player['balance']:,}\n"
                f"🏦 بانک: {player['bank']:,}\n"
                f"⭐ سطح: {player['level']}"
            )

        context.user_data.pop("admin_action", None)
        return

    try:
        target_id = int(parts[0])
        amount = int(parts[1])
    except (ValueError, IndexError):
        await update.message.reply_text(
            "فرمت اشتباه است. مثال:\n123456789 50000"
        )
        return

    if amount <= 0:
        await update.message.reply_text("مقدار باید مثبت باشد.")
        return

    player = get_player(target_id)

    if not player:
        await update.message.reply_text("بازیکن پیدا نشد.")
        return

    if action == "add":
        with db() as con:
            con.execute(
                "UPDATE players SET balance=balance+? WHERE uid=?",
                (amount, target_id)
            )

        message = "افزایش موجودی انجام شد."

    else:
        with db() as con:
            con.execute("""
            UPDATE players
            SET balance=MAX(0, balance-?)
            WHERE uid=?
            """, (amount, target_id))

        message = "کاهش موجودی انجام شد."

    context.user_data.pop("admin_action", None)

    await update.message.reply_text(
        f"✅ {message}\n"
        f"👤 {player['name']}\n"
        f"💰 مقدار: {amount:,}"
    )
  app.add_handler(CommandHandler("admin", admin_panel))

app.add_handler(CallbackQueryHandler(
    admin_callback,
    pattern="^admin_"
))

app.add_handler(MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    admin_text
))
# =========================
# مأموریت های ویژه
# =========================

def create_missions_table():
    with db() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS mission_progress (
            uid INTEGER,
            mission TEXT,
            progress INTEGER DEFAULT 0,
            completed_date TEXT DEFAULT '',
            PRIMARY KEY(uid, mission)
        )
        """)


MISSIONS = {
    "jik": {
        "name": "🐣 پنج بار جیک کردن",
        "target": 5,
        "reward": 10000
    },
    "gift": {
        "name": "🎁 دریافت یک گیفت",
        "target": 1,
        "reward": 15000
    },
    "friend": {
        "name": "👥 اضافه کردن یک دوست",
        "target": 1,
        "reward": 10000
    }
}


async def missions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    today = datetime.now().date().isoformat()
    lines = ["🎯 مأموریت‌های ویژه امروز\n"]

    with db() as con:
        for key, mission in MISSIONS.items():
            row = con.execute("""
            SELECT progress, completed_date
            FROM mission_progress
            WHERE uid=? AND mission=?
            """, (user.id, key)).fetchone()

            progress = row["progress"] if row else 0
            completed = row["completed_date"] if row else ""

            if completed != today:
                progress = 0

            status = "✅ انجام شد" if progress >= mission["target"] else "⏳ در حال انجام"

            lines.append(
                f"\n{mission['name']}\n"
                f"پیشرفت: {min(progress, mission['target'])}/{mission['target']}\n"
                f"جایزه: {mission['reward']:,} جیکو\n"
                f"وضعیت: {status}"
            )

    await update.message.reply_text("\n".join(lines))


async def mission_claim(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    today = datetime.now().date().isoformat()
    claimed = []

    with db() as con:
        for key, mission in MISSIONS.items():
            row = con.execute("""
            SELECT progress, completed_date
            FROM mission_progress
            WHERE uid=? AND mission=?
            """, (user.id, key)).fetchone()

            if not row:
                continue

            if row["progress"] >= mission["target"] and row["completed_date"] != today:
                con.execute("""
                UPDATE players
                SET balance=balance+?
                WHERE uid=?
                """, (mission["reward"], user.id))

                con.execute("""
                UPDATE mission_progress
                SET completed_date=?
                WHERE uid=? AND mission=?
                """, (today, user.id, key))

                claimed.append(mission["reward"])

    if claimed:
        total = sum(claimed)
        await update.message.reply_text(
            f"🎉 جایزه مأموریت‌ها دریافت شد!\n"
            f"💰 مجموع جایزه: {total:,} جیکو"
        )
    else:
        await update.message.reply_text(
            "هنوز مأموریت تکمیل‌نشده‌ای برای دریافت جایزه نداری."
        )


def mission_progress(uid, mission_key):
    today = datetime.now().date().isoformat()

    with db() as con:
        row = con.execute("""
        SELECT progress, completed_date
        FROM mission_progress
        WHERE uid=? AND mission=?
        """, (uid, mission_key)).fetchone()

        if row and row["completed_date"] == today:
            return

        con.execute("""
        INSERT INTO mission_progress(uid, mission, progress)
        VALUES (?, ?, 1)
        ON CONFLICT(uid, mission)
        DO UPDATE SET progress=progress+1
        """, (uid, mission_key))
      create_missions_table()

app.add_handler(CommandHandler("missions", missions))
app.add_handler(CommandHandler("claim", mission_claim))

app.add_handler(MessageHandler(
    filters.Regex("^🎯 مأموریت‌ها$"), missions
))

app.add_handler(MessageHandler(
    filters.Regex("^🎁 دریافت جایزه مأموریت$"), mission_claim
))
# =========================
# سیستم اعلان های جیکویی
# =========================

async def announce(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text("⛔ فقط مدیر اجازه دارد.")
        return

    message = " ".join(context.args).strip()

    if not message:
        await update.message.reply_text(
            "روش استفاده:\n/announce متن پیام"
        )
        return

    with db() as con:
        players = con.execute(
            "SELECT uid FROM players"
        ).fetchall()

    sent = 0

    for player in players:
        try:
            await context.bot.send_message(
                chat_id=player["uid"],
                text=f"📢 اطلاعیه جیکویی\n\n{message}"
            )
            sent += 1
        except Exception:
            pass

    await update.message.reply_text(
        f"✅ اطلاعیه ارسال شد.\n"
        f"👥 تعداد دریافت‌کنندگان: {sent}"
    )


async def welcome_new_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    for member in update.message.new_chat_members:
        ensure_player(member)

        await update.message.reply_text(
            f"🐣 به جیکویی خوش اومدی {member.first_name}!\n\n"
            "برای شروع بازی دستور /start رو بزن."
        )
      app.add_handler(CommandHandler("announce", announce))

app.add_handler(MessageHandler(
    filters.StatusUpdate.NEW_CHAT_MEMBERS,
    welcome_new_member
))
# =========================
# تنظیمات حساب
# =========================

async def account_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    keyboard = [
        [InlineKeyboardButton(
            "✏️ تغییر نام نمایشی",
            callback_data="settings_name"
        )],
        [InlineKeyboardButton(
            "👤 اطلاعات حساب",
            callback_data="settings_info"
        )]
    ]

    await update.message.reply_text(
        "⚙️ تنظیمات حساب جیکویی\n\n"
        "از این قسمت می‌تونی تنظیمات حسابت رو مدیریت کنی.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "settings_name":
        context.user_data["waiting_name"] = True

        await query.message.reply_text(
            "✏️ نام نمایشی جدیدت رو بفرست:"
        )

    elif query.data == "settings_info":
        player = get_player(query.from_user.id)

        await query.message.reply_text(
            f"👤 نام: {player['name']}\n"
            f"🆔 شناسه: {query.from_user.id}\n"
            f"⭐ سطح: {player['level']}"
        )


async def save_display_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("waiting_name"):
        return

    name = (update.message.text or "").strip()

    if len(name) < 2 or len(name) > 25:
        await update.message.reply_text(
            "❌ نام باید بین ۲ تا ۲۵ کاراکتر باشد."
        )
        return

    user = update.effective_user

    with db() as con:
        con.execute(
            "UPDATE players SET name=? WHERE uid=?",
            (name, user.id)
        )

    context.user_data.pop("waiting_name", None)

    await update.message.reply_text(
        f"✅ نام نمایشی تو به «{name}» تغییر کرد."
    )
app.add_handler(CommandHandler("settings", account_settings))

app.add_handler(MessageHandler(
    filters.Regex("^⚙️ تنظیمات حساب$"),
    account_settings
))

app.add_handler(CallbackQueryHandler(
    settings_callback,
    pattern="^settings_"
))

app.add_handler(MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    save_display_name
))
# =========================
# سیستم کد هدیه
# =========================

def create_codes_table():
    with db() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS gift_codes (
            code TEXT PRIMARY KEY,
            reward INTEGER,
            max_uses INTEGER,
            used_count INTEGER DEFAULT 0
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS used_codes (
            uid INTEGER,
            code TEXT,
            PRIMARY KEY(uid, code)
        )
        """)


async def create_gift_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text("⛔ فقط مدیر اجازه دارد.")
        return

    if len(context.args) != 3:
        await update.message.reply_text(
            "روش ساخت کد:\n"
            "/newcode CODE REWARD MAX_USES\n\n"
            "مثال:\n/newcode JIKOO100 10000 50"
        )
        return

    code = context.args[0].upper()

    try:
        reward = int(context.args[1])
        max_uses = int(context.args[2])
    except ValueError:
        await update.message.reply_text("❌ اعداد معتبر نیستند.")
        return

    if reward <= 0 or max_uses <= 0:
        await update.message.reply_text("❌ مقادیر باید مثبت باشند.")
        return

    with db() as con:
        try:
            con.execute("""
            INSERT INTO gift_codes(code, reward, max_uses)
            VALUES (?, ?, ?)
            """, (code, reward, max_uses))
        except sqlite3.IntegrityError:
            await update.message.reply_text("❌ این کد قبلاً ساخته شده.")
            return

    await update.message.reply_text(
        f"✅ کد هدیه ساخته شد!\n"
        f"🎟️ کد: {code}\n"
        f"💰 جایزه: {reward:,} جیکو\n"
        f"👥 تعداد استفاده: {max_uses}"
    )


async def redeem_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    ensure_player(user)

    if len(context.args) != 1:
        await update.message.reply_text(
            "روش استفاده:\n/redeem JIKOO100"
        )
        return

    code = context.args[0].upper()

    with db() as con:
        gift_code = con.execute(
            "SELECT * FROM gift_codes WHERE code=?",
            (code,)
        ).fetchone()

        if not gift_code:
            await update.message.reply_text("❌ کد پیدا نشد.")
            return

        if gift_code["used_count"] >= gift_code["max_uses"]:
            await update.message.reply_text("❌ ظرفیت کد تمام شده.")
            return

        try:
            con.execute(
                "INSERT INTO used_codes(uid, code) VALUES (?, ?)",
                (user.id, code)
            )
        except sqlite3.IntegrityError:
            await update.message.reply_text("❌ قبلاً از این کد استفاده کردی.")
            return

        con.execute(
            "UPDATE gift_codes SET used_count=used_count+1 WHERE code=?",
            (code,)
        )

        con.execute(
            "UPDATE players SET balance=balance+? WHERE uid=?",
            (gift_code["reward"], user.id)
        )

    await update.message.reply_text(
        f"🎉 کد هدیه با موفقیت فعال شد!\n"
        f"💰 جایزه: {gift_code['reward']:,} جیکو"
    )
  create_codes_table()

app.add_handler(CommandHandler("newcode", create_gift_code))
app.add_handler(CommandHandler("redeem", redeem_code))
# =========================
# مسابقات جیکویی
# =========================

def create_contest_table():
    with db() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS contests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            reward INTEGER DEFAULT 0,
            status TEXT DEFAULT 'open',
            winner_uid INTEGER DEFAULT 0
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS contest_players (
            contest_id INTEGER,
            uid INTEGER,
            UNIQUE(contest_id, uid)
        )
        """)


async def create_contest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text("⛔ فقط مدیر اجازه دارد.")
        return

    if len(context.args) < 2:
        await update.message.reply_text(
            "روش ساخت مسابقه:\n"
            "/newcontest جایزه عنوان\n\n"
            "مثال:\n/newcontest 50000 مسابقه جیکویی"
        )
        return

    try:
        reward = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ جایزه باید عدد باشد.")
        return

    if reward <= 0:
        await update.message.reply_text("❌ جایزه باید مثبت باشد.")
        return

    title = " ".join(context.args[1:])

    with db() as con:
        cursor = con.execute("""
        INSERT INTO contests(title, reward)
        VALUES (?, ?)
        """, (title, reward))

        contest_id = cursor.lastrowid

    await update.message.reply_text(
        f"🏆 مسابقه ساخته شد!\n\n"
        f"📝 عنوان: {title}\n"
        f"💰 جایزه: {reward:,} جیکو\n"
        f"🆔 شماره مسابقه: {contest_id}"
    )


async def contest_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as con:
        contests = con.execute("""
        SELECT * FROM contests
        WHERE status='open'
        ORDER BY id DESC
        """).fetchall()

    if not contests:
        await update.message.reply_text("🏆 مسابقه فعالی وجود ندارد.")
        return

    for contest in contests:
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "🙋 شرکت در مسابقه",
                callback_data=f"joincontest_{contest['id']}"
            )
        ]])

        await update.message.reply_text(
            f"🏆 {contest['title']}\n"
            f"💰 جایزه: {contest['reward']:,} جیکو\n"
            f"🆔 شماره: {contest['id']}",
            reply_markup=keyboard
        )


async def contest_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if not query.data.startswith("joincontest_"):
        return

    contest_id = int(query.data.split("_")[1])
    ensure_player(query.from_user)

    with db() as con:
        contest = con.execute(
            "SELECT status FROM contests WHERE id=?",
            (contest_id,)
        ).fetchone()

        if not contest or contest["status"] != "open":
            await query.message.reply_text("❌ این مسابقه فعال نیست.")
            return

        try:
            con.execute("""
            INSERT INTO contest_players(contest_id, uid)
            VALUES (?, ?)
            """, (contest_id, query.from_user.id))
        except sqlite3.IntegrityError:
            await query.message.reply_text("قبلاً ثبت‌نام کردی.")
            return

    await query.message.reply_text("✅ در مسابقه ثبت‌نام شدی!")


async def finish_contest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not is_admin(user.id):
        await update.message.reply_text("⛔ فقط مدیر اجازه دارد.")
        return

    if len(context.args) != 2:
        await update.message.reply_text(
            "روش انتخاب برنده:\n/finishcontest شماره_مسابقه شناسه_برنده"
        )
        return

    try:
        contest_id = int(context.args[0])
        winner_uid = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ شماره‌ها معتبر نیستند.")
        return

    with db() as con:
        contest = con.execute(
            "SELECT * FROM contests WHERE id=? AND status='open'",
            (contest_id,)
        ).fetchone()

        if not contest:
            await update.message.reply_text("❌ مسابقه پیدا نشد.")
            return

        participant = con.execute("""
        SELECT uid FROM contest_players
        WHERE contest_id=? AND uid=?
        """, (contest_id, winner_uid)).fetchone()

        if not participant:
            await update.message.reply_text(
                "❌ این بازیکن در مسابقه شرکت نکرده."
            )
            return

        con.execute("""
        UPDATE contests
        SET status='finished', winner_uid=?
        WHERE id=?
        """, (winner_uid, contest_id))

        con.execute("""
        UPDATE players
        SET balance=balance+?
        WHERE uid=?
        """, (contest["reward"], winner_uid))

    await update.message.reply_text(
        f"🏆 مسابقه تمام شد!\n"
        f"👤 شناسه برنده: {winner_uid}\n"
        f"💰 جایزه: {contest['reward']:,} جیکو"
    )
  create_contest_table()

app.add_handler(CommandHandler("newcontest", create_contest))
app.add_handler(CommandHandler("contests", contest_list))
app.add_handler(CommandHandler("finishcontest", finish_contest))

app.add_handler(CallbackQueryHandler(
    contest_callback,
    pattern="^joincontest_"
))
  async def public_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    target_id = None

    if update.message.reply_to_message:
        target_id = update.message.reply_to_message.from_user.id
    elif context.args:
        try:
            target_id = int(context.args[0])
        except ValueError:
            await update.message.reply_text("❌ آیدی بازیکن معتبر نیست.")
            return
    else:
        await update.message.reply_text(
            "برای دیدن پروفایل، روی پیام بازیکن ریپلای کن و بنویس:\n"
            "پروفایل"
        )
        return

    target = get_player(target_id)

    if not target:
        await update.message.reply_text("❌ این بازیکن هنوز عضو جیکویی نشده.")
        return

    await update.message.reply_text(
        f"👤 پروفایل بازیکن\n\n"
        f"🆔 آیدی: {target['uid']}\n"
        f"🏷 نام: {target['name']}\n"
        f"⭐ سطح: {target['level']}\n"
        f"💰 موجودی: {target['balance']:,} جیکو\n"
        f"🏦 موجودی بانک: {target['bank']:,} جیکو"
    )
    app.add_handler(CommandHandler("userprofile", public_profile))
app.add_handler(MessageHandler(filters.Regex("^پروفایل$"), public_profile))
ACHIEVEMENTS = {
    "first_jik": {
        "name": "🐣 اولین جیک",
        "description": "اولین بار جیک بزن",
        "reward": 5000
    },
    "rich": {
        "name": "💰 ثروتمند",
        "description": "به موجودی ۱ میلیارد جیکو برس",
        "reward": 50000
    },
    "level10": {
        "name": "⭐ بازیکن حرفه‌ای",
        "description": "به سطح ۱۰ برس",
        "reward": 25000
    },
    "social": {
        "name": "👥 اجتماعی",
        "description": "یک دوست اضافه کن",
        "reward": 10000
    }
}


def create_achievements_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS achievements (
                uid INTEGER,
                achievement TEXT,
                earned_at TEXT,
                PRIMARY KEY(uid, achievement)
            )
        """)


async def give_achievement(uid, key, context):
    achievement = ACHIEVEMENTS.get(key)

    if not achievement:
        return False

    with db() as conn:
        exists = conn.execute(
            "SELECT 1 FROM achievements WHERE uid=? AND achievement=?",
            (uid, key)
        ).fetchone()

        if exists:
            return False

        conn.execute(
            "INSERT INTO achievements VALUES (?, ?, ?)",
            (uid, key, datetime.now().isoformat())
        )

    change_balance(uid, achievement["reward"])

    try:
        await context.bot.send_message(
            chat_id=uid,
            text=(
                f"🏅 دستاورد جدید گرفتی!\n\n"
                f"{achievement['name']}\n"
                f"📝 {achievement['description']}\n"
                f"🎁 جایزه: {achievement['reward']:,} جیکو"
            )
        )
    except Exception:
        pass

    return True


async def my_achievements(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    with db() as conn:
        rows = conn.execute(
            "SELECT achievement FROM achievements WHERE uid=?",
            (uid,)
        ).fetchall()

    lines = ["🏅 دستاوردهای من\n"]

    for key, achievement in ACHIEVEMENTS.items():
        earned = any(row["achievement"] == key for row in rows)
        status = "✅" if earned else "🔒"
        lines.append(f"{status} {achievement['name']}")
        lines.append(f"   {achievement['description']}")

    await update.message.reply_text("\n".join(lines))
  create_achievements_table()
app.add_handler(CommandHandler("achievements", my_achievements))
app.add_handler(MessageHandler(filters.Regex("^🏅 دستاوردهای من$"), my_achievements))
async def daily_gift(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    today = datetime.now().date().isoformat()

    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_gifts (
                uid INTEGER PRIMARY KEY,
                last_claim TEXT
            )
        """)

        row = conn.execute(
            "SELECT last_claim FROM daily_gifts WHERE uid=?",
            (uid,)
        ).fetchone()

        if row and row["last_claim"] == today:
            await update.message.reply_text(
                "🎁 هدیه امروزت رو گرفتی!\nفردا دوباره سر بزن."
            )
            return

        reward = random.randint(10000, 100000)

        conn.execute("""
            INSERT INTO daily_gifts (uid, last_claim)
            VALUES (?, ?)
            ON CONFLICT(uid)
            DO UPDATE SET last_claim=excluded.last_claim
        """, (uid, today))

    change_balance(uid, reward)

    await update.message.reply_text(
        f"🎁 هدیه روزانه جیکویی!\n\n"
        f"💰 جایزه تو: {reward:,} جیکو\n"
        f"🐣 هر روز می‌تونی یک هدیه بگیری."
    )
  app.add_handler(CommandHandler("dailygift", daily_gift))
app.add_handler(MessageHandler(filters.Regex("^🎁 هدیه روزانه$"), daily_gift))
# =====================================
# بخش ۲۱: سیستم دعوت دوستان جیکویی
# =====================================

INVITE_REWARD = 25_000


def create_invites_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS invites (
                invited_id INTEGER PRIMARY KEY,
                inviter_id INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


async def invite_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    bot_info = await context.bot.get_me()

    link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"

    with db() as conn:
        result = conn.execute(
            "SELECT COUNT(*) FROM invites WHERE inviter_id=?",
            (user_id,)
        ).fetchone()

    count = result[0]

    await update.message.reply_text(
        "👥 دعوت دوستان جیکویی\n\n"
        "🔗 لینک اختصاصی تو:\n"
        f"{link}\n\n"
        f"👤 تعداد دعوت‌های موفق: {count}\n"
        f"🎁 جایزه هر دعوت: {INVITE_REWARD:,} جیکو\n\n"
        "لینکت رو برای دوستات بفرست تا به جیکویی دعوتشون کنی! 🐣"
    )


async def handle_referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    if not context.args:
        return

    payload = context.args[0]

    if not payload.startswith("ref_"):
        return

    try:
        inviter_id = int(payload[4:])
    except ValueError:
        return

    if inviter_id == user.id:
        return

    inviter = get_player(inviter_id)

    if not inviter:
        return

    with db() as conn:
        existing = conn.execute(
            "SELECT 1 FROM invites WHERE invited_id=?",
            (user.id,)
        ).fetchone()

        if existing:
            return

        conn.execute(
            """
            INSERT INTO invites (invited_id, inviter_id, created_at)
            VALUES (?, ?, ?)
            """,
            (
                user.id,
                inviter_id,
                datetime.now().isoformat()
            )
        )

    change_balance(inviter_id, INVITE_REWARD)

    try:
        await context.bot.send_message(
            chat_id=inviter_id,
            text=(
                "🎉 دعوت موفق!\n\n"
                "👥 یک بازیکن جدید با لینک تو وارد جیکویی شد.\n"
                f"💰 جایزه تو: {INVITE_REWARD:,} جیکو"
            )
        )
    except Exception:
        pass


async def invite_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    with db() as conn:
        rows = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM invites
            WHERE inviter_id=?
            """,
            (user_id,)
        ).fetchone()

    total = rows["total"]
    total_reward = total * INVITE_REWARD

    await update.message.reply_text(
        "📊 آمار دعوت‌های تو\n\n"
        f"👥 دعوت‌های موفق: {total}\n"
        f"💰 مجموع جایزه‌ها: {total_reward:,} جیکو"
    )
  create_invites_table()

app.add_handler(CommandHandler("invite", invite_link))
app.add_handler(CommandHandler("invitestats", invite_stats))
# =====================================
# بخش ۲۲: پشتیبانی جیکویی
# =====================================

async def support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📩 پشتیبانی جیکویی\n\n"
        "برای ارتباط با مدیریت، پیام خودت را به این شکل ارسال کن:\n\n"
        "گزارش مشکل متن پیام\n\n"
        "پیامت برای مدیر ارسال می‌شود. 🐣"
    )


async def send_support_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()

    if not text.startswith("گزارش مشکل "):
        return

    message = text.replace("گزارش مشکل ", "", 1).strip()

    if not message:
        await update.message.reply_text("❌ لطفاً متن گزارش را هم بنویس.")
        return

    user = update.effective_user

    if ADMIN_ID == 0:
        await update.message.reply_text("❌ پشتیبانی هنوز تنظیم نشده است.")
        return

    try:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                "📩 گزارش جدید جیکویی\n\n"
                f"👤 نام: {user.full_name}\n"
                f"🆔 آیدی: {user.id}\n\n"
                f"📝 متن گزارش:\n{message}"
            )
        )

        await update.message.reply_text(
            "✅ گزارش تو با موفقیت برای مدیریت ارسال شد."
        )

    except Exception:
        await update.message.reply_text(
            "❌ ارسال گزارش ناموفق بود. بعداً دوباره امتحان کن."
        )
      app.add_handler(CommandHandler("support", support))
app.add_handler(
    MessageHandler(filters.Regex(r"^گزارش مشکل "), send_support_message)
)
# =====================================
# بخش ۲۳: نظرسنجی جیکویی
# =====================================

from telegram import InlineKeyboardButton, InlineKeyboardMarkup


async def create_poll(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ فقط مدیر می‌تواند نظرسنجی بسازد.")
        return

    if len(context.args) < 3:
        await update.message.reply_text(
            "روش ساخت:\n/newpoll سوال | گزینه اول | گزینه دوم"
        )
        return

    content = " ".join(context.args)
    parts = [x.strip() for x in content.split("|")]

    if len(parts) < 3 or not parts[0] or any(not x for x in parts[1:]):
        await update.message.reply_text("❌ قالب نظرسنجی درست نیست.")
        return

    question = parts[0]
    options = parts[1:]

    if len(options) > 8:
        await update.message.reply_text("❌ حداکثر ۸ گزینه مجاز است.")
        return

    keyboard = [
        [InlineKeyboardButton(option, callback_data=f"poll_{i}")]
        for i, option in enumerate(options)
    ]

    context.bot_data["jikoo_poll"] = {
        "question": question,
        "options": options,
        "votes": {}
    }

    await update.message.reply_text(
        f"📊 نظرسنجی جیکویی\n\n❓ {question}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def vote_poll(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    poll = context.bot_data.get("jikoo_poll")

    if not poll:
        await query.answer("این نظرسنجی دیگر فعال نیست.", show_alert=True)
        return

    try:
        index = int(query.data.split("_", 1)[1])
    except (ValueError, IndexError):
        return

    if not 0 <= index < len(poll["options"]):
        return

    user_id = query.from_user.id
    poll["votes"][user_id] = index

    results = [0] * len(poll["options"])
    for selected in poll["votes"].values():
        results[selected] += 1

    text = f"📊 نظرسنجی جیکویی\n\n❓ {poll['question']}\n\n"

    for i, option in enumerate(poll["options"]):
        text += f"{option}: {results[i]} رأی\n"

    text += "\n✅ رأی تو ثبت شد."

    await query.edit_message_text(text)


async def poll_results(update: Update, context: ContextTypes.DEFAULT_TYPE):
    poll = context.bot_data.get("jikoo_poll")

    if not poll:
        await update.message.reply_text("هنوز نظرسنجی فعالی وجود ندارد.")
        return

    results = [0] * len(poll["options"])

    for selected in poll["votes"].values():
        results[selected] += 1

    text = f"📊 نتایج نظرسنجی\n\n{poll['question']}\n\n"

    for i, option in enumerate(poll["options"]):
        text += f"🔹 {option}: {results[i]} رأی\n"

    await update.message.reply_text(text)
app.add_handler(CommandHandler("newpoll", create_poll))
app.add_handler(CommandHandler("pollresults", poll_results))
app.add_handler(CallbackQueryHandler(vote_poll, pattern=r"^poll_"))
# =====================================
# بخش ۲۴: کدهای هدیه
# =====================================

def create_special_codes_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS special_codes (
                code TEXT PRIMARY KEY,
                reward INTEGER NOT NULL,
                max_uses INTEGER NOT NULL,
                uses INTEGER DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS special_code_users (
                code TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                PRIMARY KEY (code, user_id)
            )
        """)


async def make_special_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ فقط مدیر می‌تواند کد بسازد.")
        return

    if len(context.args) != 3:
        await update.message.reply_text(
            "روش ساخت:\n/newgiftcode CODE REWARD MAX_USES"
        )
        return

    code = context.args[0].strip().upper()

    try:
        reward = int(context.args[1])
        max_uses = int(context.args[2])
    except ValueError:
        await update.message.reply_text("❌ مقدارها باید عدد باشند.")
        return

    if reward <= 0 or max_uses <= 0:
        await update.message.reply_text("❌ اعداد باید بیشتر از صفر باشند.")
        return

    with db() as conn:
        try:
            conn.execute(
                "INSERT INTO special_codes (code, reward, max_uses) VALUES (?, ?, ?)",
                (code, reward, max_uses)
            )
        except sqlite3.IntegrityError:
            await update.message.reply_text("❌ این کد قبلاً ساخته شده است.")
            return

    await update.message.reply_text(
        f"✅ کد هدیه ساخته شد!\n\n🎟️ کد: {code}\n"
        f"💰 جایزه: {reward:,} جیکو\n👥 تعداد استفاده: {max_uses}"
    )


async def use_special_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("روش استفاده:\n/giftcode CODE")
        return

    user_id = update.effective_user.id
    code = context.args[0].strip().upper()

    with db() as conn:
        row = conn.execute(
            "SELECT reward, max_uses, uses FROM special_codes WHERE code=?",
            (code,)
        ).fetchone()

        if not row:
            await update.message.reply_text("❌ کد هدیه پیدا نشد.")
            return

        reward, max_uses, uses = row

        if uses >= max_uses:
            await update.message.reply_text("❌ ظرفیت این کد تمام شده است.")
            return

        used = conn.execute(
            "SELECT 1 FROM special_code_users WHERE code=? AND user_id=?",
            (code, user_id)
        ).fetchone()

        if used:
            await update.message.reply_text("❌ قبلاً از این کد استفاده کرده‌ای.")
            return

        conn.execute(
            "INSERT INTO special_code_users (code, user_id) VALUES (?, ?)",
            (code, user_id)
        )
        conn.execute(
            "UPDATE special_codes SET uses=uses+1 WHERE code=?",
            (code,)
        )

    change_balance(user_id, reward)

    await update.message.reply_text(
        f"🎉 کد هدیه پذیرفته شد!\n💰 {reward:,} جیکو دریافت کردی."
    )
  create_special_codes_table()
app.add_handler(CommandHandler("newgiftcode", make_special_code))
app.add_handler(CommandHandler("giftcode", use_special_code))
# =====================================
# بخش ۲۵: سیستم VIP جیکویی متصل به فروشگاه
# =====================================

from datetime import datetime, timedelta


# ساخت جدول اعضای VIP
def create_vip_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vip_members (
                user_id INTEGER PRIMARY KEY,
                expires_at TEXT NOT NULL
            )
        """)


# فعال‌سازی یا تمدید VIP
def give_vip(user_id, days=30):
    user_id = int(user_id)
    days = int(days)

    if user_id <= 0 or days <= 0 or days > 3650:
        raise ValueError("اطلاعات عضویت VIP معتبر نیست.")

    now = datetime.now()

    with db() as conn:
        row = conn.execute(
            "SELECT expires_at FROM vip_members WHERE user_id=?",
            (user_id,)
        ).fetchone()

        if row:
            try:
                old_expiry = datetime.fromisoformat(row[0])
                if old_expiry > now:
                    now = old_expiry
            except (ValueError, TypeError):
                pass

        expiry = now + timedelta(days=days)

        conn.execute("""
            INSERT INTO vip_members (user_id, expires_at)
            VALUES (?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET expires_at=excluded.expires_at
        """, (user_id, expiry.isoformat()))

    return expiry


# دریافت تاریخ پایان VIP
def get_vip_expiry(user_id):
    with db() as conn:
        row = conn.execute(
            "SELECT expires_at FROM vip_members WHERE user_id=?",
            (int(user_id),)
        ).fetchone()

    if not row:
        return None

    try:
        expiry = datetime.fromisoformat(row[0])
        if expiry > datetime.now():
            return expiry
    except (ValueError, TypeError):
        pass

    return None


# بررسی فعال بودن VIP
def has_vip(user_id):
    return get_vip_expiry(user_id) is not None


# نمایش نشان VIP
def vip_badge(user_id):
    return " 👑 VIP" if has_vip(user_id) else ""


# متن عضویت برای پروفایل
def vip_profile_text(user_id):
    expiry = get_vip_expiry(user_id)

    if expiry:
        return (
            "👑 عضویت: VIP فعال\n"
            f"📅 تاریخ پایان: {expiry.strftime('%Y-%m-%d')}"
        )

    return "🐣 عضویت: معمولی"


# دستور مشاهده وضعیت VIP
async def vip_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message = update.effective_message
    expiry = get_vip_expiry(user_id)

    if expiry:
        remaining = expiry - datetime.now()

        await message.reply_text(
            "👑 وضعیت عضویت جیکویی\n\n"
            "✨ عضویت VIP تو فعال است!\n"
            "🌟 نشان ویژه جیکویی برایت فعال است.\n\n"
            f"📅 تاریخ پایان: {expiry.strftime('%Y-%m-%d')}\n"
            f"⏳ روز باقی‌مانده: {remaining.days}"
        )
    else:
        await message.reply_text(
            "🐣 وضعیت عضویت جیکویی\n\n"
            "🔹 عضویت تو معمولی است.\n"
            "👑 هنوز عضویت VIP نداری."
        )


# دستور مدیر برای دادن VIP
async def admin_give_vip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    if not is_admin(update.effective_user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    if len(context.args) != 2:
        await message.reply_text(
            "📌 روش استفاده:\n"
            "/givevip USER_ID DAYS\n\n"
            "مثال:\n"
            "/givevip 123456789 30"
        )
        return

    try:
        user_id = int(context.args[0])
        days = int(context.args[1])

        if user_id <= 0 or days <= 0 or days > 3650:
            raise ValueError

    except ValueError:
        await message.reply_text(
            "❌ شناسه کاربر یا تعداد روز معتبر نیست."
        )
        return

    expiry = give_vip(user_id, days)

    await message.reply_text(
        "✅ عضویت VIP با موفقیت فعال شد.\n\n"
        f"🆔 شناسه کاربر: {user_id}\n"
        f"📅 تاریخ پایان: {expiry.strftime('%Y-%m-%d')}"
    )


# =====================================
# اتصال فروشگاه به سیستم VIP
# =====================================

VIP_PRICE_TOMAN = 250000
VIP_DEFAULT_DAYS = 30


def activate_vip_after_purchase(user_id, days=VIP_DEFAULT_DAYS):
    """
    این تابع فقط بعد از تأیید موفق پرداخت فروشگاه فراخوانی شود.
    """
    return give_vip(user_id, days)


# ثبت خرید VIP پس از تأیید مدیر
async def approve_vip_purchase(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    if not is_admin(update.effective_user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    if len(context.args) != 1:
        await message.reply_text(
            "روش استفاده:\n/approvevip USER_ID"
        )
        return

    try:
        user_id = int(context.args[0])
        if user_id <= 0:
            raise ValueError
    except ValueError:
        await message.reply_text("❌ شناسه کاربر معتبر نیست.")
        return

    expiry = activate_vip_after_purchase(user_id)

    await message.reply_text(
        "✅ خرید VIP تأیید و عضویت فعال شد.\n\n"
        f"🆔 شناسه: {user_id}\n"
        "👑 مدت عضویت: ۳۰ روز\n"
        f"📅 پایان عضویت: {expiry.strftime('%Y-%m-%d')}"
    )


# =====================================
# ثبت دستورهای VIP
# =====================================

def register_vip_handlers(application):
    create_vip_table()

    application.add_handler(
        CommandHandler("vip", vip_status)
    )

    application.add_handler(
        CommandHandler("givevip", admin_give_vip)
    )

    application.add_handler(
        CommandHandler("approvevip", approve_vip_purchase)
    )


# =====================================
# پایان بخش ۲۵
# =====================================
# =====================================
# بخش ۲۶: چرخ شانس رایگان روزانه جیکویی
# =====================================

import random
from datetime import datetime, date


def create_wheel_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_wheel (
                user_id INTEGER PRIMARY KEY,
                last_spin TEXT,
                total_spins INTEGER DEFAULT 0,
                total_rewards INTEGER DEFAULT 0
            )
        """)


WHEEL_REWARDS = [
    (100, 30),
    (250, 25),
    (500, 20),
    (1000, 15),
    (2500, 8),
    (5000, 2)
]


def get_wheel_reward():
    rewards = [item[0] for item in WHEEL_REWARDS]
    chances = [item[1] for item in WHEEL_REWARDS]

    return random.choices(
        rewards,
        weights=chances,
        k=1
    )[0]


def get_player_currency_column(conn):
    columns = conn.execute(
        "PRAGMA table_info(players)"
    ).fetchall()

    available = {column[1] for column in columns}

    for column in ("points", "balance", "jiko", "jikoo"):
        if column in available:
            return column

    return None


def add_wheel_reward(user_id, amount):
    with db() as conn:
        columns = conn.execute(
            "PRAGMA table_info(players)"
        ).fetchall()

        available = {column[1] for column in columns}

        id_column = next(
            (name for name in ("user_id", "uid") if name in available),
            None
        )

        currency_column = get_player_currency_column(conn)

        if not id_column or not currency_column:
            raise RuntimeError(
                "ستون شناسه یا موجودی بازیکنان پیدا نشد."
            )

        conn.execute(
            f"""
            UPDATE players
            SET {currency_column} = {currency_column} + ?
            WHERE {id_column} = ?
            """,
            (amount, user_id)
        )

        conn.execute("""
            UPDATE daily_wheel
            SET total_rewards = total_rewards + ?
            WHERE user_id = ?
            """, (amount, user_id))


async def daily_wheel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message = update.effective_message
    today = date.today().isoformat()

    with db() as conn:
        row = conn.execute(
            """
            SELECT last_spin, total_spins
            FROM daily_wheel
            WHERE user_id=?
            """,
            (user_id,)
        ).fetchone()

        if row and row[0] == today:
            await message.reply_text(
                "🎡 امروز چرخ شانس را چرخانده‌ای!\n\n"
                "🐣 فردا دوباره می‌توانی جایزه بگیری."
            )
            return

        conn.execute("""
            INSERT INTO daily_wheel
                (user_id, last_spin, total_spins, total_rewards)
            VALUES (?, ?, 1, 0)
            ON CONFLICT(user_id)
            DO UPDATE SET
                last_spin=excluded.last_spin,
                total_spins=daily_wheel.total_spins + 1
        """, (user_id, today))

    reward = get_wheel_reward()

    try:
        add_wheel_reward(user_id, reward)
    except Exception:
        await message.reply_text(
            "⚠️ موجودی بازیکن پیدا نشد و جایزه ثبت نشد.\n"
            "ساختار جدول بازیکنان باید بررسی شود."
        )
        return

    await message.reply_text(
        "🎡 چرخ شانس جیکویی چرخید!\n\n"
        "🎉 تبریک! جایزه امروزت:\n"
        f"💰 {reward:,} جیکو\n\n"
        "🐣 فردا دوباره شانس خودت را امتحان کن!"
    )


async def wheel_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    with db() as conn:
        row = conn.execute(
            """
            SELECT total_spins, total_rewards, last_spin
            FROM daily_wheel
            WHERE user_id=?
            """,
            (user_id,)
        ).fetchone()

    if not row:
        await update.effective_message.reply_text(
            "🎡 هنوز چرخ شانس را امتحان نکرده‌ای!"
        )
        return

    await update.effective_message.reply_text(
        "🎡 آمار چرخ شانس تو\n\n"
        f"🔄 تعداد دفعات: {row[0]}\n"
        f"💰 مجموع جوایز: {row[1]:,} جیکو\n"
        f"📅 آخرین چرخش: {row[2]}"
    )


def register_wheel_handlers(application):
    create_wheel_table()

    application.add_handler(
        CommandHandler("wheel", daily_wheel)
    )

    application.add_handler(
        CommandHandler("wheelstats", wheel_status)
    )


# =====================================
# پایان بخش ۲۶
# =====================================
# =====================================
# بخش ۲۷: سیستم دستاوردهای جیکویی
# =====================================

def create_achievements_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS achievements (
                user_id INTEGER NOT NULL,
                achievement_id TEXT NOT NULL,
                earned_at TEXT NOT NULL,
                PRIMARY KEY (user_id, achievement_id)
            )
        """)


ACHIEVEMENTS = {
    "first_jik": {
        "name": "اولین جیک",
        "description": "اولین جیک خود را انجام دادی!",
        "emoji": "🐣"
    },
    "rich_player": {
        "name": "ثروتمند",
        "description": "به موجودی یک میلیون جیکو رسیدی!",
        "emoji": "💰"
    },
    "vip_player": {
        "name": "عضو ویژه",
        "description": "عضویت VIP گرفتی!",
        "emoji": "👑"
    },
    "social_player": {
        "name": "اجتماعی",
        "description": "دوست جدید دعوت کردی!",
        "emoji": "👥"
    }
}


def give_achievement(user_id, achievement_id):
    if achievement_id not in ACHIEVEMENTS:
        return False

    with db() as conn:
        cursor = conn.execute("""
            INSERT OR IGNORE INTO achievements
            (user_id, achievement_id, earned_at)
            VALUES (?, ?, ?)
        """, (
            user_id,
            achievement_id,
            datetime.now().isoformat()
        ))

        return cursor.rowcount > 0


def get_achievements(user_id):
    with db() as conn:
        rows = conn.execute("""
            SELECT achievement_id, earned_at
            FROM achievements
            WHERE user_id=?
            ORDER BY earned_at DESC
        """, (user_id,)).fetchall()

    return rows


async def show_achievements(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    achievements = get_achievements(user_id)

    if not achievements:
        await update.effective_message.reply_text(
            "🏆 هنوز هیچ دستاوردی نگرفته‌ای!\n\n"
            "🐣 به فعالیت در جیکویی ادامه بده."
        )
        return

    text = "🏆 دستاوردهای تو در جیکویی\n\n"

    for achievement_id, earned_at in achievements:
        item = ACHIEVEMENTS.get(achievement_id)

        if not item:
            continue

        text += (
            f"{item['emoji']} {item['name']}\n"
            f"📝 {item['description']}\n\n"
        )

    await update.effective_message.reply_text(text)


def register_achievement_handlers(application):
    create_achievements_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^دستاوردهای_من$"),
            show_achievements
        )
    )


# =====================================
# پایان بخش ۲۷
# =====================================
# =====================================
# بخش ۲۸: هدیه روزانه جیکویی
# =====================================

import random
from datetime import date


DAILY_GIFT_MIN = 10000
DAILY_GIFT_MAX = 50000


def create_daily_gift_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_gifts (
                user_id INTEGER PRIMARY KEY,
                last_claim TEXT,
                total_claims INTEGER DEFAULT 0,
                total_received INTEGER DEFAULT 0
            )
        """)


def give_daily_gift(user_id, amount):
    with db() as conn:
        columns = conn.execute(
            "PRAGMA table_info(players)"
        ).fetchall()

        available = {column[1] for column in columns}

        id_column = next(
            (name for name in ("user_id", "uid") if name in available),
            None
        )

        balance_column = next(
            (name for name in ("points", "balance", "jiko", "jikoo") if name in available),
            None
        )

        if not id_column or not balance_column:
            raise RuntimeError("ستون موجودی بازیکنان پیدا نشد.")

        cursor = conn.execute(
            f"""
            UPDATE players
            SET {balance_column} = {balance_column} + ?
            WHERE {id_column} = ?
            """,
            (amount, user_id)
        )

        if cursor.rowcount == 0:
            raise ValueError("بازیکن در جدول وجود ندارد.")

        conn.execute("""
            UPDATE daily_gifts
            SET total_claims = total_claims + 1,
                total_received = total_received + ?
            WHERE user_id = ?
        """, (amount, user_id))


async def daily_gift(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message = update.effective_message
    today = date.today().isoformat()

    with db() as conn:
        row = conn.execute(
            "SELECT last_claim FROM daily_gifts WHERE user_id=?",
            (user_id,)
        ).fetchone()

        if row and row[0] == today:
            await message.reply_text(
                "🎁 هدیه امروزت را قبلاً دریافت کرده‌ای!\n\n"
                "🐣 فردا دوباره سر بزن."
            )
            return

        conn.execute("""
            INSERT INTO daily_gifts
                (user_id, last_claim, total_claims, total_received)
            VALUES (?, ?, 0, 0)
            ON CONFLICT(user_id)
            DO UPDATE SET last_claim=excluded.last_claim
        """, (user_id, today))

    amount = random.randint(DAILY_GIFT_MIN, DAILY_GIFT_MAX)

    try:
        give_daily_gift(user_id, amount)
    except Exception:
        await message.reply_text(
            "⚠️ هدیه ثبت نشد. اطلاعات حساب بازیکن باید بررسی شود."
        )
        return

    await message.reply_text(
        "🎉 هدیه روزانه جیکویی!\n\n"
        f"🎁 جایزه تو: {amount:,} جیکو\n"
        "💰 مبلغ به موجودی‌ات اضافه شد.\n\n"
        "🐣 فردا دوباره بیا!"
    )


async def daily_gift_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    with db() as conn:
        row = conn.execute("""
            SELECT total_claims, total_received, last_claim
            FROM daily_gifts
            WHERE user_id=?
        """, (user_id,)).fetchone()

    if not row:
        await update.effective_message.reply_text(
            "🎁 هنوز هدیه روزانه‌ای دریافت نکرده‌ای."
        )
        return

    await update.effective_message.reply_text(
        "🎁 آمار هدیه‌های روزانه\n\n"
        f"📦 تعداد دریافت: {row[0]}\n"
        f"💰 مجموع دریافتی: {row[1]:,} جیکو\n"
        f"📅 آخرین دریافت: {row[2]}"
    )


def register_daily_gift_handlers(application):
    create_daily_gift_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^هدیه_روزانه$"),
            daily_gift
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^آمار_هدیه_روزانه$"),
            daily_gift_status
        )
    )


# =====================================
# پایان بخش ۲۸
# =====================================
# =====================================
# بخش ۲۹: سیستم سطح و تجربه جیکویی
# =====================================

def create_level_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_levels (
                user_id INTEGER PRIMARY KEY,
                xp INTEGER DEFAULT 0,
                level INTEGER DEFAULT 1
            )
        """)


def xp_needed(level):
    return level * 100


def add_xp(user_id, amount):
    amount = int(amount)

    if amount <= 0:
        return None

    with db() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO player_levels
            (user_id, xp, level)
            VALUES (?, 0, 1)
        """, (user_id,))

        row = conn.execute("""
            SELECT xp, level
            FROM player_levels
            WHERE user_id=?
        """, (user_id,)).fetchone()

        xp, level = row
        xp += amount
        old_level = level

        while xp >= xp_needed(level):
            xp -= xp_needed(level)
            level += 1

        conn.execute("""
            UPDATE player_levels
            SET xp=?, level=?
            WHERE user_id=?
        """, (xp, level, user_id))

    return {
        "xp": xp,
        "level": level,
        "level_up": level > old_level
    }


def get_player_level(user_id):
    with db() as conn:
        row = conn.execute("""
            SELECT xp, level
            FROM player_levels
            WHERE user_id=?
        """, (user_id,)).fetchone()

    if not row:
        return {"xp": 0, "level": 1}

    return {"xp": row[0], "level": row[1]}


async def show_player_level(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    data = get_player_level(user_id)

    needed = xp_needed(data["level"])

    await update.effective_message.reply_text(
        "⭐ سطح جیکویی تو\n\n"
        f"🏆 سطح فعلی: {data['level']}\n"
        f"✨ تجربه: {data['xp']:,} از {needed:,}\n"
        f"📈 تجربه موردنیاز سطح بعد: {needed - data['xp']:,}"
    )


def register_level_handlers(application):
    create_level_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^سطح_من$"),
            show_player_level
        )
    )


# =====================================
# پایان بخش ۲۹
# =====================================
# =====================================
# بخش ۳۱: تنظیمات حساب جیکویی
# =====================================

def create_settings_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_settings (
                user_id INTEGER PRIMARY KEY,
                show_profile INTEGER DEFAULT 1,
                notifications INTEGER DEFAULT 1,
                language TEXT DEFAULT 'fa'
            )
        """)


def get_settings(user_id):
    with db() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO player_settings (user_id)
            VALUES (?)
        """, (user_id,))

        return conn.execute("""
            SELECT show_profile, notifications
            FROM player_settings
            WHERE user_id=?
        """, (user_id,)).fetchone()


async def account_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    show_profile, notifications = get_settings(user_id)

    keyboard = [
        [
            InlineKeyboardButton(
                f"👤 نمایش پروفایل: {'روشن' if show_profile else 'خاموش'}",
                callback_data="setting_profile"
            )
        ],
        [
            InlineKeyboardButton(
                f"🔔 اعلان‌ها: {'روشن' if notifications else 'خاموش'}",
                callback_data="setting_notifications"
            )
        ]
    ]

    await update.effective_message.reply_text(
        "⚙️ تنظیمات حساب جیکویی\n\n"
        "از دکمه‌های زیر برای تغییر تنظیمات استفاده کن:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def setting_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id

    if query.data == "setting_profile":
        column = "show_profile"
    elif query.data == "setting_notifications":
        column = "notifications"
    else:
        return

    with db() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO player_settings (user_id)
            VALUES (?)
        """, (user_id,))

        conn.execute(
            f"""
            UPDATE player_settings
            SET {column} = CASE WHEN {column}=1 THEN 0 ELSE 1 END
            WHERE user_id=?
            """,
            (user_id,)
        )

    show_profile, notifications = get_settings(user_id)

    keyboard = [
        [
            InlineKeyboardButton(
                f"👤 نمایش پروفایل: {'روشن' if show_profile else 'خاموش'}",
                callback_data="setting_profile"
            )
        ],
        [
            InlineKeyboardButton(
                f"🔔 اعلان‌ها: {'روشن' if notifications else 'خاموش'}",
                callback_data="setting_notifications"
            )
        ]
    ]

    await query.edit_message_text(
        "⚙️ تنظیمات حساب جیکویی\n\n"
        "تنظیمات با موفقیت تغییر کرد.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


def register_settings_handlers(application):
    create_settings_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^تنظیمات_حساب$"),
            account_settings
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            setting_callback,
            pattern=r"^setting_(profile|notifications)$"
        )
    )


# =====================================
# پایان بخش ۳۱
# =====================================
# =====================================
# بخش ۳۲: رتبه‌بندی بازیکنان جیکویی
# =====================================

async def show_leaderboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    with db() as conn:
        columns = conn.execute(
            "PRAGMA table_info(players)"
        ).fetchall()

        available = {column[1] for column in columns}

        id_column = next(
            (name for name in ("user_id", "uid") if name in available),
            None
        )

        balance_column = next(
            (name for name in ("points", "balance", "jiko", "jikoo") if name in available),
            None
        )

        name_column = next(
            (name for name in ("name", "full_name", "username") if name in available),
            None
        )

        if not id_column or not balance_column:
            await message.reply_text(
                "⚠️ اطلاعات بازیکنان قابل خواندن نیست."
            )
            return

        if name_column:
            rows = conn.execute(
                f"""
                SELECT {name_column}, {balance_column}
                FROM players
                ORDER BY {balance_column} DESC
                LIMIT 10
                """
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT {id_column}, {balance_column}
                FROM players
                ORDER BY {balance_column} DESC
                LIMIT 10
                """
            ).fetchall()

    if not rows:
        await message.reply_text("🏆 هنوز بازیکنی ثبت نشده است.")
        return

    medals = ["🥇", "🥈", "🥉"]

    text = "🏆 رتبه‌بندی ثروتمندترین بازیکنان جیکویی\n\n"

    for index, row in enumerate(rows):
        name = str(row[0] or "بازیکن")
        balance = int(row[1] or 0)

        medal = medals[index] if index < 3 else f"{index + 1}."

        text += (
            f"{medal} {name}\n"
            f"💰 موجودی: {balance:,} جیکو\n\n"
        )

    await message.reply_text(text)


def register_leaderboard_handlers(application):
    application.add_handler(
        MessageHandler(
            filters.Regex(r"^رتبه_بندی$"),
            show_leaderboard
        )
    )


# =====================================
# پایان بخش ۳۲
# =====================================
# =====================================
# بخش ۳۴: نشان‌ها و افتخارات جیکویی
# =====================================

def create_badges_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_badges (
                user_id INTEGER NOT NULL,
                badge_id TEXT NOT NULL,
                earned_at TEXT NOT NULL,
                PRIMARY KEY (user_id, badge_id)
            )
        """)


BADGES = {
    "active": {
        "name": "بازیکن فعال",
        "emoji": "🔥",
        "description": "برای فعالیت در جیکویی"
    },
    "rich": {
        "name": "ثروتمند جیکویی",
        "emoji": "💎",
        "description": "برای رسیدن به موجودی یک میلیون جیکو"
    },
    "vip": {
        "name": "عضو ویژه",
        "emoji": "👑",
        "description": "ویژه اعضای VIP"
    },
    "social": {
        "name": "دوست‌یاب",
        "emoji": "🤝",
        "description": "برای دعوت دوستان"
    },
    "legend": {
        "name": "افسانه جیکویی",
        "emoji": "🏆",
        "description": "نشان ویژه بازیکنان برتر"
    }
}


def give_badge(user_id, badge_id):
    if badge_id not in BADGES:
        return False

    with db() as conn:
        cursor = conn.execute("""
            INSERT OR IGNORE INTO player_badges
            (user_id, badge_id, earned_at)
            VALUES (?, ?, ?)
        """, (
            user_id,
            badge_id,
            datetime.now().isoformat()
        ))

        return cursor.rowcount > 0


def get_player_badges(user_id):
    with db() as conn:
        return conn.execute("""
            SELECT badge_id, earned_at
            FROM player_badges
            WHERE user_id=?
            ORDER BY earned_at DESC
        """, (user_id,)).fetchall()


async def show_badges(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    badges = get_player_badges(user_id)

    if not badges:
        await update.effective_message.reply_text(
            "🏅 هنوز نشانی دریافت نکرده‌ای!\n\n"
            "🐣 به فعالیت در جیکویی ادامه بده."
        )
        return

    text = "🏅 نشان‌ها و افتخارات تو\n\n"

    for badge_id, earned_at in badges:
        badge = BADGES.get(badge_id)

        if badge:
            text += (
                f"{badge['emoji']} {badge['name']}\n"
                f"📝 {badge['description']}\n\n"
            )

    await update.effective_message.reply_text(text)


def register_badge_handlers(application):
    create_badges_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^نشان_های_من$"),
            show_badges
        )
    )


# =====================================
# پایان بخش ۳۴
# =====================================
# =====================================
# بخش ۳۵: سیستم مسابقات جیکویی
# =====================================

def create_contests_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS contests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                prize INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active',
                winner_id INTEGER,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS contest_players (
                contest_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                joined_at TEXT NOT NULL,
                PRIMARY KEY (contest_id, user_id)
            )
        """)


async def create_contest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    if not is_admin(update.effective_user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    if len(context.args) < 3:
        await message.reply_text(
            "روش استفاده:\n"
            "ساخت_مسابقه عنوان|توضیحات|جایزه"
        )
        return

    parts = " ".join(context.args).split("|")

    if len(parts) != 3:
        await message.reply_text("❌ اطلاعات مسابقه ناقص است.")
        return

    title, description, prize_text = [part.strip() for part in parts]

    try:
        prize = int(prize_text)
        if prize < 0:
            raise ValueError
    except ValueError:
        await message.reply_text("❌ مقدار جایزه معتبر نیست.")
        return

    with db() as conn:
        cursor = conn.execute("""
            INSERT INTO contests
            (title, description, prize, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            title,
            description,
            prize,
            datetime.now().isoformat()
        ))

        contest_id = cursor.lastrowid

    await message.reply_text(
        "✅ مسابقه ساخته شد!\n\n"
        f"🏆 {title}\n"
        f"📝 {description}\n"
        f"🎁 جایزه: {prize:,} جیکو\n"
        f"🆔 شماره مسابقه: {contest_id}"
    )


async def join_contest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    if not context.args:
        await message.reply_text(
            "روش استفاده:\n"
            "شرکت_در_مسابقه شماره"
        )
        return

    try:
        contest_id = int(context.args[0])
    except ValueError:
        await message.reply_text("❌ شماره مسابقه معتبر نیست.")
        return

    user_id = update.effective_user.id

    with db() as conn:
        contest = conn.execute("""
            SELECT status FROM contests WHERE id=?
        """, (contest_id,)).fetchone()

        if not contest or contest[0] != "active":
            await message.reply_text("❌ این مسابقه فعال نیست.")
            return

        cursor = conn.execute("""
            INSERT OR IGNORE INTO contest_players
            (contest_id, user_id, joined_at)
            VALUES (?, ?, ?)
        """, (
            contest_id,
            user_id,
            datetime.now().isoformat()
        ))

        if cursor.rowcount == 0:
            await message.reply_text("⚠️ قبلاً در این مسابقه شرکت کرده‌ای.")
            return

    await message.reply_text("🎉 با موفقیت در مسابقه شرکت کردی!")


async def list_contests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as conn:
        rows = conn.execute("""
            SELECT id, title, description, prize
            FROM contests
            WHERE status='active'
            ORDER BY id DESC
        """).fetchall()

    if not rows:
        await update.effective_message.reply_text(
            "🏆 در حال حاضر مسابقه فعالی وجود ندارد."
        )
        return

    text = "🏆 مسابقات فعال جیکویی\n\n"

    for contest_id, title, description, prize in rows:
        text += (
            f"🆔 مسابقه: {contest_id}\n"
            f"🎯 {title}\n"
            f"📝 {description}\n"
            f"🎁 جایزه: {prize:,} جیکو\n\n"
        )

    await update.effective_message.reply_text(text)


async def finish_contest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    if not is_admin(update.effective_user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    if len(context.args) != 2:
        await message.reply_text(
            "روش استفاده:\n"
            "پایان_مسابقه شماره_مسابقه شناسه_برنده"
        )
        return

    try:
        contest_id = int(context.args[0])
        winner_id = int(context.args[1])
    except ValueError:
        await message.reply_text("❌ اطلاعات معتبر نیست.")
        return

    with db() as conn:
        contest = conn.execute("""
            SELECT prize, status
            FROM contests
            WHERE id=?
        """, (contest_id,)).fetchone()

        if not contest or contest[1] != "active":
            await message.reply_text("❌ مسابقه پیدا نشد یا قبلاً تمام شده.")
            return

        participant = conn.execute("""
            SELECT 1 FROM contest_players
            WHERE contest_id=? AND user_id=?
        """, (contest_id, winner_id)).fetchone()

        if not participant:
            await message.reply_text("❌ این کاربر در مسابقه شرکت نکرده است.")
            return

        conn.execute("""
            UPDATE contests
            SET status='finished', winner_id=?
            WHERE id=?
        """, (winner_id, contest_id))

    await message.reply_text(
        "🏆 مسابقه به پایان رسید!\n\n"
        f"🥇 شناسه برنده: {winner_id}\n"
        f"🎁 جایزه اعلام‌شده: {contest[0]:,} جیکو"
    )


def register_contest_handlers(application):
    create_contests_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^ساخت_مسابقه(?:\s|$)"),
            create_contest
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^شرکت_در_مسابقه(?:\s|$)"),
            join_contest
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^مسابقات$"),
            list_contests
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^پایان_مسابقه(?:\s|$)"),
            finish_contest
        )
    )


# =====================================
# پایان بخش ۳۵
# =====================================
# =====================================
# بخش ۳۶: سیستم اطلاع‌رسانی جیکویی
# =====================================

def create_announcements_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS announcements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admin_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


async def send_announcement(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    if not is_admin(update.effective_user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    announcement = message.text.partition(" ")[2].strip()

    if not announcement:
        await message.reply_text(
            "📢 روش استفاده:\n"
            "اطلاعیه متن پیام"
        )
        return

    with db() as conn:
        users = conn.execute("""
            SELECT DISTINCT user_id
            FROM player_settings
            WHERE notifications=1
        """).fetchall()

        conn.execute("""
            INSERT INTO announcements (admin_id, message, created_at)
            VALUES (?, ?, ?)
        """, (
            update.effective_user.id,
            announcement,
            datetime.now().isoformat()
        ))

    success = 0
    failed = 0

    for row in users:
        try:
            await context.bot.send_message(
                chat_id=row[0],
                text=(
                    "📢 اطلاعیه جدید جیکویی\n\n"
                    + announcement
                )
            )
            success += 1
        except Exception:
            failed += 1

    await message.reply_text(
        "✅ ارسال اطلاعیه تمام شد.\n\n"
        f"📨 ارسال موفق: {success}\n"
        f"❌ ارسال ناموفق: {failed}"
    )


async def announcement_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.effective_message.reply_text(
            "⛔ فقط مدیر دسترسی دارد."
        )
        return

    with db() as conn:
        rows = conn.execute("""
            SELECT id, message, created_at
            FROM announcements
            ORDER BY id DESC
            LIMIT 10
        """).fetchall()

    if not rows:
        await update.effective_message.reply_text(
            "📢 هنوز اطلاعیه‌ای ثبت نشده است."
        )
        return

    text = "📚 آخرین اطلاعیه‌های جیکویی\n\n"

    for announcement_id, message_text, created_at in rows:
        text += (
            f"🆔 شماره: {announcement_id}\n"
            f"📝 {message_text[:250]}\n"
            f"📅 {created_at[:10]}\n\n"
        )

    await update.effective_message.reply_text(text)


def register_announcement_handlers(application):
    create_announcements_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^اطلاعیه(?:\s|$)"),
            send_announcement
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^تاریخچه_اطلاعیه$"),
            announcement_history
        )
    )


# =====================================
# پایان بخش ۳۶
# =====================================
# =====================================
# بخش ۳۷: سیستم پشتیبانی جیکویی
# =====================================

def create_support_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS support_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                message TEXT NOT NULL,
                status TEXT DEFAULT 'open',
                created_at TEXT NOT NULL
            )
        """)


async def send_support_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user

    if not message.text:
        return

    support_text = message.text.partition(" ")[2].strip()

    if not support_text:
        await message.reply_text(
            "🎧 پشتیبانی جیکویی\n\n"
            "برای ارسال پیام بنویس:\n"
            "پشتیبانی متن پیام"
        )
        return

    with db() as conn:
        cursor = conn.execute("""
            INSERT INTO support_tickets
            (user_id, username, message, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            user.id,
            user.username or "",
            support_text,
            datetime.now().isoformat()
        ))

        ticket_id = cursor.lastrowid

    await message.reply_text(
        "✅ پیام تو برای پشتیبانی ثبت شد.\n\n"
        f"🎫 شماره پیگیری: {ticket_id}\n"
        "⏳ منتظر پاسخ مدیر باش."
    )

    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=(
                    "🎧 پیام جدید پشتیبانی\n\n"
                    f"🎫 شماره: {ticket_id}\n"
                    f"👤 کاربر: {user.full_name}\n"
                    f"🆔 شناسه: {user.id}\n\n"
                    f"📝 پیام:\n{support_text}"
                )
            )
        except Exception:
            pass


async def answer_support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    if not is_admin(update.effective_user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    if len(context.args) < 2:
        await message.reply_text(
            "روش استفاده:\n"
            "پاسخ_پشتیبانی شماره_پیگیری متن_پاسخ"
        )
        return

    try:
        ticket_id = int(context.args[0])
    except ValueError:
        await message.reply_text("❌ شماره پیگیری معتبر نیست.")
        return

    answer = " ".join(context.args[1:])

    with db() as conn:
        ticket = conn.execute("""
            SELECT user_id, status
            FROM support_tickets
            WHERE id=?
        """, (ticket_id,)).fetchone()

        if not ticket:
            await message.reply_text("❌ درخواست پیدا نشد.")
            return

        user_id, status = ticket

        if status != "open":
            await message.reply_text("⚠️ این درخواست قبلاً پاسخ داده شده.")
            return

    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "📩 پاسخ پشتیبانی جیکویی\n\n"
                f"🎫 شماره پیگیری: {ticket_id}\n\n"
                f"📝 پاسخ مدیر:\n{answer}"
            )
        )
    except Exception:
        await message.reply_text(
            "❌ ارسال پاسخ به کاربر ناموفق بود."
        )
        return

    with db() as conn:
        conn.execute("""
            UPDATE support_tickets
            SET status='answered'
            WHERE id=?
        """, (ticket_id,))

    await message.reply_text("✅ پاسخ با موفقیت ارسال شد.")


def register_support_handlers(application):
    create_support_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^پشتیبانی(?:\s|$)"),
            send_support_message
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^پاسخ_پشتیبانی(?:\s|$)"),
            answer_support
        )
    )


# =====================================
# پایان بخش ۳۷
# =====================================
# =====================================
# بخش ۳۸: سیستم تغییر نام بازیکن
# =====================================

NAME_CHANGE_PRICE = 100_000


async def change_player_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user

    if not message or not message.text:
        return

    new_name = message.text.partition(" ")[2].strip()

    if not new_name:
        await message.reply_text(
            "✏️ برای تغییر نام بنویس:\n\n"
            "تغییر_نام اسم_جدید"
        )
        return

    if len(new_name) < 2 or len(new_name) > 25:
        await message.reply_text(
            "❌ نام باید بین ۲ تا ۲۵ کاراکتر باشد."
        )
        return

    if any(ord(char) < 32 for char in new_name):
        await message.reply_text("❌ نام واردشده معتبر نیست.")
        return

    try:
        with db() as conn:
            player = conn.execute(
                "SELECT name, points FROM players WHERE uid=?",
                (user.id,)
            ).fetchone()

            if not player:
                await message.reply_text(
                    "❌ ابتدا وارد بازی جیکویی شو."
                )
                return

            old_name, points = player

            if not is_admin(user.id) and points < NAME_CHANGE_PRICE:
                await message.reply_text(
                    "❌ موجودی جیکوی تو کافی نیست.\n\n"
                    f"💰 هزینه تغییر نام: {NAME_CHANGE_PRICE:,} جیکو\n"
                    f"💳 موجودی تو: {points:,} جیکو"
                )
                return

            if not is_admin(user.id):
                conn.execute(
                    "UPDATE players SET points = points - ? WHERE uid=?",
                    (NAME_CHANGE_PRICE, user.id)
                )

            conn.execute(
                "UPDATE players SET name=? WHERE uid=?",
                (new_name, user.id)
            )

        await message.reply_text(
            "✅ نام بازیکن با موفقیت تغییر کرد!\n\n"
            f"👤 نام قبلی: {old_name}\n"
            f"✨ نام جدید: {new_name}\n"
            + (
                "👑 هزینه: رایگان (مدیر)"
                if is_admin(user.id)
                else f"💰 هزینه: {NAME_CHANGE_PRICE:,} جیکو"
            )
        )

    except Exception as error:
        print("Change name error:", error)
        await message.reply_text(
            "❌ هنگام تغییر نام مشکلی پیش آمد."
        )


def register_name_change_handlers(application):
    application.add_handler(
        MessageHandler(
            filters.Regex(r"^تغییر_نام(?:\s|$)"),
            change_player_name
        )
    )


# =====================================
# پایان بخش ۳۸
# =====================================
# =====================================
# بخش ۳۹: سیستم گزارش بازیکنان
# =====================================

def create_reports_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reporter_id INTEGER NOT NULL,
                reported_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
        """)


async def report_player(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user

    if not message or not message.reply_to_message:
        await message.reply_text(
            "🚨 برای گزارش بازیکن، روی پیام او ریپلای کن و بنویس:\n\n"
            "گزارش دلیل گزارش"
        )
        return

    target = message.reply_to_message.from_user

    if target.is_bot:
        await message.reply_text("❌ نمی‌توان ربات را گزارش کرد.")
        return

    if target.id == user.id:
        await message.reply_text("❌ نمی‌توانی خودت را گزارش کنی.")
        return

    reason = message.text.partition(" ")[2].strip()

    if not reason:
        await message.reply_text(
            "❌ لطفاً دلیل گزارش را هم بنویس.\n\n"
            "مثال: گزارش ارسال پیام نامناسب"
        )
        return

    if len(reason) > 500:
        await message.reply_text("❌ متن گزارش حداکثر ۵۰۰ کاراکتر باشد.")
        return

    with db() as conn:
        cursor = conn.execute("""
            INSERT INTO player_reports
            (reporter_id, reported_id, chat_id, reason, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (
            user.id,
            target.id,
            message.chat_id,
            reason,
            datetime.now().isoformat()
        ))

        report_id = cursor.lastrowid

    await message.reply_text(
        "✅ گزارش تو ثبت شد.\n\n"
        f"🎫 شماره گزارش: {report_id}\n"
        "👮 مدیران آن را بررسی می‌کنند."
    )

    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=(
                    "🚨 گزارش جدید بازیکن\n\n"
                    f"🎫 شماره: {report_id}\n"
                    f"👤 گزارش‌دهنده: {user.full_name}\n"
                    f"🆔 شناسه گزارش‌دهنده: {user.id}\n\n"
                    f"👤 بازیکن گزارش‌شده: {target.full_name}\n"
                    f"🆔 شناسه بازیکن: {target.id}\n\n"
                    f"📝 دلیل:\n{reason}"
                )
            )
        except Exception:
            pass


async def report_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not is_admin(user.id):
        await message.reply_text("⛔ فقط مدیر می‌تواند گزارش‌ها را ببیند.")
        return

    with db() as conn:
        reports = conn.execute("""
            SELECT id, reporter_id, reported_id, reason, status
            FROM player_reports
            ORDER BY id DESC
            LIMIT 15
        """).fetchall()

    if not reports:
        await message.reply_text("📭 هنوز گزارشی ثبت نشده است.")
        return

    result = "🚨 آخرین گزارش‌های جیکویی\n\n"

    for report in reports:
        report_id, reporter, reported, reason, status = report

        result += (
            f"🎫 گزارش: {report_id}\n"
            f"👤 گزارش‌دهنده: {reporter}\n"
            f"👤 بازیکن گزارش‌شده: {reported}\n"
            f"📝 دلیل: {reason}\n"
            f"📌 وضعیت: {status}\n"
            "〰️〰️〰️〰️〰️\n"
        )

    await message.reply_text(result)


def register_report_handlers(application):
    create_reports_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^گزارش(?:\s|$)"),
            report_player
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^گزارش_ها$"),
            report_history
        )
    )


# =====================================
# پایان بخش ۳۹
# =====================================
# =====================================
# بخش ۴۰: صندوق پیام جیکویی
# =====================================

def create_inbox_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_inbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                sender_id INTEGER DEFAULT 0,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                is_read INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)


def add_inbox_message(user_id, title, body, sender_id=0):
    with db() as conn:
        conn.execute("""
            INSERT INTO player_inbox
            (user_id, sender_id, title, body, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (
            user_id,
            sender_id,
            title,
            body,
            datetime.now().isoformat()
        ))


async def show_inbox(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    with db() as conn:
        messages = conn.execute("""
            SELECT id, title, is_read, created_at
            FROM player_inbox
            WHERE user_id=?
            ORDER BY id DESC
            LIMIT 10
        """, (user.id,)).fetchall()

    if not messages:
        await message.reply_text("📭 صندوق پیام تو خالی است.")
        return

    text = "📬 صندوق پیام جیکویی\n\n"

    for item in messages:
        status = "📩 خوانده‌نشده" if item[2] == 0 else "✅ خوانده‌شده"

        text += (
            f"🆔 شماره: {item[0]}\n"
            f"📌 عنوان: {item[1]}\n"
            f"{status}\n"
            f"📅 تاریخ: {item[3][:10]}\n"
            "〰️〰️〰️〰️\n"
        )

    text += "\nبرای خواندن پیام بنویس:\nخواندن_پیام شماره"

    await message.reply_text(text)


async def read_inbox_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    parts = message.text.split(maxsplit=1)

    if len(parts) != 2 or not parts[1].isdigit():
        await message.reply_text("❌ روش استفاده: خواندن_پیام شماره")
        return

    message_id = int(parts[1])

    with db() as conn:
        item = conn.execute("""
            SELECT title, body
            FROM player_inbox
            WHERE id=? AND user_id=?
        """, (message_id, user.id)).fetchone()

        if not item:
            await message.reply_text("❌ این پیام پیدا نشد.")
            return

        conn.execute("""
            UPDATE player_inbox
            SET is_read=1
            WHERE id=? AND user_id=?
        """, (message_id, user.id))

    await message.reply_text(
        f"📩 {item[0]}\n\n{item[1]}\n\n✅ پیام خوانده شد."
    )


async def send_inbox_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not is_admin(user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    parts = message.text.split(maxsplit=2)

    if len(parts) < 3 or not parts[1].isdigit():
        await message.reply_text(
            "روش استفاده:\n"
            "ارسال_پیام شناسه_کاربر عنوان | متن پیام"
        )
        return

    target_id = int(parts[1])
    content = parts[2].split("|", maxsplit=1)

    if len(content) != 2:
        await message.reply_text("❌ بین عنوان و متن پیام از | استفاده کن.")
        return

    title, body = content[0].strip(), content[1].strip()

    if not title or not body:
        await message.reply_text("❌ عنوان و متن پیام نباید خالی باشند.")
        return

    add_inbox_message(target_id, title, body, user.id)

    await message.reply_text("✅ پیام در صندوق کاربر ثبت شد.")


def register_inbox_handlers(application):
    create_inbox_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^صندوق_پیام$"),
            show_inbox
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^خواندن_پیام(?:\s|$)"),
            read_inbox_message
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^ارسال_پیام(?:\s|$)"),
            send_inbox_message
        )
    )


# =====================================
# پایان بخش ۴۰
# =====================================
# =====================================
# بخش ۴۱: سیستم عکس پروفایل جیکویی
# =====================================

def create_avatar_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_avatars (
                user_id INTEGER PRIMARY KEY,
                file_id TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)


async def set_player_avatar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not message.photo:
        return

    photo_id = message.photo[-1].file_id

    with db() as conn:
        conn.execute("""
            INSERT INTO player_avatars (user_id, file_id, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET
                file_id=excluded.file_id,
                updated_at=excluded.updated_at
        """, (
            user.id,
            photo_id,
            datetime.now().isoformat()
        ))

    await message.reply_text(
        "🖼️ عکس پروفایل جیکویی تو با موفقیت تغییر کرد!"
    )


async def show_player_avatar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    target_id = user.id

    if message.reply_to_message:
        target_id = message.reply_to_message.from_user.id

    with db() as conn:
        avatar = conn.execute("""
            SELECT file_id
            FROM player_avatars
            WHERE user_id=?
        """, (target_id,)).fetchone()

    if not avatar:
        await message.reply_text("🖼️ این بازیکن هنوز عکس پروفایل ندارد.")
        return

    await context.bot.send_photo(
        chat_id=message.chat_id,
        photo=avatar[0],
        caption="🖼️ عکس پروفایل بازیکن"
    )


async def delete_player_avatar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    with db() as conn:
        conn.execute("""
            DELETE FROM player_avatars
            WHERE user_id=?
        """, (user.id,))

    await message.reply_text("✅ عکس پروفایل بازی حذف شد.")


def register_avatar_handlers(application):
    create_avatar_table()

    application.add_handler(
        MessageHandler(
            filters.PHOTO,
            set_player_avatar
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^عکس_پروفایل$"),
            show_player_avatar
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^حذف_عکس$"),
            delete_player_avatar
        )
    )


# =====================================
# پایان بخش ۴۱
# =====================================
# =====================================
# بخش ۴۲: دفترچه خاطرات جیکویی
# =====================================

def create_diary_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_diary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                note TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


async def add_diary_note(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message
    note = message.text.partition(" ")[2].strip()

    if not note:
        await message.reply_text(
            "📔 برای ثبت یادداشت بنویس:\n"
            "یادداشت متن یادداشت"
        )
        return

    if len(note) > 1000:
        await message.reply_text("❌ یادداشت حداکثر ۱۰۰۰ کاراکتر باشد.")
        return

    with db() as conn:
        cursor = conn.execute("""
            INSERT INTO player_diary (user_id, note, created_at)
            VALUES (?, ?, ?)
        """, (user.id, note, datetime.now().isoformat()))

        note_id = cursor.lastrowid

    await message.reply_text(
        f"✅ یادداشت شماره {note_id} ذخیره شد."
    )


async def show_diary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    with db() as conn:
        notes = conn.execute("""
            SELECT id, note, created_at
            FROM player_diary
            WHERE user_id=?
            ORDER BY id DESC
            LIMIT 10
        """, (user.id,)).fetchall()

    if not notes:
        await message.reply_text("📭 دفترچه خاطراتت خالی است.")
        return

    result = "📔 دفترچه خاطرات تو\n\n"

    for note in notes:
        result += (
            f"🆔 شماره: {note[0]}\n"
            f"📝 {note[1]}\n"
            f"📅 {note[2][:10]}\n"
            "〰️〰️〰️〰️\n"
        )

    await message.reply_text(result)


async def delete_diary_note(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message
    parts = message.text.split(maxsplit=1)

    if len(parts) != 2 or not parts[1].isdigit():
        await message.reply_text("روش استفاده: حذف_یادداشت شماره")
        return

    note_id = int(parts[1])

    with db() as conn:
        cursor = conn.execute("""
            DELETE FROM player_diary
            WHERE id=? AND user_id=?
        """, (note_id, user.id))

    if cursor.rowcount == 0:
        await message.reply_text("❌ یادداشت پیدا نشد.")
        return

    await message.reply_text("✅ یادداشت حذف شد.")


def register_diary_handlers(application):
    create_diary_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^یادداشت(?:\s|$)"),
            add_diary_note
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^دفترچه$"),
            show_diary
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^حذف_یادداشت(?:\s|$)"),
            delete_diary_note
        )
    )


# =====================================
# پایان بخش ۴۲
# =====================================
# =====================================
# بخش ۴۳: نظرسنجی جیکویی
# =====================================

def create_poll_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jikoo_polls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                option_one TEXT NOT NULL,
                option_two TEXT NOT NULL,
                is_active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS jikoo_poll_votes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                poll_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                choice INTEGER NOT NULL,
                UNIQUE(poll_id, user_id)
            )
        """)


async def create_jikoo_poll(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not is_admin(user.id):
        await message.reply_text("⛔ فقط مدیر می‌تواند نظرسنجی بسازد.")
        return

    parts = message.text.split("|")

    if len(parts) != 4:
        await message.reply_text(
            "روش ساخت:\n"
            "ساخت_نظرسنجی | سؤال | گزینه اول | گزینه دوم"
        )
        return

    question = parts[1].strip()
    option_one = parts[2].strip()
    option_two = parts[3].strip()

    if not question or not option_one or not option_two:
        await message.reply_text("❌ همه قسمت‌ها باید تکمیل شوند.")
        return

    with db() as conn:
        cursor = conn.execute("""
            INSERT INTO jikoo_polls
            (question, option_one, option_two, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            question,
            option_one,
            option_two,
            datetime.now().isoformat()
        ))

        poll_id = cursor.lastrowid

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                option_one,
                callback_data=f"jikoo_poll:{poll_id}:1"
            ),
            InlineKeyboardButton(
                option_two,
                callback_data=f"jikoo_poll:{poll_id}:2"
            )
        ]
    ])

    await message.reply_text(
        f"🗳️ نظرسنجی شماره {poll_id}\n\n{question}",
        reply_markup=keyboard
    )


async def vote_jikoo_poll(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    try:
        _, poll_id, choice = query.data.split(":")
        poll_id = int(poll_id)
        choice = int(choice)
    except (ValueError, AttributeError):
        await query.answer("❌ گزینه نامعتبر است.", show_alert=True)
        return

    if choice not in (1, 2):
        return

    with db() as conn:
        poll = conn.execute("""
            SELECT is_active FROM jikoo_polls WHERE id=?
        """, (poll_id,)).fetchone()

        if not poll or poll[0] != 1:
            await query.answer("این نظرسنجی بسته شده است.", show_alert=True)
            return

        try:
            conn.execute("""
                INSERT INTO jikoo_poll_votes (poll_id, user_id, choice)
                VALUES (?, ?, ?)
            """, (poll_id, query.from_user.id, choice))
        except sqlite3.IntegrityError:
            await query.answer("قبلاً در این نظرسنجی شرکت کرده‌ای.", show_alert=True)
            return

    await query.answer("✅ رأی تو ثبت شد.", show_alert=True)


async def show_poll_results(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    parts = message.text.split(maxsplit=1)

    if len(parts) != 2 or not parts[1].isdigit():
        await message.reply_text("روش استفاده: نتیجه_نظرسنجی شماره")
        return

    poll_id = int(parts[1])

    with db() as conn:
        poll = conn.execute("""
            SELECT question, option_one, option_two
            FROM jikoo_polls WHERE id=?
        """, (poll_id,)).fetchone()

        if not poll:
            await message.reply_text("❌ نظرسنجی پیدا نشد.")
            return

        counts = conn.execute("""
            SELECT choice, COUNT(*)
            FROM jikoo_poll_votes
            WHERE poll_id=?
            GROUP BY choice
        """, (poll_id,)).fetchall()

    votes = {1: 0, 2: 0}

    for choice, count in counts:
        votes[choice] = count

    total = votes[1] + votes[2]

    await message.reply_text(
        f"📊 نتیجه نظرسنجی {poll_id}\n\n"
        f"❓ {poll[0]}\n\n"
        f"🅰️ {poll[1]}: {votes[1]} رأی\n"
        f"🅱️ {poll[2]}: {votes[2]} رأی\n\n"
        f"👥 مجموع آرا: {total}"
    )


def register_poll_handlers(application):
    create_poll_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^ساخت_نظرسنجی(?:\s|\|)"),
            create_jikoo_poll
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            vote_jikoo_poll,
            pattern=r"^jikoo_poll:"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^نتیجه_نظرسنجی(?:\s|$)"),
            show_poll_results
        )
    )


# =====================================
# پایان بخش ۴۳
# =====================================
# =====================================
# بخش ۴۴: سیستم قرعه‌کشی جیکویی
# =====================================

def create_lottery_tables():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jikoo_lotteries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                prize TEXT NOT NULL,
                status TEXT DEFAULT 'open',
                winner_id INTEGER DEFAULT NULL,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS jikoo_lottery_members (
                lottery_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                username TEXT,
                PRIMARY KEY (lottery_id, user_id)
            )
        """)


async def create_lottery(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not is_admin(user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    parts = message.text.split("|")

    if len(parts) != 3:
        await message.reply_text(
            "روش ساخت:\n"
            "ساخت_قرعه_کشی | عنوان | جایزه"
        )
        return

    title = parts[1].strip()
    prize = parts[2].strip()

    if not title or not prize:
        await message.reply_text("❌ عنوان و جایزه الزامی هستند.")
        return

    with db() as conn:
        cursor = conn.execute("""
            INSERT INTO jikoo_lotteries
            (title, prize, created_at)
            VALUES (?, ?, ?)
        """, (title, prize, datetime.now().isoformat()))

        lottery_id = cursor.lastrowid

    await message.reply_text(
        f"🎟️ قرعه‌کشی جدید جیکویی!\n\n"
        f"🆔 شماره: {lottery_id}\n"
        f"🎁 عنوان: {title}\n"
        f"🏆 جایزه: {prize}\n\n"
        f"برای شرکت بنویس:\n"
        f"شرکت_در_قرعه {lottery_id}"
    )


async def join_lottery(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    parts = message.text.split(maxsplit=1)

    if len(parts) != 2 or not parts[1].isdigit():
        await message.reply_text("روش استفاده: شرکت_در_قرعه شماره")
        return

    lottery_id = int(parts[1])

    with db() as conn:
        lottery = conn.execute("""
            SELECT status FROM jikoo_lotteries WHERE id=?
        """, (lottery_id,)).fetchone()

        if not lottery or lottery[0] != "open":
            await message.reply_text("❌ این قرعه‌کشی فعال نیست.")
            return

        try:
            conn.execute("""
                INSERT INTO jikoo_lottery_members
                (lottery_id, user_id, username)
                VALUES (?, ?, ?)
            """, (lottery_id, user.id, user.username or user.full_name))
        except sqlite3.IntegrityError:
            await message.reply_text("⚠️ قبلاً شرکت کرده‌ای.")
            return

    await message.reply_text("✅ با موفقیت وارد قرعه‌کشی شدی!")


async def finish_lottery(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not is_admin(user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    parts = message.text.split(maxsplit=1)

    if len(parts) != 2 or not parts[1].isdigit():
        await message.reply_text("روش استفاده: پایان_قرعه شماره")
        return

    lottery_id = int(parts[1])

    with db() as conn:
        lottery = conn.execute("""
            SELECT title, prize, status
            FROM jikoo_lotteries WHERE id=?
        """, (lottery_id,)).fetchone()

        if not lottery or lottery[2] != "open":
            await message.reply_text("❌ قرعه‌کشی پیدا نشد یا بسته شده است.")
            return

        members = conn.execute("""
            SELECT user_id FROM jikoo_lottery_members
            WHERE lottery_id=?
        """, (lottery_id,)).fetchall()

        if not members:
            conn.execute("""
                UPDATE jikoo_lotteries SET status='closed'
                WHERE id=?
            """, (lottery_id,))
            await message.reply_text("📭 شرکت‌کننده‌ای وجود نداشت.")
            return

        winner_id = random.choice(members)[0]

        conn.execute("""
            UPDATE jikoo_lotteries
            SET status='finished', winner_id=?
            WHERE id=? AND status='open'
        """, (winner_id, lottery_id))

    await message.reply_text(
        f"🎉 قرعه‌کشی به پایان رسید!\n\n"
        f"🎁 جایزه: {lottery[1]}\n"
        f"🏆 برنده: {winner_id}\n"
        f"🆔 شماره قرعه‌کشی: {lottery_id}"
    )

    try:
        await context.bot.send_message(
            winner_id,
            f"🎉 تبریک!\nدر قرعه‌کشی «{lottery[0]}» برنده شدی.\n"
            f"🎁 جایزه: {lottery[1]}"
        )
    except Exception:
        pass


def register_lottery_handlers(application):
    create_lottery_tables()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^ساخت_قرعه_کشی(?:\s|\|)"),
            create_lottery
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^شرکت_در_قرعه(?:\s|$)"),
            join_lottery
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^پایان_قرعه(?:\s|$)"),
            finish_lottery
        )
    )


# =====================================
# پایان بخش ۴۴
# =====================================
# =====================================
# بخش ۴۵: سیستم رنگ اسم جیکویی
# =====================================

NAME_COLORS = {
    "قرمز": "🔴",
    "آبی": "🔵",
    "سبز": "🟢",
    "بنفش": "🟣",
    "زرد": "🟡",
    "صورتی": "🩷",
    "نارنجی": "🟠",
    "فیروزه‌ای": "🩵"
}

COLOR_PRICE = 250_000


def create_name_colors_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_name_colors (
                user_id INTEGER PRIMARY KEY,
                color_name TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)


async def show_color_shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = "🎨 فروشگاه رنگ اسم جیکویی\n\n"

    for name, emoji in NAME_COLORS.items():
        text += f"{emoji} {name}\n"

    text += (
        f"\n💰 قیمت هر رنگ: {COLOR_PRICE:,} جیکو\n\n"
        "برای خرید بنویس:\n"
        "خرید_رنگ نام_رنگ"
    )

    await update.effective_message.reply_text(text)


async def buy_name_color(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    parts = message.text.split(maxsplit=1)

    if len(parts) != 2:
        await message.reply_text("مثال: خرید_رنگ آبی")
        return

    color = parts[1].strip()

    if color not in NAME_COLORS:
        await message.reply_text("❌ این رنگ در فروشگاه وجود ندارد.")
        return

    with db() as conn:
        player = conn.execute(
            "SELECT points FROM players WHERE uid=?",
            (user.id,)
        ).fetchone()

        if not player:
            await message.reply_text("❌ ابتدا وارد بازی شو.")
            return

        if not is_admin(user.id) and player[0] < COLOR_PRICE:
            await message.reply_text("❌ موجودی جیکوی تو کافی نیست.")
            return

        if not is_admin(user.id):
            conn.execute("""
                UPDATE players
                SET points=points-?
                WHERE uid=?
            """, (COLOR_PRICE, user.id))

        conn.execute("""
            INSERT INTO player_name_colors
            (user_id, color_name, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET
                color_name=excluded.color_name,
                updated_at=excluded.updated_at
        """, (user.id, color, datetime.now().isoformat()))

    await message.reply_text(
        f"🎉 رنگ اسم تو تغییر کرد!\n\n"
        f"{NAME_COLORS[color]} رنگ انتخابی: {color}\n"
        + (
            "👑 خرید رایگان مدیر"
            if is_admin(user.id)
            else f"💰 هزینه: {COLOR_PRICE:,} جیکو"
        )
    )


async def show_my_color(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    with db() as conn:
        color = conn.execute("""
            SELECT color_name
            FROM player_name_colors
            WHERE user_id=?
        """, (user.id,)).fetchone()

    if not color:
        await update.effective_message.reply_text(
            "🎨 هنوز رنگی انتخاب نکرده‌ای."
        )
        return

    name = color[0]

    await update.effective_message.reply_text(
        f"🎨 رنگ فعلی تو: {NAME_COLORS.get(name, '')} {name}"
    )


def register_color_handlers(application):
    create_name_colors_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^فروشگاه_رنگ$"),
            show_color_shop
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^خرید_رنگ(?:\s|$)"),
            buy_name_color
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^رنگ_من$"),
            show_my_color
        )
    )


# =====================================
# پایان بخش ۴۵
# =====================================
# =====================================
# بخش ۴۶: مسدودسازی بازیکنان
# =====================================

def create_bans_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS banned_players (
                user_id INTEGER PRIMARY KEY,
                reason TEXT,
                banned_at TEXT NOT NULL
            )
        """)


async def ban_player(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not is_admin(user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    if not message.reply_to_message:
        await message.reply_text(
            "روی پیام بازیکن ریپلای کن و بنویس:\n"
            "مسدود دلیل"
        )
        return

    target = message.reply_to_message.from_user

    if target.id == user.id or target.is_bot:
        await message.reply_text("❌ این کاربر قابل مسدودسازی نیست.")
        return

    reason = message.text.partition(" ")[2].strip() or "بدون دلیل"

    with db() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO banned_players
            (user_id, reason, banned_at)
            VALUES (?, ?, ?)
        """, (target.id, reason, datetime.now().isoformat()))

    await message.reply_text(
        f"🚫 کاربر {target.full_name} مسدود شد."
    )


async def unban_player(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not is_admin(user.id):
        await message.reply_text("⛔ فقط مدیر دسترسی دارد.")
        return

    parts = message.text.split(maxsplit=1)

    if len(parts) != 2 or not parts[1].isdigit():
        await message.reply_text("روش استفاده: رفع_مسدودی شناسه")
        return

    target_id = int(parts[1])

    with db() as conn:
        cursor = conn.execute("""
            DELETE FROM banned_players WHERE user_id=?
        """, (target_id,))

    if cursor.rowcount:
        await message.reply_text("✅ مسدودیت برداشته شد.")
    else:
        await message.reply_text("❌ این بازیکن مسدود نبود.")


def register_ban_handlers(application):
    create_bans_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^مسدود(?:\s|$)"),
            ban_player
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^رفع_مسدودی(?:\s|$)"),
            unban_player
        )
    )


# =====================================
# پایان بخش ۴۶
# =====================================
# =====================================
# بخش ۴۷: انتقال جیکو
# =====================================

MIN_TRANSFER = 100
MAX_TRANSFER = 1_000_000_000


async def transfer_jikoo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not message.reply_to_message:
        await message.reply_text(
            "برای انتقال، روی پیام بازیکن ریپلای کن و بنویس:\n"
            "انتقال_جیکو 5000"
        )
        return

    target = message.reply_to_message.from_user

    if target.is_bot or target.id == user.id:
        await message.reply_text("❌ انتقال به این کاربر امکان‌پذیر نیست.")
        return

    parts = message.text.split(maxsplit=1)

    if len(parts) != 2 or not parts[1].isdigit():
        await message.reply_text("❌ مبلغ انتقال را وارد کن.")
        return

    amount = int(parts[1])

    if not MIN_TRANSFER <= amount <= MAX_TRANSFER:
        await message.reply_text("❌ مبلغ انتقال معتبر نیست.")
        return

    with db() as conn:
        sender = conn.execute(
            "SELECT points FROM players WHERE uid=?",
            (user.id,)
        ).fetchone()

        receiver = conn.execute(
            "SELECT points FROM players WHERE uid=?",
            (target.id,)
        ).fetchone()

        if not sender or not receiver:
            await message.reply_text("❌ هر دو بازیکن باید عضو بازی باشند.")
            return

        if not is_admin(user.id) and sender[0] < amount:
            await message.reply_text("❌ موجودی تو کافی نیست.")
            return

        if not is_admin(user.id):
            conn.execute(
                "UPDATE players SET points=points-? WHERE uid=?",
                (amount, user.id)
            )

        conn.execute(
            "UPDATE players SET points=points+? WHERE uid=?",
            (amount, target.id)
        )

    await message.reply_text(
        f"✅ انتقال انجام شد!\n\n"
        f"👤 گیرنده: {target.full_name}\n"
        f"💰 مبلغ: {amount:,} جیکو"
    )

    try:
        await context.bot.send_message(
            target.id,
            f"🎁 مبلغ {amount:,} جیکو از طرف {user.full_name} دریافت کردی."
        )
    except Exception:
        pass


def register_transfer_handlers(application):
    application.add_handler(
        MessageHandler(
            filters.Regex(r"^انتقال_جیکو(?:\s|$)"),
            transfer_jikoo
        )
    )


# =====================================
# پایان بخش ۴۷
# =====================================
# =====================================
# بخش ۴۸: تاریخچه تراکنش‌های جیکویی
# =====================================

def create_transactions_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jikoo_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL,
                receiver_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


def save_transaction(sender_id, receiver_id, amount):
    with db() as conn:
        conn.execute("""
            INSERT INTO jikoo_transactions
            (sender_id, receiver_id, amount, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            sender_id,
            receiver_id,
            amount,
            datetime.now().isoformat()
        ))


async def transaction_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    with db() as conn:
        transactions = conn.execute("""
            SELECT sender_id, receiver_id, amount, created_at
            FROM jikoo_transactions
            WHERE sender_id=? OR receiver_id=?
            ORDER BY id DESC
            LIMIT 20
        """, (user.id, user.id)).fetchall()

    if not transactions:
        await update.effective_message.reply_text(
            "📭 هنوز تراکنشی ثبت نکرده‌ای."
        )
        return

    result = "📜 تاریخچه تراکنش‌های تو\n\n"

    for sender, receiver, amount, created in transactions:
        if sender == user.id:
            result += f"📤 پرداخت: {amount:,} جیکو\n"
            result += f"👤 گیرنده: {receiver}\n"
        else:
            result += f"📥 دریافت: {amount:,} جیکو\n"
            result += f"👤 فرستنده: {sender}\n"

        result += f"📅 تاریخ: {created[:16]}\n"
        result += "〰️〰️〰️〰️\n"

    await update.effective_message.reply_text(result)


def register_transaction_handlers(application):
    create_transactions_table()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^تاریخچه_تراکنش$"),
            transaction_history
        )
    )


# =====================================
# پایان بخش ۴۸
# =====================================
# =====================================
# بخش ۴۹: سیستم بانک جیکویی
# =====================================

BANK_INTEREST_RATE = 0.03
BANK_MIN_DEPOSIT = 100


def create_bank_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_bank (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER DEFAULT 0,
                last_interest TEXT
            )
        """)


def get_bank_balance(user_id):
    with db() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO player_bank (user_id, balance)
            VALUES (?, 0)
        """, (user_id,))

        result = conn.execute("""
            SELECT balance FROM player_bank WHERE user_id=?
        """, (user_id,)).fetchone()

    return result[0]


async def show_bank(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    balance = get_bank_balance(user.id)

    await update.effective_message.reply_text(
        "🏦 بانک جیکویی\n\n"
        f"💰 موجودی بانک: {balance:,} جیکو\n"
        f"📈 سود هفتگی: ۳٪\n\n"
        "برای واریز:\nواریز_بانک مبلغ\n\n"
        "برای برداشت:\nبرداشت_بانک مبلغ"
    )


async def bank_deposit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message
    parts = message.text.split(maxsplit=1)

    if len(parts) != 2 or not parts[1].isdigit():
        await message.reply_text("مثال: واریز_بانک 5000")
        return

    amount = int(parts[1])

    if amount < BANK_MIN_DEPOSIT:
        await message.reply_text("❌ حداقل واریز ۱۰۰ جیکو است.")
        return

    with db() as conn:
        player = conn.execute(
            "SELECT points FROM players WHERE uid=?",
            (user.id,)
        ).fetchone()

        if not player or player[0] < amount:
            await message.reply_text("❌ موجودی کافی نیست.")
            return

        conn.execute(
            "UPDATE players SET points=points-? WHERE uid=?",
            (amount, user.id)
        )

        conn.execute("""
            INSERT INTO player_bank (user_id, balance)
            VALUES (?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET balance=balance+excluded.balance
        """, (user.id, amount))

    await message.reply_text(f"✅ {amount:,} جیکو به بانک واریز شد.")


async def bank_withdraw(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message
    parts = message.text.split(maxsplit=1)

    if len(parts) != 2 or not parts[1].isdigit():
        await message.reply_text("مثال: برداشت_بانک 5000")
        return

    amount = int(parts[1])

    if amount <= 0:
        await message.reply_text("❌ مبلغ نامعتبر است.")
        return

    with db() as conn:
        bank = conn.execute(
            "SELECT balance FROM player_bank WHERE user_id=?",
            (user.id,)
        ).fetchone()

        if not bank or bank[0] < amount:
            await message.reply_text("❌ موجودی بانک کافی نیست.")
            return

        conn.execute(
            "UPDATE player_bank SET balance=balance-? WHERE user_id=?",
            (amount, user.id)
        )

        conn.execute(
            "UPDATE players SET points=points+? WHERE uid=?",
            (amount, user.id)
        )

    await message.reply_text(f"✅ {amount:,} جیکو از بانک برداشت شد.")


async def bank_interest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message
    now = datetime.now()

    with db() as conn:
        bank = conn.execute("""
            SELECT balance, last_interest
            FROM player_bank WHERE user_id=?
        """, (user.id,)).fetchone()

        if not bank or bank[0] <= 0:
            await message.reply_text("🏦 موجودی بانک تو صفر است.")
            return

        balance, last_interest = bank

        if last_interest:
            last_date = datetime.fromisoformat(last_interest)

            if now - last_date < timedelta(days=7):
                remaining = timedelta(days=7) - (now - last_date)
                await message.reply_text(
                    f"⏳ سود بعدی هنوز آماده نیست.\n"
                    f"حدود {remaining.days + 1} روز دیگر مراجعه کن."
                )
                return

        interest = int(balance * BANK_INTEREST_RATE)

        if interest <= 0:
            await message.reply_text("❌ سود قابل محاسبه نیست.")
            return

        conn.execute("""
            UPDATE player_bank
            SET balance=balance+?, last_interest=?
            WHERE user_id=?
        """, (interest, now.isoformat(), user.id))

    await message.reply_text(
        "🎉 سود هفتگی بانک دریافت شد!\n\n"
        f"💰 سود: {interest:,} جیکو\n"
        f"🏦 موجودی جدید: {balance + interest:,} جیکو"
    )


def register_bank_handlers(application):
    create_bank_table()

    application.add_handler(
        MessageHandler(filters.Regex(r"^بانک$"), show_bank)
    )

    application.add_handler(
        MessageHandler(filters.Regex(r"^واریز_بانک(?:\s|$)"), bank_deposit)
    )

    application.add_handler(
        MessageHandler(filters.Regex(r"^برداشت_بانک(?:\s|$)"), bank_withdraw)
    )

    application.add_handler(
        MessageHandler(filters.Regex(r"^دریافت_سود$"), bank_interest)
    )


# =====================================
# پایان بخش ۴۹
# =====================================
# =====================================
# بخش ۵۰: سیستم طوطی جیکویی
# =====================================

PARROT_PRICE = 5_000_000
SEED_PRICE = 100_000
PARROT_PRODUCTION = 50_000
PARROT_PRODUCTION_HOURS = 6
PARROT_HUNT_COOLDOWN = 4


def create_parrot_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_parrots (
                user_id INTEGER PRIMARY KEY,
                seeds INTEGER DEFAULT 0,
                is_fed INTEGER DEFAULT 0,
                last_production TEXT,
                last_hunt TEXT
            )
        """)


def get_parrot(user_id):
    with db() as conn:
        return conn.execute("""
            SELECT seeds, is_fed, last_production, last_hunt
            FROM player_parrots
            WHERE user_id=?
        """, (user_id,)).fetchone()


async def show_parrot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    parrot = get_parrot(user.id)

    if not parrot:
        await update.effective_message.reply_text(
            "🦜 هنوز طوطی نداری!\n\n"
            f"💰 قیمت خرید طوطی: {PARROT_PRICE:,} جیکو\n"
            "برای خرید بنویس:\nخرید_طوطی"
        )
        return

    seeds, is_fed, last_production, last_hunt = parrot

    food_status = "🍎 سیر است" if is_fed else "🥺 گرسنه است"

    await update.effective_message.reply_text(
        "🦜 طوطی تو\n\n"
        f"🌾 تعداد دونه‌ها: {seeds}\n"
        f"🍽 وضعیت غذا: {food_status}\n"
        f"💰 تولید هر ۶ ساعت: {PARROT_PRODUCTION:,} جیکو\n\n"
        "برای غذا دادن بنویس: دونه\n"
        "برای دریافت تولید بنویس: دریافت_جیک\n"
        "برای شکار بنویس: شکار_با_طوطی"
    )


async def buy_parrot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    with db() as conn:
        exists = conn.execute(
            "SELECT user_id FROM player_parrots WHERE user_id=?",
            (user.id,)
        ).fetchone()

        if exists:
            await message.reply_text("🦜 تو از قبل طوطی داری!")
            return

        player = conn.execute(
            "SELECT points FROM players WHERE uid=?",
            (user.id,)
        ).fetchone()

        if not player or player[0] < PARROT_PRICE:
            await message.reply_text("❌ جیکوی کافی برای خرید طوطی نداری.")
            return

        conn.execute(
            "UPDATE players SET points=points-? WHERE uid=?",
            (PARROT_PRICE, user.id)
        )

        conn.execute("""
            INSERT INTO player_parrots (user_id, seeds, is_fed)
            VALUES (?, 0, 0)
        """, (user.id,))

    await message.reply_text(
        "🎉 طوطی جدیدت به خونه جیکویی اومد!\n"
        "🦜 مراقبش باش و براش دونه بخر."
    )


async def buy_parrot_seeds(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    with db() as conn:
        parrot = conn.execute(
            "SELECT user_id FROM player_parrots WHERE user_id=?",
            (user.id,)
        ).fetchone()

        if not parrot:
            await message.reply_text("❌ اول باید طوطی بخری.")
            return

        player = conn.execute(
            "SELECT points FROM players WHERE uid=?",
            (user.id,)
        ).fetchone()

        if not player or player[0] < SEED_PRICE:
            await message.reply_text("❌ جیکوی کافی نداری.")
            return

        conn.execute(
            "UPDATE players SET points=points-? WHERE uid=?",
            (SEED_PRICE, user.id)
        )

        conn.execute("""
            UPDATE player_parrots
            SET seeds=seeds+1
            WHERE user_id=?
        """, (user.id,))

    await message.reply_text(
        "🌾 یک بسته دونه خریدی!\n"
        f"💰 هزینه: {SEED_PRICE:,} جیکو"
    )


async def feed_parrot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    with db() as conn:
        parrot = conn.execute("""
            SELECT seeds, is_fed
            FROM player_parrots
            WHERE user_id=?
        """, (user.id,)).fetchone()

        if not parrot:
            await message.reply_text("❌ هنوز طوطی نداری.")
            return

        seeds, is_fed = parrot

        if seeds <= 0:
            await message.reply_text("🌾 دونه نداری! اول دونه بخر.")
            return

        if is_fed:
            await message.reply_text("🦜 طوطی‌ات هنوز سیر است!")
            return

        conn.execute("""
            UPDATE player_parrots
            SET seeds=seeds-1,
                is_fed=1,
                last_production=?
            WHERE user_id=?
        """, (datetime.now().isoformat(), user.id))

    await message.reply_text(
        "🦜 نوش جان طوطی!\n"
        "🍎 طوطی سیر شد و شروع به تولید جیکو کرد."
    )


async def collect_parrot_production(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user = update.effective_user
    message = update.effective_message
    now = datetime.now()

    with db() as conn:
        parrot = conn.execute("""
            SELECT is_fed, last_production
            FROM player_parrots
            WHERE user_id=?
        """, (user.id,)).fetchone()

        if not parrot:
            await message.reply_text("❌ هنوز طوطی نداری.")
            return

        is_fed, last_production = parrot

        if not is_fed or not last_production:
            await message.reply_text("🦜 اول با دستور «دونه» به طوطی غذا بده.")
            return

        last_date = datetime.fromisoformat(last_production)

        if now - last_date < timedelta(hours=PARROT_PRODUCTION_HOURS):
            await message.reply_text("⏳ طوطی هنوز جیکوی کافی تولید نکرده.")
            return

        conn.execute("""
            UPDATE player_parrots
            SET is_fed=0
            WHERE user_id=?
        """, (user.id,))

        conn.execute("""
            UPDATE players
            SET points=points+?
            WHERE uid=?
        """, (PARROT_PRODUCTION, user.id))

    await message.reply_text(
        "🦜 طوطی برات جیکو تولید کرد!\n\n"
        f"💰 جایزه: {PARROT_PRODUCTION:,} جیکو"
    )


async def parrot_hunt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message
    now = datetime.now()

    rewards = [
        10_000,
        25_000,
        50_000,
        100_000,
        250_000
    ]

    with db() as conn:
        parrot = conn.execute("""
            SELECT last_hunt
            FROM player_parrots
            WHERE user_id=?
        """, (user.id,)).fetchone()

        if not parrot:
            await message.reply_text("❌ برای شکار باید طوطی داشته باشی.")
            return

        last_hunt = parrot[0]

        if last_hunt:
            last_date = datetime.fromisoformat(last_hunt)

            if now - last_date < timedelta(hours=PARROT_HUNT_COOLDOWN):
                await message.reply_text(
                    "⏳ طوطی خسته است!\n"
                    "بعداً دوباره امتحان کن."
                )
                return

        reward = random.choice(rewards)

        conn.execute("""
            UPDATE player_parrots
            SET last_hunt=?
            WHERE user_id=?
        """, (now.isoformat(), user.id))

        conn.execute("""
            UPDATE players
            SET points=points+?
            WHERE uid=?
        """, (reward, user.id))

    await message.reply_text(
        "🦜 طوطی خوردش 😋\n\n"
        "🎁 طوطی برات جایزه پیدا کرد!\n"
        f"💰 جایزه: {reward:,} جیکو"
    )


def register_parrot_handlers(application):
    create_parrot_table()

    application.add_handler(
        MessageHandler(filters.Regex(r"^طوطی$"), show_parrot)
    )

    application.add_handler(
        MessageHandler(filters.Regex(r"^خرید_طوطی$"), buy_parrot)
    )

    application.add_handler(
        MessageHandler(filters.Regex(r"^خرید_دونه$"), buy_parrot_seeds)
    )

    application.add_handler(
        MessageHandler(filters.Regex(r"^دونه$"), feed_parrot)
    )

    application.add_handler(
        MessageHandler(filters.Regex(r"^دریافت_جیک$"), collect_parrot_production)
    )

    application.add_handler(
        MessageHandler(filters.Regex(r"^شکار_با_طوطی$"), parrot_hunt)
    )


# =====================================
# پایان بخش ۵۰
# =====================================
# =====================================
# بخش ۵۱: سیستم ارتقای طوطی
# =====================================

PARROT_LEVELS = {
    1: {"name": "معمولی", "price": 0, "reward": 50_000},
    2: {"name": "باهوش", "price": 2_000_000, "reward": 100_000},
    3: {"name": "طلایی", "price": 5_000_000, "reward": 200_000},
    4: {"name": "افسانه‌ای", "price": 10_000_000, "reward": 400_000},
}


def add_parrot_level_column():
    with db() as conn:
        columns = [
            row[1] for row in
            conn.execute("PRAGMA table_info(player_parrots)").fetchall()
        ]

        if "level" not in columns:
            conn.execute("""
                ALTER TABLE player_parrots
                ADD COLUMN level INTEGER DEFAULT 1
            """)


async def show_parrot_upgrade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    with db() as conn:
        parrot = conn.execute("""
            SELECT level FROM player_parrots WHERE user_id=?
        """, (user.id,)).fetchone()

    if not parrot:
        await update.effective_message.reply_text("❌ هنوز طوطی نداری.")
        return

    level = parrot[0]
    info = PARROT_LEVELS[level]

    next_level = PARROT_LEVELS.get(level + 1)

    if not next_level:
        await update.effective_message.reply_text(
            f"🦜 سطح طوطی: {info['name']}\n"
            "🏆 طوطی تو به بالاترین سطح رسیده!"
        )
        return

    await update.effective_message.reply_text(
        "🦜 ارتقای طوطی\n\n"
        f"⭐ سطح فعلی: {info['name']}\n"
        f"💰 تولید فعلی: {info['reward']:,} جیکو\n\n"
        f"⬆️ سطح بعدی: {next_level['name']}\n"
        f"💵 هزینه ارتقا: {next_level['price']:,} جیکو\n"
        f"🎁 تولید جدید: {next_level['reward']:,} جیکو\n\n"
        "برای ارتقا بنویس:\nارتقای_طوطی"
    )


async def upgrade_parrot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    with db() as conn:
        parrot = conn.execute("""
            SELECT level FROM player_parrots WHERE user_id=?
        """, (user.id,)).fetchone()

        if not parrot:
            await message.reply_text("❌ هنوز طوطی نداری.")
            return

        level = parrot[0]
        next_level = PARROT_LEVELS.get(level + 1)

        if not next_level:
            await message.reply_text("🏆 طوطی تو در بالاترین سطح است.")
            return

        player = conn.execute("""
            SELECT points FROM players WHERE uid=?
        """, (user.id,)).fetchone()

        if not player or player[0] < next_level["price"]:
            await message.reply_text("❌ جیکوی کافی برای ارتقا نداری.")
            return

        conn.execute("""
            UPDATE players SET points=points-? WHERE uid=?
        """, (next_level["price"], user.id))

        conn.execute("""
            UPDATE player_parrots SET level=?
            WHERE user_id=?
        """, (level + 1, user.id))

    await message.reply_text(
        "🎉 طوطی‌ات ارتقا پیدا کرد!\n\n"
        f"🦜 سطح جدید: {next_level['name']}\n"
        f"💰 تولید هر دوره: {next_level['reward']:,} جیکو"
    )


def register_parrot_upgrade_handlers(application):
    add_parrot_level_column()

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^ارتقای_طوطی$"),
            upgrade_parrot
        )
    )

    application.add_handler(
        MessageHandler(
            filters.Regex(r"^سطح_طوطی$"),
            show_parrot_upgrade
        )
    )


# =====================================
# پایان بخش ۵۱
# =====================================
# =====================================
# بخش ۵۳: سیستم توتی
# =====================================

TOTI_PRODUCTION = 20_000
TOTI_PRODUCTION_HOURS = 12


def create_toti_table():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_toti (
                user_id INTEGER PRIMARY KEY,
                last_production TEXT
            )
        """)


async def show_toti(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    with db() as conn:
        parrot = conn.execute("""
            SELECT user_id FROM player_parrots
            WHERE user_id=?
        """, (user.id,)).fetchone()

        toti = conn.execute("""
            SELECT last_production FROM player_toti
            WHERE user_id=?
        """, (user.id,)).fetchone()

    if not parrot:
        await update.effective_message.reply_text(
            "❌ اول باید طوطی داشته باشی."
        )
        return

    if not toti:
        await update.effective_message.reply_text(
            "🐣 هنوز توتی نداری!\n"
            "توتی بعد از تشکیل خانواده به دنیا میاد."
        )
        return

    await update.effective_message.reply_text(
        "🐣 توتی کوچولوی تو\n\n"
        f"💰 تولید هر ۱۲ ساعت: {TOTI_PRODUCTION:,} جیکو\n"
        "برای دریافت جیکو بنویس:\nدریافت_جیک_توتی"
    )


async def collect_toti(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    now = datetime.now()

    with db() as conn:
        toti = conn.execute("""
            SELECT last_production FROM player_toti
            WHERE user_id=?
        """, (user.id,)).fetchone()

        if not toti:
            await update.effective_message.reply_text(
                "🐣 هنوز توتی نداری."
            )
            return

        last = toti[0]

        if last:
            last_date = datetime.fromisoformat(last)

            if now - last_date < timedelta(hours=TOTI_PRODUCTION_HOURS):
                await update.effective_message.reply_text(
                    "⏳ توتی هنوز آماده تولید جیکو نیست."
                )
                return

        conn.execute("""
            UPDATE player_toti
            SET last_production=?
            WHERE user_id=?
        """, (now.isoformat(), user.id))

        conn.execute("""
            UPDATE players
            SET points=points+?
            WHERE uid=?
        """, (TOTI_PRODUCTION, user.id))

    await update.effective_message.reply_text(
        "🐣 توتی کوچولو برات جیک تولید کرد!\n\n"
        f"💰 جایزه: {TOTI_PRODUCTION:,} جیکو"
    )


def register_toti_handlers(application):
    create_toti_table()

    application.add_handler(
        MessageHandler(filters.Regex(r"^توتی$"), show_toti)
    )

    application.add_handler(
        MessageHandler(filters.Regex(r"^دریافت_جیک_توتی$"), collect_toti)
    )


# =====================================
# پایان بخش ۵۳
# =====================================
