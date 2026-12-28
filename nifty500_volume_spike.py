# Nifty 500: Volume > 5 x previous day's EMA(Volume, 20)
# Saves date and close of the last 3 signal candles for each stock.
# Google Colab: paste into a cell and press Run (after market close).

import io
import os
import pandas as pd
import requests
import yfinance as yf

EMA_LENGTH = 20
MULTIPLIER = 5
HISTORY = "5y"
OUTPUT = "nifty500_volume_spikes.csv"
WEEKLY_OUTPUT = "nifty500_weekly_spikes.csv"
RSI_LENGTH = 14
RSI_LEVEL = 80
RSI_DAYS = 2


def rsi_streak(close):
    """Latest RSI and how many days in a row it has been above RSI_LEVEL."""
    change = close.diff().dropna()
    gain = change.clip(lower=0).ewm(alpha=1 / RSI_LENGTH, adjust=False).mean()
    loss = (-change.clip(upper=0)).ewm(alpha=1 / RSI_LENGTH, adjust=False).mean()
    rsi = 100 * gain / (gain + loss)
    days = 0
    for value in rsi.iloc[::-1]:
        if not value > RSI_LEVEL:
            break
        days += 1
    return rsi.iloc[-1], days


def last_three(symbol, df):
    ema = df["Volume"].ewm(span=EMA_LENGTH, adjust=False).mean().shift(1)  # earlier candles only
    signal = df["Volume"] > ema * MULTIPLIER
    signal.iloc[:EMA_LENGTH] = False   # not enough history yet
    row = {"Symbol": symbol}
    newest = df[signal].tail(3).iloc[::-1]
    for n, (date, candle) in enumerate(newest.iterrows(), start=1):
        row[f"Date_{n}"] = date.strftime("%Y-%m-%d")
        row[f"High_{n}"] = round(float(candle["High"]), 2)
        row[f"Close_{n}"] = round(float(candle["Close"]), 2)
    return row


def to_weekly(df):
    week = df.resample("W-FRI").agg({"High": "max", "Close": "last", "Volume": "sum"}).dropna()
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    end = week.index[-1].date()
    if end > now.date() or (end == now.date() and now.hour < 16):
        week = week.iloc[:-1]   # skip the unfinished week
    return week


# 1. Nifty 500 stock list
url = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
try:
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    stocks = pd.read_csv(io.StringIO(r.text))
except Exception:
    # If NSE blocks the download, save the list yourself and upload it
    stocks = pd.read_csv("ind_nifty500list.csv")

symbols = stocks["Symbol"].str.strip().tolist()

# 2. Scan in batches of 50
rows, weekly_rows, failed = [], [], []
rsi_hits, dates = [], []
for i in range(0, len(symbols), 50):
    batch = symbols[i:i + 50]
    data = yf.download([s + ".NS" for s in batch], period=HISTORY,
                       group_by="ticker", auto_adjust=False, progress=False)
    for s in batch:
        try:
            df = data[s + ".NS"][["High", "Close", "Volume"]].dropna()
            if df.empty:
                raise ValueError("no data")
            now = pd.Timestamp.now(tz="Asia/Kolkata")
            if df.index[-1].date() == now.date() and now.hour < 16:
                df = df.iloc[:-1]   # skip today's unfinished candle
        except Exception:
            failed.append(s)
            continue

        dates.append(df.index[-1].date())
        if len(df) > 100:   # RSI needs enough history
            value, days = rsi_streak(df["Close"])
            if days >= RSI_DAYS and df.index[-1].date() == max(dates):
                rsi_hits.append((value, days, s, float(df["Close"].iloc[-1])))
        rows.append(last_three(s, df.tail(500)))   # daily: about 2 years
        weekly_rows.append(last_three(s, to_weekly(df)))
    print(f"Done {min(i + 50, len(symbols))} of {len(symbols)}")

# 3. Save
columns = ["Symbol"] + [f"{name}_{n}" for n in (1, 2, 3) for name in ("Date", "High", "Close")]
for found, path in ((rows, OUTPUT), (weekly_rows, WEEKLY_OUTPUT)):
    result = pd.DataFrame(found).reindex(columns=columns)
    result = result.sort_values("Date_1", ascending=False, na_position="last")
    result.to_csv(path, index=False)
    print("Saved", path)
if failed:
    print("No data for:", ", ".join(failed))

# 4. RSI alert on Telegram
token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
holiday_run = (os.environ.get("GITHUB_EVENT_NAME") == "schedule" and dates
               and max(dates) != pd.Timestamp.now(tz="Asia/Kolkata").date())
if token and chat and dates and not holiday_run:
    lines = [f"{s}: RSI {value:.1f}, {days} din se, close {price:.2f}"
             for value, days, s, price in sorted(rsi_hits, reverse=True)]
    title = f"RSI {RSI_LEVEL}+ ({RSI_DAYS} ya zyada din), {max(dates)}"
    lines = lines or ["Aaj koi stock nahi."]
    for i in range(0, len(lines), 40):
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          data={"chat_id": chat, "text": "\n".join([title] + lines[i:i + 40])},
                          timeout=30)
        if not r.ok:
            raise SystemExit(f"Telegram error {r.status_code}")

# Download the file automatically in Colab
try:
    from google.colab import files
    files.download(OUTPUT)
    files.download(WEEKLY_OUTPUT)
except ImportError:
    pass
