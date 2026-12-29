import os, asyncio, sqlite3, random
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiohttp import web

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

db = sqlite3.connect("bots.db")
cur = db.cursor()
cur.execute("CREATE TABLE IF NOT EXISTS bots(id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT, emoji TEXT, channel TEXT, username TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS majburiy(channel TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS blocked(channel TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS bot_users(user_id INTEGER, token TEXT, PRIMARY KEY(user_id, token))")
cur.execute("CREATE TABLE IF NOT EXISTS stats(key TEXT PRIMARY KEY, value INTEGER DEFAULT 0)")
db.commit()
try: cur.execute("ALTER TABLE bots ADD COLUMN username TEXT"); db.commit()
except: pass

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
BOT_TASKS = {}

ALL_EMOJIS = ["⭐","😘","👏","😇","😁","🤔","😍","🥰","😳","🙏","👌","🕊️","😴","🤡","🐳","❤️‍🔥","💯","😈","⚡","🏆","❤️‍🩹","🍓","😌","🍊","🎄","😎","🫠","🥳","❤️","🔥","👍","👎","😂","🤣","😮","😢","😡","🎉","🙈","🙉","🙊","🐶","👀","💔","💙","👻"]
RANDOM_EMOJIS = ["👏","🤔","😍","🥰","🙏","🕊️","😴","🤡","❤️‍🔥","💯","⚡","🏆","❤️‍🩹","🍓","😎","🫠","🥳","❤️","🔥","👍","👎","😂","🤣","😮","😢","😡","🎉","🙈","🙉","🙊","👀","💔","👻"]

def emoji_name(e):
    return {"RANDOM":"🎲 Aralash","AI":"🤖 AI"}.get(e, e)
def current_emoji(token):
    cur.execute("SELECT emoji FROM bots WHERE token=?", (token,)); r = cur.fetchone()
    return r[0] if r else "❤️"

class AddBot(StatesGroup):
    wait_token = State(); wait_emoji = State()
class EditEmoji(StatesGroup):
    wait_emoji = State()
class AddMajburiy(StatesGroup):
    wait_channel = State()
class AddBlocked(StatesGroup):
    wait_channel = State()

def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Yangi Reaksiya Bot Qo'shish", callback_data="add_bot", style="success")],
        [InlineKeyboardButton(text="🤖 Botlarim", callback_data="my_bots", style="primary")],
        [InlineKeyboardButton(text="📢 Majburiy Obuna Paneli", callback_data="majburiy_panel")],
        [InlineKeyboardButton(text="🚫 Kanal Bloklash", callback_data="block_panel", style="danger")],
        [InlineKeyboardButton(text="📊 Statistika", callback_data="statistika", style="success")],
    ])

def emoji_kb():
    rows = [[InlineKeyboardButton(text="🎲 Aralash (random)", callback_data="emoji_RANDOM", style="primary"),
             InlineKeyboardButton(text="🤖 AI (postga mos)", callback_data="emoji_AI", style="success")]]
    for i in range(0, len(ALL_EMOJIS), 5):
        rows.append([InlineKeyboardButton(text=e, callback_data=f"emoji_{e}") for e in ALL_EMOJIS[i:i+5]])
    return InlineKeyboardMarkup(inline_keyboard=rows)

@dp.message(CommandStart())
async def start(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        await m.answer("⛔ Bu bot shaxsiy! Faqat egasi ishlata oladi!")
        return
    await m.answer("👋 Salom Admin!\nGlavniy Bot - Faqat Baza!", reply_markup=admin_kb())

@dp.callback_query(lambda c: c.data == "back")
async def back(c: types.CallbackQuery):
    await c.message.answer("👋 Admin Panel:", reply_markup=admin_kb()); await c.answer()

@dp.callback_query(lambda c: c.data == "none")
async def none_btn(c: types.CallbackQuery):
    await c.answer()

@dp.callback_query(lambda c: c.data == "add_bot")
async def add_bot_start(c: types.CallbackQuery, state: FSMContext):
    if c.from_user.id != ADMIN_ID: return
    await c.message.answer("🔑 Yangi botning TOKEN ni yuboring:")
    await state.set_state(AddBot.wait_token); await c.answer()

@dp.message(StateFilter(AddBot.wait_token))
async def get_token(m: types.Message, state: FSMContext):
    if m.from_user.id != ADMIN_ID: return
    token = m.text.strip()
    cur.execute("SELECT id FROM bots WHERE token=?", (token,))
    if cur.fetchone():
        await m.answer("❌ Bu bot allaqachon qo'shilgan!"); return
    try:
        test_bot = Bot(token=token); me = await test_bot.get_me(); await test_bot.session.close()
    except:
        await m.answer("❌ Token noto'g'ri! Qaytadan yuboring:"); return
    await state.update_data(token=token, bot_name=me.username)
    await m.answer(f"✅ @{me.username} topildi!\n\nEndi reaksiyani tanla:", reply_markup=emoji_kb())
    await state.set_state(AddBot.wait_emoji)

@dp.callback_query(StateFilter(AddBot.wait_emoji))
async def get_emoji(c: types.CallbackQuery, state: FSMContext):
    emoji = c.data.replace("emoji_", "")
    data = await state.get_data(); await state.clear()
    cur.execute("INSERT INTO bots(token, emoji, channel, username) VALUES(?,?,?,?)",
                (data['token'], emoji, "ALL", data['bot_name'])); db.commit()
    await c.message.answer(f"✅ Tayyor!\n\n🤖 Bot: @{data['bot_name']}\n{emoji_name(emoji)} Reaksiya\n📢 Kanal: HAMMA KANALDA!", reply_markup=admin_kb())
    BOT_TASKS[data['token']] = asyncio.create_task(run_reaction_bot(data['token']))
    await c.answer()

@dp.callback_query(lambda c: c.data == "my_bots")
async def my_bots(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    cur.execute("SELECT id, emoji, username FROM bots"); rows = cur.fetchall()
    if not rows:
        await c.message.answer("Hozircha bot yo'q!")
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"{emoji_name(e)} @{u or id}", callback_data="none"),
             InlineKeyboardButton(text="✏️ Emoji", callback_data=f"edit_emoji_{id}"),
             InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"del_bot_{id}", style="danger")]
            for id, e, u in rows])
        await c.message.answer("🤖 Botlarim:", reply_markup=kb)
    await c.answer()

@dp.callback_query(lambda c: c.data.startswith("edit_emoji_"))
async def edit_emoji_start(c: types.CallbackQuery, state: FSMContext):
    if c.from_user.id != ADMIN_ID: return
    await state.update_data(bot_id=int(c.data.replace("edit_emoji_", "")))
    await state.set_state(EditEmoji.wait_emoji)
    await c.message.answer("✏️ Yangi reaksiyani tanla:", reply_markup=emoji_kb()); await c.answer()

@dp.callback_query(StateFilter(EditEmoji.wait_emoji))
async def edit_emoji_save(c: types.CallbackQuery, state: FSMContext):
    if c.from_user.id != ADMIN_ID: return
    emoji = c.data.replace("emoji_", "")
    data = await state.get_data(); await state.clear()
    cur.execute("UPDATE bots SET emoji=? WHERE id=?", (emoji, data['bot_id'])); db.commit()
    await c.message.answer(f"✅ Reaksiya: {emoji_name(emoji)}\nDarhol ishlaydi!", reply_markup=admin_kb())
    await c.answer()

@dp.callback_query(lambda c: c.data.startswith("del_bot_"))
async def del_bot(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    bot_id = int(c.data.replace("del_bot_", ""))
    cur.execute("SELECT token FROM bots WHERE id=?", (bot_id,)); row = cur.fetchone()
    if row and row[0] in BOT_TASKS:
        BOT_TASKS[row[0]].cancel(); del BOT_TASKS[row[0]]
    cur.execute("DELETE FROM bots WHERE id=?", (bot_id,)); db.commit()
    await c.message.answer("🗑 Bot o'chirildi, bolasi ham to'xtadi!"); await c.answer()

@dp.callback_query(lambda c: c.data == "majburiy_panel")
async def majburiy_panel(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Majburiy Kanal Qo'shish", callback_data="maj_add", style="success")],
        [InlineKeyboardButton(text="📋 Ro'yxat", callback_data="maj_list")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back")]])
    await c.message.answer("📢 Majburiy Obuna Paneli:\n⚠️ Glavniy bot kanalda admin bo'lishi kerak!", reply_markup=kb)
    await c.answer()

@dp.callback_query(lambda c: c.data == "maj_add")
async def maj_add_start(c: types.CallbackQuery, state: FSMContext):
    await c.message.answer("Majburiy kanal username ni yuboring:\nMasalan: @kanal")
    await state.set_state(AddMajburiy.wait_channel); await c.answer()

@dp.message(StateFilter(AddMajburiy.wait_channel))
async def maj_add_save(m: types.Message, state: FSMContext):
    if m.from_user.id != ADMIN_ID: return
    await state.clear()
    ch = m.text.strip()
    if not ch.startswith("@"): ch = "@" + ch
    cur.execute("SELECT channel FROM majburiy WHERE channel=?", (ch,))
    if cur.fetchone():
        await m.answer("❌ Allaqachon bor!"); return
    try:
        me = await bot.get_me()
        member = await bot.get_chat_member(chat_id=ch, user_id=me.id)
        if member.status not in ("administrator", "creator"):
            await m.answer(f"❌ Glavniy bot {ch} da admin emas! Avval admin qil."); return
    except:
        await m.answer(f"❌ {ch} topilmadi yoki glavniy bot admin emas!"); return
    cur.execute("INSERT INTO majburiy(channel) VALUES(?)", (ch,)); db.commit()
    await m.answer(f"✅ {ch} majburiy obunaga qo'shildi!")

@dp.callback_query(lambda c: c.data == "maj_list")
async def maj_list(c: types.CallbackQuery):
    cur.execute("SELECT rowid, channel FROM majburiy"); rows = cur.fetchall()
    if not rows:
        await c.message.answer("Bo'sh!")
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=ch, callback_data="none"),
             InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"del_maj_{rowid}", style="danger")]
            for rowid, ch in rows])
        await c.message.answer("📋 Majburiy kanallar:", reply_markup=kb)
    await c.answer()

@dp.callback_query(lambda c: c.data.startswith("del_maj_"))
async def del_maj(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    cur.execute("DELETE FROM majburiy WHERE rowid=?", (int(c.data.replace("del_maj_", "")),)); db.commit()
    await c.message.answer("🗑 Majburiy kanal o'chirildi!"); await c.answer()

@dp.callback_query(lambda c: c.data == "block_panel")
async def block_panel(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚫 Kanal Bloklash", callback_data="block_add", style="danger")],
        [InlineKeyboardButton(text="📋 Bloklanganlar", callback_data="block_list")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back")]])
    await c.message.answer("🚫 Bloklangan kanalda reaksiya bosilmaydi:", reply_markup=kb); await c.answer()

@dp.callback_query(lambda c: c.data == "block_add")
async def block_add_start(c: types.CallbackQuery, state: FSMContext):
    await c.message.answer("Bloklanadigan kanalni yubor:\nMasalan: @kanal")
    await state.set_state(AddBlocked.wait_channel); await c.answer()

@dp.message(StateFilter(AddBlocked.wait_channel))
async def block_add_save(m: types.Message, state: FSMContext):
    if m.from_user.id != ADMIN_ID: return
    await state.clear()
    cur.execute("INSERT INTO blocked(channel) VALUES(?)", (m.text.strip().lower(),)); db.commit()
    await m.answer(f"🚫 {m.text} bloklandi!")

@dp.callback_query(lambda c: c.data == "block_list")
async def block_list(c: types.CallbackQuery):
    cur.execute("SELECT rowid, channel FROM blocked"); rows = cur.fetchall()
    if not rows:
        await c.message.answer("Bloklangan kanal yo'q!")
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=ch, callback_data="none"),
             InlineKeyboardButton(text="✅ Blokdan chiqarish", callback_data=f"unblock_{rowid}", style="success")]
            for rowid, ch in rows])
        await c.message.answer("🚫 Bloklanganlar:", reply_markup=kb)
    await c.answer()

@dp.callback_query(lambda c: c.data.startswith("unblock_"))
async def unblock(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    cur.execute("DELETE FROM blocked WHERE rowid=?", (int(c.data.replace("unblock_", "")),)); db.commit()
    await c.message.answer("✅ Blokdan chiqarildi!"); await c.answer()

@dp.callback_query(lambda c: c.data == "statistika")
async def statistika(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    cur.execute("SELECT COUNT(*) FROM bots"); bots = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM majburiy"); maj = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM blocked"); blocked = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM bot_users"); users = cur.fetchone()[0]
    cur.execute("SELECT value FROM stats WHERE key='reactions'")
    row = cur.fetchone(); reactions = row[0] if row else 0
    await c.message.answer("📊 Statistika:\n\n"
        f"🤖 Reaksiya botlar: {bots} ta\n📢 Majburiy kanallar: {maj} ta\n🚫 Bloklangan: {blocked} ta\n"
        f"👤 /start bosganlar: {users} ta\n❤️ Reaksiyalar: {reactions} ta")
    await c.answer()

# Majburiyni GLAVNIY bot tekshiradi
async def check_majburiy(user_id):
    cur.execute("SELECT channel FROM majburiy")
    not_sub = []
    for (ch,) in cur.fetchall():
        try:
            member = await bot.get_chat_member(chat_id=ch, user_id=user_id)
            if member.status in ("left", "kicked"): not_sub.append(ch)
        except: not_sub.append(ch)
    return not_sub

def majburiy_kb(channels):
    rows = [[InlineKeyboardButton(text=f"📢 {ch}", url=f"https://t.me/{ch.replace('@','')}", style="primary")] for ch in channels]
    rows.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_sub", style="success")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def react_kb(username):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 Yo'riqnoma", callback_data="yoriqnoma", style="primary")],
        [InlineKeyboardButton(text="➕ Kanalga admin qilish", style="success",
            url=f"https://t.me/{username}?startchannel=true&admin=post_messages+edit_messages+delete_messages")]])

# ---------- 🤖 AI REAKSIYA ----------
async def ai_emoji(text):
    text = (text or "").strip()
    if GEMINI_API_KEY and text:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={GEMINI_API_KEY}"
            payload = {"contents": [{"parts": [{"text":
                "Quyidagi postga mos bitta reaksiya emoji tanla. Faqat emojining o'zini yoz, boshqa hech narsa yozma.\n"
                f"Tanlash mumkin: {' '.join(RANDOM_EMOJIS)}\nPost: {text[:500]}"}]}]}
            async with aiohttp.ClientSession() as s:
                async with s.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=15)) as r:
                    data = await r.json()
            answer = data["candidates"][0]["content"]["parts"][0]["text"]
            for e in RANDOM_EMOJIS:
                if e in answer: return e
        except Exception as ex:
            print(f"AI xato: {ex}")
    # Kalit bo'lmasa yoki post bo'sh bo'lsa, so'ziga qarab
    t = text.lower()
    rules = [(["kulgi","hazil"],"😂"), (["yutuq","g'alaba","chempion"],"🏆"),
             (["tabrik","tug'ilgan"],"🎉"), (["sevgi","yurak"],"❤️"),
             (["olov","zo'r","kuchli"],"🔥"), (["xafa","yig'i"],"😢"),
             (["rahmat","iltimos"],"🙏"), (["hayrat","voy"],"😮")]
    for words, e in rules:
        if any(w in t for w in words): return e
    return random.choice(RANDOM_EMOJIS)

async def run_reaction_bot(token):
    try:
        b = Bot(token=token); d = Dispatcher(); me = await b.get_me()
        cur.execute("UPDATE bots SET username=? WHERE token=?", (me.username, token)); db.commit()

        @d.message(CommandStart())
        async def react_start(msg: types.Message):
            cur.execute("INSERT OR IGNORE INTO bot_users(user_id, token) VALUES(?,?)", (msg.from_user.id, token)); db.commit()
            not_sub = await check_majburiy(msg.from_user.id)
            if not_sub:
                await msg.answer("❌ Avval kanallarga obuna bo'l:", reply_markup=majburiy_kb(not_sub))
            else:
                await msg.answer(f"✅ Salom! Men {emoji_name(current_emoji(token))} reaksiya botman", reply_markup=react_kb(me.username))

        @d.callback_query(lambda c: c.data == "check_sub")
        async def check_sub(c: types.CallbackQuery):
            if await check_majburiy(c.from_user.id):
                await c.answer("❌ Hali obuna bo'lmading!", show_alert=True)
            else:
                await c.message.answer(f"✅ Tayyor! Men {emoji_name(current_emoji(token))} reaksiya botman", reply_markup=react_kb(me.username))
            await c.answer()

        @d.callback_query(lambda c: c.data == "yoriqnoma")
        async def yoriqnoma(c: types.CallbackQuery):
            await c.message.answer("📖 Yo'riqnoma:\n\n1. Pastdagi tugmani bos\n2. Kanalni tanla\n3. Admin qilib tasdiqla\n"
                f"4. Post chiqarsang, men {emoji_name(current_emoji(token))} bosaman ✅", reply_markup=react_kb(me.username))
            await c.answer()

        @d.channel_post()
        async def react(msg: types.Message):
            username = f"@{msg.chat.username}".lower() if msg.chat.username else ""
            cur.execute("SELECT channel FROM blocked WHERE channel=? OR channel=?", (username, str(msg.chat.id)))
            if cur.fetchone():
                print(f"🚫 Bloklangan kanal: {msg.chat.title}"); return
            mode = current_emoji(token)
            if mode == "AI":
                tries = [await ai_emoji(msg.text or msg.caption or "")]
            elif mode == "RANDOM":
                tries = random.sample(RANDOM_EMOJIS, 3)
            else:
                tries = [mode]
            for e in tries:
                try:
                    await b.set_message_reaction(chat_id=msg.chat.id, message_id=msg.message_id,
                                                 reaction=[types.ReactionTypeEmoji(emoji=e)])
                    cur.execute("INSERT INTO stats(key, value) VALUES('reactions',1) ON CONFLICT(key) DO UPDATE SET value=value+1")
                    db.commit(); print(f"{e} bosildi -> {msg.chat.title}"); break
                except Exception as ex:
                    print(f"Reaksiya xato: {ex}")

        await d.start_polling(b)
    except Exception as e:
        print(f"Bot ishga tushmadi: {e}")

async def keep_alive():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="Bot ishlayapti!"))
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", 10000))).start()
    print("Port ochildi!")

async def main():
    await keep_alive()
    cur.execute("SELECT token FROM bots")
    for (token,) in cur.fetchall():
        BOT_TASKS[token] = asyncio.create_task(run_reaction_bot(token))
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
