from random import choice, randrange
import os
import re
import sys

from dotenv import load_dotenv
from telegram import (BotCommand, ForceReply, InlineKeyboardButton, InlineKeyboardMarkup,
                      KeyboardButton, Message, ReplyKeyboardMarkup, Update)
from telegram.constants import ChatType
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes,
                          MessageHandler, filters)

from places import (CATEGORIES, LOOKUP_ERRORS, describe_origin, format_suggestion, location_origin,
                    maps_url, parse_request, search, town_origin, towns)

load_dotenv()
for key in ('Bot_Token', 'GEOAPIFY_API_KEY'):
    if not os.getenv(key):
        raise SystemExit(f'Missing {key} in .env')

CATEGORY_LABELS = {'parks': '🌳 Parks', 'malls': '🛍 Malls', 'food': '🍜 Food'}
assert CATEGORY_LABELS.keys() == CATEGORIES.keys()

# Telegram only allows the share-location button in private chats
LOCATION_KEYBOARD = ReplyKeyboardMarkup([[KeyboardButton('📍 Share my location', request_location=True)]],
                                        resize_keyboard=True, is_persistent=True)

UNKNOWN_TOWN = 'I don\'t know that town 🤔 Check /towns for the list, or /help for how to use me.'

MAX_CACHED_RESULTS = 20  # Per chat, for "Another one"


def is_private(update: Update) -> bool:
    return update.effective_chat.type == ChatType.PRIVATE


def replied_to_bot(message: Message, context: ContextTypes.DEFAULT_TYPE) -> bool:
    replied = message.reply_to_message
    return bool(replied and replied.from_user and replied.from_user.id == context.bot.id)


def category_keyboard(origin: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(label, callback_data=f'cat|{cat}|{origin}') for cat, label in CATEGORY_LABELS.items()],
        [InlineKeyboardButton('🎲 Surprise me', callback_data=f'cat|surprise|{origin}')],
    ])


def suggestion_keyboard(place: dict, category: str, origin: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton('🔁 Another one', callback_data=f'more|{category}|{origin}'),
        InlineKeyboardButton('🗺 Open in Maps', url=maps_url(place)),
    ]])


def pick(places: list[dict], category: str, origin: str) -> tuple[str, InlineKeyboardMarkup]:
    """Remove a random place from places and return its message and buttons."""
    place = places.pop(randrange(len(places)))
    return format_suggestion(place, origin), suggestion_keyboard(place, category, origin)


async def new_suggestion(origin: str, category: str) -> tuple[str, InlineKeyboardMarkup | None, list[dict]]:
    """Look up places and return (message, buttons, places not shown yet)."""
    try:
        category, places = await search(origin, category)
    except LOOKUP_ERRORS as e:
        # Don't log str(e): httpx errors include the request URL, which contains the API key
        print(f'Place lookup failed for {origin} / {category}: {type(e).__name__}')
        return 'Sorry, I couldn\'t look up places right now. Please try again in a bit!', None, []

    if not places:
        what = category if category in CATEGORIES else 'spots'
        return f'I couldn\'t find any {what} around {describe_origin(origin)}. Try another category or town!', None, []

    return *pick(places, category, origin), places


def remember(context: ContextTypes.DEFAULT_TYPE, message_id: int, places: list[dict]) -> None:
    cache = context.chat_data.setdefault('results', {})
    cache[message_id] = places
    while len(cache) > MAX_CACHED_RESULTS:
        cache.pop(next(iter(cache)))  # Drop the oldest


async def reply_with_suggestion(update: Update, context: ContextTypes.DEFAULT_TYPE, origin: str, category: str):
    text, keyboard, rest = await new_suggestion(origin, category)
    sent = await update.message.reply_text(text, reply_markup=keyboard)
    remember(context, sent.message_id, rest)


async def ask_category(update: Update, origin: str, intro: str):
    await update.message.reply_text(f'{intro} What are you in the mood for?', reply_markup=category_keyboard(origin))


#Commands
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('Hello! Looking for somewhere to lepak? 🌴')
    await lepak_command(update, context)


async def lepak_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if is_private(update):
        await update.message.reply_text('Tap 📍 Share my location below, or type a town name (e.g. Bugis).',
                                        reply_markup=LOCATION_KEYBOARD)
    else:
        # Replies to the bot's own message reach it in groups, so ask for one
        await update.message.reply_text(
            'Where are we lepak-ing? Reply to this message with a town name (e.g. Bugis) '
            'or a 📍 location (📎 → Location on your phone).',
            reply_markup=ForceReply(selective=True, input_field_placeholder='Town, e.g. Bugis'),
            do_quote=True)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        '🌴 I find chill spots around Singapore: parks, malls and food.\n'
        '\n'
        '👤 In a private chat with me\n'
        '• Tap 📍 Share my location, or type a town (e.g. bugis)\n'
        '• Pick a category, then tap 🔁 Another one for more ideas\n'
        '• Shortcut: town + category, e.g. bugis food\n'
        '\n'
        '👥 In a group\n'
        '• Type /lepak, then reply to my message with a town, or a 📍 location '
        '(📎 → Location on your phone)\n'
        f'• Or mention me: @{context.bot.username} bugis food\n'
        '• Anyone in the group can tap the buttons\n'
        '\n'
        'Commands\n'
        '/lepak – find a spot\n'
        '/towns – browse all towns\n'
        '/random – a spot in a random town\n'
        '/help – show this message')


async def towns_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    buttons = [InlineKeyboardButton(town, callback_data=f'town|{town.lower()}') for town in towns]
    keyboard = [buttons[i:i+2] for i in range(0, len(buttons), 2)]
    await update.message.reply_text('Pick a town:', reply_markup=InlineKeyboardMarkup(keyboard))


async def random_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply_with_suggestion(update, context, town_origin(choice(towns).lower()), 'surprise')


#Messages
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    text = message.text
    mentioned = False

    # In groups, only react when someone talks to the bot
    if not is_private(update):
        mention = f'@{context.bot.username}'
        mentioned = mention.lower() in text.lower()
        if not (mentioned or replied_to_bot(message, context)):
            return
        text = re.sub(re.escape(mention), '', text, flags=re.IGNORECASE).strip()
        if mentioned and not text:
            await lepak_command(update, context)
            return

    print(f'Request in {message.chat.type}: "{text}"')
    town, category = parse_request(text)

    if not town:
        # Stay quiet on group replies that aren't town names, e.g. "lol nice" under a suggestion
        if is_private(update) or mentioned:
            await message.reply_text(UNKNOWN_TOWN)
        return

    if category:
        await reply_with_suggestion(update, context, town_origin(town), category)
    else:
        await ask_category(update, town_origin(town), f'{town.title()} it is!')


async def handle_location(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    # In groups, only locations sent as a reply to the bot are meant for it
    if not is_private(update) and not replied_to_bot(message, context):
        return

    print(f'Location request in {message.chat.type}')
    origin = location_origin(message.location.latitude, message.location.longitude)
    await ask_category(update, origin, 'Got your location!')


#Buttons
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action, *args = query.data.split('|')

    if action == 'town':
        town = args[0]
        await query.edit_message_text(f'{town.title()} it is! What are you in the mood for?',
                                      reply_markup=category_keyboard(town_origin(town)))

    elif action == 'cat':
        category, origin = args
        text, keyboard, rest = await new_suggestion(origin, category)
        await query.edit_message_text(text, reply_markup=keyboard)
        remember(context, query.message.message_id, rest)

    elif action == 'more':
        category, origin = args
        rest = context.chat_data.get('results', {}).get(query.message.message_id)
        if rest:
            text, keyboard = pick(rest, category, origin)
        else:  # Shown everything, or the bot restarted: look up again
            text, keyboard, rest = await new_suggestion(origin, category)
            remember(context, query.message.message_id, rest)
        await query.edit_message_text(text, reply_markup=keyboard)


async def error(update: Update, context: ContextTypes.DEFAULT_TYPE):
    print(f'Update {update} caused error {context.error!r}')


async def set_commands(app: Application):
    # Keeps Telegram's command menu in sync with the code
    await app.bot.set_my_commands([
        BotCommand('lepak', 'Find a spot to lepak'),
        BotCommand('towns', 'Browse all towns'),
        BotCommand('random', 'A spot in a random town'),
        BotCommand('help', 'How to use me in private chats and groups'),
    ])


if __name__ == '__main__':
    # Emoji in logged messages would crash prints when output goes to a file on Windows
    sys.stdout.reconfigure(encoding='utf-8')
    print('Starting bot...')
    app = Application.builder().token(os.environ['Bot_Token']).post_init(set_commands).build()

    #Commands
    app.add_handler(CommandHandler('start', start_command))
    app.add_handler(CommandHandler('lepak', lepak_command))
    app.add_handler(CommandHandler('help', help_command))
    app.add_handler(CommandHandler('towns', towns_command))
    app.add_handler(CommandHandler('random', random_command))

    #Messages (new messages only; edits, e.g. live location updates, are ignored)
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & filters.LOCATION, handle_location))
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & filters.TEXT & ~filters.COMMAND, handle_text))

    #Buttons
    app.add_handler(CallbackQueryHandler(button_handler))

    #Errors
    app.add_error_handler(error)

    print('Polling....')
    app.run_polling()
