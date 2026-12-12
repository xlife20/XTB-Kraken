from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Status Burse Live", page_icon="🏦", layout="centered")

@st.cache_data(ttl=60)
def get_variatie_indice(ticker):
    try:
        data = yf.Ticker(ticker).history(period="2d")
        if len(data) >= 2:
            inchidere_ieri = data["Close"].iloc[-2]
            pret_curent = data["Close"].iloc[-1]
            pct = ((pret_curent - inchidere_ieri) / inchidere_ieri) * 100
            icon = "📈" if pct > 0 else "📉"
            return f"{pct:+.2f}% {icon}"
    except Exception:
        pass
    return "N/A"

def status_bolsa_madrid(acum_es):
    if acum_es.weekday() >= 5:
        return "🔴 ÎNCHISĂ (Weekend)"
    minute_zi = acum_es.hour * 60 + acum_es.minute
    deschidere = 9 * 60          # 09:00
    inchidere = 17 * 60 + 30     # 17:30

    if minute_zi < deschidere:
        ramase = deschidere - minute_zi
        return f"⏳ deschidere în {ramase // 60}h{ramase % 60:02d}m"
    elif minute_zi <= inchidere:
        ramase = inchidere - minute_zi
        return f"🟢 DESCHISĂ · închidere în {ramase // 60}h{ramase % 60:02d}m"
    else:
        return "🔴 ÎNCHISĂ 💤"

def status_wall_street(acum_es):
    if acum_es.weekday() >= 5:
        return "🔴 ÎNCHIS (Weekend)"
    minute_es = acum_es.hour * 60 + acum_es.minute
    deschidere_ws = 15 * 60 + 30  # 15:30
    inchidere_ws = 22 * 60        # 22:00

    if minute_es < deschidere_ws:
        ramase = deschidere_ws - minute_es
        return f"deschidere la 15:30 CET (în {ramase // 60}h{ramase % 60:02d}m) ⏳"
    elif minute_es <= inchidere_ws:
        ramase = inchidere_ws - minute_es
        sp = get_variatie_indice("^GSPC")
        nas = get_variatie_indice("^IXIC")
        vix = get_variatie_indice("^VIX")
        return f"🟢 LIVE · închidere în {ramase // 60}h{ramase % 60:02d}m | S&P {sp} • NAS {nas} • VIX {vix}"
    else:
        return "🔴 ÎNCHIS 💤"

@st.fragment(run_every=60)
def casuta_status_burse():
    acum_es = datetime.now(ZoneInfo("Europe/Madrid"))
    acum_us = datetime.now(ZoneInfo("America/New_York"))

    ws_txt = status_wall_street(acum_es)
    eu_txt = status_bolsa_madrid(acum_es)
    ora_txt = f"🕒 {acum_es.strftime('%H:%M')} 🇪🇸 / {acum_us.strftime('%H:%M')} 🇺🇸"

    html_card = f"""
    <style>
        .status-card {{
            background-color: #132238;
            border: 1px solid #26436c;
            border-radius: 10px;
            padding: 14px 18px;
            color: #e2e8f0;
            font-family: 'Segoe UI', sans-serif;
            text-align: center;
            box-shadow: 0 4px 10px rgba(0, 0, 0, 0.35);
            overflow: hidden;
        }}
        .status-header {{
            font-size: 13px;
            font-weight: 700;
            letter-spacing: 0.8px;
            color: #93c5fd;
            margin-bottom: 10px;
            text-transform: uppercase;
        }}
        .ticker-wrap {{
            width: 100%;
            overflow: hidden;
            white-space: nowrap;
            margin: 6px 0;
        }}
        .ticker-move {{
            display: inline-block;
            padding-left: 100%;
            animation: ticker 18s linear infinite;
            font-size: 14px;
            font-weight: 600;
            color: #f8fafc;
        }}
        .ticker-move:hover {{
            animation-play-state: paused;
        }}
        .crypto-line {{
            font-size: 13px;
            color: #cbd5e1;
            margin-top: 8px;
            padding-top: 8px;
            border-top: 1px solid #1e3a5f;
        }}
        @keyframes ticker {{
            0%   {{ transform: translate3d(0, 0, 0); }}
            100% {{ transform: translate3d(-100%, 0, 0); }}
        }}
    </style>

    <div class="status-card">
        <div class="status-header">🏦 STATUS BURSE LIVE</div>
        
        <div class="ticker-wrap">
            <div class="ticker-move">
                🇺🇸 Status Wall Street: {ws_txt} &nbsp;&nbsp;&nbsp;•&nbsp;&nbsp;&nbsp; {ora_txt}
            </div>
        </div>

        <div class="ticker-wrap">
            <div class="ticker-move" style="animation-duration: 16s;">
                🇪🇺 Status Europa / Xetra / Madrid: {eu_txt}
            </div>
        </div>

        <div class="crypto-line">
            ₿ Piața Crypto: 🟢 <strong>24/7 ACTIVĂ</strong>
        </div>
    </div>
    """
    st.markdown(html_card, unsafe_allow_html=True)

casuta_status_burse()
