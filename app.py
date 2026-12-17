from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import pandas as pd, streamlit as st, yfinance as yf

from ui_components import apply_global_theme, render_settings_button
from utils import gh_get, num, get_xtb_curat, get_kraken_curat, get_portofoliu_combinat
from xtb import tbl_xtb, tbl_div, render_xtb
from kraken import tbl_kraken, tbl_kraken_dep, render_kraken
from recomandat import render_recomandat
from import_date import render_import
from acasa import render_acasa

st.set_page_config(page_title="NEXUS LIVE // XTB & Kraken Terminal", page_icon="⚡", layout="wide")
th = apply_global_theme()

@st.cache_data(ttl=60)
def indices_live_html():
    items = [("^GSPC", "S&P 500"), ("^IXIC", "NASDAQ"), ("^VIX", "VIX")]
    html_out = ""
    try:
        data = yf.download([x[0] for x in items], period="5d", interval="1d", progress=False, group_by="ticker", threads=True)
    except Exception:
        data = None

    for tk, nm in items:
        try:
            c = data[tk]["Close"].dropna()
            lp = float(c.iloc[-1])
            p = (lp - float(c.iloc[-2])) / float(c.iloc[-2]) * 100
            clr = "#00FF66" if p >= 0 else "#FF5722"
            arr = "▲" if p >= 0 else "▼"
            html_out += f"<div class='hud-box' style='flex:1 1 0;min-width:0;padding:8px 6px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;border-left:2px solid {th['c1']};'><div class='hud-title' style='font-size:9px;margin:0;white-space:nowrap;'>{nm}</div><div class='hud-val' style='font-size:13px;margin:2px 0;white-space:nowrap;'>{lp:,.1f}</div><div style='font-size:10px;font-weight:700;color:{clr};white-space:nowrap;'>{arr} {p:+.2f}%</div></div>"
        except Exception:
            html_out += f"<div class='hud-box' style='flex:1 1 0;min-width:0;padding:8px 6px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;'><div class='hud-title' style='font-size:9px;margin:0;white-space:nowrap;'>{nm}</div><div class='hud-val' style='font-size:13px;margin:2px 0;'>—</div></div>"
    return html_out

@st.fragment(run_every=60)
def header_live():
    utc = datetime.now(timezone.utc)
    es = utc.astimezone(ZoneInfo("Europe/Madrid"))
    us = utc.astimezone(ZoneInfo("America/New_York"))
    mins_es = es.hour * 60 + es.minute
    mins_us = us.hour * 60 + us.minute

    def st_wall_street():
        if us.weekday() >= 5: return "<span style='color:#FF5722'>● ÎNCHIS</span>"
        if 570 <= mins_us <= 960: return "<span style='color:#00FF66'>● DESCHIS</span>"
        if 240 <= mins_us < 570: return "<span style='color:#facc15'>● PRE-MARKET</span>"
        return "<span style='color:#FF5722'>● ÎNCHIS</span>"

    def st_europa():
        if es.weekday() >= 5: return "<span style='color:#FF5722'>● ÎNCHIS</span>"
        if 540 <= mins_es <= 1050: return "<span style='color:#00FF66'>● DESCHIS</span>"
        if 480 <= mins_es < 540: return "<span style='color:#facc15'>● PRE-MARKET</span>"
        return "<span style='color:#FF5722'>● ÎNCHIS</span>"

    dx, dk = get_xtb_curat(), get_kraken_curat()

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

    col_pn = lambda v: "#00FF66" if v >= 0 else "#FF5722"
    sgn_pn = lambda v: "+" if v > 0 else ""

    def box(t, s, v, c=th["c3"], sg="", pct=None):
        sub = f" <span style='color:#64748B'>({s})</span>" if s else ""
        pct_html = f"<div style='font-size:11px;font-weight:700;color:{c};margin-top:1px;'>{pct:+.2f}%</div>" if pct is not None else ""
        return f"<div class='hud-box' style='flex:1.15 1 0;min-width:0;padding:6px 8px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;border-left:3px solid {c};'><div class='hud-title' style='font-size:9px;margin:0;white-space:nowrap;'>{t}{sub}</div><div style='font-family:JetBrains Mono,monospace;font-weight:700;color:{c};font-size:14px;margin-top:2px;white-space:nowrap;'>{sg}{v:,.2f} €</div>{pct_html}</div>"

    if st.session_state.get("b1"):
        ch = f"{box('Depozit','XTB',dep_x,th['c1'])}{box('Retragere','XTB',ret_x,th['c2'],'-' if ret_x>0 else '')}{box('Investit','XTB',inv_x,'#38BDF8')}{box('Profit','XTB',px,col_pn(px),sgn_pn(px))}{box('Divident','Net XTB',div_x,col_pn(div_x),sgn_pn(div_x))}"
    elif st.session_state.get("b2"):
        ch = f"{box('Depozit','Kraken',dep_k,th['c1'])}{box('Retragere','Kraken',ret_k,th['c2'],'-' if ret_k>0 else '')}{box('Investit','Kraken',inv_k,'#38BDF8')}{box('EARN','Kraken',earn_k,'#facc15')}{box('Profit','Kraken',pk,col_pn(pk),sgn_pn(pk))}"
    elif st.session_state.get("b3"):
        base_df = get_portofoliu_combinat()
        xtb_only = base_df[base_df["Platformă"] == "XTB"] if not base_df.empty else pd.DataFrame()
        sel_tk = st.session_state.get("rec_selected_tickers")
        if sel_tk is None:
            df_rec_s, _ = gh_get("recomandat_sel.csv")
            if not df_rec_s.empty and "Tiker" in df_rec_s.columns:
                sel_tk = [str(x).strip() for x in df_rec_s["Tiker"].dropna().tolist() if str(x).strip()]
            elif not xtb_only.empty:
                sel_tk = xtb_only["Tiker"].tolist()
        sel_set = set(sel_tk or list())

        sub_df = xtb_only[xtb_only["Tiker"].isin(sel_set)] if not xtb_only.empty else pd.DataFrame()
        inv_sel = float(sub_df["Valoare investită"].sum()) if not sub_df.empty else 0.0
        prof_sel = float(sub_df["Profit / Pierdere"].sum()) if not sub_df.empty else 0.0

        d_sum, _ = tbl_div(dx)
        div_sel = float(d_sum[d_sum["Tiker"].isin(sel_set)]["Net (€)"].sum()) if not d_sum.empty else 0.0

        castig_sel = prof_sel + div_sel
        rand_prof = (prof_sel / inv_sel * 100) if inv_sel > 0 else 0.0
        rand_castig = (castig_sel / inv_sel * 100) if inv_sel > 0 else 0.0

        ch = (
            f"{box('Investit', '', inv_sel, '#38BDF8')}"
            f"{box('Profit', '', prof_sel, col_pn(prof_sel), sgn_pn(prof_sel), rand_prof)}"
            f"{box('Divident', '', div_sel, col_pn(div_sel), sgn_pn(div_sel))}"
            f"{box('Câștig', '', castig_sel, col_pn(castig_sel), sgn_pn(castig_sel), rand_castig)}"
        )
    else:
        ch = f"{box('Depozit','Total',dep_x+dep_k,th['c1'])}{box('Retragere','Total',ret_x+ret_k,th['c2'],'-' if (ret_x+ret_k)>0 else '')}{box('Investit','Total',inv_x+inv_k,'#38BDF8')}{box('Profit','Total',px+pk,col_pn(px+pk),sgn_pn(px+pk))}"

    clock_box = f"<div class='hud-box' style='flex:0 0 auto;padding:6px 14px;font-size:10px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;line-height:1.38;border-left:2px solid {th['c1']};white-space:nowrap;'><div style='border-bottom:1px solid #1e3a5f;padding-bottom:2px;margin-bottom:2px;font-weight:700;'>🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</div><div>🇺🇸 Wall Street: {st_wall_street()}</div><div>🇪🇺 Europa: {st_europa()}</div><div>₿ Crypto 24/7: <span style='color:#00FF66'>● LIVE</span></div></div>"
    st.markdown(f"<div style='display:flex;gap:6px;align-items:stretch;margin-bottom:8px;'>{indices_live_html()}{clock_box}{ch}</div>", unsafe_allow_html=True)

def toggle(k):
    st.session_state[k] = not st.session_state.get(k, False)
    if k == "b1" and st.session_state.b1: st.session_state.xtb_tab = None
    if k == "b2" and st.session_state.b2: st.session_state.kr_tab = None
    if k in ("b1", "b2", "b3") and st.session_state[k]:
        for x in ("b1", "b2", "b3"):
            if x != k: st.session_state[x] = False

for k, v in [("imp", False), ("err", False), ("msg", list()), ("b1", False), ("b2", False), ("b3", False), ("xtb_tab", None), ("kr_tab", None), ("watchlist", list()), ("rec_selected_tickers", None), ("active_export_df", None), ("active_export_name", "")]:
    st.session_state.setdefault(k, v)

header_live()

imp_lbl = "⚠️ Eroare Import" if st.session_state.err else ("✖ Închide Import / Export" if st.session_state.imp else "📥 Import / Export")
btns = [("Portofoliu XTB", "b1"), ("Kraken", "b2"), ("Recomandat XTB", "b3"), (imp_lbl, "imp")]

nav_cols = st.columns((1, 1, 1, 1, 0.22))
for col, (lbl, k) in zip(nav_cols[:4], btns):
    with col:
        st.button(
            lbl, key=f"btn_{k}",
            type="primary" if st.session_state.get(k) else "secondary",
            use_container_width=True,
            on_click=lambda key=k: (st.session_state.update(imp=not st.session_state.imp, err=False) if key == "imp" else toggle(key))
        )
with nav_cols[4]:
    render_settings_button()

if st.session_state.msg:
    for m in st.session_state.msg:
        if m.startswith(("✅", "ℹ️")):
            st.toast(m)
        else:
            st.error(m)
    if not st.session_state.err:
        st.session_state.msg = list()

HR = f"<hr style='border:none;border-top:1px solid {th['c1']}55;margin:8px 0 12px 0;'>"

slot_import = st.container()
st.session_state["active_export_df"] = None
st.session_state["active_export_name"] = ""

if st.session_state.b1: render_xtb(HR)
elif st.session_state.b2: render_kraken(HR)
elif st.session_state.b3: render_recomandat(HR)
else: render_acasa(HR)

with slot_import:
    render_import()
