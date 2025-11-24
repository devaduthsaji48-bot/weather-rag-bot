import streamlit as st
import requests
import os
import re
from datetime import datetime
from dotenv import load_dotenv
from openai import OpenAI

# Load API keys
load_dotenv()
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# --- Safety checks for missing keys ---
if not OPENWEATHER_API_KEY:
    st.error("❌ OPENWEATHER_API_KEY is not set. Please add it to your .env file.")
if not OPENAI_API_KEY:
    st.error("❌ OPENAI_API_KEY is not set. Please add it to your .env file.")

# OpenAI client (new SDK style)
client = OpenAI(api_key=OPENAI_API_KEY)

# Streamlit setup
st.set_page_config(page_title="Climate Chat Bot 🌤️", layout="centered")

st.markdown("""
<h1 style='text-align: center;'>💬 Climate Chat Bot 🌦️</h1>
<p style='text-align: center;'>Ask about weather, forecasts, or summaries — powered by OpenAI & OpenWeather! ⚡</p>
""", unsafe_allow_html=True)

# Initialize chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Weather emoji mapper
def get_weather_icon(desc: str) -> str:
    desc = desc.lower()
    if "rain" in desc:
        return "🌧️"
    elif "cloud" in desc:
        return "⛅"
    elif "clear" in desc:
        return "☀️"
    elif "snow" in desc:
        return "❄️"
    elif "storm" in desc or "thunder" in desc:
        return "🌩️"
    elif "mist" in desc or "fog" in desc:
        return "🌫️"
    else:
        return "🌍"

# Suggestion generator
def generate_suggestion(weather_desc: str, temp: float, humidity: int) -> str:
    weather_desc = weather_desc.lower()
    if "rain" in weather_desc:
        return "☔ Take an umbrella — it’s a rainy day!"
    elif "cloud" in weather_desc:
        return "🌥️ Cloudy skies — perfect for a calm walk."
    elif "clear" in weather_desc:
        return "🌞 Clear and sunny — great for outdoor fun!"
    elif "snow" in weather_desc:
        return "❄️ Snowy day! Time for some cozy hot chocolate."
    elif "storm" in weather_desc:
        return "⚡ Stormy weather — better stay indoors!"
    elif temp > 35:
        return "🥵 It’s really hot — stay hydrated!"
    elif temp < 10:
        return "🧣 Quite cold — bundle up!"
    elif humidity > 85:
        return "💦 Humid weather — keep yourself cool!"
    else:
        return "😊 Pleasant day ahead!"

# Current weather with time
def get_current_weather(city: str) -> str:
    if not OPENWEATHER_API_KEY:
        return "❌ OpenWeather API key missing. Please configure it first."

    url = (
        f"http://api.openweathermap.org/data/2.5/weather"
        f"?q={city}&appid={OPENWEATHER_API_KEY}&units=metric"
    )
    response = requests.get(url)
    data = response.json()

    # 'cod' can be int or string depending on response
    cod = data.get("cod")
    if cod != 200 and cod != "200":
        msg = data.get("message", "Unknown error")
        return f"❌ I couldn’t find '{city}'. Error from API: {msg}"

    desc = data["weather"][0]["description"].capitalize()
    temp = data["main"]["temp"]
    humidity = data["main"]["humidity"]
    wind = data["wind"]["speed"]
    icon = get_weather_icon(desc)
    suggestion = generate_suggestion(desc, temp, humidity)
    now = datetime.now().strftime("%A, %b %d, %Y — %I:%M %p")

    return (
        f"{icon} **{now}**\n\n"
        f"📍 **{city.title()}** — **{desc}**\n\n"
        f"🌡️ Temp: **{temp}°C** | 💧 Humidity: **{humidity}%** | 🌬️ Wind: **{wind} m/s**\n\n"
        f"{suggestion}"
    )

# Forecast (up to 7 days)
def get_forecast(city: str, days: int):
    if not OPENWEATHER_API_KEY:
        return ["❌ OpenWeather API key missing. Please configure it first."]

    if days > 7:
        days = 7

    url = (
        f"http://api.openweathermap.org/data/2.5/forecast"
        f"?q={city}&appid={OPENWEATHER_API_KEY}&units=metric"
    )
    response = requests.get(url)
    data = response.json()

    if data.get("cod") != "200":
        msg = data.get("message", "Unknown error")
        return [f"❌ Couldn’t get forecast for '{city}'. Error from API: {msg}"]

    forecasts = []
    # 5-day forecast every 3 hours → 8 data points per day
    for i in range(0, min(days * 8, len(data["list"])), 8):
        day_data = data["list"][i]
        dt_txt = day_data["dt_txt"]
        date_obj = datetime.strptime(dt_txt, "%Y-%m-%d %H:%M:%S")
        formatted_date = date_obj.strftime("%A, %b %d, %Y — %I:%M %p")

        desc = day_data["weather"][0]["description"].capitalize()
        temp = day_data["main"]["temp"]
        humidity = day_data["main"]["humidity"]
        icon = get_weather_icon(desc)
        suggestion = generate_suggestion(desc, temp, humidity)

        forecasts.append(
            f"{icon} **{formatted_date}**\n\n"
            f"📍 **{city.title()}** — **{desc}**\n\n"
            f"🌡️ Temp: **{temp}°C** | 💧 Humidity: **{humidity}%**\n\n"
            f"{suggestion}"
        )
    return forecasts

# GPT-powered forecast summary + mini trend report
def summarize_forecast(city: str, days: int = 5) -> str:
    if not OPENWEATHER_API_KEY:
        return "❌ OpenWeather API key missing. Please configure it first."
    if not OPENAI_API_KEY:
        return "❌ OpenAI API key missing. Please configure it first."

    if days > 7:
        days = 7

    url = (
        f"http://api.openweathermap.org/data/2.5/forecast"
        f"?q={city}&appid={OPENWEATHER_API_KEY}&units=metric"
    )
    response = requests.get(url)
    data = response.json()

    if data.get("cod") != "200":
        msg = data.get("message", "Unknown error")
        return f"❌ Couldn’t get forecast for '{city}'. Error from API: {msg}"

    records = []
    temps = []
    for i in range(0, min(days * 8, len(data["list"])), 8):
        dt = data["list"][i]["dt_txt"]
        temp = data["list"][i]["main"]["temp"]
        desc = data["list"][i]["weather"][0]["description"]
        humidity = data["list"][i]["main"]["humidity"]
        temps.append(temp)
        records.append(f"{dt}: {desc}, {temp}°C, Humidity: {humidity}%")

    # Detect temperature trend
    trend = ""
    if len(temps) > 1:
        if temps[-1] > temps[0] + 1.5:
            trend = "🌡️ Overall, temperatures are rising — expect warmer days ahead!"
        elif temps[-1] < temps[0] - 1.5:
            trend = "❄️ A cooling trend — expect slightly colder days coming up."
        else:
            trend = "🌤️ Temperatures are stable — comfortable weather continues."
    else:
        trend = "ℹ️ Not enough data to determine a clear temperature trend."

    # GPT summary prompt
    prompt = f"""
You are a friendly weather assistant. Here's the {days}-day forecast for {city}:
{' ; '.join(records)}

Please:
1. Rate each day (1–10) for comfort.
2. Write a short, clear summary (3–5 lines) about the week's weather.
3. Mention the best day for outdoor activities.
4. Use emojis and a friendly tone.
"""

    completion = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}]
    )
    summary = completion.choices[0].message.content.strip()

    return (
        f"📅 **{days}-Day Weather Summary for {city.title()}**\n\n"
        f"{summary}\n\n"
        f"📊 **Trend Report:** {trend}"
    )

# --- Chat handling ---
user_input = st.chat_input("Ask about the weather")

if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})

    # Parse number of days (e.g. "3 day forecast")
    match = re.search(r"(\d+)\s*day", user_input.lower())
    days = int(match.group(1)) if match else 1

    # Try to extract city after "for", otherwise use last word (clean punctuation)
    city_match = re.search(r"for\s+([a-zA-Z\s]+)$", user_input.lower())
    if city_match:
        raw_city = city_match.group(1)
    else:
        raw_city = user_input.strip().split()[-1]

    # Remove trailing punctuation from city, e.g. "London?" → "London"
    city = re.sub(r"[^\w\s]", "", raw_city).strip()

    if "summarize" in user_input.lower():
        reply = summarize_forecast(city, days)
    elif days > 1:
        replies = get_forecast(city, days)
        reply = "\n\n".join(replies)
    else:
        reply = get_current_weather(city)

    st.session_state.messages.append({"role": "bot", "content": reply})
    st.rerun()

# --- Chat UI ---
for msg in st.session_state.messages:
    if msg["role"] == "user":
        st.markdown(f"""
        <div style="background-color:#e3f2fd; padding:10px 15px; border-radius:15px;
                    margin-bottom:10px; width:fit-content; max-width:80%; margin-left:auto;">
            👤 <b>You:</b> {msg["content"]}
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div style="background-color:#f1f3f4; padding:10px 15px; border-radius:15px;
                    margin-bottom:10px; width:fit-content; max-width:80%; white-space:pre-wrap;">
            🤖 <b>Bot:</b> {msg["content"]}
        </div>
        """, unsafe_allow_html=True)

