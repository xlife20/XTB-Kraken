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

def get_status(acum_es, start_m, end_m, nume_live="DESCHISĂ"):
    if acum_es.weekday() >= 5:
        return "<span class='pill red'>● ÎNCHIS</span> <span class='sub'>Wkd</span>", 0
    m = acum_es.hour * 60 + acum_es.minute
    if m < start_m:
        r = start_m - m
        return f"<span class='pill yel'>● AȘTEPT</span> <span class='sub'>-{r//60}h{r%60:02d}m</span>", 0
    if m <= end_m:
        r = end_m - m
        pct = int((m - start_m) / (end_m - start_m) * 100)
        return f"<span class='pill grn'>● {nume_live}</span> <span class='sub'>-{r//60}h{r%60:02d}m</span>", pct
    return "<span class='pill red'>● ÎNCHIS</span>", 0

@st.fragment(run_every=60)
def casuta_status_burse():
    es = datetime.now(ZoneInfo("Europe/Madrid"))
    us = datetime.now(ZoneInfo("America/New_York"))

    ws_html, ws_pct = get_status(es, 15 * 60 + 30, 22 * 60, "LIVE")
    eu_html, _ = get_status(es, 9 * 60, 17 * 60 + 30, "DESCHISĂ")
    bara = f"<div class='bar'><div style='width:{ws_pct}%'></div></div>" if ws_pct else ""

    indici = (
        get_indice("^GSPC", "S&P 500") +
        get_indice("^IXIC", "NASDAQ") +
        get_indice("^VIX", "VIX")
    )

    st.markdown(f"""<style>
.stApp {{ background:#0b111e; }}
.block-container {{ padding:1rem !important; max-width:100% !important; }}
header[data-testid="stHeader"] {{ background:transparent; }}
.wrap {{ display:flex; align-items:stretch; gap:6px; width:fit-content; font-family:system-ui,sans-serif; color:#f1f5f9; }}
.box {{ background:#132238; border:1px solid #26436c; border-radius:8px; padding:5px 9px; box-shadow:0 3px 10px #0005; }}
.idx {{ background:#132238; border:1px solid #26436c; border-radius:8px; padding:5px 7px; min-width:65px; text-align:center; display:flex; flex-direction:column; justify-content:center; }}
.lbl {{ font-size:8.5px; font-weight:700; color:#93c5fd; }}
.val {{ font-size:12px; font-weight:800; line-height:1.15; }}
.pct {{ font-size:9px; font-weight:700; margin-top:2px; }}
.hdr {{ display:flex; justify-content:space-between; gap:10px; border-bottom:1px solid #1e3a5f; padding-bottom:3px; margin-bottom:3px; font-size:8.5px; font-weight:700; color:#93c5fd; }}
.row {{ display:flex; justify-content:space-between; align-items:center; gap:12px; font-size:9.5px; font-weight:600; padding:1.5px 0; white-space:nowrap; }}
.pill {{ padding:1px 5px; border-radius:99px; font-size:7.5px; font-weight:700; }}
.grn {{ background:#10b98129; color:#34d399; border:1px solid #34d39959; }}
.red {{ background:#ef444429; color:#f87171; border:1px solid #f8717159; }}
.yel {{ background:#f59e0b29; color:#fbbf24; border:1px solid #fbbf2459; }}
.sub {{ font-size:8px; color:#94a3b8; font-weight:500; }}
.bar {{ height:2px; background:#1e293b; border-radius:2px; margin:1px 0; overflow:hidden; }}
.bar div {{ height:100%; background:#34d399; }}
</style>

<div class="wrap">
{indici}
<div class="box" style="display:flex; flex-direction:column; justify-content:space-between;">
<div class="hdr"><span>🏦 STATUS BURSE</span><span style="color:#cbd5e1">🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</span></div>
<div class="row"><span>🇺🇸 Wall Street</span><span>{ws_html}</span></div>
{bara}
<div class="row"><span>🇪🇺 Europa / Madrid</span><span>{eu_html}</span></div>
<div class="row"><span>₿ Crypto</span><span><span class="pill grn">● 24/7 ACTIVĂ</span></span></div>
</div>
</div>""", unsafe_allow_html=True)

casuta_status_burse()
