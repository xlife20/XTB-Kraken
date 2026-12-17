from concurrent.futures import ThreadPoolExecutor
import pandas as pd, streamlit as st
from utils import gh_get, gh_save, yf_sym, stil_tabel, get_portofoliu_combinat, get_xtb_curat, clasifica_activ
from xtb import open_xtb
from urmareste import rezolva_tiker_si_isin, _render_fisa_10_capitole
from motor_analiza import analiza_unificata_100 as analiza_unificata_activ, istoric_batch_100 as _istoric_batch_2y

FIS_REC = "recomandat_sel.csv"

XTB_SCAN_UNIV = [
    # US Mega-Cap & Dividend Aristocrats
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "AVGO", "UNH", "LLY", "JNJ",
    "V", "MA", "JPM", "BRK-B", "COST", "WMT", "PG", "KO", "MCD", "CAT", "XOM", "NEE", "O", "VICI",
    # Europa XTB (in EUR - 0% comision FX)
    "ASML.AS", "SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE", "RHM.DE", "MC.PA", "OR.PA", "AIR.PA", "SU.PA", "IBE.MC", "ITX.MC", "SAN.MC",
    # ETF-uri & Marfuri UCITS (in EUR)
    "SXR8.DE", "SXRV.DE", "VWCE.DE", "SPYD.DE", "VGWE.DE", "SGLD.L", "COPX.L", "URNU.DE"
]

def _render_tabel_recomandat(df_sub: pd.DataFrame, key_suffix: str):
    if df_sub.empty:
        st.info("Nu există active în această categorie.")
        return
    cols_vis = [c for c in df_sub.columns if c not in ("_ord", "_raw", "_in_port")]
    ev = st.dataframe(
        stil_tabel(df_sub[cols_vis]),
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key=f"df_rec_{key_suffix}",
        column_config={
            "Preț curent": st.column_config.NumberColumn(format="%.2f"),
            "Scor (0-100)": st.column_config.ProgressColumn("Scor (0-100)", min_value=0, max_value=100, format="%d"),
            "P/E": st.column_config.NumberColumn(format="%.2f"),
            "Fwd P/E": st.column_config.NumberColumn(format="%.2f"),
            "Val. DCF": st.column_config.NumberColumn(format="%.2f"),
            "Țintă 12L": st.column_config.NumberColumn(format="%.2f"),
            "RSI (14)": st.column_config.NumberColumn(format="%.1f"),
            "Explicație Tehnică": st.column_config.TextColumn(width="large"),
        },
    )
    if ev and ev.selection and ev.selection.rows:
        row_sel = df_sub.iloc[ev.selection.rows[0]]
        st.markdown("---")
        _render_fisa_10_capitole(row_sel)
@st.cache_data(ttl=3600)
def _ruleaza_xtb_scan(tikere_tuple: tuple, port_syms_tuple: tuple) -> list:
    hist_map = _istoric_batch_2y(tikere_tuple)
    port_set = set(port_syms_tuple)

    def _proc(sym):
        teh = hist_map.get(sym)
        if not teh:
            return None
        res = analiza_unificata_activ(sym, "", teh, pondere_pct=0.0)
        if not res:
            return None
        res["În Portofoliu"] = "✅ Da" if sym in port_set else "🆕 Nou"
        return res

    with ThreadPoolExecutor(max_workers=6) as ex:
        return [r for r in ex.map(_proc, tikere_tuple) if r is not None]

def render_recomandat(HR=None):
    tabs_rec = ["☆ Portofoliu", "☆ Acțiuni", "☆ ETF", "☆ Crypto", "☆ XTB Scan"]
    if "rec_subtab" not in st.session_state or st.session_state["rec_subtab"] not in tabs_rec:
        st.session_state["rec_subtab"] = tabs_rec[0]

    st.markdown('<div class="subtab-marker"></div>', unsafe_allow_html=True)
    cols_t = st.columns(len(tabs_rec))
    for i, t_name in enumerate(tabs_rec):
        if cols_t[i].button(t_name, key=f"rec_tab_{i}", use_container_width=True, type="primary" if st.session_state["rec_subtab"] == t_name else "secondary"):
            st.session_state["rec_subtab"] = t_name
            st.rerun()

    sub_act = st.session_state["rec_subtab"]

    # Extragem portofoliul XTB combinat
    df_comb = get_portofoliu_combinat()
    port_xtb = df_comb[df_comb["Platformă"] == "XTB"].copy() if (not df_comb.empty and "Platformă" in df_comb.columns) else pd.DataFrame()
    port_syms = []
    pondere_map = {}
    if not port_xtb.empty:
        for _, r in port_xtb.iterrows():
            s = yf_sym(str(r["Tiker"]).strip())
            if s:
                port_syms.append(s)
                try:
                    pondere_map[s] = float(str(r.get("Pondere %", "0")).replace("%", "").replace(",", ".").strip() or 0.0)
                except Exception:
                    pondere_map[s] = 0.0
    port_syms = sorted(list(set(port_syms)))

    if sub_act != "☆ XTB Scan":
        c_top1, c_top2 = st.columns([5, 1.2])
        c_top1.caption("Analiză completă pe 100 de puncte pentru activele din portofoliul tău XTB. Dă click pe un rând pentru **Fișa în 10 Capitole**.")
        if c_top2.button("🔄 Refresh", key="ref_rec_port", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

        if not port_syms:
            st.info("Nu există active în portofoliul XTB.")
            return

        hist_port = _istoric_batch_2y(tuple(port_syms))

        def _proc_port(sym):
            teh = hist_port.get(sym)
            if not teh:
                return None
            res = analiza_unificata_activ(sym, "", teh, pondere_pct=pondere_map.get(sym, 0.0))
            if res:
                res["Pondere %"] = f"{pondere_map.get(sym, 0.0):.2f}%"
            return res

        with ThreadPoolExecutor(max_workers=6) as ex:
            rows_p = [r for r in ex.map(_proc_port, port_syms) if r is not None]

        if not rows_p:
            st.warning("Nu s-au putut încărca datele pentru portofoliu.")
            return

        df_p = pd.DataFrame(rows_p).sort_values(["_ord", "Scor (0-100)", "RSI (14)"], ascending=[True, False, True]).reset_index(drop=True)
        cols_order = ["Clasă", "Tiker", "Companie", "Pondere %", "Preț curent", "Mon.", "Scor (0-100)", "Concluzie", "Piotroski", "P/E", "Fwd P/E", "Val. DCF", "Marjă DCF %", "Divid. %", "Țintă 12L", "Potențial %", "RSI (14)", "vs SMA 50 %", "vs SMA 200 %", "MACD", "Poziție 52S %", "Acțiune Recomandată", "Explicație Tehnică", "_ord", "_raw"]
        df_p = df_p[[c for c in cols_order if c in df_p.columns]]

        if sub_act == "☆ Portofoliu":
            _render_tabel_recomandat(df_p, "port_all")
        elif sub_act == "☆ Acțiuni":
            _render_tabel_recomandat(df_p[df_p["Clasă"] == "Acțiuni"].reset_index(drop=True), "port_act")
        elif sub_act == "☆ ETF":
            _render_tabel_recomandat(df_p[df_p["Clasă"].isin(["ETF-uri", "Mărfuri / ETC"])].reset_index(drop=True), "port_etf")
        elif sub_act == "☆ Crypto":
            _render_tabel_recomandat(df_p[df_p["Clasă"] == "Crypto"].reset_index(drop=True), "port_cry")

    else:
        c_s1, c_s2, c_s3 = st.columns([3.5, 2.0, 1.3])
        c_s1.markdown("#### 🔍 Scanner Automat Piață XTB (45 Active de Elită)")
        doar_opp = c_s2.checkbox("Arată doar Oportunități / Reduceri", value=True)
        if c_s3.button("🔄 Rescanează", key="ref_xtb_scan", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

        rows_scan = _ruleaza_xtb_scan(tuple(XTB_SCAN_UNIV), tuple(port_syms))
        if rows_scan:
            df_s = pd.DataFrame(rows_scan).sort_values(["_ord", "Scor (0-100)", "RSI (14)"], ascending=[True, False, True]).reset_index(drop=True)
            if doar_opp:
                df_s = df_s[df_s["_ord"].isin(["1. Oportunități", "2. Watch DCA"])].reset_index(drop=True)
            cols_s = ["În Portofoliu", "Clasă", "Tiker", "Companie", "Sector", "Preț curent", "Mon.", "Scor (0-100)", "Concluzie", "Piotroski", "P/E", "Fwd P/E", "Val. DCF", "Marjă DCF %", "Divid. %", "Țintă 12L", "Potențial %", "RSI (14)", "vs SMA 50 %", "vs SMA 200 %", "MACD", "Poziție 52S %", "Acțiune Recomandată", "Explicație Tehnică", "_ord", "_raw"]
            df_s = df_s[[c for c in cols_s if c in df_s.columns]]
            if df_s.empty:
                st.info("Nicio acțiune din cele 45 scanate nu este în zonă de reducere extremă azi. Debifează filtrul de mai sus pentru a vedea toate cele 45 de active.")
            else:
                _render_tabel_recomandat(df_s, "xtb_scan")
