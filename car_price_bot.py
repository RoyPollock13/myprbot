import re
import time
import requests
import pandas as pd
import telebot
from telebot import types
from io import StringIO

# ====== Налаштування ======
BOT_TOKEN = "8366282228:AAH0b-ClNH3dV2c65n9d969vzMXqMa02eXE"
SHEET_URL = "https://docs.google.com/spreadsheets/d/e/2PACX-1vQFLH6UtUs7Z2nGFV_EApgZybGhjeFOBsulhQ8ugRZ_2mcH-Vx1U_abvGjQNXuQdNwcQtuRPUQ-pclr/pub?gid=1355913644&single=true&output=csv"

bot = telebot.TeleBot(BOT_TOKEN)

# ====== Завантаження даних з Google Sheets ======
def load_data():
    r = requests.get(SHEET_URL)
    r.encoding = "utf-8"
    df = pd.read_csv(StringIO(r.text))
    
    df.columns = ["price_from", "price_to", "fee"]

    def parse_price(x):
        x = str(x).replace("€", "").replace(" ", "")
        if "%" in x:
            return float(x.replace("%", "")) / 100
        x = x.replace(".", "")
        x = x.replace(",", ".")
        return float(x)

    df["price_from"] = df["price_from"].apply(parse_price)
    df["price_to"] = df["price_to"].apply(parse_price)
    df["fee"] = df["fee"].apply(parse_price)
    
    return df

# ====== Стани користувача ======
user_data = {}

# ====== Стартовий обробник ======
@bot.message_handler(commands=['start'])
def send_welcome(message):
    user_data[message.chat.id] = {"step": "confirm"}
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("Так", "Ні")
    bot.send_message(message.chat.id, "Привіт! Хочете обрахувати вартість автомобіля?", reply_markup=markup)

# ====== Обробка відповіді Так/Ні ======
@bot.message_handler(func=lambda message: user_data.get(message.chat.id, {}).get("step") == "confirm")
def confirm(message):
    if message.text == "Так":
        user_data[message.chat.id]["step"] = "price"
        bot.send_message(message.chat.id, "Введіть суму (тільки число):", reply_markup=types.ReplyKeyboardRemove())
    elif message.text == "Ні":
        user_data[message.chat.id]["step"] = "confirm"
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        markup.add("Так", "Ні")
        bot.send_message(message.chat.id, "Добре, якщо передумаєте — напишіть /start", reply_markup=markup)
    else:
        bot.send_message(message.chat.id, "Будь ласка, оберіть Так або Ні.")

# ====== Обробка суми ======
@bot.message_handler(func=lambda message: user_data.get(message.chat.id, {}).get("step") == "price")
def handle_price(message):
    if not re.match(r"^\d+(\.\d+)?$", message.text.strip()):
        bot.send_message(message.chat.id, "Будь ласка, введіть тільки число без букв та символів.")
        return
    user_data[message.chat.id]["price"] = float(message.text.strip())
    user_data[message.chat.id]["step"] = "engine"
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("До 2л", "Більше 2л")
    bot.send_message(message.chat.id, "Оберіть обʼєм двигуна:", reply_markup=markup)

# ====== Обробка обʼєму двигуна та розрахунок ======
@bot.message_handler(func=lambda message: user_data.get(message.chat.id, {}).get("step") == "engine")
def calculate(message):
    if message.text not in ["До 2л", "Більше 2л"]:
        bot.send_message(message.chat.id, "Будь ласка, оберіть один з варіантів.")
        return

    price = user_data[message.chat.id]["price"]
    percent = 3.1 if message.text == "До 2л" else 18.6

    try:
        df = load_data()
    except Exception as e:
        bot.send_message(message.chat.id, f"Помилка завантаження даних: {e}")
        user_data[message.chat.id]["step"] = "confirm"
        return

    fee_row = df[(df["price_from"] <= price) & (df["price_to"] >= price)]
    if fee_row.empty:
        bot.send_message(message.chat.id, "Не знайшли збір для цієї суми.")
        user_data[message.chat.id]["step"] = "confirm"
        return

    fee_value = float(fee_row.iloc[0]["fee"])
    if fee_value < 1:  # якщо це відсоток
        fee = price * fee_value
    else:
        fee = fee_value

    # ===== Додаємо додаткові суми =====
    additional_fee = 31 + 45 + 10 + 25  # 111 €
    fee += additional_fee

    # ===== Додаємо податок 23% на збір =====
    tax = fee * 0.23
    fee += tax
    total = price + fee + (price * percent / 100)

    bot.send_message(
        message.chat.id,
        f"🔹 Ціна: {price:.2f} €\n"
        f"🔹 Збір орієнтовний: {fee:.2f} €\n"
        f"🔹 Акциз ({percent}%): {price * percent / 100:.2f} €\n"
        f"💰 Разом: {total:.2f} €",
        reply_markup=types.ReplyKeyboardRemove()
    )

    # Повертаємо користувача у початковий стан
    user_data[message.chat.id]["step"] = "confirm"
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("Так", "Ні")
    bot.send_message(message.chat.id, "Хочете розрахувати ще один автомобіль?", reply_markup=markup)

# ====== Запуск з авто-перезапуском ======
def starting_bot():
    print("Бот запущений...")
    while True:
        try:
            bot.infinity_polling(timeout=60, long_polling_timeout=60)
        except Exception as e:
            print(f"Помилка: {e}")
            time.sleep(5)

starting_bot()