import asyncio
import random
import string
import logging
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ForceReply
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters
from telethon import TelegramClient
from telethon.tl.functions.account import CheckUsernameRequest
from telethon.errors import SessionPasswordNeededError

# ==========================================
BOT_TOKEN = "8689238256:AAFN_cHbCIQmzWR8sxWT3rcF7qrs-Fs4go4"
API_ID = 37056208
API_HASH = "4b42b8f703652b38cbfa71a7ab9ffac6"
# ==========================================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

telethon_client = TelegramClient("session", API_ID, API_HASH, receive_updates=False)
active_searches: dict[int, asyncio.Task] = {}
user_templates: dict[int, str] = {}   # user_id -> шаблон
user_masks: dict[int, str] = {}       # user_id -> маска (напр. "red??")
waiting_mask: set[int] = set()        # user_id ожидающие ввода маски

VOWELS = "aeiou"
CONSONANTS = "bcdfghjklmnpqrstvwxyz"
TEMPLATES = ["CVCVC", "CCVCC", "CVCCV", "CCCVV", "VVCCC"]
PATTERN_MAP = {
    "CVCVC": [False, True, False, True, False],
    "CCVCC": [False, False, True, False, False],
    "CVCCV": [False, True, False, False, True],
    "CCCVV": [False, False, False, True, True],
    "VVCCC": [True, True, False, False, False],
}


def generate_username(template: str = None, mask: str = None) -> str:
    if mask:
        result = ""
        for ch in mask:
            if ch == "?":
                result += random.choice(string.ascii_lowercase)
            else:
                result += ch
        return result
    if template and template in PATTERN_MAP:
        pattern = PATTERN_MAP[template]
        return "".join(
            random.choice(VOWELS) if is_vowel else random.choice(CONSONANTS)
            for is_vowel in pattern
        )
    return "".join(random.choices(string.ascii_lowercase, k=5))


async def check_username(username: str) -> bool:
    try:
        result = await telethon_client(CheckUsernameRequest(username))
        print(f"@{username} — {'СВОБОДЕН ✅' if result else 'ЗАНЯТ'}")
        return result
    except Exception as e:
        print(f"@{username} — ОШИБКА: {type(e).__name__}: {e}")
        return False


def main_menu_keyboard(user_id: int):
    template = user_templates.get(user_id)
    mask = user_masks.get(user_id)
    if mask:
        label = f"🔍 Искать по маске ({mask})"
    elif template:
        label = f"🔍 Искать ({template})"
    else:
        label = "🔍 Искать (случайный)"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(label, callback_data="search")],
        [InlineKeyboardButton("🎛 Шаблон", callback_data="templates"),
         InlineKeyboardButton("⚛️ Фильтр", callback_data="filter")],
    ])


def templates_keyboard(selected: str = None):
    buttons = []
    for t in TEMPLATES:
        mark = "✅ " if t == selected else ""
        buttons.append([InlineKeyboardButton(f"{mark}{t}", callback_data=f"pick:{t}")])
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(buttons)


def filter_keyboard(mask: str = None):
    buttons = []
    if mask:
        buttons.append([InlineKeyboardButton(f"🔍 Поиск по маске ({mask})", callback_data="search_mask")])
    buttons.append([InlineKeyboardButton("✏️ Ввести маску", callback_data="enter_mask")])
    if mask:
        buttons.append([InlineKeyboardButton("🗑 Сбросить маску", callback_data="clear_mask")])
    buttons.append([InlineKeyboardButton("◀️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(buttons)


def search_again_keyboard(user_id: int):
    template = user_templates.get(user_id)
    mask = user_masks.get(user_id)
    if mask:
        label = f"🔍 Искать снова ({mask})"
    elif template:
        label = f"🔍 Искать снова ({template})"
    else:
        label = "🔍 Искать снова"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(label, callback_data="search")],
        [InlineKeyboardButton("🎛 Шаблон", callback_data="templates"),
         InlineKeyboardButton("⚛️ Фильтр", callback_data="filter")],
    ])


def main_menu_text():
    return (
        "👋 <b>Username Finder Bot</b>\n\n"
        "Генерирую случайные юзернеймы из 5 букв и проверяю доступность через MTProto.\n\n"
        "Нажми кнопку чтобы начать! 🚀"
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    await update.message.reply_text(
        main_menu_text(),
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(user_id),
    )


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    data = query.data

    if data == "back":
        waiting_mask.discard(user_id)
        await query.edit_message_text(
            main_menu_text(),
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(user_id),
        )
        return

    if data == "templates":
        user_masks.pop(user_id, None)  # сбрасываем маску при выборе шаблона
        selected = user_templates.get(user_id)
        await query.edit_message_text(
            "🎛 <b>Выбери шаблон юзернейма</b>\n\n"
            "<b>C</b> — согласная\n"
            "<b>V</b> — гласная\n\n"
            "Нажми на шаблон чтобы выбрать, затем ◀️ Назад для поиска.",
            parse_mode="HTML",
            reply_markup=templates_keyboard(selected),
        )
        return

    if data.startswith("pick:"):
        template = data.split(":")[1]
        user_templates[user_id] = template
        await query.edit_message_text(
            "🎛 <b>Выбери шаблон юзернейма</b>\n\n"
            "<b>C</b> — согласная\n"
            "<b>V</b> — гласная\n\n"
            f"Выбран: <b>{template}</b> ✅\n\n"
            "Нажми ◀️ Назад для поиска.",
            parse_mode="HTML",
            reply_markup=templates_keyboard(template),
        )
        return

    if data == "filter":
        user_templates.pop(user_id, None)  # сбрасываем шаблон при фильтре
        mask = user_masks.get(user_id)
        await query.edit_message_text(
            "⚛️ <b>Фильтр по маске</b>\n\n"
            "Введи маску юзернейма — используй <code>?</code> для случайных букв.\n\n"
            "Примеры:\n"
            "<code>red??</code> → redab, redxz...\n"
            "<code>??pro</code> → abpro, xypro...\n"
            "<code>a??b?</code> → axybz, amkbc...\n\n"
            "Маска должна быть ровно 5 символов.",
            parse_mode="HTML",
            reply_markup=filter_keyboard(mask),
        )
        return

    if data == "enter_mask":
        waiting_mask.add(user_id)
        await query.edit_message_text(
            "⚛️ <b>Введи маску</b>\n\n"
            "Напиши маску в чат (например <code>red??</code>).\n"
            "Используй <code>?</code> для случайных букв.\n"
            "Маска должна быть ровно 5 символов.",
            parse_mode="HTML",
        )
        return

    if data == "clear_mask":
        user_masks.pop(user_id, None)
        mask = user_masks.get(user_id)
        await query.edit_message_text(
            "⚛️ <b>Фильтр по маске</b>\n\n"
            "Введи маску юзернейма — используй <code>?</code> для случайных букв.\n\n"
            "Примеры:\n"
            "<code>red??</code> → redab, redxz...\n"
            "<code>??pro</code> → abpro, xypro...\n"
            "<code>a??b?</code> → axybz, amkbc...\n\n"
            "Маска должна быть ровно 5 символов.",
            parse_mode="HTML",
            reply_markup=filter_keyboard(mask),
        )
        return

    if data in ("search", "search_mask"):
        template = user_templates.get(user_id)
        mask = user_masks.get(user_id)

        if user_id in active_searches:
            active_searches[user_id].cancel()
            del active_searches[user_id]

        if mask:
            label = f"маске <b>{mask}</b>"
        elif template:
            label = f"шаблону <b>{template}</b>"
        else:
            label = "случайному"

        msg = await query.edit_message_text(
            f"⏳ <b>Начинаю поиск по {label}...</b>",
            parse_mode="HTML",
        )

        task = asyncio.create_task(
            search_loop(user_id, msg.chat_id, msg.message_id, context, template, mask)
        )
        active_searches[user_id] = task


async def mask_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    if user_id not in waiting_mask:
        return

    mask = update.message.text.strip().lower()

    if len(mask) != 5 or not all(c in string.ascii_lowercase + "?" for c in mask):
        await update.message.reply_text(
            "❌ Маска должна быть ровно 5 символов, только буквы и <code>?</code>.\n"
            "Попробуй снова:",
            parse_mode="HTML",
        )
        return

    waiting_mask.discard(user_id)
    user_masks[user_id] = mask
    user_templates.pop(user_id, None)

    await update.message.reply_text(
        f"✅ Маска <code>{mask}</code> применена!\n\n"
        "Нажми кнопку ниже для поиска.",
        parse_mode="HTML",
        reply_markup=filter_keyboard(mask),
    )


async def search_loop(
    user_id: int,
    chat_id: int,
    message_id: int,
    context: ContextTypes.DEFAULT_TYPE,
    template: str = None,
    mask: str = None,
):
    checked = 0
    last_checked = ""
    last_update_time = asyncio.get_event_loop().time()

    if mask:
        label = f"маске <b>{mask}</b>"
    elif template:
        label = f"шаблону <b>{template}</b>"
    else:
        label = "случайному"

    try:
        while True:
            username = generate_username(template, mask)
            is_free = await check_username(username)
            checked += 1
            last_checked = username

            now = asyncio.get_event_loop().time()
            if now - last_update_time >= 5:
                last_update_time = now
                try:
                    await context.bot.edit_message_text(
                        chat_id=chat_id,
                        message_id=message_id,
                        text=(
                            f"🔍 <b>Идёт поиск по {label}...</b>\n\n"
                            f"🔤 Последний: <code>@{last_checked}</code>\n"
                            f"📊 Проверено: <b>{checked}</b>"
                        ),
                        parse_mode="HTML",
                    )
                except Exception:
                    pass

            if is_free:
                await context.bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=(
                        f"✅ <b>Найден свободный юзернейм!</b>\n\n"
                        f"👤 <code>@{username}</code>\n\n"
                        f"📊 Проверено всего: <b>{checked}</b>\n\n"
                        f"Перейди в настройки Telegram и смени юзернейм, пока он свободен!"
                    ),
                    parse_mode="HTML",
                    reply_markup=search_again_keyboard(user_id),
                )
                print(f"\n🎉 НАЙДЕН: @{username} (проверено: {checked})\n")
                if user_id in active_searches:
                    del active_searches[user_id]
                return

            await asyncio.sleep(0.5)

    except asyncio.CancelledError:
        print(f"[INFO] Поиск для user {user_id} остановлен.")
    except Exception as e:
        logger.error(f"Ошибка в search_loop: {e}")
        try:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=f"❌ Произошла ошибка: {e}",
                parse_mode="HTML",
            )
        except Exception:
            pass


async def authorize():
    if os.path.exists("session.session"):
        await telethon_client.connect()
        if await telethon_client.is_user_authorized():
            logger.info("Сессия найдена, авторизация не нужна ✅")
            return
        logger.info("Сессия есть, но не авторизована. Повторная авторизация...")

    phone = input("Введи номер телефона (например +79991234567): ").strip()
    await telethon_client.connect()
    result = await telethon_client.send_code_request(phone)
    print("Код отправлен в Telegram!")
    code = input("Введи код из Telegram: ").strip()

    try:
        await telethon_client.sign_in(phone, code, phone_code_hash=result.phone_code_hash)
    except SessionPasswordNeededError:
        password = input("Введи пароль двухфакторной аутентификации: ").strip()
        await telethon_client.sign_in(password=password)

    print("Авторизация успешна! ✅")


async def post_init(application: Application):
    await authorize()
    logger.info("Telethon клиент готов ✅")


async def post_shutdown(application: Application):
    await telethon_client.disconnect()
    logger.info("Telethon клиент отключён.")


def main():
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, mask_input_handler))

    logger.info("Бот запущен 🚀")
    app.run_polling()


if __name__ == "__main__":
    main()