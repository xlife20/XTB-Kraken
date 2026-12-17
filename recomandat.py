from concurrent.futures import ThreadPoolExecutor
import pandas as pd, streamlit as st
from utils import gh_get, gh_save, yf_sym, stil_tabel, get_portofoliu_combinat
from urmareste import rezolva_tiker_si_isin, _render_fisa_10_capitole, _populeaza_isin_batch
from motor_analiza import analiza_unificata_100 as analiza_unificata_activ, istoric_batch_100 as _istoric_batch_2y

FIS_REC = "recomandat_sel.csv"

XTB_SCAN_UNIV = [
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "AVGO", "UNH", "LLY", "JNJ",
    "V", "MA", "JPM", "BRK-B", "COST", "WMT", "PG", "KO", "MCD", "CAT", "XOM", "NEE", "O", "VICI",
    "ASML.AS", "SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE", "RHM.DE", "MC.PA", "OR.PA", "AIR.PA", "SU.PA", "IBE.MC", "ITX.MC", "SAN.MC",
    "SXR8.DE", "SXRV.DE", "VWCE.DE", "SPYD.DE", "VGWE.DE", "SGLD.L", "COPX.L", "URNU.DE"
]

def _render_tabel_recomandat(df_sub: pd.DataFrame, key_suffix: str, sel_state_key: str = ""):
    if df_sub.empty:
        st.info("Nu există active în această categorie.")
        return
    cols_vis = [c for c in df_sub.columns if c not in ("_ord", "_raw")]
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
        if sel_state_key:
            st.session_state[sel_state_key] = row_sel["Tiker"]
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
    tabs_rec = ["Portofoliu", "Acțiuni", "ETF", "Crypto", "XTB Scan"]
    if "rec_subtab" not in st.session_state:
        st.session_state["rec_subtab"] = None
    if "rec_show_manage" not in st.session_state:
        st.session_state["rec_show_manage"] = False

    st.markdown("""
        <style>
        div[data-testid="stHorizontalBlock"]:has(.rec-subtab-flag) button {
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
            color: #cbd5e1 !important;
            font-size: 0.92rem !important;
            font-weight: 500 !important;
            padding: 0.25rem 0.45rem !important;
            white-space: nowrap !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.rec-subtab-flag) button:hover {
            color: #38bdf8 !important;
        }
        div[data-testid="stHorizontalBlock"]:has(.rec-subtab-flag) button[kind="primary"] {
            color: #38bdf8 !important;
            font-weight: 700 !important;
        }
        </style>
    """, unsafe_allow_html=True)

    # Bara unica text cu stelute: sub-taburile + Adauga / Sterge + Refresh
    cols_t = st.columns([1.2, 1.1, 0.9, 1.0, 1.2, 1.5, 1.1, 2.0])
    for i, t_name in enumerate(tabs_rec):
        is_sel = (st.session_state["rec_subtab"] == t_name)
        lbl = f"★ {t_name}" if is_sel else f"☆ {t_name}"
        with cols_t[i]:
            if i == 0:
                st.markdown('<span class="rec-subtab-flag" style="display:none"></span>', unsafe_allow_html=True)
            if st.button(lbl, key=f"rec_tab_{i}", type="primary" if is_sel else "secondary"):
                st.session_state["rec_subtab"] = t_name
                st.rerun()

    with cols_t[5]:
        is_mgr = st.session_state["rec_show_manage"]
        if st.button("★ Adaugă / Șterge" if is_mgr else "☆ Adaugă / Șterge", key="rec_mgr_btn", type="primary" if is_mgr else "secondary"):
            st.session_state["rec_show_manage"] = not is_mgr
            st.rerun()

    with cols_t[6]:
        if st.button("🔄 Refresh", key="rec_ref_top", type="secondary"):
            st.cache_data.clear()
            st.rerun()

    sub_act = st.session_state["rec_subtab"]

    # Panoul Adauga / Sterge (apare doar cand apesi pe Adauga / Sterge)
    if st.session_state["rec_show_manage"]:
        df_rec, sha_rec = gh_get(FIS_REC)
        lista_rec = []
        if not df_rec.empty and "Tiker" in df_rec.columns:
            for _, r in df_rec.iterrows():
                t = str(r.get("Tiker", "")).strip()
                if t and t.lower() != "nan":
                    isin_v = str(r.get("ISIN", "")).strip()
                    lista_rec.append({"Tiker": t, "ISIN": "" if isin_v in ("-", "None", "nan") else isin_v})

        c_in, c_b1, c_b2 = st.columns([5.5, 1.2, 1.2])
        nou = c_in.text_input("Tikere", placeholder="Introdu unul sau mai multe tikere/ISIN separate prin virgulă (ex: NVDA, RHM.DE, SXR8.DE)...", label_visibility="collapsed")
        if c_b1.button("➕ Adaugă", key="rec_add_exec", use_container_width=True) and nou.strip():
            bucati = [b.strip() for b in nou.replace("\n", ",").replace(";", ",").split(",") if b.strip()]
            adaugat = False
            for b in bucati:
                sym, isin_g = rezolva_tiker_si_isin(b)
                if sym and not any(x["Tiker"] == sym for x in lista_rec):
                    lista_rec.append({"Tiker": sym, "ISIN": isin_g})
                    adaugat = True
            if adaugat:
                gh_save(FIS_REC, pd.DataFrame(lista_rec), sha_rec)
                st.cache_data.clear()
                st.rerun()

        sel_del = st.session_state.get("rec_sel_tiker", "")
        if c_b2.button("🗑️ Șterge", key="rec_del_exec", use_container_width=True, disabled=not sel_del):
            lista_noua = [x for x in lista_rec if x["Tiker"] != sel_del]
            gh_save(FIS_REC, pd.DataFrame(lista_noua), sha_rec)
            st.session_state["rec_sel_tiker"] = ""
            st.cache_data.clear()
            st.rerun()

    # Daca nu s-a selectat niciun sub-tab inca, pagina ramane goala si rapida
    if not sub_act:
        st.caption("Selectează o categorie de mai sus (**☆ Portofoliu**, **☆ Acțiuni**, **☆ ETF**, **☆ Crypto** sau **☆ XTB Scan**) pentru a încărca analiza.")
        return

    pondere_map = {}
    df_comb = get_portofoliu_combinat()
    if not df_comb.empty:
        for _, r in df_comb.iterrows():
            raw_t = str(r["Tiker"]).strip()
            plat = str(r.get("Platformă", "XTB"))
            s = f"{raw_t}-EUR" if (plat == "Kraken" and "-" not in raw_t) else yf_sym(raw_t)
            if s:
                try:
                    pondere_map[s] = pondere_map.get(s, 0.0) + float(str(r.get("Pondere %", "0")).replace("%", "").replace(",", ".").strip() or 0.0)
                except Exception:
                    pass

    if sub_act != "XTB Scan":
        df_rec, sha_rec = gh_get(FIS_REC)
        lista_rec = []
        if not df_rec.empty and "Tiker" in df_rec.columns:
            for _, r in df_rec.iterrows():
                t = str(r.get("Tiker", "")).strip()
                if t and t.lower() != "nan":
                    isin_v = str(r.get("ISIN", "")).strip()
                    lista_rec.append({"Tiker": t, "ISIN": "" if isin_v in ("-", "None", "nan") else isin_v})

        if not lista_rec:
            st.info("Lista ta este goală. Apasă pe **☆ Adaugă / Șterge** de mai sus pentru a adăuga tickere.")
            return

        if _populeaza_isin_batch(lista_rec):
            gh_save(FIS_REC, pd.DataFrame(lista_rec), sha_rec)

        syms = [x["Tiker"] for x in lista_rec]
        hist_map = _istoric_batch_2y(tuple(syms))

        def _proc_rec(item):
            sym, isin_cod = item["Tiker"], item["ISIN"]
            teh = hist_map.get(sym)
            if not teh:
                return None
            return analiza_unificata_activ(sym, isin_cod, teh, pondere_pct=pondere_map.get(sym, 0.0))

        with ThreadPoolExecutor(max_workers=6) as ex:
            rows_r = [r for r in ex.map(_proc_rec, lista_rec) if r is not None]

        if not rows_r:
            return

        df_p = pd.DataFrame(rows_r).sort_values(["_ord", "Scor (0-100)", "RSI (14)"], ascending=[True, False, True]).reset_index(drop=True)

        if sub_act == "Portofoliu":
            _render_tabel_recomandat(df_p, "port_all", "rec_sel_tiker")
        elif sub_act == "Acțiuni":
            _render_tabel_recomandat(df_p[df_p["Clasă"] == "Acțiuni"].reset_index(drop=True), "port_act", "rec_sel_tiker")
        elif sub_act == "ETF":
            _render_tabel_recomandat(df_p[df_p["Clasă"].isin(["ETF-uri", "Mărfuri / ETC"])].reset_index(drop=True), "port_etf", "rec_sel_tiker")
        elif sub_act == "Crypto":
            _render_tabel_recomandat(df_p[df_p["Clasă"] == "Crypto"].reset_index(drop=True), "port_cry", "rec_sel_tiker")

    else:
        c_s1, c_s2 = st.columns([4.5, 2.5])
        c_s1.markdown("#### 🔍 Scanner Automat Piață XTB (45 Active de Elită)")
