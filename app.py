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
                f"<div class='idx-pct' style='color:{culoare};'>{icon} {pct:+.2f}%</div>"
            )
    except Exception:
        pass
    return "<div class='idx-price'>—</div><div class='idx-pct' style='color:#64748b;'>N/A</div>"

def get_status_europa(acum_es):
    if acum_es.weekday() >= 5:
        return "<span class='pill pill-red'><span class='dot dot-red'></span>ÎNCHISĂ</span><span class='time-left'>Wkd</span>"
    minute_zi = acum_es.hour * 60 + acum_es.minute
    deschidere = 9 * 60
    inchidere = 17 * 60 + 30

    if minute_zi < deschidere:
        ramase = deschidere - minute_zi
        return f"<span class='pill pill-yellow'><span class='dot dot-yellow'></span>AȘTEPT</span><span class='time-left'>-{ramase // 60}h{ramase % 60:02d}m</span>"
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
        return "<span class='pill pill-red'><span class='dot dot-red'></span>ÎNCHIS</span><span class='time-left'>Wkd</span>", 0
    elif minute_es < deschidere_ws:
        ramase = deschidere_ws - minute_es
        return f"<span class='pill pill-yellow'><span class='dot dot-yellow'></span>15:30</span><span class='time-left'>-{ramase // 60}h{ramase % 60:02d}m</span>", 0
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
/* Ancorare direct în colțul din stânga sus */
.block-container {{
    padding-top: 1rem !important;
    padding-left: 1rem !important;
    padding-right: 1rem !important;
    max-width: 100% !important;
}}
header[data-testid="stHeader"] {{
    background: transparent;
}}
/* Rândul principal: 3 căsuțe în stânga + caseta status în dreapta */
.top-row-container {{
    display: flex;
    align-items: stretch;
    gap: 8px;
    width: fit-content;
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    color: #f1f5f9;
}}
/* Cele 3 căsuțe de indici (stânga sus) */
.indices-group {{
    display: flex;
    gap: 6px;
}}
.idx-card {{
    background: #132238;
    border: 1px solid #26436c;
    border-radius: 9px;
    padding: 6px 10px;
    min-width: 82px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    text-align: center;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.35);
    box-sizing: border-box;
}}
.idx-name {{
    font-size: 9px;
    font-weight: 700;
    color: #93c5fd;
    letter-spacing: 0.4px;
    margin-bottom: 2px;
    white-space: nowrap;
}}
.idx-price {{
    font-size: 13px;
    font-weight: 800;
    color: #f8fafc;
    line-height: 1.15;
    white-space: nowrap;
}}
.idx-pct {{
    font-size: 9.5px;
    font-weight: 700;
    line-height: 1.1;
    margin-top: 2px;
    white-space: nowrap;
}}
/* Căsuța de status în dreapta lor, exact aceeași înălțime */
.status-box {{
    background: #132238;
    border: 1px solid #26436c;
    border-radius: 9px;
    padding: 5px 10px;
    width: 295px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.35);
    box-sizing: border-box;
}}
.status-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid rgba(30, 58, 95, 0.7);
    padding-bottom: 2px;
    margin-bottom: 2px;
}}
.status-title {{
    font-size: 8.5px;
    font-weight: 800;
    color: #93c5fd;
    letter-spacing: 0.3px;
    white-space: nowrap;
}}
.clock-mini {{
    font-size: 8.5px;
    font-weight: 600;
    color: #cbd5e1;
    white-space: nowrap;
}}
.s-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    line-height: 1.15;
    padding: 1px 0;
}}
.s-label {{
    font-size: 9.5px;
    font-weight: 600;
    color: #f8fafc;
    white-space: nowrap;
}}
.s-right {{
    display: flex;
    align-items: center;
    gap: 4px;
    white-space: nowrap;
}}
.pill {{
    display: inline-flex;
    align-items: center;
    gap: 3px;
    padding: 0px 5px;
    border-radius: 999px;
    font-size: 8px;
    font-weight: 700;
    line-height: 1.3;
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
    width: 3.5px;
    height: 3.5px;
    border-radius: 50%;
    display: inline-block;
}}
.dot-green {{ background: #34d399; }}
.dot-red {{ background: #f87171; }}
.dot-yellow {{ background: #fbbf24; }}
.time-left {{
    font-size: 8.5px;
    color: #94a3b8;
    font-weight: 500;
}}
.progress-track {{
    width: 100%;
    height: 2px;
    background: #1e293b;
    border-radius: 2px;
    margin: 1px 0;
    overflow: hidden;
}}
.progress-fill {{
    height: 100%;
    background: linear-gradient(90deg, #10b981, #34d399);
}}
</style>

<div class="top-row-container">
<div class="indices-group">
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

<div class="status-box">
<div class="status-header">
<span class="status-title">🏦 STATUS BURSE</span>
<span class="clock-mini">🕒 {acum_es.strftime('%H:%M')} 🇪🇸 | {acum_us.strftime('%H:%M')} 🇺🇸</span>
</div>
<div class="s-row">
<span class="s-label">🇺🇸 Wall Street</span>
<span class="s-right">{ws_status}</span>
</div>
{bara_ws}
<div class="s-row">
<span class="s-label">🇪🇺 Europa / Madrid</span>
<span class="s-right">{eu_status}</span>
</div>
<div class="s-row">
<span class="s-label">₿ Crypto</span>
<span class="s-right"><span class="pill pill-green"><span class="dot dot-green"></span>24/7 ACTIVĂ</span></span>
</div>
</div>
</div>"""

    st.markdown(html_card, unsafe_allow_html=True)

casuta_status_burse()
