from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Status Burse Live", page_icon="🏦", layout="centered")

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
    return "<div class='idx-price'>N/A</div><div class='idx-pct' style='color:#64748b;'>—</div>"

def get_status_europa(acum_es):
    if acum_es.weekday() >= 5:
        return "<span class='pill pill-red'><span class='dot dot-red'></span> ÎNCHISĂ</span><span class='time-left'>Weekend</span>"
    minute_zi = acum_es.hour * 60 + acum_es.minute
    deschidere = 9 * 60
    inchidere = 17 * 60 + 30

    if minute_zi < deschidere:
        ramase = deschidere - minute_zi
        return f"<span class='pill pill-yellow'><span class='dot dot-yellow'></span> ÎN AȘTEPTARE</span><span class='time-left'>deschidere în {ramase // 60}h {ramase % 60:02d}m</span>"
    elif minute_zi <= inchidere:
        ramase = inchidere - minute_zi
        return f"<span class='pill pill-green'><span class='dot dot-green'></span> DESCHISĂ</span><span class='time-left'>închidere în {ramase // 60}h {ramase % 60:02d}m</span>"
    else:
        return "<span class='pill pill-red'><span class='dot dot-red'></span> ÎNCHISĂ</span><span class='time-left'>După program</span>"

def get_status_us(acum_es):
    minute_es = acum_es.hour * 60 + acum_es.minute
    deschidere_ws = 15 * 60 + 30
    inchidere_ws = 22 * 60

    if acum_es.weekday() >= 5:
        return "<span class='pill pill-red'><span class='dot dot-red'></span> ÎNCHIS</span><span class='time-left'>Weekend</span>", 0
    elif minute_es < deschidere_ws:
        ramase = deschidere_ws - minute_es
        return f"<span class='pill pill-yellow'><span class='dot dot-yellow'></span> ÎN AȘTEPTARE</span><span class='time-left'>deschidere în {ramase // 60}h {ramase % 60:02d}m</span>", 0
    elif minute_es <= inchidere_ws:
        ramase = inchidere_ws - minute_es
        ora_zecimal = acum_es.hour + acum_es.minute / 60
        prog = min(7, max(0, round(ora_zecimal - 15.5)))
        procent = int(((minute_es - deschidere_ws) / (inchidere_ws - deschidere_ws)) * 100)
        return f"<span class='pill pill-green'><span class='dot dot-green'></span> LIVE</span><span class='time-left'>închidere în {ramase // 60}h {ramase % 60:02d}m ({prog}/7h)</span>", procent
    else:
        return "<span class='pill pill-red'><span class='dot dot-red'></span> ÎNCHIS</span><span class='time-left'>Sesiune încheiată</span>", 0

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
        bara_ws = f"""<div class='progress-track'><div class='progress-fill' style='width:{procent_ws}%;'></div></div>"""

    html_card = f"""<style>
.stApp {{
    background-color: #0b111e;
}}
.card-box {{
    background: #121c2d;
    border: 1px solid #1f2e47;
    border-radius: 16px;
    padding: 24px 28px;
    max-width: 560px;
    margin: 10px auto;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.5);
    color: #f1f5f9;
}}
.header-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding-bottom: 16px;
    border-bottom: 1px solid #1e2d45;
    margin-bottom: 16px;
}}
.header-title {{
    font-size: 16px;
    font-weight: 800;
    letter-spacing: 0.6px;
    color: #93c5fd;
    display: flex;
    align-items: center;
    gap: 8px;
}}
.clock-pill {{
    background: #0b1220;
    border: 1px solid #1e2d45;
    border-radius: 8px;
    padding: 5px 12px;
    font-size: 13px;
    font-weight: 600;
    color: #cbd5e1;
}}
.row-item {{
    padding: 12px 0;
    border-bottom: 1px solid #1a273d;
}}
.row-item.no-border {{
    border-bottom: none;
}}
.row-flex {{
    display: flex;
    justify-content: space-between;
    align-items: center;
}}
.mkt-label {{
    font-size: 15px;
    font-weight: 600;
    color: #f8fafc;
    display: flex;
    align-items: center;
    gap: 8px;
}}
.status-right {{
    display: flex;
    align-items: center;
    gap: 10px;
}}
.pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 700;
    letter-spacing: 0.4px;
}}
.pill-green {{
    background: rgba(16, 185, 129, 0.14);
    color: #34d399;
    border: 1px solid rgba(52, 211, 153, 0.35);
}}
.pill-red {{
    background: rgba(239, 68, 68, 0.14);
    color: #f87171;
    border: 1px solid rgba(248, 113, 113, 0.35);
}}
.pill-yellow {{
    background: rgba(245, 158, 11, 0.14);
    color: #fbbf24;
    border: 1px solid rgba(251, 191, 36, 0.35);
}}
.dot {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    display: inline-block;
}}
.dot-green {{ background: #34d399; box-shadow: 0 0 6px #34d399; }}
.dot-red {{ background: #f87171; }}
.dot-yellow {{ background: #fbbf24; }}
.time-left {{
    font-size: 13px;
    color: #94a3b8;
    font-weight: 500;
}}
.progress-track {{
    width: 100%;
    height: 6px;
    background: #1e293b;
    border-radius: 4px;
    margin-top: 12px;
    overflow: hidden;
}}
.progress-fill {{
    height: 100%;
    background: linear-gradient(90deg, #10b981, #34d399);
    border-radius: 4px;
}}
.indices-panel {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    background: #0d1524;
    border: 1px solid #1e2d45;
    border-radius: 12px;
    padding: 14px 8px;
    margin-top: 14px;
    text-align: center;
}}
.idx-col {{
    border-right: 1px solid #1e2d45;
}}
.idx-col:last-child {{
    border-right: none;
}}
.idx-name {{
    font-size: 11px;
    font-weight: 700;
    color: #94a3b8;
    letter-spacing: 0.6px;
    margin-bottom: 4px;
}}
.idx-price {{
    font-size: 16px;
    font-weight: 800;
    color: #f8fafc;
    margin-bottom: 2px;
}}
.idx-pct {{
    font-size: 12px;
    font-weight: 700;
}}
</style>

<div class="card-box">
<div class="header-bar">
<div class="header-title">🏦 STATUS BURSE LIVE</div>
<div class="clock-pill">🕒 {acum_es.strftime('%H:%M')} 🇪🇸 &nbsp;|&nbsp; {acum_us.strftime('%H:%M')} 🇺🇸</div>
</div>

<div class="row-item">
<div class="row-flex">
<div class="mkt-label">🇺🇸 Wall Street (NYSE)</div>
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
<div class="status-right"><span class="pill pill-green"><span class="dot dot-green"></span> 24/7 ACTIVĂ</span></div>
</div>
</div>

<div class="indices-panel">
<div class="idx-col">
<div class="idx-name">S&P 500</div>
{sp}
</div>
<div class="idx-col">
<div class="idx-name">NASDAQ</div>
{nas}
</div>
<div class="idx-col">
<div class="idx-name">INDICE VIX</div>
{vix}
</div>
</div>
</div>"""

    st.markdown(html_card, unsafe_allow_html=True)

casuta_status_burse()
