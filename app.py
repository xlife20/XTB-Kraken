from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Status Burse Live", page_icon="🏦", layout="wide")

@st.cache_data(ttl=60)
def get_date_indice(ticker):
    try:
        data = yf.Ticker(ticker).history(period="5d")
        if len(data) >= 2:
            inchidere_ieri = data["Close"].iloc[-2]
            pret_curent = data["Close"].iloc[-1]
            pct = ((pret_curent - inchidere_ieri) / inchidere_ieri) * 100
            culoare = "#10b981" if pct >= 0 else "#ef4444"
            icon = "▲" if pct >= 0 else "▼"
            pret_fmt = f"{pret_curent:,.2f}"
            return (
                f"<div class='idx-price'>{pret_fmt}</div>"
                f"<div class='idx-pct' style='color:{culoare};'>{icon}{pct:+.2f}%</div>"
            )
    except Exception:
        pass
    return "<div class='idx-price'>—</div><div class='idx-pct' style='color:#64748b;'>N/A</div>"

def get_status_europa(acum_es):
    if acum_es.weekday() >= 5:
        return "<span class='pill pill-red'><span class='dot dot-red'></span>ÎNCHISĂ</span><span class='time-left'>Weekend</span>"
    minute_zi = acum_es.hour * 60 + acum_es.minute
    deschidere = 9 * 60
    inchidere = 17 * 60 + 30

    if minute_zi < deschidere:
        ramase = deschidere - minute_zi
        return f"<span class='pill pill-yellow'><span class='dot dot-yellow'></span>AȘTEPTARE</span><span class='time-left'>-{ramase // 60}h{ramase % 60:02d}m</span>"
    elif minute_zi <= inchidere:
        ramase = inchidere - minute_zi
        return f"<span class='pill pill-green'><span class='dot dot-green'></span>DESCHISĂ</span><span class='time-left'>-{ramase // 60}h{ramase % 60:02d}m</span>"
    else:
        return "<span class='pill pill-red'><span class='dot dot-red'></span>ÎNCHISĂ</span>"

def get_status_us(acum_es):
    minute_es = acum_es.hour * 60 + acum_es.minute
    deschidere_ws = 15 * 60 + 30
    inchidere_ws = 22 * 60

    if acum_es.weekday() >= 5:
        return "<span class='pill pill-red'><span class='dot dot-red'></span>ÎNCHIS</span><span class='time-left'>Weekend</span>", 0
    elif minute_es < deschidere_ws:
        ramase = deschidere_ws - minute_es
        return f"<span class='pill pill-yellow'><span class='dot dot-yellow'></span>15:30 CET</span><span class='time-left'>-{ramase // 60}h{ramase % 60:02d}m</span>", 0
    elif minute_es <= inchidere_ws:
        ramase = inchidere_ws - minute_es
        procent = int(((minute_es - deschidere_ws) / (inchidere_ws - deschidere_ws)) * 100)
        return f"<span class='pill pill-green'><span class='dot dot-green'></span>LIVE</span><span class='time-left'>-{ramase // 60}h{ramase % 60:02d}m</span>", procent
    else:
        return "<span class='pill pill-red'><span class='dot dot-red'></span>ÎNCHIS</span>", 0

@st.fragment(run_every=60)
def casuta_status_burse():
    acum_es = datetime.now(ZoneInfo("Europe/Madrid"))
    acum_us = datetime.now(ZoneInfo("America/New_York"))

    ws_status, procent_ws = get_status_us(acum_es)
    eu_status = get_status_europa(acum_es)

    sp = get_date_indice("^GSPC")
    nas = get_date_indice("^IXIC")
    vix = get_date_indice("^VIX")

    bara_ws = ""
    if procent_ws > 0:
        bara_ws = f"<div class='progress-track'><div class='progress-fill' style='width:{procent_ws}%;'></div></div>"

    html_card = f"""<style>
.stApp {{
    background-color: #0b111e;
}}
/* Elimină marginile mari de sus și stânga din Streamlit pentru ancorare în colț */
.block-container {{
    padding-top: 1.2rem !important;
    padding-left: 1.2rem !important;
    padding-right: 1rem !important;
    max-width: 100% !important;
}}
header[data-testid="stHeader"] {{
    background: transparent;
}}
.widget-wrapper {{
    width: 100%;
    max-width: 300px;
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    color: #f1f5f9;
}}
.card-box {{
    background: #132238;
    border: 1px solid #26436c;
    border-radius: 10px;
    padding: 8px 11px;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.4);
    box-sizing: border-box;
}}
.header-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding-bottom: 5px;
    border-bottom: 1px solid #1e3a5f;
    margin-bottom: 5px;
}}
.header-title {{
    font-size: 10.5px;
    font-weight: 800;
    letter-spacing: 0.3px;
    color: #93c5fd;
    white-space: nowrap;
}}
.clock-pill {{
    background: #0b1220;
    border: 1px solid #1e3a5f;
    border-radius: 5px;
    padding: 1px 5px;
    font-size: 9.5px;
    font-weight: 600;
    color: #cbd5e1;
    white-space: nowrap;
}}
.row-item {{
    padding: 4px 0;
    border-bottom: 1px solid rgba(30, 58, 95, 0.6);
}}
.row-item.no-border {{
    border-bottom: none;
    padding-bottom: 1px;
}}
.row-flex {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 4px;
}}
.mkt-label {{
    font-size: 11px;
    font-weight: 600;
    color: #f8fafc;
    white-space: nowrap;
}}
.status-right {{
    display: flex;
    align-items: center;
    gap: 4px;
    white-space: nowrap;
}}
.pill {{
    display: inline-flex;
    align-items: center;
    gap: 3px;
    padding: 1px 6px;
    border-radius: 999px;
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 0.2px;
}}
.pill-green {{
    background: rgba(16, 185, 129, 0.16);
    color: #34d399;
    border: 1px solid rgba(52, 211, 153, 0.35);
}}
.pill-red {{
    background: rgba(239, 68, 68, 0.16);
    color: #f87171;
    border: 1px solid rgba(248, 113, 113, 0.35);
}}
.pill-yellow {{
    background: rgba(245, 158, 11, 0.16);
    color: #fbbf24;
    border: 1px solid rgba(251, 191, 36, 0.35);
}}
.dot {{
    width: 4px;
    height: 4px;
    border-radius: 50%;
    display: inline-block;
}}
.dot-green {{ background: #34d399; box-shadow: 0 0 4px #34d399; }}
.dot-red {{ background: #f87171; }}
.dot-yellow {{ background: #fbbf24; }}
.time-left {{
    font-size: 9.5px;
    color: #94a3b8;
    font-weight: 500;
}}
.progress-track {{
    width: 100%;
    height: 3px;
    background: #1e293b;
    border-radius: 2px;
    margin-top: 4px;
    overflow: hidden;
}}
.progress-fill {{
    height: 100%;
    background: linear-gradient(90deg, #10b981, #34d399);
    border-radius: 2px;
}}
/* 3 căsuțe separate sub panoul principal */
.indices-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px;
    margin-top: 6px;
}}
.idx-card {{
    background: #132238;
    border: 1px solid #26436c;
    border-radius: 8px;
    padding: 5px 4px;
    text-align: center;
    box-shadow: 0 3px 10px rgba(0, 0, 0, 0.35);
}}
.idx-name {{
    font-size: 8.5px;
    font-weight: 700;
    color: #93c5fd;
    letter-spacing: 0.3px;
    margin-bottom: 1px;
}}
.idx-price {{
    font-size: 11px;
    font-weight: 800;
    color: #f8fafc;
    line-height: 1.15;
}}
.idx-pct {{
    font-size: 9px;
    font-weight: 700;
    line-height: 1.1;
}}
</style>

<div class="widget-wrapper">
<div class="card-box">
<div class="header-bar">
<div class="header-title">🏦 STATUS BURSE LIVE</div>
<div class="clock-pill">🕒 {acum_es.strftime('%H:%M')} 🇪🇸 | {acum_us.strftime('%H:%M')} 🇺🇸</div>
</div>

<div class="row-item">
<div class="row-flex">
<div class="mkt-label">🇺🇸 Wall Street</div>
<div class="status-right">{ws_status}</div>
</div>
{bara_ws}
</div>

<div class="row-item">
<div class="row-flex">
<div class="mkt-label">🇪🇺 Europa / Madrid</div>
<div class="status-right">{eu_status}</div>
</div>
</div>

<div class="row-item no-border">
<div class="row-flex">
<div class="mkt-label">₿ Piața Crypto</div>
<div class="status-right"><span class="pill pill-green"><span class="dot dot-green"></span>24/7 ACTIVĂ</span></div>
</div>
</div>
</div>

<div class="indices-grid">
<div class="idx-card">
<div class="idx-name">S&P 500</div>
{sp}
</div>
<div class="idx-card">
<div class="idx-name">NASDAQ</div>
{nas}
</div>
<div class="idx-card">
<div class="idx-name">VIX</div>
{vix}
</div>
</div>
</div>"""

    st.markdown(html_card, unsafe_allow_html=True)

casuta_status_burse()
