import os
import logging
import sqlite3
from datetime import date, datetime, timedelta
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = 7562108832
BOT_NAME = "💠 𝐐𝐮𝐢𝐜𝐤 𝐄𝐚𝐫𝐧 💠"
DB_PATH = os.getenv("DB_PATH", "quickearn.sqlite3")
DAILY_BONUS = 2.0
REFERRAL_BONUS = 5.0
MIN_WITHDRAWAL = 50.0

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("quickearn")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
            balance REAL NOT NULL DEFAULT 0, referred_by INTEGER,
            joined_at TEXT NOT NULL, last_daily TEXT
        );
        CREATE TABLE IF NOT EXISTS tasks(
            task_id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            details TEXT NOT NULL, reward REAL NOT NULL, active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS submissions(
            submission_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            task_id INTEGER NOT NULL, proof TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS withdrawals(
            withdrawal_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            amount REAL NOT NULL, payout_info TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ledger(
            entry_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            amount REAL NOT NULL, note TEXT NOT NULL, created_at TEXT NOT NULL
        );
        """)

def user_row(uid):
    with db() as c:
        return c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()

def ensure_user(tg_user, referrer=None):
    uid = tg_user.id
    with db() as c:
        exists = c.execute("SELECT user_id FROM users WHERE user_id=?", (uid,)).fetchone()
        if exists:
            c.execute("UPDATE users SET username=?, first_name=? WHERE user_id=?",
                      (tg_user.username or "", tg_user.first_name or "", uid))
            return False
        valid_ref = None
        if referrer and referrer != uid:
            r = c.execute("SELECT user_id FROM users WHERE user_id=?", (referrer,)).fetchone()
            if r:
                valid_ref = referrer
        c.execute("INSERT INTO users(user_id,username,first_name,referred_by,joined_at) VALUES(?,?,?,?,?)",
                  (uid, tg_user.username or "", tg_user.first_name or "", valid_ref, datetime.utcnow().isoformat()))
        if valid_ref:
            c.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (REFERRAL_BONUS, valid_ref))
            c.execute("INSERT INTO ledger(user_id,amount,note,created_at) VALUES(?,?,?,?)",
                      (valid_ref, REFERRAL_BONUS, f"Referral bonus: {uid}", datetime.utcnow().isoformat()))
        return True

class Form(StatesGroup):
    proof = State()
    withdraw_amount = State()
    withdraw_info = State()
    add_task_title = State()
    add_task_details = State()
    add_task_reward = State()
    add_balance_user = State()
    add_balance_amount = State()

def money(v):
    return f"{float(v):.2f}".rstrip("0").rstrip(".")

async def is_admin(message: Message):
    return message.from_user and message.from_user.id == ADMIN_ID

async def start(message: Message):
    ref = None
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) > 1 and parts[1].startswith("ref"):
        try:
            ref = int(parts[1][3:])
        except ValueError:
            pass
    new = ensure_user(message.from_user, ref)
    u = user_row(message.from_user.id)
    await message.answer(
        f"{BOT_NAME}\n\nস্বাগতম, {message.from_user.first_name}!\n"
        f"💰 ব্যালেন্স: ৳{money(u['balance'])}\n\n"
        "কমান্ড:\n/balance - ব্যালেন্স\n/tasks - কাজ দেখুন\n"
        "/submit - কাজের প্রমাণ জমা\n/daily - দৈনিক বোনাস\n"
        "/referrals - রেফারেল লিংক\n/withdraw - টাকা তোলার আবেদন\n/help - সাহায্য"
    )

async def balance(message: Message):
    ensure_user(message.from_user)
    u = user_row(message.from_user.id)
    await message.answer(f"💰 আপনার ব্যালেন্স: ৳{money(u['balance'])}")

async def daily(message: Message):
    ensure_user(message.from_user)
    today = date.today().isoformat()
    with db() as c:
        u = c.execute("SELECT last_daily FROM users WHERE user_id=?", (message.from_user.id,)).fetchone()
        if u["last_daily"] == today:
            await message.answer("আজকের বোনাস নেওয়া হয়েছে। আগামীকাল আবার চেষ্টা করুন।")
            return
        c.execute("UPDATE users SET balance=balance+?, last_daily=? WHERE user_id=?",
                  (DAILY_BONUS, today, message.from_user.id))
        c.execute("INSERT INTO ledger(user_id,amount,note,created_at) VALUES(?,?,?,?)",
                  (message.from_user.id, DAILY_BONUS, "Daily bonus", datetime.utcnow().isoformat()))
    await message.answer(f"🎁 দৈনিক বোনাস ৳{money(DAILY_BONUS)} যোগ হয়েছে!")

async def referrals(message: Message, bot: Bot):
    ensure_user(message.from_user)
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start=ref{message.from_user.id}"
    with db() as c:
        count = c.execute("SELECT COUNT(*) n FROM users WHERE referred_by=?", (message.from_user.id,)).fetchone()["n"]
    await message.answer(f"👥 আপনার রেফারেল: {count}\nপ্রতি নতুন রেফারেলে ৳{money(REFERRAL_BONUS)}\n\nআপনার লিংক:\n{link}")

async def tasks(message: Message):
    ensure_user(message.from_user)
    with db() as c:
        rows = c.execute("SELECT * FROM tasks WHERE active=1 ORDER BY task_id").fetchall()
    if not rows:
        await message.answer("এখন কোনো কাজ চালু নেই। পরে আবার দেখুন।")
        return
    out = ["📋 চলমান কাজ:"]
    for t in rows:
        out.append(f"\n#{t['task_id']} — {t['title']}\nপুরস্কার: ৳{money(t['reward'])}\n{t['details']}")
    out.append("\nকাজ শেষ হলে /submit লিখে প্রমাণ জমা দিন।")
    await message.answer("\n".join(out))

async def submit_cmd(message: Message, state: FSMContext):
    ensure_user(message.from_user)
    await state.set_state(Form.proof)
    await message.answer("কাজের ID এবং প্রমাণ একসাথে পাঠান। উদাহরণ:\n1 | কাজ সম্পন্নের স্ক্রিনশট/লিংক/বর্ণনা")

async def proof_received(message: Message, state: FSMContext, bot: Bot):
    raw = (message.text or "").strip()
    try:
        task_id_text, proof = raw.split("|", 1)
        task_id = int(task_id_text.strip())
        proof = proof.strip()
    except Exception:
        await message.answer("ফরম্যাট ঠিক হয়নি। এভাবে পাঠান: 1 | আপনার প্রমাণ")
        return
    with db() as c:
        t = c.execute("SELECT * FROM tasks WHERE task_id=? AND active=1", (task_id,)).fetchone()
        if not t:
            await message.answer("এই কাজের ID পাওয়া যায়নি বা কাজটি বন্ধ। /tasks দেখুন।")
            return
        cur = c.execute("INSERT INTO submissions(user_id,task_id,proof,created_at) VALUES(?,?,?,?)",
                        (message.from_user.id, task_id, proof, datetime.utcnow().isoformat()))
        sid = cur.lastrowid
    await state.clear()
    await message.answer(f"✅ প্রমাণ জমা হয়েছে। Submission ID: {sid}\nঅ্যাডমিন যাচাই করবেন।")
    try:
        await bot.send_message(ADMIN_ID, f"নতুন কাজ জমা\nID: {sid}\nUser: {message.from_user.id}\nTask: {task_id}\nপ্রমাণ: {proof}\n\nApprove: /approve {sid}\nReject: /reject {sid}")
    except Exception:
        log.exception("Could not notify admin")

async def withdraw_cmd(message: Message, state: FSMContext):
    ensure_user(message.from_user)
    await state.set_state(Form.withdraw_amount)
    await message.answer(f"কত টাকা তুলতে চান? সর্বনিম্ন ৳{money(MIN_WITHDRAWAL)}। শুধু পরিমাণ লিখুন।")

async def withdraw_amount(message: Message, state: FSMContext):
    try:
        amount = float((message.text or "").strip())
        if amount < MIN_WITHDRAWAL or amount <= 0:
            raise ValueError()
    except ValueError:
        await message.answer(f"সঠিক পরিমাণ লিখুন। সর্বনিম্ন ৳{money(MIN_WITHDRAWAL)}।")
        return
    u = user_row(message.from_user.id)
    if not u or u["balance"] < amount:
        await message.answer(f"পর্যাপ্ত ব্যালেন্স নেই। আপনার ব্যালেন্স ৳{money(u['balance'] if u else 0)}")
        await state.clear()
        return
    await state.update_data(amount=amount)
    await state.set_state(Form.withdraw_info)
    await message.answer("পেমেন্টের মাধ্যম ও প্রাপকের তথ্য লিখুন। অপ্রয়োজনীয় গোপন তথ্য দেবেন না।")

async def withdraw_info(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    amount = float(data["amount"])
    uid = message.from_user.id
    with db() as c:
        u = c.execute("SELECT balance FROM users WHERE user_id=?", (uid,)).fetchone()
        if not u or u["balance"] < amount:
            await message.answer("ব্যালেন্স পরিবর্তিত হয়েছে; আবেদন করা যায়নি।")
            await state.clear()
            return
        c.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (amount, uid))
        cur = c.execute("INSERT INTO withdrawals(user_id,amount,payout_info,created_at) VALUES(?,?,?,?)",
                        (uid, amount, (message.text or "")[:1000], datetime.utcnow().isoformat()))
        wid = cur.lastrowid
        c.execute("INSERT INTO ledger(user_id,amount,note,created_at) VALUES(?,?,?,?)",
                  (uid, -amount, f"Withdrawal request #{wid}", datetime.utcnow().isoformat()))
    await state.clear()
    await message.answer(f"✅ উইথড্র আবেদন জমা হয়েছে। ID: {wid}\nঅ্যাডমিন যাচাই করবেন।")
    await bot.send_message(ADMIN_ID, f"উইথড্র আবেদন #{wid}\nUser: {uid}\nAmount: ৳{money(amount)}\nপেমেন্ট তথ্য: {message.text}\n\nPaid: /paid {wid}\nReject/refund: /refund {wid}")

async def help_cmd(message: Message):
    await message.answer("সহায়তা: /tasks দিয়ে কাজ দেখুন, /submit দিয়ে প্রমাণ পাঠান, /daily দিয়ে বোনাস নিন, /withdraw দিয়ে আবেদন করুন। অ্যাডমিনের সিদ্ধান্ত চূড়ান্ত।")

async def admin_help(message: Message):
    if not await is_admin(message): return
    await message.answer("অ্যাডমিন কমান্ড:\n/addtask - নতুন কাজ যোগ\n/approve ID - কাজ অনুমোদন\n/reject ID - কাজ বাতিল\n/pending - অপেক্ষমাণ কাজ\n/addbalance - ব্যালেন্স যোগ\n/pendingwithdraw - উইথড্র তালিকা\n/paid ID - উইথড্র পরিশোধ হয়েছে\n/refund ID - উইথড্র বাতিল ও টাকা ফেরত\n/stats - পরিসংখ্যান")

async def addtask_start(message: Message, state: FSMContext):
    if not await is_admin(message): return
    await state.set_state(Form.add_task_title)
    await message.answer("কাজের শিরোনাম লিখুন:")

async def addtask_title(message: Message, state: FSMContext):
    await state.update_data(title=(message.text or "")[:150])
    await state.set_state(Form.add_task_details)
    await message.answer("কাজের নির্দেশনা লিখুন:")

async def addtask_details(message: Message, state: FSMContext):
    await state.update_data(details=(message.text or "")[:1500])
    await state.set_state(Form.add_task_reward)
    await message.answer("পুরস্কারের পরিমাণ লিখুন (টাকা):")

async def addtask_reward(message: Message, state: FSMContext):
    try:
        reward = float((message.text or "").strip())
        if reward <= 0: raise ValueError()
    except ValueError:
        await message.answer("সঠিক ধনাত্মক পরিমাণ লিখুন:")
        return
    data = await state.get_data()
    with db() as c:
        cur = c.execute("INSERT INTO tasks(title,details,reward) VALUES(?,?,?)",
                        (data["title"], data["details"], reward))
        tid = cur.lastrowid
    await state.clear()
    await message.answer(f"কাজ #{tid} যোগ হয়েছে।")

async def pending(message: Message):
    if not await is_admin(message): return
    with db() as c:
        rows = c.execute("SELECT s.*,t.title FROM submissions s JOIN tasks t ON t.task_id=s.task_id WHERE s.status='pending' ORDER BY s.submission_id").fetchall()
    if not rows:
        await message.answer("কোনো pending কাজ নেই।")
        return
    for r in rows:
        await message.answer(f"Submission #{r['submission_id']}\nUser: {r['user_id']}\nTask: {r['title']} (#{r['task_id']})\nProof: {r['proof']}\n/approve {r['submission_id']} অথবা /reject {r['submission_id']}")

async def approve(message: Message):
    if not await is_admin(message): return
    try: sid = int(message.text.split()[1])
    except Exception:
        await message.answer("ব্যবহার: /approve ID"); return
    with db() as c:
        s = c.execute("SELECT s.*,t.reward FROM submissions s JOIN tasks t ON t.task_id=s.task_id WHERE s.submission_id=?", (sid,)).fetchone()
        if not s or s["status"] != "pending":
            await message.answer("Submission পাওয়া যায়নি বা আগেই নিষ্পত্তি হয়েছে।"); return
        c.execute("UPDATE submissions SET status='approved' WHERE submission_id=?", (sid,))
        c.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (s["reward"], s["user_id"]))
        c.execute("INSERT INTO ledger(user_id,amount,note,created_at) VALUES(?,?,?,?)",
                  (s["user_id"], s["reward"], f"Task approved #{sid}", datetime.utcnow().isoformat()))
    await message.answer(f"Submission #{sid} অনুমোদিত। ৳{money(s['reward'])} যোগ হয়েছে।")

async def reject(message: Message, bot: Bot):
    if not await is_admin(message): return
    try: sid = int(message.text.split()[1])
    except Exception:
        await message.answer("ব্যবহার: /reject ID"); return
    with db() as c:
        s = c.execute("SELECT * FROM submissions WHERE submission_id=?", (sid,)).fetchone()
        if not s or s["status"] != "pending":
            await message.answer("Submission পাওয়া যায়নি বা আগেই নিষ্পত্তি হয়েছে।"); return
        c.execute("UPDATE submissions SET status='rejected' WHERE submission_id=?", (sid,))
    await message.answer(f"Submission #{sid} বাতিল হয়েছে।")

async def addbalance_start(message: Message, state: FSMContext):
    if not await is_admin(message): return
    await state.set_state(Form.add_balance_user)
    await message.answer("যে ইউজারের ব্যালেন্স যোগ করবেন তার Telegram numeric ID লিখুন:")

async def addbalance_user(message: Message, state: FSMContext):
    try: uid = int((message.text or "").strip())
    except ValueError:
        await message.answer("শুধু numeric ID লিখুন:"); return
    if not user_row(uid):
        await message.answer("এই ইউজার এখনো বট চালু করেননি। আবার ID দিন:"); return
    await state.update_data(uid=uid)
    await state.set_state(Form.add_balance_amount)
    await message.answer("কত টাকা যোগ করবেন?")

async def addbalance_amount(message: Message, state: FSMContext, bot: Bot):
    try:
        amount = float((message.text or "").strip())
        if amount <= 0: raise ValueError()
    except ValueError:
        await message.answer("সঠিক ধনাত্মক পরিমাণ লিখুন:"); return
    data = await state.get_data()
    with db() as c:
        c.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (amount, data["uid"]))
        c.execute("INSERT INTO ledger(user_id,amount,note,created_at) VALUES(?,?,?,?)",
                  (data["uid"], amount, "Admin credit", datetime.utcnow().isoformat()))
    await state.clear()
    await message.answer(f"User {data['uid']} এর ব্যালেন্সে ৳{money(amount)} যোগ হয়েছে।")
    try: await bot.send_message(data["uid"], f"অ্যাডমিন আপনার ব্যালেন্সে ৳{money(amount)} যোগ করেছেন।")
    except Exception: pass

async def pendingwithdraw(message: Message):
    if not await is_admin(message): return
    with db() as c:
        rows = c.execute("SELECT * FROM withdrawals WHERE status='pending' ORDER BY withdrawal_id").fetchall()
    if not rows:
        await message.answer("কোনো pending withdrawal নেই।"); return
    for r in rows:
        await message.answer(f"Withdrawal #{r['withdrawal_id']}\nUser: {r['user_id']}\nAmount: ৳{money(r['amount'])}\nInfo: {r['payout_info']}\n/paid {r['withdrawal_id']} অথবা /refund {r['withdrawal_id']}")

async def paid(message: Message):
    if not await is_admin(message): return
    try: wid = int(message.text.split()[1])
    except Exception:
        await message.answer("ব্যবহার: /paid ID"); return
    with db() as c:
        r = c.execute("SELECT * FROM withdrawals WHERE withdrawal_id=?", (wid,)).fetchone()
        if not r or r["status"] != "pending":
            await message.answer("আবেদন পাওয়া যায়নি বা নিষ্পত্তি হয়েছে।"); return
        c.execute("UPDATE withdrawals SET status='paid' WHERE withdrawal_id=?", (wid,))
    await message.answer(f"Withdrawal #{wid} paid হিসেবে চিহ্নিত হয়েছে।")

async def refund(message: Message):
    if not await is_admin(message): return
    try: wid = int(message.text.split()[1])
    except Exception:
        await message.answer("ব্যবহার: /refund ID"); return
    with db() as c:
        r = c.execute("SELECT * FROM withdrawals WHERE withdrawal_id=?", (wid,)).fetchone()
        if not r or r["status"] != "pending":
            await message.answer("আবেদন পাওয়া যায়নি বা নিষ্পত্তি হয়েছে।"); return
        c.execute("UPDATE withdrawals SET status='refunded' WHERE withdrawal_id=?", (wid,))
        c.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (r["amount"], r["user_id"]))
        c.execute("INSERT INTO ledger(user_id,amount,note,created_at) VALUES(?,?,?,?)",
                  (r["user_id"], r["amount"], f"Withdrawal refund #{wid}", datetime.utcnow().isoformat()))
    await message.answer(f"Withdrawal #{wid} বাতিল; টাকা ফেরত দেওয়া হয়েছে।")

async def stats(message: Message):
    if not await is_admin(message): return
    with db() as c:
        users = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        tasks_count = c.execute("SELECT COUNT(*) n FROM tasks WHERE active=1").fetchone()["n"]
        pending_s = c.execute("SELECT COUNT(*) n FROM submissions WHERE status='pending'").fetchone()["n"]
        pending_w = c.execute("SELECT COUNT(*) n FROM withdrawals WHERE status='pending'").fetchone()["n"]
        total = c.execute("SELECT COALESCE(SUM(balance),0) s FROM users").fetchone()["s"]
    await message.answer(f"📊 Stats\nUsers: {users}\nActive tasks: {tasks_count}\nPending submissions: {pending_s}\nPending withdrawals: {pending_w}\nTotal user balances: ৳{money(total)}")

async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing. Set it in your hosting secrets.")
    init_db()
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.register(start, CommandStart())
    dp.message.register(balance, Command("balance"))
    dp.message.register(daily, Command("daily"))
    dp.message.register(referrals, Command("referrals"))
    dp.message.register(tasks, Command("tasks"))
    dp.message.register(submit_cmd, Command("submit"))
    dp.message.register(withdraw_cmd, Command("withdraw"))
    dp.message.register(help_cmd, Command("help"))
    dp.message.register(admin_help, Command("admin"))
    dp.message.register(addtask_start, Command("addtask"))
    dp.message.register(pending, Command("pending"))
    dp.message.register(approve, Command("approve"))
    dp.message.register(reject, Command("reject"))
    dp.message.register(addbalance_start, Command("addbalance"))
    dp.message.register(pendingwithdraw, Command("pendingwithdraw"))
    dp.message.register(paid, Command("paid"))
    dp.message.register(refund, Command("refund"))
    dp.message.register(stats, Command("stats"))
    dp.message.register(proof_received, Form.proof)
    dp.message.register(withdraw_amount, Form.withdraw_amount)
    dp.message.register(withdraw_info, Form.withdraw_info)
    dp.message.register(addtask_title, Form.add_task_title)
    dp.message.register(addtask_details, Form.add_task_details)
    dp.message.register(addtask_reward, Form.add_task_reward)
    dp.message.register(addbalance_user, Form.add_balance_user)
    dp.message.register(addbalance_amount, Form.add_balance_amount)
    log.info("Starting %s", BOT_NAME)
    await dp.start_polling(bot)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
