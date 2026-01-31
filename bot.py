# ==================================
# PaisaBonusBot
# Powered By @suest
# ==================================

import sqlite3
import time
from telegram import (
    Update,
    ReplyKeyboardMarkup,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# ================= CONFIG =================
BOT_TOKEN = "8201333035:AAEay9qnwZJJ--x3kL7LkYpBi99TD4vOtZI"
BOT_USERNAME = "PaisaBonusbot"

ADMIN_IDS = {5851567058, 5619325814}

WELCOME_BONUS = 100
REFERRAL_REWARD = 50
DAILY_BONUS = 20

MIN_WITHDRAW = 500
REQUIRED_REFERRALS = 20
VERIFICATION_DAYS = 7

SUPPORT_USERNAME = "@DlVYA"
CREDIT = "\n━━━━━━━━━━━━━━━\n⚡ Powered By @suest\n━━━━━━━━━━━━━━━"

# ================= DATABASE =================
db = sqlite3.connect("users.db", check_same_thread=False)
cur = db.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    balance INTEGER DEFAULT 0,
    total_earned INTEGER DEFAULT 0,
    withdrawn INTEGER DEFAULT 0,
    referrals INTEGER DEFAULT 0,
    referred_by INTEGER,
    last_bonus INTEGER DEFAULT 0,
    verify_start INTEGER DEFAULT 0,
    upi TEXT
)
""")

def add_column_safe(sql):
    try:
        cur.execute(sql)
        db.commit()
    except:
        pass

add_column_safe("ALTER TABLE users ADD COLUMN welcome INTEGER DEFAULT 0")

cur.execute("""
CREATE TABLE IF NOT EXISTS withdrawals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    upi TEXT,
    status TEXT,
    time INTEGER
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS daily_channels (
    channel_id INTEGER PRIMARY KEY,
    added_at INTEGER
)
""")

db.commit()

# ================= HELPERS =================
def now(): return int(time.time())
def footer(t): return t + CREDIT

def countdown(sec):
    d = sec // 86400
    h = (sec % 86400) // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    return f"{d} days : {h} hours : {m} minutes : {s} seconds"

def menu():
    return ReplyKeyboardMarkup(
        [
            ["💰 Balance", "👥 Refer & Earn"],
            ["🎁 Bonus", "💸 Withdraw"],
            ["🆘 Support", "⚙️ My Account"],
        ],
        resize_keyboard=True
    )

async def ensure_user(update: Update):
    u = update.effective_user
    cur.execute("SELECT welcome FROM users WHERE user_id=?", (u.id,))
    row = cur.fetchone()
    if not row:
        cur.execute(
            "INSERT INTO users (user_id, username, balance, total_earned, welcome) VALUES (?,?,?,?,1)",
            (u.id, u.username or "", WELCOME_BONUS, WELCOME_BONUS)
        )
        db.commit()
        return True
    return False

# ================= START =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    new = await ensure_user(update)
    msg = f"🎉 Welcome Bonus!\n₹{WELCOME_BONUS} added to your wallet." if new else "Welcome back 🎉"
    await update.message.reply_text(footer(msg), reply_markup=menu())

# ================= DAILY CHECK =================
async def check_daily(uid, bot):
    cur.execute("SELECT channel_id, added_at FROM daily_channels")
    rows = cur.fetchall()

    active = []
    for cid, ts in rows:
        if now() - ts <= 86400:
            active.append(cid)
        else:
            cur.execute("DELETE FROM daily_channels WHERE channel_id=?", (cid,))
    db.commit()

    not_joined = []
    for cid in active:
        try:
            m = await bot.get_chat_member(cid, uid)
            if m.status not in ("member", "administrator", "creator"):
                not_joined.append(cid)
        except:
            not_joined.append(cid)
    return not_joined

# ================= ROUTER =================
async def router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await ensure_user(update)
    uid = update.effective_user.id
    text = update.message.text

    if text == "🆘 Support":
        await update.message.reply_text(
            footer(f"Contact support 👇\n{SUPPORT_USERNAME}"),
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("💬 Support", url="https://t.me/DlVYA")]]
            )
        )

    elif text == "👥 Refer & Earn":
        cur.execute("SELECT referrals FROM users WHERE user_id=?", (uid,))
        refs = cur.fetchone()[0]
        link = f"https://t.me/{BOT_USERNAME}?start={uid}"
        await update.message.reply_text(
            footer(f"Earn ₹{REFERRAL_REWARD} per referral\n\n{link}\n\nReferrals: {refs}")
        )

    elif text == "🎁 Bonus":
        cur.execute("SELECT last_bonus FROM users WHERE user_id=?", (uid,))
        last = cur.fetchone()[0]

        if now() - last < 86400:
            await update.message.reply_text(
                footer(f"⏳ Cooldown\n{countdown(86400 - (now()-last))}")
            )
            return

        not_joined = await check_daily(uid, context.bot)
        if not_joined:
            buttons = [[InlineKeyboardButton("Join Channel", url=f"https://t.me/c/{str(cid)[4:]}")] for cid in not_joined]
            buttons.append([InlineKeyboardButton("✅ I Have Joined", callback_data="recheck_daily")])
            await update.message.reply_text(
                footer("🚫 Join all channels to claim daily bonus"),
                reply_markup=InlineKeyboardMarkup(buttons)
            )
            return

        cur.execute(
            "UPDATE users SET balance=balance+?, total_earned=total_earned+?, last_bonus=? WHERE user_id=?",
            (DAILY_BONUS, DAILY_BONUS, now(), uid)
        )
        db.commit()
        await update.message.reply_text(footer(f"🎉 Bonus Claimed ₹{DAILY_BONUS}"))

    elif text == "💸 Withdraw":
        cur.execute("SELECT balance, verify_start, referrals FROM users WHERE user_id=?", (uid,))
        bal, vs, refs = cur.fetchone()

        if bal < MIN_WITHDRAW:
            await update.message.reply_text(
                footer(f"❌ Minimum withdraw ₹{MIN_WITHDRAW}\nYour balance: ₹{bal}")
            )
            return

        if vs == 0:
            cur.execute("UPDATE users SET verify_start=? WHERE user_id=?", (now(), uid))
            db.commit()
            await update.message.reply_text(
                footer("🔐 Verification started\nPlease wait 7 days")
            )
            return

        end = vs + VERIFICATION_DAYS * 86400
        if now() < end:
            await update.message.reply_text(
                footer(f"⏳ Verification running\n{countdown(end-now())}")
            )
            return

        if refs < REQUIRED_REFERRALS:
            await update.message.reply_text(
                footer(f"🔒 Refer {REQUIRED_REFERRALS - refs} more users to withdraw")
            )
            return

        context.user_data["awaiting_upi"] = True
        await update.message.reply_text(
            footer("✅ Eligible for withdrawal\nSend your *UPI ID* now"),
            parse_mode="Markdown"
        )

    elif text == "💰 Balance":
        cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,))
        bal = cur.fetchone()[0]
        await update.message.reply_text(footer(f"💰 Balance: ₹{bal}"))

    elif text == "⚙️ My Account":
        cur.execute("SELECT balance,total_earned,withdrawn,referrals FROM users WHERE user_id=?", (uid,))
        b, te, w, r = cur.fetchone()
        await update.message.reply_text(
            footer(f"💼 Balance: ₹{b}\n💰 Earned: ₹{te}\n💸 Withdrawn: ₹{w}\n👥 Referrals: {r}")
        )

# ================= CALLBACK =================
async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "recheck_daily":
        await router(update, context)

# ================= UPI HANDLER =================
async def handle_upi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("awaiting_upi"):
        return

    uid = update.effective_user.id
    upi = update.message.text.strip()

    if "@" not in upi:
        await update.message.reply_text(footer("❌ Invalid UPI\nExample: name@upi"))
        return

    cur.execute(
        "INSERT INTO withdrawals (user_id, amount, upi, status, time) VALUES (?,?,?,?,?)",
        (uid, MIN_WITHDRAW, upi, "pending", now())
    )
    cur.execute(
        "UPDATE users SET balance=balance-?, withdrawn=withdrawn+?, upi=? WHERE user_id=?",
        (MIN_WITHDRAW, MIN_WITHDRAW, upi, uid)
    )
    db.commit()

    context.user_data["awaiting_upi"] = False
    await update.message.reply_text(footer("✅ Withdrawal request submitted"))

# ================= ADMIN =================
async def add_daily(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        return
    cid = int(context.args[0])
    cur.execute("INSERT OR REPLACE INTO daily_channels VALUES (?,?)", (cid, now()))
    db.commit()
    await update.message.reply_text(footer("✅ Daily force-sub channel added (24h)"))

# ================= RUN =================
app = ApplicationBuilder().token(BOT_TOKEN).build()

app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("daily", add_daily))
app.add_handler(CallbackQueryHandler(callbacks))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_upi))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, router))

print("PaisaBonusBot running…")
app.run_polling()
