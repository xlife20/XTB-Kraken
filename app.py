import streamlit as st
from datetime import datetime
import pytz
import yfinance as yf
from ui_components import apply_global_theme, render_settings_button

# 1. CONFIGURARE PAGINĂ & APLICARE TEMĂ GLOBALĂ
st.set_page_config(
    page_title="NEXUS LIVE // XTB & Kraken Terminal",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed"
)

th = apply_global_theme()

if "active_page" not in st.session_state:
    st.session_state.active_page = "Acasă"

# 2. INDICI MACRO LIVE (S&P 500, NASDAQ, VIX)
@st.cache_data(ttl=600)
def get_macro_bar():
    res = {}
    for name, sym in {"S&P 500": "^GSPC", "NASDAQ": "^IXIC", "VIX": "^VIX"}.items():
        try:
            h = yf.Ticker(sym).history(period="2d")
            c, p = float(h["Close"].iloc[-1]), float(h["Close"].iloc[-2])
            res[name] = (c, ((c - p) / p) * 100)
        except Exception:
            res[name] = (0.0, 0.0)
    return res

pulse = get_macro_bar()
now_es = datetime.now(pytz.timezone("Europe/Madrid")).strftime("%H:%M")
now_us = datetime.now(pytz.timezone("America/New_York")).strftime("%H:%M")

# 3. BARA SUPERIOARĂ CU INDICI & CEAS LIVE
sp_v, sp_c = pulse["S&P 500"]
nq_v, nq_c = pulse["NASDAQ"]
vx_v, vx_c = pulse["VIX"]

st.markdown(f"""
<div class="hud-box" style="border-left: 3px solid {th['c1']}; padding: 10px 18px; margin-bottom: 14px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;">
    <div style="font-family: 'Orbitron', sans-serif; font-weight: 800; font-size: 1rem; letter-spacing: 1.5px;">
        <span style="color:{th['c2']}">XTB</span> // <span style="color:{th['c1']}">KRAKEN</span> QUANTUM TERMINAL
    </div>
    <div style="display: flex; gap: 22px; font-size: 0.82rem;">
        <span><b>S&P 500:</b> <span style="color:{th['c1']}">{sp_v:,.1f}</span> <span style="color:{'#00FF66' if sp_c>=0 else '#FF5722'}">({sp_c:+.2f}%)</span></span>
        <span><b>NASDAQ:</b> <span style="color:{th['c1']}">{nq_v:,.1f}</span> <span style="color:{'#00FF66' if nq_c>=0 else '#FF5722'}">({nq_c:+.2f}%)</span></span>
        <span><b>VIX:</b> <span style="color:{th['c1']}">{vx_v:.2f}</span> <span style="color:{'#FF5722' if vx_c>=0 else '#00FF66'}">({vx_c:+.2f}%)</span></span>
    </div>
    <div style="font-size: 0.78rem; color: #94A3B8;">
        🕒 <b>{now_es} ES</b> | <b>{now_us} US</b> &nbsp;•&nbsp; <span style="color:#00FF66">● LIVE</span>
    </div>
</div>
""", unsafe_allow_html=True)

# 4. MENIU DE NAVIGARE CU TOATE PAGINILE TALE + ICONIȚA ⚙️
cols = st.columns((1, 1, 1, 1, 1, 1, 0.22))

pages_map = [
    ("🌐 Acasă", "Acasă"),
    ("🔵 XTB", "XTB"),
    ("🟠 Kraken", "Kraken"),
    ("👁️ Urmărește", "Urmareste"),
    ("⭐ Recomandat", "Recomandat"),
    ("📥 Import", "Import"),
]

for idx, (label, key) in enumerate(pages_map):
    if cols[idx].button(label, use_container_width=True):
        st.session_state.active_page = key

with cols[6]:
    render_settings_button()

st.write("")

# 5. ÎNCĂRCARE DINAMICĂ A PAGINII SELECTATE
page = st.session_state.active_page

if page == "Acasă":
    import acasa
    if hasattr(acasa, "show"): acasa.show()
    elif hasattr(acasa, "render"): acasa.render()
    elif hasattr(acasa, "main"): acasa.main()

elif page == "XTB":
    import xtb
    if hasattr(xtb, "show"): xtb.show()
    elif hasattr(xtb, "render"): xtb.render()
    elif hasattr(xtb, "main"): xtb.main()

elif page == "Kraken":
    import kraken
    if hasattr(kraken, "show"): kraken.show()
    elif hasattr(kraken, "render"): kraken.render()
    elif hasattr(kraken, "main"): kraken.main()

elif page == "Urmareste":
    import urmareste
    if hasattr(urmareste, "show"): urmareste.show()
    elif hasattr(urmareste, "render"): urmareste.render()
    elif hasattr(urmareste, "main"): urmareste.main()

elif page == "Recomandat":
    import recomandat
    if hasattr(recomandat, "show"): recomandat.show()
    elif hasattr(recomandat, "render"): recomandat.render()
    elif hasattr(recomandat, "main"): recomandat.main()

elif page == "Import":
    import import_date
    if hasattr(import_date, "show"): import_date.show()
    elif hasattr(import_date, "render"): import_date.render()
    elif hasattr(import_date, "main"): import_date.main()
