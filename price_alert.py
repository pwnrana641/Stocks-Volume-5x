# Sends a Telegram alert when price crosses above a spike candle close
import json, os, sys
import pandas as pd
import requests
import yfinance as yf

def send(text):
    r = requests.post(
        f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage",
        data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text}, timeout=30)
    if not r.ok:
        sys.exit(f"Telegram error: {r.status_code} {r.text}")

if "--test" in sys.argv:
    send("Test OK: your stock alerts are connected.")
    sys.exit()

now = pd.Timestamp.now(tz="Asia/Kolkata")
if not "09:15" <= now.strftime("%H:%M") <= "15:45":
    sys.exit()
today = str(now.date())

frames = []
for label, path in (("Daily", "nifty500_volume_spikes.csv"),
                    ("Weekly", "nifty500_weekly_spikes.csv")):
    if os.path.exists(path):
        frames.append(pd.read_csv(path).assign(Type=label))
levels = pd.concat(frames).dropna(subset=["Close_1"])
try:
    with open("alerted.json") as f:
        state = json.load(f)
except FileNotFoundError:
    state = {}
done = set(state.get(today, []))

data = yf.download([s + ".NS" for s in levels["Symbol"].unique()], period="5d",
                   group_by="ticker", auto_adjust=False, progress=False)
messages = []
for _, row in levels.iterrows():
    s = row["Symbol"]
    try:
        close = data[s + ".NS"]["Close"].dropna()
        if len(close) < 2 or str(close.index[-1].date()) != today:
            continue
        prev, price = close.iloc[-2], close.iloc[-1]
    except KeyError:
        continue
    for n in (1, 2, 3):
        level, date = row[f"Close_{n}"], row[f"Date_{n}"]
        kind = row["Type"]
        key = f"{kind}|{s}|{date}"
        if pd.notna(level) and prev <= level < price and key not in done:
            messages.append(f"{s} {price:.2f} crossed above close {level:.2f} ({kind} spike {date})")
            done.add(key)

for i in range(0, len(messages), 40):
    send("\n".join(messages[i:i + 40]))
with open("alerted.json", "w") as f:
    json.dump({today: sorted(done)}, f)
