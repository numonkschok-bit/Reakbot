import os, asyncio, sqlite3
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
db.commit()

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

ALL_EMOJIS = [
"⭐","😘","👏","😇","😁","🤔","😍","🥰","😳","🙏","👌",
"🕊️","😴","🤡","😍","🐳","❤️‍🔥","💯","😈","⚡","🏆",
"❤️‍🩹","😴","🍓","😌","🍊","🎄","😇","😎","🫠","🥳",
"❤️","🔥","👍","👎","😂","🤣","😮","😢","😡","👏",
"🎉","🥰","🙈","🙉","🙊","🐶","👀","💔","💙","👻"
]

class AddBot(StatesGroup):
    wait_token = State()
    wait_emoji = State()
    wait_channel = State()

class AddMajburiy(StatesGroup):
    wait_channel = State()

def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Yangi Reaksiya Bot Qo'shish", callback_data="add_bot")],
        [InlineKeyboardButton(text="🤖 Botlarim", callback_data="my_bots")],
        [InlineKeyboardButton(text="📢 Majburiy Obuna Paneli", callback_data="majburiy_panel")],
    ])

def emoji_kb():
    rows = []
    for i in range(0, len(ALL_EMOJIS), 5):
        rows.append([InlineKeyboardButton(text=e, callback_data=f"emoji_{e}") for e in ALL_EMOJIS[i:i+5]])
    return InlineKeyboardMarkup(inline_keyboard=rows)

@dp.message(CommandStart())
async def start(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        await m.answer("⛔ Bu bot shaxsiy! Faqat egasi ishlata oladi!")
        return
    await m.answer("👋 Salom Admin!\nGlavniy Bot - Faqat Baza!", reply_markup=admin_kb())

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
    await m.answer(f"✅ @{me.username} topildi!\n\nEndi qaysi reaksiyani bossin? Tanlang:", reply_markup=emoji_kb())
    await state.set_state(AddBot.wait_emoji)

@dp.callback_query(StateFilter(AddBot.wait_emoji))
async def get_emoji(c: types.CallbackQuery, state: FSMContext):
    emoji = c.data.replace("emoji_", "")
    await state.update_data(emoji=emoji)
    await c.message.answer(f"Tanlandi: {emoji}\n\nEndi qaysi kanalda ishlasin? Kanal username ni yuboring:\nMasalan: @mening_kanalim")
    await state.set_state(AddBot.wait_channel)
    await c.answer()

@dp.message(StateFilter(AddBot.wait_channel))
async def get_channel(m: types.Message, state: FSMContext):
    if m.from_user.id != ADMIN_ID: return
    data = await state.get_data()
    channel = m.text.strip()
    cur.execute("INSERT INTO bots(token, emoji, channel) VALUES(?,?,?)", (data['token'], data['emoji'], channel))
    db.commit()
    await m.answer(f"✅ Tayyor!\n\n🤖 Bot: @{data['bot_name']}\n{data['emoji']} Reaksiya\n📢 Kanal: {channel}\n\nBot ishga tushdi!", reply_markup=admin_kb())
    await state.clear()
    asyncio.create_task(run_reaction_bot(data['token'], data['emoji'], channel))

@dp.callback_query(lambda c: c.data == "my_bots")
async def my_bots(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    cur.execute("SELECT emoji, channel FROM bots")
    rows = cur.fetchall()
    if not rows:
        await c.message.answer("Hozircha bot yo'q!")
    else:
        txt = "🤖 Botlarim:\n\n"
        for emoji, ch in rows:
            txt += f"{emoji} - {ch}\n"
        await c.message.answer(txt)
    await c.answer()

@dp.callback_query(lambda c: c.data == "majburiy_panel")
async def majburiy_panel(c: types.CallbackQuery):
    if c.from_user.id != ADMIN_ID: return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Majburiy Kanal Qo'shish", callback_data="maj_add")],
        [InlineKeyboardButton(text="📋 Ro'yxat", callback_data="maj_list")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back")]
    ])
    await c.message.answer("📢 Majburiy Obuna Paneli (Faqat Admin):", reply_markup=kb)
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
    cur.execute("SELECT channel FROM majburiy")
    rows = cur.fetchall()
    txt = "📋 Majburiy kanallar:\n" + "\n".join([r[0] for r in rows]) if rows else "Bo'sh!"
    await c.message.answer(txt)
    await c.answer()

async def run_reaction_bot(token, emoji, channel):
    try:
        b = Bot(token=token)
        d = Dispatcher()
        @d.channel_post()
        async def react(msg: types.Message):
            try:
                await b.set_message_reaction(
                    chat_id=msg.chat.id,
                    message_id=msg.message_id,
                    reaction=[types.ReactionTypeEmoji(emoji=emoji)]
                )
                print(f"{emoji} bosildi -> {msg.chat.title}")
            except Exception as e:
                print(f"Reaksiya xato: {e}")
        await d.start_polling(b)
    except Exception as e:
        print(f"Bot ishga tushmadi: {e}")

# --- WEB SERVICE UCHUN PORT ---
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
    print(f"Port {port} ochildi - Web Service tayyor!")

async def main():
    await keep_alive()
    cur.execute("SELECT token, emoji, channel FROM bots")
    for token, emoji, ch in cur.fetchall():
        asyncio.create_task(run_reaction_bot(token, emoji, ch))
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
