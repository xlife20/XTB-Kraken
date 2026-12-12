from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Comparație 10 Fonturi", page_icon="🔤", layout="wide")

@st.cache_data(ttl=60)
def get_indice(ticker, nume):
    try:
        df = yf.Ticker(ticker).history(period="5d")
        pret, ieri = df["Close"].iloc[-1], df["Close"].iloc[-2]
        pct = (pret - ieri) / ieri * 100
        col, ic = ("#10b981", "▲") if pct >= 0 else ("#ef4444", "▼")
        return f"<div class='idx'><div class='lbl'>{nume}</div><div class='val'>{pret:,.2f}</div><div class='pct' style='color:{col}'>{ic} {pct:+.2f}%</div></div>"
    except Exception:
        return f"<div class='idx'><div class='lbl'>{nume}</div><div class='val'>—</div><div class='pct'>N/A</div></div>"

def get_status(acum_es, start_m, end_m):
    if acum_es.weekday() >= 5:
        return "<span class='st-red'>● ÎNCHIS</span>"
    m = acum_es.hour * 60 + acum_es.minute
    if m < start_m:
        return "<span class='st-yel'>● AȘTEPT</span>"
    if m <= end_m:
        return "<span class='st-grn'>● DESCHIS</span>"
    return "<span class='st-red'>● ÎNCHIS</span>"

@st.fragment(run_every=60)
def afiseaza_modele():
    es = datetime.now(ZoneInfo("Europe/Madrid"))
    us = datetime.now(ZoneInfo("America/New_York"))

    ws_html = get_status(es, 15 * 60 + 30, 22 * 60)
    eu_html = get_status(es, 9 * 60, 17 * 60 + 30)
    indici = (
        get_indice("^GSPC", "S&P 500") +
        get_indice("^IXIC", "NASDAQ") +
        get_indice("^VIX", "VIX")
    )

    modele = [
        ("MODEL 1 — Source Sans Pro (Nativ Streamlit)", '"Source Sans Pro", sans-serif'),
        ("MODEL 2 — Inter (Fintech Modern)", '"Inter", sans-serif'),
        ("MODEL 3 — Roboto (Google / Android)", '"Roboto", sans-serif'),
        ("MODEL 4 — JetBrains Mono (Terminal / Trading)", '"JetBrains Mono", monospace'),
        ("MODEL 5 — Segoe UI (Windows Clean)", '"Segoe UI", sans-serif'),
        ("MODEL 6 — Montserrat (Geometric Modern)", '"Montserrat", sans-serif'),
        ("MODEL 7 — Poppins (Rotunjit / Aerisit)", '"Poppins", sans-serif'),
        ("MODEL 8 — IBM Plex Sans (Corporate / Bloomberg)", '"IBM Plex Sans", sans-serif'),
        ("MODEL 9 — Fira Code (Cifre Aliniate)", '"Fira Code", monospace'),
        ("MODEL 10 — Oswald (Condensat / Îngust)", '"Oswald", sans-serif'),
    ]

    # Încărcăm fonturile Google Fonts ca să se vadă exact pe orice dispozitiv
    st.markdown("""
    <link href="https://googleapis.com" rel="stylesheet">
    <style>
    .stApp { background:#0b111e; }
    .block-container { padding:0.8rem 1.2rem !important; max-width:100% !important; }
    header[data-testid="stHeader"] { background:transparent; }
    .model-block { margin-bottom:12px; }
    .model-tag { font-size:11px; font-weight:700; color:#64748b; margin-bottom:4px; font-family:system-ui,sans-serif; }
    .wrap { display:flex; align-items:stretch; gap:5px; width:fit-content; color:#f1f5f9; }
    .idx { background:#132238; border:1px solid #26436c; border-radius:6px; padding:5px 8px; width:fit-content; text-align:center; display:flex; flex-direction:column; justify-content:center; white-space:nowrap; }
    .lbl { font-size:8.5px; font-weight:600; color:#93c5fd; line-height:1.15; }
    .val { font-size:11px; font-weight:700; margin:1.5px 0; line-height:1.15; }
    .pct { font-size:9px; font-weight:600; line-height:1.15; }
    .box { background:#132238; border:1px solid #26436c; border-radius:6px; padding:5px 9px; width:fit-content; display:flex; flex-direction:column; justify-content:space-between; }
    .hdr { display:flex; justify-content:space-between; gap:10px; border-bottom:1px solid #1e3a5f; padding-bottom:2px; margin-bottom:2px; font-size:9px; font-weight:600; color:#93c5fd; white-space:nowrap; line-height:1.15; }
    .row { display:flex; justify-content:space-between; align-items:center; gap:11px; font-size:9.5px; font-weight:400; padding:1px 0; white-space:nowrap; line-height:1.15; }
    .st-grn { color:#34d399; font-weight:600; }
    .st-red { color:#f87171; font-weight:600; }
    .st-yel { color:#fbbf24; font-weight:600; }
    </style>
    """, unsafe_allow_html=True)

    html_all = ""
    for titlu, font_css in modele:
        html_all += f"""
        <div class="model-block">
            <div class="model-tag">{titlu}</div>
            <div class="wrap" style='font-family:{font_css};'>
                {indici}
                <div class="box">
                    <div class="hdr"><span>🏦 STATUS BURSE</span><span style="color:#cbd5e1">🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</span></div>
                    <div class="row"><span>🇺🇸 Wall Street:</span>{ws_html}</div>
                    <div class="row"><span>🇪🇺 Europa / Madrid:</span>{eu_html}</div>
                    <div class="row"><span>₿ Piața Crypto:</span><span class="st-grn">● DESCHIS</span></div>
                </div>
            </div>
        </div>
        """

    st.markdown(html_all, unsafe_allow_html=True)

afiseaza_modele()
