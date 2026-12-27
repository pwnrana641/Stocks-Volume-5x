# Nifty 500: Volume > 5 x previous day's EMA(Volume, 20)
# Saves date and close of the last 3 signal candles for each stock.
# Google Colab: paste into a cell and press Run (after market close).

import io
import pandas as pd
import requests
import yfinance as yf

EMA_LENGTH = 20
MULTIPLIER = 5
HISTORY = "2y"
OUTPUT = "nifty500_volume_spikes.csv"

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
rows, failed = [], []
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

        ema = df["Volume"].ewm(span=EMA_LENGTH, adjust=False).mean().shift(1)  # previous days only
        signal = df["Volume"] > ema * MULTIPLIER
        signal.iloc[:EMA_LENGTH] = False   # not enough history yet
        last3 = df[signal].tail(3).iloc[::-1]   # newest first

        row = {"Symbol": s}
        for n, (date, candle) in enumerate(last3.iterrows(), start=1):
            row[f"Date_{n}"] = date.strftime("%Y-%m-%d")
            row[f"Close_{n}"] = round(float(candle["Close"]), 2)
        rows.append(row)
    print(f"Done {min(i + 50, len(symbols))} of {len(symbols)}")

# 3. Save
columns = ["Symbol", "Date_1", "Close_1", "Date_2", "Close_2", "Date_3", "Close_3"]
result = pd.DataFrame(rows).reindex(columns=columns)
result = result.sort_values("Date_1", ascending=False, na_position="last")
result.to_csv(OUTPUT, index=False)
print("Saved", OUTPUT)
if failed:
    print("No data for:", ", ".join(failed))

# Download the file automatically in Colab
try:
    from google.colab import files
    files.download(OUTPUT)
except ImportError:
    pass
