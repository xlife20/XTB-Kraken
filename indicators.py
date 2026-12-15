import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf

@st.cache_data(ttl=900)
def get_history_data(ticker, period="1y"):
    """Descarcă istoricul o singură dată și îl păstrează în cache 15 minute."""
    clean = str(ticker).strip().replace(".US", "").replace(".UK", ".L")
    try:
        df = yf.Ticker(clean).history(period=period)
        return df if not df.empty else pd.DataFrame()
    except Exception:
        return pd.DataFrame()

def calc_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def calc_sma(series, period=50):
    return series.rolling(period).mean()

def calc_ema(series, period=20):
    return series.ewm(span=period, adjust=False).mean()

def calc_macd(series):
    ema12 = calc_ema(series, 12)
    ema26 = calc_ema(series, 26)
    macd_line = ema12 - ema26
    signal_line = calc_ema(macd_line, 9)
    return macd_line, signal_line

def calc_bollinger(series, period=20, std_dev=2):
    sma = calc_sma(series, period)
    std = series.rolling(period).std()
    return sma + (std * std_dev), sma - (std * std_dev)

@st.cache_data(ttl=1800)
def analyze_ticker(ticker):
    """Returnează toți indicatorii și scorul tehnic pentru un simbol."""
    df = get_history_data(ticker, period="1y")
    if df.empty or len(df) < 30:
        return None

    close = df["Close"]
    price = float(close.iloc[-1])
    prev = float(close.iloc[-2])
    chg_pct = ((price - prev) / prev) * 100

    rsi = float(calc_rsi(close, 14).iloc[-1])
    sma50 = float(calc_sma(close, 50).iloc[-1]) if len(close) >= 50 else price
    sma200 = float(calc_sma(close, 200).iloc[-1]) if len(close) >= 200 else sma50
    macd, sig = calc_macd(close)
    bb_up, bb_low = calc_bollinger(close)

    # Logică unitară de semnal
    if rsi < 32 and price <= float(bb_low.iloc[-1]):
        semnal = "🟢 CUMPĂRARE PUTERNICĂ"
    elif rsi < 40 and price > sma200:
        semnal = "🟢 OPORTUNITATE (TREND SUS)"
    elif rsi > 72:
        semnal = "🔴 SUPRACUMPĂRAT"
    else:
        semnal = "⚪ NEUTRU"

    return {
        "Tiker": ticker,
        "Preț": round(price, 2),
        "Var %": round(chg_pct, 2),
        "RSI (14)": round(rsi, 1),
        "SMA 50": round(sma50, 2),
        "SMA 200": round(sma200, 2),
        "MACD": round(float(macd.iloc[-1]), 3),
        "Semnal": semnal
    }
