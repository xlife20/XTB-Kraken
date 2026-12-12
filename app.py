from datetime import datetime
from zoneinfo import ZoneInfo
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

st.set_page_config(
    page_title="XTB-Kraken | Investment Dashboard",
    page_icon="🟢",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Stil CSS global inspirat din LWIX Emerald Dark Dashboard
st.markdown("""
<style>
    /* Fundal general */
    .stApp {
        background-color: #070b0a;
        color: #f8fafc;
        font-family: 'Inter', 'Segoe UI', sans-serif;
    }
    section[data-testid="stSidebar"] {
        background-color: #0b1210;
        border-right: 1px solid #152620;
    }
    /* Carduri */
    .lwix-card {
        background-color: #0d1613;
        border: 1px solid #182c25;
        border-radius: 16px;
        padding: 18px 20px;
        margin-bottom: 14px;
        box-shadow: 0 6px 20px rgba(0, 0, 0, 0.4);
    }
    .lwix-title {
        font-size: 13px;
        color: #8ba39b;
        font-weight: 600;
        margin-bottom: 6px;
    }
    .lwix-value {
        font-size: 26px;
        font-weight: 800;
        color: #ffffff;
        letter-spacing: -0.5px;
    }
    .badge-emerald {
        background: rgba(16, 185, 129, 0.15);
        color: #10b981;
        border: 1px solid rgba(16, 185, 129, 0.35);
        padding: 3px 9px;
        border-radius: 20px;
        font-size: 11.5px;
        font-weight: 700;
    }
    .badge-red {
        background: rgba(239, 68, 68, 0.15);
        color: #f87171;
        border: 1px solid rgba(239, 68, 68, 0.35);
        padding: 3px 9px;
        border-radius: 20px;
        font-size: 11.5px;
        font-weight: 700;
    }
    .badge-yellow {
        background: rgba(245, 158, 11, 0.15);
        color: #fbbf24;
        border: 1px solid rgba(245, 158, 11, 0.35);
        padding: 3px 9px;
        border-radius: 20px;
        font-size: 11.5px;
        font-weight: 700;
    }
    .market-item {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 10px 0;
        border-bottom: 1px solid #152620;
        font-size: 13.5px;
    }
    .market-item:last-child { border-bottom: none; }
    .progress-bg {
        width: 100%;
        height: 6px;
        background: #152620;
        border-radius: 6px;
        margin: 8px 0;
        overflow: hidden;
    }
    .progress-fill {
        height: 100%;
        background: linear-gradient(90deg, #059669, #10b981);
        border-radius: 6px;
    }
</style>
""", unsafe_allow_html=True)

@st.cache_data(ttl=60)
def get_ticker_info(ticker):
    try:
        data = yf.Ticker(ticker).history(period="5d")
        if len(data) >= 2:
            ieri = data["Close"].iloc[-2]
            azi = data["Close"].iloc[-1]
            pct = ((azi - ieri) / ieri) * 100
            return azi, pct
    except Exception:
        pass
    return 0.0, 0.0

# --- SIDEBAR (Meniu lateral stil LWIX) ---
with st.sidebar:
    st.markdown("### 🟢 XTB · KRAKEN")
    st.caption("INVESTMENT DASHBOARD")
    st.markdown("---")
    pagina = st.radio(
        "Navigare",
        ["📊 Dashboard Principal", "🏦 Status Burse Live", "₿ Portofoliu Crypto", "📈 Acțiuni & ETF"],
        label_visibility="collapsed"
    )
    st.markdown("---")
    st.markdown("""
    <div class="lwix-card" style="padding:12px;">
        <div style="font-size:12px; color:#8ba39b;">Cont Conectat</div>
        <div style="font-size:14px; font-weight:700; color:#10b981;">● XTB + Kraken Live</div>
    </div>
    """, unsafe_allow_html=True)

# --- FUNCȚIE STATUS BURSE LIVE (Actualizare la 60s) ---
@st.fragment(run_every=60)
def widget_status_burse():
    acum_es = datetime.now(ZoneInfo("Europe/Madrid"))
    acum_us = datetime.now(ZoneInfo("America/New_York"))
    min_es = acum_es.hour * 60 + acum_es.minute

    # Status Wall Street
    if acum_es.weekday() >= 5:
        ws_status = "<span class='badge-red'>● ÎNCHIS (Weekend)</span>"
        bara = ""
    elif min_es < 15 * 60 + 30:
        r = (15 * 60 + 30) - min_es
        ws_status = f"<span class='badge-yellow'>⏳ Deschide în {r//60}h {r%60:02d}m</span>"
        bara = ""
    elif min_es <= 22 * 60:
        r = (22 * 60) - min_es
        pct_sesiune = int(((min_es - 930) / 390) * 100)
        ws_status = f"<span class='badge-emerald'>● LIVE · -{r//60}h {r%60:02d}m</span>"
        bara = f"<div class='progress-bg'><div class='progress-fill' style='width:{pct_sesiune}%;'></div></div>"
    else:
        ws_status = "<span class='badge-red'>● ÎNCHIS</span>"
        bara = ""

    # Status Europa
    if acum_es.weekday() >= 5:
        eu_status = "<span class='badge-red'>● ÎNCHISĂ</span>"
    elif 9 * 60 <= min_es <= 17 * 60 + 30:
        r = (17 * 60 + 30) - min_es
        eu_status = f"<span class='badge-emerald'>● DESCHISĂ · -{r//60}h {r%60:02d}m</span>"
    else:
        eu_status = "<span class='badge-red'>● ÎNCHISĂ</span>"

    st.markdown(f"""
    <div class="lwix-card">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
            <span style="font-weight:700; font-size:15px; color:#10b981;">🏦 STATUS BURSE LIVE</span>
            <span style="font-size:12px; color:#8ba39b;">🕒 {acum_es.strftime('%H:%M')} 🇪🇸 | {acum_us.strftime('%H:%M')} 🇺🇸</span>
        </div>
        <div class="market-item">
            <span>🇺🇸 <b>Wall Street (NYSE)</b></span>
            <span>{ws_status}</span>
        </div>
        {bara}
        <div class="market-item">
            <span>🇪🇺 <b>Europa / Madrid</b></span>
            <span>{eu_status}</span>
        </div>
        <div class="market-item">
            <span>₿ <b>Piața Crypto</b></span>
            <span><span class='badge-emerald'>● 24/7 ACTIVĂ</span></span>
        </div>
    </div>
    """, unsafe_allow_html=True)

# --- LAYOUT PRINCIPAL ---
col_main, col_right = st.columns([2.2, 1])

with col_main:
    # Rândul 1: Sold Portofoliu + Grafic Bare Verzi
    c1, c2 = st.columns([1, 1.6])
    with c1:
        st.markdown("""
        <div class="lwix-card" style="height:260px; display:flex; flex-direction:column; justify-content:space-between;">
            <div>
                <div class="lwix-title">VALOARE PORTOFOLIU</div>
                <div class="lwix-value">2,763.52 €</div>
                <div style="margin-top:6px;"><span class="badge-emerald">▲ +4.85% luna aceasta</span></div>
            </div>
            <div>
                <div class="lwix-title">PROFIT / PIERDERE TOTAL</div>
                <div style="font-size:20px; font-weight:700; color:#f87171;">-46.94 € (-1.67%)</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    with c2:
        # Grafic cu bare verzi (stil LWIX)
        luni = ["Iul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        valori = [1850, 2100, 1980, 2340, 2590, 2763]
        fig_bar = go.Figure(go.Bar(
            x=luni, y=valori,
            marker=dict(color=["#064e3b", "#047857", "#059669", "#10b981", "#34d399", "#10b981"], cornerradius=6)
        ))
        fig_bar.update_layout(
            title=dict(text="Evoluție Portofoliu (€)", font=dict(size=14, color="#8ba39b")),
            paper_bgcolor="#0d1613", plot_bgcolor="#0d1613",
            margin=dict(l=15, r=15, t=40, b=15), height=260,
            xaxis=dict(showgrid=False, color="#8ba39b"),
            yaxis=dict(showgrid=True, gridcolor="#152620", color="#8ba39b")
        )
        st.plotly_chart(fig_bar, use_container_width=True, config={"displayModeBar": False})

    # Rândul 2: 3 Mini-Carduri Indici Live (S&P 500, NASDAQ, BTC/EUR)
    sp_val, sp_pct = get_ticker_info("^GSPC")
    nas_val, nas_pct = get_ticker_info("^IXIC")
    btc_val, btc_pct = get_ticker_info("BTC-EUR")

    m1, m2, m3 = st.columns(3)
    for col, nume, val, pct in [
        (m1, "S&P 500", f"{sp_val:,.2f}", sp_pct),
        (m2, "NASDAQ", f"{nas_val:,.2f}", nas_pct),
        (m3, "BTC / EUR", f"{btc_val:,.0f} €", btc_pct),
    ]:
        badge_cls = "badge-emerald" if pct >= 0 else "badge-red"
        semn = "▲" if pct >= 0 else "▼"
        with col:
            st.markdown(f"""
            <div class="lwix-card">
                <div class="lwix-title">{nume}</div>
                <div style="font-size:20px; font-weight:800; margin:4px 0;">{val}</div>
                <span class="{badge_cls}">{semn} {pct:+.2f}%</span>
            </div>
            """, unsafe_allow_html=True)

with col_right:
    # Grafic Inelar Alocare Active (stil LWIX dreapta sus)
    fig_donut = go.Figure(go.Pie(
        labels=["Acțiuni", "Crypto", "ETF-uri", "Aur/Argint"],
        values=[82.3, 6.3, 6.3, 5.1],
        hole=0.68,
        marker=dict(colors=["#10b981", "#059669", "#34d399", "#064e3b"]),
        textinfo="none"
    ))
    fig_donut.update_layout(
        title=dict(text="Alocare Portofoliu", font=dict(size=14, color="#8ba39b")),
        annotations=[dict(text="<b>82.3%</b><br>Acțiuni", x=0.5, y=0.5, font_size=14, font_color="#ffffff", showarrow=False)],
        paper_bgcolor="#0d1613", plot_bgcolor="#0d1613",
        margin=dict(l=15, r=15, t=40, b=15), height=260,
        showlegend=True, legend=dict(font=dict(color="#8ba39b", size=11), orientation="h", y=-0.15)
    )
    st.plotly_chart(fig_donut, use_container_width=True, config={"displayModeBar": False})

    # Caseta ta STATUS BURSE LIVE integrată în coloana din dreapta
    widget_status_burse()
