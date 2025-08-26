from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from fastapi import FastAPI    
from fastapi import FastAPI, Request  # Make sure Request is imported
from telegram import Update           # Needed to parse the incoming Telegram updategit add .
import uvicorn                         # ✅ New
import threading                       # ✅ New

import requests
import datetime
import difflib
import openai
import nest_asyncio
import asyncio
import os
import logging
from dotenv import load_dotenv

# === LOGGING SETUP ===

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
# === FASTAPI APP ===

fastapi_app = FastAPI()

@fastapi_app.get("/")
def home():
    return {"status": "✅ Bot is alive!", "message": "Ping OK"}

@fastapi_app.post(f"/bot{TELEGRAM_BOT_TOKEN}")
async def telegram_webhook(req: Request):
    data = await req.json()
    update = Update.de_json(data, app.bot)  # 'app' must be defined earlier in your code
    await app.process_update(update)
    return {"ok": True}



# === LOAD ENVIRONMENT ===
load_dotenv()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
FOOTBALL_API_KEY = os.getenv("FOOTBALL_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
openai.api_key = OPENAI_API_KEY

API_BASE = 'https://v3.football.api-sports.io'
HEADERS = {"x-apisports-key": FOOTBALL_API_KEY}

# === PREMIUM USER ID LIST ===
PREMIUM_USERS = [123456789, 987654321]  # Replace with actual user IDs

# === CORE FUNCTIONS ===
def calculate_overround(odds):
    if not odds: return None
    try:
        total_inverse = sum(1 / o for o in odds if o > 0)
        return round(total_inverse * 100, 2)
    except Exception as e:
        logger.error(f"Error calculating overround: {e}")
        return None

def get_fixture_data(team1, team2):
    today = datetime.datetime.now().strftime('%Y-%m-%d')
    url = f"{API_BASE}/fixtures?date={today}"
    try:
        response = requests.get(url, headers=HEADERS)
        fixtures = response.json().get('response', [])

        for f in fixtures:
            home = f['teams']['home']['name']
            away = f['teams']['away']['name']
            if (difflib.get_close_matches(team1.lower(), [home.lower()]) and
                difflib.get_close_matches(team2.lower(), [away.lower()])):
                return f
    except Exception as e:
        logger.error(f"Fixture fetch error: {e}")
    return None

def analyze_match(fixture):
    analysis = {}
    try:
        home_team = fixture['teams']['home']['name']
        away_team = fixture['teams']['away']['name']
        fixture_id = fixture['fixture']['id']

        odds_url = f"{API_BASE}/odds?fixture={fixture_id}"
        odds_res = requests.get(odds_url, headers=HEADERS).json()
        odds_data = odds_res.get('response', [])

        odds_values = []
        if odds_data:
            bookmakers = odds_data[0].get('bookmakers', [])
            for bookmaker in bookmakers:
                match_winner = next((b for b in bookmaker['bets'] if b['name'] == 'Match Winner'), None)
                if match_winner:
                    odds_values = match_winner['values']
                    break

        odds_numbers = [float(o['odd']) for o in odds_values if o['value'] in ['Home', 'Draw', 'Away']]
        overround = calculate_overround(odds_numbers)

        analysis.update({
            'match': f"{home_team} vs {away_team}",
            'overround': overround,
            'value_bet': (overround is not None and 98 <= overround <= 106),
            'winner': home_team if odds_numbers and odds_numbers[0] < odds_numbers[2] else away_team,
            'goals_expected': "2.5",
            'form': "Home strong form, Away inconsistent",
            'corners': "Avg 8-10 corners",
            'scorers': f"Likely scorer: Player A (Home), Player B (Away)",
            'cards': f"High chance of cards (avg 4.2 per match)",
            'stars': "⭐⭐⭐"
        })
    except Exception as e:
        logger.error(f"Analysis error: {e}")
        analysis['error'] = "⚠️ Error analyzing match data."
    return analysis

async def gpt_insight(prompt):
    try:
        completion = openai.ChatCompletion.create(
            model="gpt-4",
            messages=[{"role": "user", "content": prompt}]
        )
        return completion.choices[0].message.content
    except Exception as e:
        logger.error(f"GPT API error: {e}")
        return "GPT Error: Unable to fetch insight."

# === TELEGRAM HANDLERS ===
async def start(update, context):
    await update.message.reply_text("Welcome to StarBetAnalyzerBot! Send matchups like 'Man City vs Arsenal'. Use /vip for premium info.")

async def vip(update, context):
    await update.message.reply_text("🎟️ GPT Premium Access:\n1 Month – $5\n3 Months – $12\nLifetime – $25\n\nPay via M-Pesa or contact @YourUsername for access.")

async def analyze(update, context):
    input_text = update.message.text
    user_id = update.message.from_user.id
    lines = input_text.strip().split('\n')
    results = []

    for line in lines[:5]:  # Limit to 5 lines max
        if 'vs' not in line.lower():
            continue
        team1, team2 = map(str.strip, line.lower().split('vs'))
        fixture = get_fixture_data(team1, team2)
        if not fixture:
            results.append(f"❌ Could not find: {team1.title()} vs {team2.title()}")
            continue

        analysis = analyze_match(fixture)
        if 'error' in analysis:
            results.append(analysis['error'])
            continue

        gpt_tip = "🚫 GPT Access Locked. Subscribe for AI insights."
        if user_id in PREMIUM_USERS:
            prompt = f"Match: {analysis['match']}\nExpected Winner: {analysis['winner']}\nOverround: {analysis['overround']}%\nExpected Goals: {analysis['goals_expected']}\nCards: {analysis['cards']}\nForm: {analysis['form']}\nScorers: {analysis['scorers']}\nCorners: {analysis['corners']}\nWhat is the best bet suggestion based on this data?"
            gpt_tip = await gpt_insight(prompt)

        output = f"""
🔍 Match: {analysis['match']}
⭐ Star Rating: {analysis['stars']}
📈 Overround: {analysis['overround']}%
🎯 Value Bet: {'Yes' if analysis['value_bet'] else 'No'}
🏆 Expected Winner: {analysis['winner']}
⚽ Expected Goals: {analysis['goals_expected']}
🚀 Form: {analysis['form']}
🟨 Cards: {analysis['cards']}
🎯 Scorers: {analysis['scorers']}
🧮 Corners: {analysis['corners']}
🤖 GPT Insight: {gpt_tip}
"""
        results.append(output.strip())

    await update.message.reply_text("\n\n".join(results))

# === RUNNING THE BOT ===
print("Loaded Telegram Token:", TELEGRAM_BOT_TOKEN)

app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("vip", vip))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, analyze))

async def run_bot():
    logger.info("Starting Telegram bot webhook...")

    port = int(os.environ.get("PORT", 8443))
    app_url = os.environ.get("APP_URL", "")  # Replace with your actual Render domain

    # Set the webhook URL
    await app.bot.set_webhook(f"{app_url}/bot{TELEGRAM_BOT_TOKEN}")

    # Start the Telegram bot webhook server
    await app.run_webhook(
        listen="0.0.0.0",
        port=port,
        webhook_url=f"{app_url}/bot{TELEGRAM_BOT_TOKEN}"
    )

if __name__ == "__main__":
    nest_asyncio.apply ()

    # 🔁 Start FastAPI in a background thread
    threading.Thread(
        target=lambda: uvicorn.run(fastapi_app, host="0.0.0.0", port=int(os.environ.get("PORT", 8443)))
    ).start()

    # ✅ Run the Telegram bot
    asyncio.run(run_bot())

