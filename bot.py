import os, asyncio, sqlite3, random
from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiohttp import web

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

db = sqlite3.connect("bots.db")
cur = db.cursor()
cur.execute("CREATE TABLE IF NOT EXISTS bots(id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT, emoji TEXT, channel TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS majburiy(channel TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS blocked(channel TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS bot_users(user_id INTEGER, token TEXT, PRIMARY KEY(user_id, token))")
cur.execute("CREATE TABLE IF NOT EXISTS stats(key TEXT PRIMARY KEY, value INTEGER DEFAULT 0)")
db.commit()

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
BOT_TASKS = {}

ALL_EMOJIS = [
"⭐","😘","👏","😇","😁","🤔","😍","🥰","😳","🙏","👌",
"🕊️","😴","🤡","🐳","❤️‍🔥","💯","😈","⚡","🏆",
"❤️‍🩹","🍓","😌","🍊","🎄","😎","🫠","🥳",
"❤️","🔥","👍","👎","😂","🤣","😮","😢","😡",
"🎉","🙈","🙉","🙊","🐶","👀","💔","💙","👻"
]

# Aralashda faqat Telegram reaksiya qilib qabul qiladiganlar
RANDOM_EMOJIS = [
"👏","🤔","😍","🥰","🙏","🕊️","😴","🤡","❤️‍🔥","💯","⚡","🏆",
"❤️‍🩹","🍓","😎","🫠","🥳","❤️","🔥","👍","👎","😂","🤣","😮",
"😢","😡","🎉","🙈","🙉","🙊","👀","💔","👻"
]

def emoji_name(e):
    return "🎲 Aralash" if e == "RANDOM" else e

def current_emoji(token):
    cur.execute("SELECT emoji FROM bots WHERE token=?", (token,))
    row = cur.fetchone()
    return row[0] if row else "❤️"

class AddBot(StatesGroup):
    wait_token = State()
    wait_emoji = State()

class EditEmoji(StatesGroup):
    wait_emoji = State()

class AddMajburiy(StatesGroup):
    wait_channel = State()

class AddBlocked(StatesGroup):
    wait_channel = State()

def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Yangi Reaksiya Bot Qo'shish", callback_data="add_bot")],
        [InlineKeyboardButton(text="🤖 Botlarim", callback_data="my_bots")],
        [InlineKeyboardButton(text="📢 Majburiy Obuna Paneli", callback_data="majburiy_panel")],
        [InlineKeyboardButton(text="🚫 Kanal Bloklash", callback_data="block_panel")],
        [InlineKeyboardButton(text="📊 Statistika", callback_data="statistika")],
    ])

def emoji_kb():
    rows = [[InlineKeyboardButton(text="🎲 Aralash (har postga random)", callback_data="emoji_RANDOM")]]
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
    await c.message.answer("👋 Admin Panel:", reply_markup=admin_kb())
    await c.answer()

@dp.callback_query(lambda c: c.data == "none")
async def none_btn(c: types.CallbackQuery):
    await c.answer()

@dp.callback_query(lambda c: c.data == "add_bot")
async def add_bot_start(c: types.CallbackQuery, state: FSMContext):
    if c.from_user.id != ADMIN_ID:
        await c.answer("⛔ Faqat admin!", show_alert=True)
        return
    await c.message.answer("🔑 Yangi botning TOKEN ni yuboring:")
    await state.set_state(AddBot.wait_token)
    await c.answer()

@dp.message(StateFilter(AddBot.wait_token))
async def get_token(m: types.Message, state: FSMContext):
    if m.from_user.id != ADMIN_ID: return
    token = m.text.strip()
    try:
        test_bot = Bot(token=token)
        me = await test_bot.get_me()
        await test_bot.session.close()
    except:
        await m.answer("❌ Token noto'g'ri! Qaytadan yuboring:")
        return
    await state.update_data(token=token, bot_name=me.username)
    await m.answer(f"✅ @{me.username} topildi!\n\nEndi reaksiyani tanla:", reply_markup=emoji_kb())
    await state.set_state(AddBot.wait_emoji)

@dp.callback_query(StateFilter(AddBot.wait_emoji))
async def get_emoji(c: types.CallbackQuery, state: FSMContext):
    emoji = c.data.replace("emoji_", "")
    data = await state.get_data()
    cur.execute("INSERT INTO bots(token, emoji, channel) VALUES(?,?,?)", (data['token'], emoji, "ALL"))
    db.commit()
    await c.message.answer(f"✅ Tayyor!\n\n🤖 Bot: @{data['bot_name']}\n{emoji_name(emoji)} Reaksiya\n📢 Kanal: HAMMA KANALDA!", reply_markup=admin_kb())
    await state.clear()
    BOT_TASKS[data['token']] = asyncio.create_task(run_reaction_bot(data['token']))
    await c.answer()

@dp.callback_query(lambda c: c.data == "my_bots")
async def my_bots(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    cur.execute("SELECT id, emoji FROM bots")
    rows = cur.fetchall()
    if not rows:
        await c.message.answer("Hozircha bot yo'q!")
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"{emoji_name(emoji)} Bot #{id}", callback_data="none"),
             InlineKeyboardButton(text="✏️ Emoji", callback_data=f"edit_emoji_{id}"),
             InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"del_bot_{id}")]
            for id, emoji in rows
        ])
        await c.message.answer("🤖 Botlarim:", reply_markup=kb)
    await c.answer()

@dp.callback_query(lambda c: c.data.startswith("edit_emoji_"))
async def edit_emoji_start(c: types.CallbackQuery, state: FSMContext):
    if c.from_user.id != ADMIN_ID: return
    bot_id = int(c.data.replace("edit_emoji_", ""))
    await state.update_data(bot_id=bot_id)
    await state.set_state(EditEmoji.wait_emoji)
    await c.message.answer(f"✏️ Bot #{bot_id} uchun yangi reaksiyani tanla:", reply_markup=emoji_kb())
    await c.answer()

@dp.callback_query(StateFilter(EditEmoji.wait_emoji))
async def edit_emoji_save(c: types.CallbackQuery, state: FSMContext):
    if c.from_user.id != ADMIN_ID: return
    emoji = c.data.replace("emoji_", "")
    data = await state.get_data()
    cur.execute("UPDATE bots SET emoji=? WHERE id=?", (emoji, data['bot_id']))
    db.commit()
    await state.clear()
    await c.message.answer(f"✅ Bot #{data['bot_id']} reaksiyasi: {emoji_name(emoji)}\nDarhol ishlaydi!", reply_markup=admin_kb())
    await c.answer()

@dp.callback_query(lambda c: c.data.startswith("del_bot_"))
async def del_bot(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    bot_id = int(c.data.replace("del_bot_", ""))
    cur.execute("SELECT token FROM bots WHERE id=?", (bot_id,))
    row = cur.fetchone()
    if row and row[0] in BOT_TASKS:
        BOT_TASKS[row[0]].cancel()
        del BOT_TASKS[row[0]]
    cur.execute("DELETE FROM bots WHERE id=?", (bot_id,))
    db.commit()
    await c.message.answer("🗑 Bot o'chirildi, bolasi ham to'xtadi!")
    await c.answer()

@dp.callback_query(lambda c: c.data == "majburiy_panel")
async def majburiy_panel(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Majburiy Kanal Qo'shish", callback_data="maj_add")],
        [InlineKeyboardButton(text="📋 Ro'yxat", callback_data="maj_list")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back")]
    ])
    await c.message.answer("📢 Majburiy Obuna Paneli:", reply_markup=kb)
    await c.answer()

@dp.callback_query(lambda c: c.data == "maj_add")
async def maj_add_start(c: types.CallbackQuery, state: FSMContext):
    await c.message.answer("Majburiy kanal username ni yuboring:\nMasalan: @kanal")
    await state.set_state(AddMajburiy.wait_channel)
    await c.answer()

@dp.message(StateFilter(AddMajburiy.wait_channel))
async def maj_add_save(m: types.Message, state: FSMContext):
    if m.from_user.id != ADMIN_ID: return
    cur.execute("INSERT INTO majburiy(channel) VALUES(?)", (m.text.strip(),))
    db.commit()
    await m.answer(f"✅ {m.text} majburiy obunaga qo'shildi!")
    await state.clear()

@dp.callback_query(lambda c: c.data == "maj_list")
async def maj_list(c: types.CallbackQuery):
    cur.execute("SELECT rowid, channel FROM majburiy")
    rows = cur.fetchall()
    if not rows:
        await c.message.answer("Bo'sh!")
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=ch, callback_data="none"),
             InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"del_maj_{rowid}")]
            for rowid, ch in rows
        ])
        await c.message.answer("📋 Majburiy kanallar:", reply_markup=kb)
    await c.answer()

@dp.callback_query(lambda c: c.data.startswith("del_maj_"))
async def del_maj(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    rowid = int(c.data.replace("del_maj_", ""))
    cur.execute("DELETE FROM majburiy WHERE rowid=?", (rowid,))
    db.commit()
    await c.message.answer("🗑 Majburiy kanal o'chirildi!")
    await c.answer()

@dp.callback_query(lambda c: c.data == "block_panel")
async def block_panel(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚫 Kanal Bloklash", callback_data="block_add")],
        [InlineKeyboardButton(text="📋 Bloklanganlar", callback_data="block_list")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back")]
    ])
    await c.message.answer("🚫 Bloklangan kanalda reaksiya bosilmaydi:", reply_markup=kb)
    await c.answer()

@dp.callback_query(lambda c: c.data == "block_add")
async def block_add_start(c: types.CallbackQuery, state: FSMContext):
    await c.message.answer("Bloklanadigan kanalni yubor:\nMasalan: @kanal")
    await state.set_state(AddBlocked.wait_channel)
    await c.answer()

@dp.message(StateFilter(AddBlocked.wait_channel))
async def block_add_save(m: types.Message, state: FSMContext):
    if m.from_user.id != ADMIN_ID: return
    cur.execute("INSERT INTO blocked(channel) VALUES(?)", (m.text.strip().lower(),))
    db.commit()
    await m.answer(f"🚫 {m.text} bloklandi!")
    await state.clear()

@dp.callback_query(lambda c: c.data == "block_list")
async def block_list(c: types.CallbackQuery):
    cur.execute("SELECT rowid, channel FROM blocked")
    rows = cur.fetchall()
    if not rows:
        await c.message.answer("Bloklangan kanal yo'q!")
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=ch, callback_data="none"),
             InlineKeyboardButton(text="✅ Blokdan chiqarish", callback_data=f"unblock_{rowid}")]
            for rowid, ch in rows
        ])
        await c.message.answer("🚫 Bloklanganlar:", reply_markup=kb)
    await c.answer()

@dp.callback_query(lambda c: c.data.startswith("unblock_"))
async def unblock(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    rowid = int(c.data.replace("unblock_", ""))
    cur.execute("DELETE FROM blocked WHERE rowid=?", (rowid,))
    db.commit()
    await c.message.answer("✅ Blokdan chiqarildi!")
    await c.answer()

@dp.callback_query(lambda c: c.data == "statistika")
async def statistika(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    cur.execute("SELECT COUNT(*) FROM bots"); bots = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM majburiy"); maj = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM blocked"); blocked = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM bot_users"); users = cur.fetchone()[0]
    cur.execute("SELECT value FROM stats WHERE key='reactions'")
    row = cur.fetchone(); reactions = row[0] if row else 0
    await c.message.answer(
        "📊 Statistika:\n\n"
        f"🤖 Reaksiya botlar: {bots} ta\n"
        f"📢 Majburiy kanallar: {maj} ta\n"
        f"🚫 Bloklangan kanallar: {blocked} ta\n"
        f"👤 /start bosganlar: {users} ta\n"
        f"❤️ Bosilgan reaksiyalar: {reactions} ta"
    )
    await c.answer()

# Majburiyni GLAVNIY bot tekshiradi, bolalar emas!
async def check_majburiy(user_id):
    cur.execute("SELECT channel FROM majburiy")
    channels = [r[0] for r in cur.fetchall()]
    not_sub = []
    for ch in channels:
        try:
            member = await bot.get_chat_member(chat_id=ch, user_id=user_id)
            if member.status in ("left", "kicked"):
                not_sub.append(ch)
        except:
            not_sub.append(ch)
    return not_sub

def majburiy_kb(channels):
    rows = [[InlineKeyboardButton(text=f"📢 {ch}", url=f"https://t.me/{ch.replace('@','')}")] for ch in channels]
    rows.append([InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def react_kb(username):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 Yo'riqnoma", callback_data="yoriqnoma")],
        [InlineKeyboardButton(text="➕ Kanalga admin qilish", url=f"https://t.me/{username}?startchannel=true&admin=post_messages+edit_messages+delete_messages")]
    ])

async def run_reaction_bot(token):
    try:
        b = Bot(token=token)
        d = Dispatcher()
        me = await b.get_me()

        @d.message(CommandStart())
        async def react_start(msg: types.Message):
            cur.execute("INSERT OR IGNORE INTO bot_users(user_id, token) VALUES(?,?)", (msg.from_user.id, token))
            db.commit()
            not_sub = await check_majburiy(msg.from_user.id)
            if not_sub:
                await msg.answer("❌ Avval kanallarga obuna bo'l:", reply_markup=majburiy_kb(not_sub))
            else:
                await msg.answer(f"✅ Salom! Men {emoji_name(current_emoji(token))} reaksiya botman", reply_markup=react_kb(me.username))

        @d.callback_query(lambda c: c.data == "check_sub")
        async def check_sub(c: types.CallbackQuery):
            not_sub = await check_majburiy(c.from_user.id)
            if not_sub:
                await c.answer("❌ Hali obuna bo'lmading!", show_alert=True)
            else:
                await c.message.answer(f"✅ Tayyor! Men {emoji_name(current_emoji(token))} reaksiya botman", reply_markup=react_kb(me.username))
            await c.answer()

        @d.callback_query(lambda c: c.data == "yoriqnoma")
        async def yoriqnoma(c: types.CallbackQuery):
            await c.message.answer(
                "📖 Yo'riqnoma:\n\n"
                "1. Pastdagi tugmani bos\n"
                "2. Kanalni tanla\n"
                "3. Admin qilib tasdiqla\n"
                f"4. Post chiqarsang, men {emoji_name(current_emoji(token))} bosaman ✅",
                reply_markup=react_kb(me.username)
            )
            await c.answer()

        @d.channel_post()
        async def react(msg: types.Message):
            username = f"@{msg.chat.username}".lower() if msg.chat.username else ""
            cur.execute("SELECT channel FROM blocked WHERE channel=? OR channel=?", (username, str(msg.chat.id)))
            if cur.fetchone():
                print(f"🚫 Bloklangan kanal: {msg.chat.title}")
                return
            emoji = current_emoji(token)
            # Aralash bo'lsa random, kanal qabul qilmasa boshqasini sinaydi
            tries = random.sample(RANDOM_EMOJIS, 3) if emoji == "RANDOM" else [emoji]
            for e in tries:
                try:
                    await b.set_message_reaction(chat_id=msg.chat.id, message_id=msg.message_id, reaction=[types.ReactionTypeEmoji(emoji=e)])
                    cur.execute("INSERT INTO stats(key, value) VALUES('reactions',1) ON CONFLICT(key) DO UPDATE SET value=value+1")
                    db.commit()
                    print(f"{e} bosildi -> {msg.chat.title}")
                    break
                except Exception as ex:
                    print(f"Reaksiya xato: {ex}")

        await d.start_polling(b)
    except Exception as e:
        print(f"Bot ishga tushmadi: {e}")

async def keep_alive():
    app = web.Application()
    async def hello(request):
        return web.Response(text="Bot ishlayapti!")
    app.router.add_get("/", hello)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"Port {port} ochildi!")

async def main():
    await keep_alive()
    cur.execute("SELECT token FROM bots")
    for (token,) in cur.fetchall():
        BOT_TASKS[token] = asyncio.create_task(run_reaction_bot(token))
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
