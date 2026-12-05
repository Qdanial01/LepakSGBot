# 📱LepakSGbot
A Telegram bot that recommends chill spots around Singapore based on town and category preferences, using live place data from Geoapify.

## 🛠️ Technology
- `Python`
- `BotFather`
- `JSON`
- `Geoapify Places API`

## 🚀 Features
- **Location-based recommendations** - share your location or name a town, pick a category with a tap, and get a spot (with distance and a Maps link when you shared your location)
- **Built for groups** - type `/lepak` in a group chat and anyone can pick a category or tap 🔁 *Another one*
- **Buttons, not typing** - categories, rerolls and the town list are all inline buttons
- **Live place data** - spots (parks, malls, food) are looked up from Geoapify's OpenStreetMap-based Places API instead of a hardcoded list
- **Flexible data-driven configuration** - towns and reply templates are defined in JSON files for easy modification
- **Works on Telegram** - users interact with the bot through commands and messages to get suggestions

## 🧠 The Process
My friends and I would constantly be faced with a dilemma on where we should hang out, so I  built LepakSGbot to help us and other friend groups discover nice chill spots around Singapore based on what kind of mood or area they’re in. Instead of hard-coding every possible reply, I structured the bot to load its data (towns, categories, reply templates) from JSON files. This makes it super easy to extend the list of towns or categories without touching the code logic. The spots themselves used to be a hand-written list; they now come from the Geoapify Places API, so every town gets real, up-to-date places without me maintaining them.

When a user shares a location or names a town, the bot asks for a category with inline buttons, looks up matching places around that spot, and sends back a recommendation with 🔁 *Another one* and 🗺 *Open in Maps* buttons. `places.py` handles town matching and the Geoapify lookups; `main.py` handles commands, messages (private and group), and button taps.

## 💬 Using the Bot
**In a private chat:** tap 📍 *Share my location* or type a town (e.g. `bugis`), then pick a category. Shortcut: `bugis food`.

**In a group:** type `/lepak`, then reply to the bot's message with a town or a location (📎 → Location on your phone). You can also mention the bot: `@LepakSG_Bot bugis food`. Anyone in the group can tap the buttons. In groups the bot only reacts to `/lepak`, mentions and replies to its own messages.

Commands: `/lepak`, `/towns`, `/random`, `/help`. Using a data-driven approach with JSON plus a bot registered via BotFather gave me simple, maintainable code and flexibility to expand later.

## 📦 Running the Project
If you wish to use the repository, use your own tokens. I am not providing LepakSG’s tokens.

1. Clone or download the repository
2. Make sure you have Python installed, then run: `pip install python-telegram-bot python-dotenv`
3. Register your bot with BotFather on Telegram.
4. Get a free API key from [Geoapify](https://www.geoapify.com/) (no credit card needed)
5. Create a `.env` file with both keys:
   ```
   Bot_Token=your-telegram-bot-token
   GEOAPIFY_API_KEY=your-geoapify-key
   ```
6. Run the bot: `python main.py`
7. Open Telegram, find your bot, and send a command or message to receive place recommendations

## 🖼️ Preview
![Image](https://github.com/user-attachments/assets/c3c4ffa0-1694-4993-b769-4565e958d3ca)
