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
            culoare = "#4ade80" if pct >= 0 else "#f87171"
            icon = "▲" if pct >= 0 else "▼"
            pret_fmt = f"{pret_curent:,.2f}"
            return (
                f"<div style='font-weight:700; color:#f8fafc; font-size:13.5px;'>{pret_fmt}</div>"
                f"<div style='color:{culoare}; font-weight:700; font-size:11.5px;'>{icon} {pct:+.2f}%</div>"
            )
    except Exception:
        pass
    return "<div style='color:#94a3b8;'>N/A</div>"

def get_status_europa(acum_es):
    if acum_es.weekday() >= 5:
        return "<span class='badge badge-red'>🔴 ÎNCHISĂ</span> <span class='sub-txt'>(Weekend)</span>"
    minute_zi = acum_es.hour * 60 + acum_es.minute
    deschidere = 9 * 60
    inchidere = 17 * 60 + 30

    if minute_zi < deschidere:
        ramase = deschidere - minute_zi
        return f"<span class='badge badge-yellow'>⏳ ÎN AȘTEPTARE</span> <span class='sub-txt'>deschidere în {ramase // 60}h {ramase % 60:02d}m</span>"
    elif minute_zi <= inchidere:
        ramase = inchidere - minute_zi
        return f"<span class='badge badge-green'>🟢 DESCHISĂ</span> <span class='sub-txt'>închidere în {ramase // 60}h {ramase % 60:02d}m</span>"
    else:
        return "<span class='badge badge-red'>🔴 ÎNCHISĂ</span> <span class='sub-txt'>(După program)</span>"

def get_status_us(acum_es):
    minute_es = acum_es.hour * 60 + acum_es.minute
    deschidere_ws = 15 * 60 + 30
    inchidere_ws = 22 * 60

    if acum_es.weekday() >= 5:
        return "<span class='badge badge-red'>🔴 ÎNCHIS</span> <span class='sub-txt'>(Weekend)</span>", ""
    elif minute_es < deschidere_ws:
        ramase = deschidere_ws - minute_es
        return f"<span class='badge badge-yellow'>⏳ ÎN AȘTEPTARE</span> <span class='sub-txt'>deschidere la 15:30 ({ramase // 60}h {ramase % 60:02d}m)</span>", ""
    elif minute_es <= inchidere_ws:
        ramase = inchidere_ws - minute_es
        ora_zecimal = acum_es.hour + acum_es.minute / 60
        prog = min(7, max(0, round(ora_zecimal - 15.5)))
        procent = int(((minute_es - deschidere_ws) / (inchidere_ws - deschidere_ws)) * 100)
        bara_html = f"""
        <div class='progress-container'>
            <div class='progress-bar' style='width: {procent}%;'></div>
        </div>
        """
        return f"<span class='badge badge-green'>🟢 LIVE</span> <span class='sub-txt'>închidere în {ramase // 60}h {ramase % 60:02d}m ({prog}/7h)</span>", bara_html
    else:
        return "<span class='badge badge-red'>🔴 ÎNCHIS</span> <span class='sub-txt'>(Sesiune încheiată)</span>", ""

@st.fragment(run_every=60)
def casuta_status_burse():
    acum_es = datetime.now(ZoneInfo("Europe/Madrid"))
    acum_us = datetime.now(ZoneInfo("America/New_York"))

    ws_badge, bara_html = get_status_us(acum_es)
    eu_badge = get_status_europa(acum_es)

    sp = get_date_indice("^GSPC")
    nas = get_date_indice("^IXIC")
    vix = get_date_indice("^VIX")

    html_card = f"""<style>
.status-card {{
    background: linear-gradient(145deg, #132238 0%, #0f172a 100%);
    border: 1px solid #26436c;
    border-radius: 14px;
    padding: 20px 24px;
    color: #f8fafc;
    font-family: 'Segoe UI', system-ui, sans-serif;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
    max-width: 540px;
    margin: 0 auto;
}}
.card-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid #1e3a5f;
    padding-bottom: 12px;
    margin-bottom: 14px;
}}
.status-title {{
    font-size: 14px;
    font-weight: 800;
    letter-spacing: 0.8px;
    color: #93c5fd;
}}
.clocks {{
    font-size: 13px;
    font-weight: 600;
    color: #cbd5e1;
    background: #0b1324;
    padding: 4px 10px;
    border-radius: 8px;
    border: 1px solid #1e3a5f;
}}
.market-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 9px 0;
    border-bottom: 1px solid rgba(30, 58, 95, 0.5);
    font-size: 14px;
}}
.market-row:last-child {{
    border-bottom: none;
    padding-bottom: 0;
}}
.market-name {{
    font-weight: 600;
    color: #e2e8f0;
}}
.badge {{
    padding: 3px 9px;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 700;
}}
.badge-green {{ background: rgba(34, 197, 94, 0.15); color: #4ade80; border: 1px solid rgba(74, 222, 128, 0.3); }}
.badge-red {{ background: rgba(239, 68, 68, 0.15); color: #f87171; border: 1px solid rgba(248, 113, 113, 0.3); }}
.badge-yellow {{ background: rgba(234, 179, 8, 0.15); color: #facc15; border: 1px solid rgba(250, 204, 21, 0.3); }}
.sub-txt {{
    font-size: 12.5px;
    color: #94a3b8;
    margin-left: 6px;
}}
.progress-container {{
    width: 100%;
    height: 6px;
    background: #1e293b;
    border-radius: 4px;
    margin: 8px 0 4px 0;
    overflow: hidden;
}}
.progress-bar {{
    height: 100%;
    background: linear-gradient(90deg, #22c55e, #4ade80);
    border-radius: 4px;
}}
.indices-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
    background: rgba(11, 19, 36, 0.85);
    padding: 10px 12px;
    border-radius: 10px;
    margin-top: 12px;
    border: 1px solid #1e3a5f;
    text-align: center;
}}
.index-box {{
    border-right: 1px solid #1e3a5f;
}}
.index-box:last-child {{
    border-right: none;
}}
.index-label {{
    font-size: 11px;
    font-weight: 700;
    color: #94a3b8;
    margin-bottom: 3px;
    letter-spacing: 0.5px;
}}
</style>

<div class="status-card">
<div class="card-top">
<div class="status-title">🏦 STATUS BURSE LIVE</div>
<div class="clocks">🕒 {acum_es.strftime('%H:%M')} 🇪🇸 &nbsp;|&nbsp; {acum_us.strftime('%H:%M')} 🇺🇸</div>
</div>

<div class="market-row">
<span class="market-name">🇺🇸 Wall Street (NYSE)</span>
<div>{ws_badge}</div>
</div>

{bara_html}

<div class="market-row">
<span class="market-name">🇪🇺 Europa / Madrid</span>
<div>{eu_badge}</div>
</div>

<div class="market-row">
<span class="market-name">₿ Piața Crypto</span>
<div><span class="badge badge-green">🟢 24/7 ACTIVĂ</span></div>
</div>

<div class="indices-grid">
<div class="index-box">
<div class="index-label">S&P 500</div>
{sp}
</div>
<div class="index-box">
<div class="index-label">NASDAQ</div>
{nas}
</div>
<div class="index-box">
<div class="index-label">INDICE VIX</div>
{vix}
</div>
</div>
</div>"""

    st.markdown(html_card, unsafe_allow_html=True)

casuta_status_burse()
