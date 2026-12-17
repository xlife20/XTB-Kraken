from concurrent.futures import ThreadPoolExecutor
import altair as alt
import pandas as pd
import streamlit as st
from utils import gh_get, gh_save, yf_sym, stil_tabel, get_xtb_curat, parse_pct
from xtb import tbl_xtb
from urmareste import rezolva_tiker_si_isin, _render_fisa_10_capitole, _populeaza_isin_batch
from motor_analiza import analiza_unificata_100 as analiza_unificata_activ, istoric_batch_100 as _istoric_batch_2y
from ui_components import get_active_theme

FIS_REC = "recomandat_sel.csv"
REC_TABS = ["Portofoliu", "Acțiuni", "ETF", "Crypto", "XTB Scan"]

XTB_SCAN_UNIV = [
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "AVGO", "UNH", "LLY", "JNJ",
    "V", "MA", "JPM", "BRK-B", "COST", "WMT", "PG", "KO", "MCD", "CAT", "XOM", "NEE", "O", "VICI",
    "ASML.AS", "SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE", "RHM.DE", "MC.PA", "OR.PA", "AIR.PA", "SU.PA", "IBE.MC", "ITX.MC", "SAN.MC",
    "SXR8.DE", "SXRV.DE", "VWCE.DE", "SPYD.DE", "VGWE.DE", "SGLD.L", "COPX.L", "URNU.DE"
]


def _render_tabel_recomandat(df_sub: pd.DataFrame, key_suffix: str):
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
            "Tiker": st.column_config.TextColumn("Tiker", pinned=True),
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


def _render_dashboard_grafice(df_p: pd.DataFrame, tx_xtb: pd.DataFrame):
    th = get_active_theme()
    txt_c = th["txt"]
    grid_c = th["grid"]

    # Mapăm strict pozițiile XTB (cantitate, valoare investită, valoare piață, profit)
    xtb_map = {}
    if not tx_xtb.empty:
        for _, r in tx_xtb.iterrows():
            s = yf_sym(str(r["Tiker"]).strip())
            if s:
                cur = xtb_map.get(s, {"cant": 0.0, "inv": 0.0, "pia": 0.0, "prof": 0.0})
                cur["cant"] += float(r.get("Acțiuni", 0.0) or 0.0)
                cur["inv"] += float(r.get("Valoare investită", 0.0) or 0.0)
                cur["pia"] += float(r.get("Valoare piață", 0.0) or 0.0)
                cur["prof"] += float(r.get("Profit / Pierdere", 0.0) or 0.0)
                xtb_map[s] = cur

    rows_g = []
    tot_pia_rec = sum(xtb_map.get(t, {}).get("pia", 0.0) for t in df_p["Tiker"]) or 1.0

    for _, r in df_p.iterrows():
        tk = r["Tiker"]
        info_x = xtb_map.get(tk, {"cant": 0.0, "inv": 0.0, "pia": 0.0, "prof": 0.0})
        inv = info_x["inv"]
        pia = info_x["pia"]
        prof = info_x["prof"]
        rand_pct = (prof / inv * 100.0) if inv > 0 else 0.0
        pond_rec = (pia / tot_pia_rec * 100.0) if pia > 0 else 0.0
        pot_12l = parse_pct(r.get("Potențial %")) or 0.0
        marja_dcf = parse_pct(r.get("Marjă DCF %")) or 0.0

        rows_g.append({
            "Tiker": tk,
            "Companie": r["Companie"],
            "Clasă": r["Clasă"],
            "Cantitate": round(info_x["cant"], 4),
            "Investit (€)": round(inv, 2),
            "Valoare Piață (€)": round(pia, 2),
            "Pondere (%)": round(pond_rec, 1),
            "Profit (€)": round(prof, 2),
            "Randament (%)": round(rand_pct, 1),
            "Scor (0-100)": int(r["Scor (0-100)"]),
            "RSI (14)": float(r["RSI (14)"]),
            "Potențial 12L (%)": round(pot_12l, 1),
            "Marjă DCF (%)": round(marja_dcf, 1),
            "Acțiune": r["Acțiune Recomandată"],
            "Bula": max(pia, 40.0),
        })

    dg = pd.DataFrame(rows_g)
    dg_detinute = dg[dg["Valoare Piață (€)"] > 0].copy()

    def _cfg_chart(ch):
        return (
            ch.configure(background="transparent")
            .configure_axis(labelColor=txt_c, titleColor=th["c1"], gridColor=grid_c, domainColor=grid_c)
            .configure_legend(labelColor=txt_c, titleColor=th["c1"])
            .configure_title(color=th["c1"], fontSize=13, anchor="start")
        )

    c1, c2 = st.columns(2)

    with c1:
        st.markdown("<div class='hud-title'>🍩 Alocare Recomandat XTB (Valoare Piață & Pondere %)</div>", unsafe_allow_html=True)
        if not dg_detinute.empty:
            donut = (
                alt.Chart(dg_detinute)
                .mark_arc(innerRadius=55, outerRadius=105, stroke="#060911", strokeWidth=2)
                .encode(
                    theta=alt.Theta("Valoare Piață (€):Q"),
                    color=alt.Color("Tiker:N", scale=alt.Scale(scheme="tableau10"), legend=alt.Legend(orient="right")),
                    tooltip=[
                        alt.Tooltip("Tiker:N"),
                        alt.Tooltip("Cantitate:Q", format=".4f"),
                        alt.Tooltip("Valoare Piață (€):Q", format=",.2f"),
                        alt.Tooltip("Pondere (%):Q", format=".1f"),
                    ],
                )
                .properties(height=265)
            )
            st.altair_chart(_cfg_chart(donut), use_container_width=True)
        else:
            st.info("Activele selectate nu au încă poziții deschise în XTB.")
    with c2:
        st.markdown("<div class='hud-title'>📊 Profit / Pierdere (€) pe Fiecare Activ Selectat</div>", unsafe_allow_html=True)
        if not dg_detinute.empty:
            dg_prof = dg_detinute.sort_values("Profit (€)", ascending=False)
            bars_p = (
                alt.Chart(dg_prof)
                .mark_bar(cornerRadius=4)
                .encode(
                    x=alt.X("Tiker:N", sort=dg_prof["Tiker"].tolist(), title=None),
                    y=alt.Y("Profit (€):Q", title="Profit / Pierdere (€)"),
                    color=alt.condition(
                        alt.datum["Profit (€)"] >= 0,
                        alt.value(th["c3"]),
                        alt.value(th["c2"]),
                    ),
                    tooltip=[
                        alt.Tooltip("Tiker:N"),
                        alt.Tooltip("Cantitate:Q", format=".4f"),
                        alt.Tooltip("Investit (€):Q", format=",.2f"),
                        alt.Tooltip("Valoare Piață (€):Q", format=",.2f"),
                        alt.Tooltip("Profit (€):Q", format="+.2f"),
                        alt.Tooltip("Randament (%):Q", format="+.1f"),
                    ],
                )
                .properties(height=265)
            )
            rule0 = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=txt_c, opacity=0.4).encode(y="y:Q")
            st.altair_chart(_cfg_chart(bars_p + rule0), use_container_width=True)
        else:
            st.info("Nu există profit/pierdere de afișat pentru active fără poziții deschise în XTB.")

    c3, c4 = st.columns(2)

    with c3:
        st.markdown("<div class='hud-title'>🎯 Harta Oportunităților: Scor Calitate vs. RSI (14)</div>", unsafe_allow_html=True)
        pts = (
            alt.Chart(dg)
            .mark_circle(opacity=0.85, stroke="#FFFFFF", strokeWidth=1)
            .encode(
                x=alt.X("RSI (14):Q", scale=alt.Scale(domain=[15, 85]), title="RSI (14) — Sub 30 Supravândut | Peste 70 Supraîncălzit"),
                y=alt.Y("Scor (0-100):Q", scale=alt.Scale(domain=[0, 100]), title="Scor Motor Analiză (0-100)"),
                size=alt.Size("Bula:Q", scale=alt.Scale(range=[80, 750]), legend=None),
                color=alt.Color("Clasă:N", scale=alt.Scale(range=[th["c1"], th["c3"], th["c2"], "#A855F7"])),
                tooltip=[
                    alt.Tooltip("Tiker:N"),
                    alt.Tooltip("Companie:N"),
                    alt.Tooltip("Scor (0-100):Q"),
                    alt.Tooltip("RSI (14):Q", format=".1f"),
                    alt.Tooltip("Valoare Piață (€):Q", format=",.2f"),
                    alt.Tooltip("Acțiune:N"),
                ],
            )
        )
        lbls = (
            alt.Chart(dg)
            .mark_text(dy=-12, fontSize=10, fontWeight="bold", color=txt_c)
            .encode(x="RSI (14):Q", y="Scor (0-100):Q", text="Tiker:N")
        )
        r_rsi30 = alt.Chart(pd.DataFrame({"x": [30]})).mark_rule(color=th["c3"], strokeDash=[4, 4]).encode(x="x:Q")
        r_rsi70 = alt.Chart(pd.DataFrame({"x": [70]})).mark_rule(color=th["c2"], strokeDash=[4, 4]).encode(x="x:Q")
        r_sc60 = alt.Chart(pd.DataFrame({"y": [60]})).mark_rule(color=th["c1"], strokeDash=[4, 4], opacity=0.6).encode(y="y:Q")
        st.altair_chart(_cfg_chart((pts + lbls + r_rsi30 + r_rsi70 + r_sc60).properties(height=275)), use_container_width=True)

    with c4:
        st.markdown("<div class='hud-title'>🚀 Potențial Creștere 12 Luni (%) vs. Marjă DCF (%)</div>", unsafe_allow_html=True)
        dg_pot = dg[(dg["Potențial 12L (%)"] != 0) | (dg["Marjă DCF (%)"] != 0)].copy()
        if not dg_pot.empty:
            dg_melt = dg_pot.melt(
                id_vars=["Tiker", "Companie"],
                value_vars=["Potențial 12L (%)", "Marjă DCF (%)"],
                var_name="Indicator",
                value_name="Procent (%)",
            )
            bars_pot = (
                alt.Chart(dg_melt)
                .mark_bar(cornerRadius=3)
                .encode(
                    x=alt.X("Tiker:N", title=None),
                    xOffset="Indicator:N",
                    y=alt.Y("Procent (%):Q", title="Potențial / Marjă (%)"),
                    color=alt.Color(
                        "Indicator:N",
                        scale=alt.Scale(domain=["Potențial 12L (%)", "Marjă DCF (%)"], range=[th["c1"], th["c3"]]),
                        legend=alt.Legend(orient="top"),
                    ),
                    tooltip=[
                        alt.Tooltip("Tiker:N"),
                        alt.Tooltip("Indicator:N"),
                        alt.Tooltip("Procent (%):Q", format="+.1f"),
                    ],
                )
                .properties(height=275)
            )
            st.altair_chart(_cfg_chart(bars_pot), use_container_width=True)
        else:
            st.info("Activele selectate (ETF / ETC / Crypto) nu au ținte DCF sau estimări de preț 12L.")
def render_recomandat(hr=""):
    cur_r = st.session_state.get("rec_subtab")

    pondere_map = {}
    xtb_owned_list = []
    tx_xtb = tbl_xtb(get_xtb_curat())
    if not tx_xtb.empty:
        tot_xtb = float(tx_xtb["Valoare piață"].sum()) or 1.0
        for _, r in tx_xtb.iterrows():
            s = yf_sym(str(r["Tiker"]).strip())
            if s:
                if s not in xtb_owned_list:
                    xtb_owned_list.append(s)
                pia_v = float(r.get("Valoare piață", 0.0) or 0.0)
                pondere_map[s] = pondere_map.get(s, 0.0) + (pia_v / tot_xtb * 100.0)
    xtb_owned_list.sort()

    df_rec, sha_rec = gh_get(FIS_REC)
    lista_rec = []
    if not df_rec.empty and "Tiker" in df_rec.columns:
        for _, r in df_rec.iterrows():
            t = str(r.get("Tiker", "")).strip()
            if t and t.lower() != "nan":
                isin_v = str(r.get("ISIN", "")).strip()
                lista_rec.append({"Tiker": t, "ISIN": "" if isin_v in ("-", "None", "nan") else isin_v})

    existing_syms = [x["Tiker"] for x in lista_rec]
    st.session_state["rec_selected_tickers"] = existing_syms
    disponibile_xtb = [s for s in xtb_owned_list if s not in existing_syms]

    cols_nav = st.columns([1, 1, 1, 1, 1, 1.3, 1])
    for col_r, rb in zip(cols_nav[:5], REC_TABS):
        with col_r:
            st.button(
                f"{'⭐' if cur_r == rb else '☆'} {rb}",
                key=f"rec_t_{rb}",
                type="tertiary",
                on_click=lambda t=rb: st.session_state.update(rec_subtab=None if st.session_state.get("rec_subtab") == t else t)
            )

    with cols_nav[5]:
        with st.popover("☆ Adaugă / Șterge"):
            c_a1, c_a2 = st.columns([5.0, 1.0])
            de_adaugat = c_a1.multiselect(
                "Adaugă",
                options=disponibile_xtb,
                placeholder="Alege din Portofoliu XTB sau scrie tiker nou...",
                accept_new_options=True,
                label_visibility="collapsed",
            )
            if c_a2.button("➕", key="rec_add_unified", help="Adaugă în listă") and de_adaugat:
                adaugat = False
                for item in de_adaugat:
                    for b in str(item).replace("\n", ",").replace(";", ",").split(","):
                        b_clean = b.strip()
                        if not b_clean:
                            continue
                        sym, isin_g = rezolva_tiker_si_isin(b_clean)
                        if sym and not any(x["Tiker"] == sym for x in lista_rec):
                            lista_rec.append({"Tiker": sym, "ISIN": isin_g})
                            adaugat = True
                if adaugat:
                    gh_save(FIS_REC, pd.DataFrame(lista_rec), sha_rec)
                    st.cache_data.clear()
                    st.rerun()

            c_d1, c_d2 = st.columns([5.0, 1.0])
            de_sters = c_d1.multiselect(
                "Șterge",
                options=existing_syms,
                placeholder="Selectează tikerele de șters...",
                label_visibility="collapsed",
            )
            if c_d2.button("➖", key="rec_del_unified", help="Șterge selectate") and de_sters:
                lista_noua = [x for x in lista_rec if x["Tiker"] not in set(de_sters)]
                gh_save(FIS_REC, pd.DataFrame(lista_noua), sha_rec)
                st.cache_data.clear()
                st.rerun()

    with cols_nav[6]:
        if st.button("🔄 Refresh", key="rec_ref_top", type="tertiary"):
            st.cache_data.clear()
            st.rerun()

    if hr:
        st.markdown(hr, unsafe_allow_html=True)

    if cur_r != "XTB Scan":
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
        st.session_state["export_rec_df"] = df_p[[c for c in df_p.columns if c not in ("_ord", "_raw")]]

        if not cur_r:
            _render_dashboard_grafice(df_p, tx_xtb)
            return

        if cur_r == "Portofoliu":
            _render_tabel_recomandat(df_p, "port_all")
        elif cur_r == "Acțiuni":
            _render_tabel_recomandat(df_p[df_p["Clasă"] == "Acțiuni"].reset_index(drop=True), "port_act")
        elif cur_r == "ETF":
            _render_tabel_recomandat(df_p[df_p["Clasă"].isin(["ETF-uri", "Mărfuri / ETC"])].reset_index(drop=True), "port_etf")
        elif cur_r == "Crypto":
            _render_tabel_recomandat(df_p[df_p["Clasă"] == "Crypto"].reset_index(drop=True), "port_cry")

    else:
        c_s1, c_s2 = st.columns([3, 1])
        c_s1.markdown("#### 🔍 Scanner Automat Piață XTB (45 Active de Elită)")
        doar_opp = c_s2.checkbox("Arată doar Oportunități / Reduceri", value=True)

        rows_scan = _ruleaza_xtb_scan(tuple(XTB_SCAN_UNIV), tuple(pondere_map.keys()))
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
