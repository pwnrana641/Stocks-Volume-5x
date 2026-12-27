# Nifty 500: Volume > 5 x previous day's EMA(Volume, 20)
# Saves date and close of the last 3 signal candles for each stock.
# Google Colab: paste into a cell and press Run (after market close).

import io
import pandas as pd
import requests
import yfinance as yf

EMA_LENGTH = 20
MULTIPLIER = 5
HISTORY = "5y"
OUTPUT = "nifty500_volume_spikes.csv"
WEEKLY_OUTPUT = "nifty500_weekly_spikes.csv"


def last_three(symbol, df):
    ema = df["Volume"].ewm(span=EMA_LENGTH, adjust=False).mean().shift(1)  # earlier candles only
    signal = df["Volume"] > ema * MULTIPLIER
    signal.iloc[:EMA_LENGTH] = False   # not enough history yet
    row = {"Symbol": symbol}
    newest = df[signal].tail(3).iloc[::-1]
    for n, (date, candle) in enumerate(newest.iterrows(), start=1):
        row[f"Date_{n}"] = date.strftime("%Y-%m-%d")
        row[f"Close_{n}"] = round(float(candle["Close"]), 2)
    return row


def to_weekly(df):
    week = df.resample("W-FRI").agg({"Close": "last", "Volume": "sum"}).dropna()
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
for i in range(0, len(symbols), 50):
    batch = symbols[i:i + 50]
    data = yf.download([s + ".NS" for s in batch], period=HISTORY,
                       group_by="ticker", auto_adjust=False, progress=False)
    for s in batch:
        try:
            df = data[s + ".NS"][["Close", "Volume"]].dropna()
            if df.empty:
                raise ValueError("no data")
            now = pd.Timestamp.now(tz="Asia/Kolkata")
            if df.index[-1].date() == now.date() and now.hour < 16:
                df = df.iloc[:-1]   # skip today's unfinished candle
        except Exception:
            failed.append(s)
            continue

        rows.append(last_three(s, df.tail(500)))   # daily: about 2 years
        weekly_rows.append(last_three(s, to_weekly(df)))
    print(f"Done {min(i + 50, len(symbols))} of {len(symbols)}")

# 3. Save
columns = ["Symbol", "Date_1", "Close_1", "Date_2", "Close_2", "Date_3", "Close_3"]
for found, path in ((rows, OUTPUT), (weekly_rows, WEEKLY_OUTPUT)):
    result = pd.DataFrame(found).reindex(columns=columns)
    result = result.sort_values("Date_1", ascending=False, na_position="last")
    result.to_csv(path, index=False)
    print("Saved", path)
if failed:
    print("No data for:", ", ".join(failed))

# Download the file automatically in Colab
try:
    from google.colab import files
    files.download(OUTPUT)
    files.download(WEEKLY_OUTPUT)
except ImportError:
    pass
