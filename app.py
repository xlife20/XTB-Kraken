from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="Status Burse Live", page_icon="🏦", layout="wide")

@st.cache_data(ttl=60)
def get_indice(ticker, nume):
    try:
        df = yf.Ticker(ticker).history(period="5d")
        pret, ieri = df["Close"].iloc[-1], df["Close"].iloc[-2]
        pct = (pret - ieri) / ieri * 100
        col, ic = ("#10b981", "▲") if pct >= 0 else ("#ef4444", "▼")
        return f"<div class='idx'><div class='lbl'>{nume}</div><div class='val'>{pret:,.2f}</div><div class='pct' style='color:{col}'>{ic}{pct:+.2f}%</div></div>"
    except Exception:
        return f"<div class='idx'><div class='lbl'>{nume}</div><div class='val'>—</div><div class='pct'>N/A</div></div>"

def get_status(acum_es, start_m, end_m):
    if acum_es.weekday() >= 5:
        return "<span class='pill red'>● ÎNCHIS</span>"
    m = acum_es.hour * 60 + acum_es.minute
    if m < start_m:
        return "<span class='pill yel'>● AȘTEPT</span>"
    if m <= end_m:
        return "<span class='pill grn'>● DESCHIS</span>"
    return "<span class='pill red'>● ÎNCHIS</span>"

@st.fragment(run_every=60)
def casuta_status_burse():
    es = datetime.now(ZoneInfo("Europe/Madrid"))
    us = datetime.now(ZoneInfo("America/New_York"))

    ws_html = get_status(es, 15 * 60 + 30, 22 * 60)
    eu_html = get_status(es, 9 * 60, 17 * 60 + 30)

    indici = (
        get_indice("^GSPC", "S&P 500") +
        get_indice("^IXIC", "NASDAQ") +
        get_indice("^VIX", "VIX")
    )

    st.markdown(f"""<style>
.stApp {{ background:#0b111e; }}
.block-container {{ padding:0.8rem !important; max-width:100% !important; }}
header[data-testid="stHeader"] {{ background:transparent; }}
.wrap {{ display:flex; align-items:stretch; gap:4px; width:fit-content; font-family:system-ui,sans-serif; color:#f1f5f9; }}
.idx {{ background:#132238; border:1px solid #26436c; border-radius:6px; padding:4px 6px; width:fit-content; text-align:center; display:flex; flex-direction:column; justify-content:center; white-space:nowrap; }}
.lbl {{ font-size:7px; font-weight:700; color:#93c5fd; line-height:1.2; }}
.val {{ font-size:7px; font-weight:800; line-height:1.2; margin:1px 0; }}
.pct {{ font-size:7px; font-weight:700; line-height:1.2; }}
.box {{ background:#132238; border:1px solid #26436c; border-radius:6px; padding:4px 7px; width:fit-content; display:flex; flex-direction:column; justify-content:space-between; }}
.hdr {{ display:flex; justify-content:space-between; gap:6px; border-bottom:1px solid #1e3a5f; padding-bottom:2px; margin-bottom:2px; font-size:7px; font-weight:700; color:#93c5fd; white-space:nowrap; }}
.row {{ display:flex; justify-content:space-between; align-items:center; gap:8px; font-size:7px; font-weight:600; padding:1px 0; white-space:nowrap; }}
.pill {{ padding:1px 4px; border-radius:99px; font-size:4px; font-weight:700; line-height:1.1; }}
.grn {{ background:#10b98129; color:#34d399; border:1px solid #34d39959; }}
.red {{ background:#ef444429; color:#f87171; border:1px solid #f8717159; }}
.yel {{ background:#f59e0b29; color:#fbbf24; border:1px solid #fbbf2459; }}
</style>

<div class="wrap">
{indici}
<div class="box">
<div class="hdr"><span>🏦 BURSE</span><span style="color:#cbd5e1">🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</span></div>
<div class="row"><span>🇺🇸 Wall Street</span>{ws_html}</div>
<div class="row"><span>🇪🇺 Europa / Madrid</span>{eu_html}</div>
<div class="row"><span>₿ Crypto</span><span class="pill grn">● DESCHIS</span></div>
</div>
</div>""", unsafe_allow_html=True)

casuta_status_burse()
