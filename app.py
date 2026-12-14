import time
from datetime import datetime, timedelta, timezone
import pandas as pd, streamlit as st, yfinance as yf

from utils import gh_get, num, cur_xtb, prep_kr, fx_live, fx_ist, info_live
from xtb import tbl_xtb, tbl_div, render_xtb
from kraken import tbl_kraken, tbl_kraken_ist, tbl_kraken_dep, spark_7d, render_kraken
from recomandat import render_recomandat
from import_date import render_import
from acasa import render_acasa

st.set_page_config(page_title="XTB & Kraken Live", page_icon="🏦", layout="wide")

@st.cache_data(ttl=55)
def idx_html(tk, nm):
    try:
        tk_o = yf.Ticker(tk)
        c = tk_o.history(period="5d")["Close"]
        lp = float(getattr(tk_o.fast_info, "last_price", None) or c.iloc[-1])
        p = (lp - c.iloc[-2]) / c.iloc[-2] * 100
        clr = "#10b981" if p >= 0 else "#ef4444"
        arr = "▲" if p >= 0 else "▼"
        return f"<div class='idx'><div class='lbl'>{nm}</div><div class='val'>{lp:,.2f}</div><div class='pct' style='color:{clr}'>{arr} {p:+.2f}%</div></div>"
    except Exception:
        return f"<div class='idx'><div class='lbl'>{nm}</div><div class='val'>—</div><div class='pct'>N/A</div></div>"

def refresh_live():
    funcs = (
        gh_get, fx_live, info_live, spark_7d,
        tbl_xtb, tbl_div, tbl_kraken, tbl_kraken_ist, tbl_kraken_dep, idx_html
    )
    for fn in funcs:
        fn.clear()

@st.fragment(run_every=60)
def header_live():
    now = time.time()
    if "t0" not in st.session_state or (now - st.session_state.t0) >= 59.0:
        st.session_state.t0 = now
        refresh_live()
    el = max(0.0, min(59.9, now - st.session_state.t0))
    utc = datetime.now(timezone.utc)
    es = utc + timedelta(hours=1)
    us = utc - timedelta(hours=5)
    st_f = lambda a, b: "<span class='st-red'>● ÎNCHIS</span>" if es.weekday() >= 5 else ("<span class='st-yel'>● AȘTEPT</span>" if es.hour*60+es.minute < a else ("<span class='st-grn'>● DESCHIS</span>" if es.hour*60+es.minute <= b else "<span class='st-red'>● ÎNCHIS</span>"))

    raw_x, _ = gh_get("date_xtb.csv")
    raw_k, _ = gh_get("date_kraken.csv")
    dx, dk = cur_xtb(raw_x), prep_kr(raw_k)

    cx = dx[dx["_tip_raport"] == "XTB Cash"] if (not dx.empty and "_tip_raport" in dx.columns) else pd.DataFrame()
    tc = cx["Type"].astype(str).str.lower() if not cx.empty else pd.Series(dtype=str)
    dep_x = float(num(cx[tc.str.contains("deposit")]["Amount"]).clip(lower=0).sum()) if not cx.empty else 0.0
    ret_x = float(abs(num(cx[tc.str.contains("withdraw|payout")]["Amount"]).sum())) if not cx.empty else 0.0
    div_x = float(num(cx[tc.str.contains("divident|dividend|withholding")]["Amount"]).sum()) if not cx.empty else 0.0

    dk_dep = tbl_kraken_dep(dk)
    dep_k = float(dk_dep["Valoare (€)"].sum()) if not dk_dep.empty else 0.0
    ret_k = float(abs(num(dk[(dk["type"].astype(str).str.lower() == "withdrawal") & (dk["mon"] == "EUR")]["amount"]).sum())) if not dk.empty else 0.0

    tx, tk = tbl_xtb(dx), tbl_kraken(dk)
    inv_x = float(tx["Valoare investită"].sum()) if not tx.empty else 0.0
    inv_k = float(tk["Valoare investită"].sum()) if not tk.empty else 0.0
    earn_k = float((tk["Recomp. Earn"] * tk["Preț curent"]).sum()) if not tk.empty else 0.0
    px = float(tx["Profit / Pierdere"].sum()) if not tx.empty else 0.0
    pk = float(((tk["Cantit."] - tk["Recomp. Earn"]) * tk["Preț curent"] - tk["Valoare investită"]).sum()) if not tk.empty else 0.0

    box = lambda t, s, v, c="#34d399", sg="": f"<div class='stat'><div class='lbl'>{t}</div><div class='pct' style='color:#94a3b8;margin:0.5px 0;'>{s}</div><div class='val' style='color:{c};font-weight:900;font-size:7px;margin:0;'>{sg}{v:,.2f} €</div></div>"

    if st.session_state.get("b1"):
        ch = f"{box('Depozit','XTB',dep_x)}{box('Retragere','XTB',ret_x,'#f87171','-' if ret_x>0 else '')}{box('Investit','XTB',inv_x)}{box('Profit','XTB',px,'#34d399' if px>=0 else '#f87171','+' if px>0 else '')}{box('Divident','Net XTB',div_x,'#34d399' if div_x>=0 else '#f87171')}"
    elif st.session_state.get("b2"):
        ch = f"{box('Depozit','Kraken',dep_k)}{box('Retragere','Kraken',ret_k,'#f87171','-' if ret_k>0 else '')}{box('Investit','Kraken',inv_k)}{box('EARN','Kraken',earn_k)}{box('Profit','Kraken',pk,'#34d399' if pk>=0 else '#f87171','+' if pk>0 else '')}"
    else:
        ch = f"{box('Depozit','XTB + Kraken',dep_x+dep_k)}{box('Retragere','XTB + Kraken',ret_x+ret_k,'#f87171','-' if (ret_x+ret_k)>0 else '')}{box('Investit','XTB + Kraken',inv_x+inv_k)}{box('Profit','XTB + Kraken',px+pk,'#34d399' if (px+pk)>=0 else '#f87171','+' if (px+pk)>0 else '')}"

    uid = int(st.session_state.t0 * 1000)
    css = f"<style>.stApp{{background:#0b111e;color:#f1f5f9;}}.block-container{{padding:2.3rem 1rem 0.6rem 1rem!important;max-width:100%!important;}}header[data-testid='stHeader']{{background:transparent;pointer-events:none;}}header[data-testid='stHeader'] *{{pointer-events:auto;}}div[class*='statusWidget'],[data-testid='manage-app-button'],.stAppDeployButton,iframe[title='streamlit_cloud_badge']{{opacity:0!important;transition:opacity 0.25s ease!important;}}div[class*='statusWidget']:hover,[data-testid='manage-app-button']:hover,.stAppDeployButton:hover,iframe[title='streamlit_cloud_badge']:hover{{opacity:1!important;}}.wrap{{display:flex;align-items:stretch;gap:5px;width:calc(100% - 175px);font-family:'Segoe UI',sans-serif;margin-bottom:4px;}}.idx,.box,.stat{{background:#132238;border:1px solid #26436c;border-radius:4px;padding:3px 6px;white-space:nowrap;display:flex;flex-direction:column;justify-content:center;box-sizing:border-box;}}.idx{{flex:0 0 68px;text-align:center;}}.box{{flex:0 0 auto;}}.stat{{flex:1 1 0;min-width:0;text-align:center;}}.lbl{{font-size:4.25px;font-weight:600;color:#93c5fd;line-height:1.1;}}.val{{font-size:5.5px;font-weight:700;margin:1px 0;line-height:1.1;}}.pct{{font-size:4.5px;font-weight:600;line-height:1.1;}}.hdr{{border-bottom:1px solid #1e3a5f;padding-bottom:1px;margin-bottom:1px;font-size:4.5px;font-weight:600;color:#cbd5e1;text-align:center;}}.row{{display:flex;justify-content:space-between;gap:6px;font-size:4.75px;padding:0.5px 0;}}.st-grn{{color:#34d399;font-weight:600;}}.st-red{{color:#f87171;font-weight:600;}}.st-yel{{color:#fbbf24;font-weight:600;}}.prog-bg{{width:calc(100% - 175px);height:2px;background:#1e293b;border-radius:2px;overflow:hidden;margin-bottom:8px;}}.prog-bar-{uid}{{height:100%;width:0%;background:linear-gradient(90deg,#3b82f6,#34d399);animation:load60-{uid} 60s linear -{el:.2f}s forwards;}}@keyframes load60-{uid}{{from{{width:0%;}}to{{width:100%;}}}}div.stButton>button{{background:#132238;color:#93c5fd;border:1px solid #26436c;border-radius:6px;font-size:12px;padding:4px 12px;}}button[kind='primary'],button[kind='primary'] *{{color:#facc15!important;border-color:#facc15!important;background:#132238!important;}}div.stButton>button[kind='tertiary'],div.stButton>button[kind='tertiary']:hover,div.stButton>button[kind='tertiary']:focus{{background:transparent!important;border:none!important;box-shadow:none!important;padding:0!important;min-height:0!important;height:auto!important;line-height:1.1!important;margin:-6px 0 -8px 2px!important;}}div.stButton>button[kind='tertiary'] p{{color:#f1f5f9!important;font-size:11px!important;font-weight:600!important;margin:0!important;white-space:nowrap!important;}}</style>"
    st.markdown(f"{css}<div class='wrap'>{idx_html('^GSPC','S&P 500')}{idx_html('^IXIC','NASDAQ')}{idx_html('^VIX','VIX')}<div class='box'><div class='hdr'>🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</div><div class='row'><span>🇺🇸 Wall Street:</span>{st_f(930,1320)}</div><div class='row'><span>🇪🇺 Europa / Madrid:</span>{st_f(540,1050)}</div><div class='row'><span>₿ Piața Crypto:</span><span class='st-grn'>● DESCHIS</span></div></div>{ch}</div><div class='prog-bg'><div class='prog-bar-{uid}'></div></div>", unsafe_allow_html=True)

def toggle(k):
    st.session_state[k] = not st.session_state.get(k, False)
    if k == "b1" and st.session_state.b1:
        st.session_state.xtb_tab = None
    if k == "b2" and st.session_state.b2:
        st.session_state.kr_tab = None
    if k in ("b1", "b2", "b3") and st.session_state[k]:
        for x in ("b1", "b2", "b3"):
            if x != k:
                st.session_state[x] = False

defaults = [
    ("imp", False), ("err", False), ("msg", list()),
    ("b1", False), ("b2", False), ("b3", False),
    ("xtb_tab", None), ("kr_tab", None), ("watchlist", list())
]
for k, v in defaults:
    st.session_state.setdefault(k, v)

header_live()

imp_lbl = "⚠️ Eroare Import" if st.session_state.err else ("✖ Închide Import" if st.session_state.imp else "📥 Importă Fișiere")
btns = [("Portofoliu XTB", "b1"), ("Kraken", "b2"), ("Recomandat XTB", "b3"), (imp_lbl, "imp")]

if st.session_state.err:
    st.markdown("<style>div[data-testid='stHorizontalBlock'] div:last-child button,div[data-testid='stHorizontalBlock'] div:last-child button *{background:#7f1d1d!important;color:#fca5a5!important;border-color:#ef4444!important;}</style>", unsafe_allow_html=True)

for col, (lbl, k) in zip(st.columns(len(btns)), btns):
    with col:
        btn_type = "primary" if st.session_state.get(k) else "secondary"
        st.button(
            lbl,
            key=f"btn_{k}",
            type=btn_type,
            use_container_width=True,
            on_click=lambda key=k: (st.session_state.update(imp=not st.session_state.imp, err=False) if key == "imp" else toggle(key))
        )

if st.session_state.msg:
    for m in st.session_state.msg:
        if m.startswith("✅"):
            st.success(m)
        elif m.startswith("ℹ️"):
            st.info(m)
        else:
            st.error(m)
    if not st.session_state.err:
        time.sleep(5)
        st.session_state.msg = list()
        st.rerun()

HR = "<hr style='border:none;border-top:2px solid #fff;margin:6px 0 12px 0;'>"

render_import()
if st.session_state.b1:
    render_xtb(HR)
elif st.session_state.b2:
    render_kraken(HR)
