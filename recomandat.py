from concurrent.futures import ThreadPoolExecutor
import altair as alt
import pandas as pd
import streamlit as st
import yfinance as yf
from utils import gh_get, gh_save, yf_sym, stil_tabel, get_xtb_curat, fx_live, num
from xtb import tbl_xtb, open_xtb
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

@st.cache_data(ttl=900)
def _calculeaza_curba_istorica(syms_tuple: tuple) -> pd.DataFrame:
    df_raw = get_xtb_curat()
    op = open_xtb(df_raw)
    if op.empty or not syms_tuple:
        return pd.DataFrame()

    c_tk = next((c for c in op.columns if "ticker" in str(c).lower() and op[c].notna().any()), op.columns[1])
    c_dt = next((c for c in op.columns if "open time" in str(c).lower() and op[c].notna().any()), None)
    if not c_dt:
        c_dt = next((c for c in op.columns if any(w in str(c).lower() for w in ["time", "date", "data"]) and op[c].notna().any()), None)
    if not c_dt:
        return pd.DataFrame()

    target_set = set(syms_tuple)
    op = op.copy()
    op["_yfs"] = op[c_tk].apply(lambda x: yf_sym(str(x).strip()))
    op = op[op["_yfs"].isin(target_set)].copy()
    if op.empty:
        return pd.DataFrame()

    op["_dt"] = pd.to_datetime(op[c_dt], errors="coerce").dt.tz_localize(None).dt.normalize()
    op = op[op["_dt"].notna()].copy()
    if op.empty:
        return pd.DataFrame()

    op["_cost_eur"] = op["pu"].where(op["pu"] > 0, op["v"] * op["pr"])

    start_dt = op["_dt"].min()
    end_dt = pd.Timestamp.now().normalize()
    if start_dt >= end_dt:
        start_dt = end_dt - pd.Timedelta(days=15)

    idx_zile = pd.date_range(start=start_dt, end=end_dt, freq="B")
    if len(idx_zile) == 0:
        idx_zile = pd.date_range(start=start_dt, end=end_dt, freq="D")

    syms_active = sorted(op["_yfs"].unique().tolist())
    fx = fx_live()
    tx_now = tbl_xtb(df_raw)
    mon_map = {yf_sym(str(r["Tiker"]).strip()): str(r.get("Mon.", "EUR")) for _, r in tx_now.iterrows()} if not tx_now.empty else {}

    close_df = pd.DataFrame(index=idx_zile)
    for s in syms_active:
        try:
            hist_s = yf.Ticker(s).history(start=(start_dt - pd.Timedelta(days=7)).strftime("%Y-%m-%d"), auto_adjust=False)
            if hist_s is not None and not hist_s.empty and "Close" in hist_s.columns:
                ser = hist_s["Close"].dropna()
                ser.index = pd.to_datetime(ser.index).tz_localize(None).normalize()
                ser = ser[~ser.index.duplicated(keep="last")]
                mon_s = mon_map.get(s, "USD" if s.endswith(".US") else ("GBP" if s.endswith(".L") else "EUR"))
                if s.endswith(".L") and ser.iloc[-1] > 100 and mon_s == "GBP":
                    ser = ser / 100.0
                close_df[s] = ser.reindex(idx_zile).ffill().bfill() * fx.get(mon_s, 1.0)
        except Exception:
            pass

    if close_df.empty:
        return pd.DataFrame()

    val_piata = pd.Series(0.0, index=idx_zile)
    val_investit = pd.Series(0.0, index=idx_zile)

    for _, lot in op.iterrows():
        s = lot["_yfs"]
        if s not in close_df.columns:
            continue
        mask = idx_zile >= lot["_dt"]
        val_piata[mask] += float(lot["v"]) * close_df.loc[mask, s]
        val_investit[mask] += float(lot["_cost_eur"])

    out = pd.DataFrame({
        "Data": idx_zile,
        "Valoare Piață (€)": val_piata.round(2).values,
        "Investit Cumulat (€)": val_investit.round(2).values,
    })
    return out[out["Investit Cumulat (€)"] > 0].reset_index(drop=True)

    c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1])
    c_dt = next((c for c in op.columns if "open time" in str(c).lower()), None)
    if not c_dt:
        return pd.DataFrame()

    target_set = set(syms_tuple)
    op = op.copy()
    op["_yfs"] = op[c_tk].apply(lambda x: yf_sym(str(x).strip()))
    op = op[op["_yfs"].isin(target_set)].copy()
    if op.empty:
        return pd.DataFrame()

    op["_dt"] = pd.to_datetime(op[c_dt], errors="coerce").dt.tz_localize(None).dt.normalize()
    op = op[op["_dt"].notna()].copy()
    if op.empty:
        return pd.DataFrame()

    # Costul real per lot (folosim Value - Net Profit din XTB care e deja in EUR)
    op["_cost_eur"] = op["pu"].where(op["pu"] > 0, op["v"] * op["pr"])

    start_dt = op["_dt"].min()
    end_dt = pd.Timestamp.now().normalize()
    idx_zile = pd.date_range(start=start_dt, end=end_dt, freq="B")
    if len(idx_zile) == 0:
        idx_zile = pd.date_range(start=start_dt, end=end_dt, freq="D")

    syms_active = sorted(op["_yfs"].unique().tolist())
    try:
        raw_hist = yf.download(syms_active, start=(start_dt - pd.Timedelta(days=5)).strftime("%Y-%m-%d"), progress=False, threads=True)
    except Exception:
        return pd.DataFrame()

    if raw_hist is None or raw_hist.empty:
        return pd.DataFrame()

    fx = fx_live()
    tx_now = tbl_xtb(df_raw)
    mon_map = {yf_sym(str(r["Tiker"]).strip()): str(r.get("Mon.", "EUR")) for _, r in tx_now.iterrows()} if not tx_now.empty else {}

    close_df = pd.DataFrame(index=idx_zile)
    for s in syms_active:
        try:
            if isinstance(raw_hist.columns, pd.MultiIndex):
                ser = raw_hist["Close"][s].dropna() if s in raw_hist["Close"].columns else pd.Series(dtype=float)
            else:
                ser = raw_hist["Close"].dropna() if "Close" in raw_hist.columns else pd.Series(dtype=float)
            if not ser.empty:
                ser.index = pd.to_datetime(ser.index).tz_localize(None).normalize()
                ser = ser[~ser.index.duplicated(keep="last")]
                mon_s = mon_map.get(s, "USD" if s.endswith(".US") else ("GBP" if s.endswith(".L") else "EUR"))
                if s.endswith(".L") and ser.iloc[-1] > 100 and mon_s == "GBP":
                    ser = ser / 100.0
                close_df[s] = ser.reindex(idx_zile).ffill().bfill() * fx.get(mon_s, 1.0)
        except Exception:
            pass

    if close_df.empty:
        return pd.DataFrame()

    val_piata = pd.Series(0.0, index=idx_zile)
    val_investit = pd.Series(0.0, index=idx_zile)

    for _, lot in op.iterrows():
        s = lot["_yfs"]
        if s not in close_df.columns:
            continue
        dt_lot = lot["_dt"]
        mask = idx_zile >= dt_lot
        val_piata[mask] += float(lot["v"]) * close_df.loc[mask, s]
        val_investit[mask] += float(lot["_cost_eur"])

    out = pd.DataFrame({
        "Data": idx_zile,
        "Valoare Piață (€)": val_piata.round(2).values,
        "Investit Cumulat (€)": val_investit.round(2).values,
    })
    return out[out["Investit Cumulat (€)"] > 0].reset_index(drop=True)
def _render_dashboard_grafice(df_p: pd.DataFrame, tx_xtb: pd.DataFrame):
    th = get_active_theme()
    txt_c = th["txt"]
    grid_c = th["grid"]

    def _cfg_chart(ch):
        return (
            ch.configure(background="transparent")
            .configure_axis(labelColor=txt_c, titleColor=th["c1"], gridColor=grid_c, domainColor=grid_c)
            .configure_legend(labelColor=txt_c, titleColor=th["c1"])
        )

    st.markdown("<div class='hud-title'>📈 Evoluția Portofoliului</div>", unsafe_allow_html=True)
    df_hist = _calculeaza_curba_istorica(tuple(sorted(df_p["Tiker"].unique().tolist())))
    if not df_hist.empty:
        df_m = df_hist.melt(id_vars=["Data"], value_vars=["Valoare Piață (€)", "Investit Cumulat (€)"], var_name="Serie", value_name="EUR")
        area_pia = (
            alt.Chart(df_hist)
            .mark_area(
                line={"color": th["c1"], "strokeWidth": 2.5},
                color=alt.Gradient(
                    gradient="linear",
                    stops=[
                        alt.GradientStop(color=th["c1"], offset=0.0),
                        alt.GradientStop(color="rgba(0,0,0,0)", offset=1.0),
                    ],
                    x1=1, x2=1, y1=0, y2=1,
                ),
                opacity=0.28,
            )
            .encode(
                x=alt.X("Data:T", title=None, axis=alt.Axis(format="%d %b %Y")),
                y=alt.Y("Valoare Piață (€):Q", title="Valoare (€)", scale=alt.Scale(zero=False)),
            )
        )
        lines_both = (
            alt.Chart(df_m)
            .mark_line(strokeWidth=2.2)
            .encode(
                x=alt.X("Data:T", title=None),
                y=alt.Y("EUR:Q", scale=alt.Scale(zero=False)),
                color=alt.Color(
                    "Serie:N",
                    scale=alt.Scale(domain=["Valoare Piață (€)", "Investit Cumulat (€)"], range=[th["c1"], "#F59E0B"]),
                    legend=alt.Legend(orient="top", title=None),
                ),
                strokeDash=alt.condition(
                    alt.datum["Serie"] == "Investit Cumulat (€)",
                    alt.value([5, 4]),
                    alt.value([0]),
                ),
                tooltip=[
                    alt.Tooltip("Data:T", format="%d %b %Y"),
                    alt.Tooltip("Serie:N"),
                    alt.Tooltip("EUR:Q", format=",.2f"),
                ],
            )
        )
        st.altair_chart(_cfg_chart((area_pia + lines_both).properties(height=280)), use_container_width=True)
    else:
        st.info("Nu există încă istoric de tranzacții XTB pentru activele selectate în Recomandat XTB.")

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
        ix = xtb_map.get(tk, {"cant": 0.0, "inv": 0.0, "pia": 0.0, "prof": 0.0})
        if ix["pia"] > 0 or ix["inv"] > 0:
            rand_pct = (ix["prof"] / ix["inv"] * 100.0) if ix["inv"] > 0 else 0.0
            pond_pct = (ix["pia"] / tot_pia_rec * 100.0) if ix["pia"] > 0 else 0.0
            cl_raw = str(r.get("Clasă", "Acțiuni"))
            tip_scurt = "Crypto" if "Crypto" in cl_raw else ("ETF" if ("ETF" in cl_raw or "Mărfuri" in cl_raw or "ETC" in cl_raw) else "Acțiuni")
            rows_g.append({
                "Tiker": tk,
                "Companie": r["Companie"],
                "Tip": tip_scurt,
                "Cantitate": round(ix["cant"], 4),
                "Investit (€)": round(ix["inv"], 2),
                "Valoare Piață (€)": round(ix["pia"], 2),
                "Profit (€)": round(ix["prof"], 2),
                "Randament (%)": round(rand_pct, 2),
                "Randament Label": f"{rand_pct:+.2f}%",
                "Pondere (%)": round(pond_pct, 1),
                "Pondere Label": f"{pond_pct:.1f}%",
            })

    dg = pd.DataFrame(rows_g)
    h_bars = max(320, len(dg) * 32)
    c_st, c_dr = st.columns(2)

    with c_st:
        st.markdown("<div class='hud-title'>🏆 Randament (%)</div>", unsafe_allow_html=True)
        if not dg.empty:
            dg_ord = dg.sort_values("Randament (%)", ascending=False)
            bars_r = (
                alt.Chart(dg_ord)
                .mark_bar(cornerRadius=4)
                .encode(
                    y=alt.Y("Tiker:N", sort=dg_ord["Tiker"].tolist(), title=None),
                    x=alt.X("Randament (%):Q", title="Randament (%)", scale=alt.Scale(padding=35)),
                    color=alt.condition(
                        alt.datum["Randament (%)"] >= 0,
                        alt.value(th["c3"]),
                        alt.value(th["c2"]),
                    ),
                    tooltip=[
                        alt.Tooltip("Tiker:N"),
                        alt.Tooltip("Companie:N"),
                        alt.Tooltip("Investit (€):Q", format=",.2f"),
                        alt.Tooltip("Valoare Piață (€):Q", format=",.2f"),
                        alt.Tooltip("Profit (€):Q", format="+.2f"),
                        alt.Tooltip("Randament (%):Q", format="+.2f"),
                    ],
                )
            )
            txt_r = (
                alt.Chart(dg_ord)
                .mark_text(
                    align=alt.expr("datum['Randament (%)'] >= 0 ? 'left' : 'right'"),
                    dx=alt.expr("datum['Randament (%)'] >= 0 ? 5 : -5"),
                    fontSize=11,
                    fontWeight="bold",
                    color=txt_c,
                )
                .encode(
                    y=alt.Y("Tiker:N", sort=dg_ord["Tiker"].tolist()),
                    x="Randament (%):Q",
                    text="Randament Label:N",
                )
            )
            st.altair_chart(_cfg_chart((bars_r + txt_r).properties(height=280)), use_container_width=True)
        else:
            st.info("Nu există poziții active pentru calculul randamentului.")

    with c_dr:
        c_act = th["c1"]
        c_etf = th["c3"]
        c_cry = "#A855F7"
        st.markdown("<div class='hud-title'>📊 Ponderea Activelor (%)</div>", unsafe_allow_html=True)
        if not dg.empty:
            dg_pond = dg.sort_values("Pondere (%)", ascending=False)
            bars_p = (
                alt.Chart(dg_pond)
                .mark_bar(cornerRadius=4)
                .encode(
                    y=alt.Y("Tiker:N", sort=dg_pond["Tiker"].tolist(), title=None),
                    x=alt.X("Pondere (%):Q", title="Pondere (%)", scale=alt.Scale(padding=35)),
                    color=alt.Color(
                        "Tip:N",
                        scale=alt.Scale(domain=["Acțiuni", "ETF", "Crypto"], range=[c_act, c_etf, c_cry]),
                        legend=alt.Legend(
                            orient="bottom-right",
                            title=None,
                            fillColor="rgba(6, 9, 17, 0.85)",
                            strokeColor=grid_c,
                            padding=6,
                            cornerRadius=4,
                            labelFontSize=11,
                        ),
                    ),
                    tooltip=[
                        alt.Tooltip("Tiker:N"),
                        alt.Tooltip("Companie:N"),
                        alt.Tooltip("Tip:N"),
                        alt.Tooltip("Cantitate:Q", format=".4f"),
                        alt.Tooltip("Valoare Piață (€):Q", format=",.2f"),
                        alt.Tooltip("Pondere (%):Q", format=".1f"),
                    ],
                )
            )
            txt_p = (
                alt.Chart(dg_pond)
                .mark_text(
                    align="left",
                    dx=5,
                    fontSize=11,
                    fontWeight="bold",
                    color=txt_c,
                )
                .encode(
                    y=alt.Y("Tiker:N", sort=dg_pond["Tiker"].tolist()),
                    x="Pondere (%):Q",
                    text="Pondere Label:N",
                )
            )
            st.altair_chart(_cfg_chart((bars_p + txt_p).properties(height=h_bars)), use_container_width=True)
        else:
            st.info("Nu există poziții active pentru afișarea ponderii.")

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

        if cur_r == "Portofoliu":
            st.session_state["active_export_df"] = df_p[[c for c in df_p.columns if c not in ("_ord", "_raw")]]
            st.session_state["active_export_name"] = "Recomandat_XTB_Portofoliu"
            _render_tabel_recomandat(df_p, "port_all")
        elif cur_r == "Acțiuni":
            sub_df = df_p[df_p["Clasă"] == "Acțiuni"].reset_index(drop=True)
            st.session_state["active_export_df"] = sub_df[[c for c in sub_df.columns if c not in ("_ord", "_raw")]]
            st.session_state["active_export_name"] = "Recomandat_XTB_Actiuni"
            _render_tabel_recomandat(sub_df, "port_act")
        elif cur_r == "ETF":
            sub_df = df_p[df_p["Clasă"].isin(["ETF-uri", "Mărfuri / ETC"])].reset_index(drop=True)
            st.session_state["active_export_df"] = sub_df[[c for c in sub_df.columns if c not in ("_ord", "_raw")]]
            st.session_state["active_export_name"] = "Recomandat_XTB_ETF"
            _render_tabel_recomandat(sub_df, "port_etf")
        elif cur_r == "Crypto":
            sub_df = df_p[df_p["Clasă"] == "Crypto"].reset_index(drop=True)
            st.session_state["active_export_df"] = sub_df[[c for c in sub_df.columns if c not in ("_ord", "_raw")]]
            st.session_state["active_export_name"] = "Recomandat_XTB_Crypto"
            _render_tabel_recomandat(sub_df, "port_cry")

    else:
        c_s1, c_s2 = st.columns([4.5, 2.5])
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
                st.session_state["active_export_df"] = df_s[[c for c in df_s.columns if c not in ("_ord", "_raw")]]
                st.session_state["active_export_name"] = "Recomandat_XTB_Scan"
                _render_tabel_recomandat(df_s, "xtb_scan")
