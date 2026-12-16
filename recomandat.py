import pandas as pd, streamlit as st
from utils import yf_sym, stil_tabel, parse_pct, get_watchlist, preload_info_live, get_portofoliu_combinat
from ui_components import get_active_theme

def _analiza_pozitie(row):
    th = get_active_theme()
    rsi = row["RSI (14)"] if pd.notna(row["RSI (14)"]) else None
    sma = parse_pct(row["vs SMA 200 %"])
    rand = parse_pct(row["Rand. %"]) or 0.0
    pond = parse_pct(row["Pond. Total %"]) or 0.0
    if pond >= 15.0:
        return "⚖️ Risc Concentrare", f"Deține {pond:.1f}% din selecție — evită suplimentarea acum", "#a855f7", "2. Echilibrare"
    if rsi is not None and rsi <= 30:
        if sma is not None and sma < -12:
            return "🟢 Cumpărare Puternică", f"Supravândut sever (RSI {rsi:.1f}) și {sma:.1f}% sub SMA 200", th["c3"], "1. Oportunități"
        return "🟢 Cumpărare (DCA)", f"Zonă de supravânzare (RSI {rsi:.1f}) — preț atractiv pentru acumulare", th["c3"], "1. Oportunități"
    if sma is not None and sma <= -15 and (rsi is None or rsi < 42):
        return "🟢 Cumpărare (Retroceso)", f"Corecție majoră ({sma:.1f}% sub SMA 200) cu RSI {rsi if rsi is not None else '—'}", th["c3"], "1. Oportunități"
    if rsi is not None and rsi >= 75:
        if rand >= 20:
            return "🔴 Marcaj Profit Parțial", f"Supracumpărat (RSI {rsi:.1f}) cu profit +{rand:.1f}% — ia 15-25% profit", th["c2"], "3. Supraîncălzite"
        return "🟠 Supracumpărat", f"RSI ridicat ({rsi:.1f}) — așteaptă o corecție înainte de a cumpăra", "#fb923c", "3. Supraîncălzite"
    if sma is not None and sma > 0 and (rsi is None or 40 <= rsi <= 65):
        return "🔵 Păstrează (Trend Sus)", f"Trend pozitiv (+{sma:.1f}% peste SMA 200) și RSI echilibrat", th["c1"], "4. Trend Pozitiv"
    return "⚪ Păstrează / Monitorizează", "Fără semnal extrem — menține poziția actuală", "#94a3b8", "5. Neutru"

def render_recomandat(hr):
    th = get_active_theme()
    st.markdown(hr, unsafe_allow_html=True)
    base_df = get_portofoliu_combinat()

    if base_df.empty:
        st.info("Nu există încă date în portofoliu. Importă rapoartele XTB sau Kraken pentru a genera recomandări automate.")
        return

    with st.expander("🧪 Simulare / Experiment Portofoliu (Alege activele incluse în calcul)", expanded=False):
        c_mod, c_sel = st.columns((1, 3))
        with c_mod:
            mod_sim = st.radio(
                "Preset selecție:",
                ["Toate activele", "Doar XTB", "Selecție manuală"],
                key="sim_mod_rec",
                label_visibility="collapsed"
            )
        toate_tk = base_df["Tiker"].tolist()
        xtb_tk = base_df[base_df["Platformă"] == "XTB"]["Tiker"].tolist()
        def_sel = xtb_tk if mod_sim == "Doar XTB" else toate_tk
        with c_sel:
            sel_tk = st.multiselect(
                "Active incluse în simulare:",
                options=toate_tk,
                default=def_sel,
                key=f"sim_ms_{mod_sim}",
                label_visibility="collapsed",
                placeholder="Selectează unul sau mai multe tikere pentru test..."
            )

    all_df = base_df[base_df["Tiker"].isin(sel_tk)].copy().reset_index(drop=True) if sel_tk else base_df.iloc[0:0].copy()
    if all_df.empty:
        st.warning("Selectează cel puțin un activ în panoul de simulare de mai sus.")
        return

    tot_pia = float(all_df["Valoare piață"].sum()) or 1.0
    all_df["Pond. Total %"] = all_df["Valoare piață"].apply(lambda x: f"{(x / tot_pia * 100):.2f}%")

    rez = all_df.apply(_analiza_pozitie, axis=1)
    all_df["Acțiune Recomandată"] = [r[0] for r in rez]
    all_df["Explicație Tehnică"] = [r[1] for r in rez]
    all_df["_col"] = [r[2] for r in rez]
    all_df["_ord"] = [r[3] for r in rez]

    c_buy = sum(1 for r in rez if "Cumpărare" in r[0])
    c_sell = sum(1 for r in rez if "Profit" in r[0] or "Supracumpărat" in r[0])
    c_conc = sum(1 for r in rez if "Concentrare" in r[0])
    c_hold = len(all_df) - c_buy - c_sell - c_conc

    st.markdown(f"""
    <div style='display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:10px;'>
        <div class='hud-box' style='border-left:3px solid {th["c3"]};padding:10px 14px;'><div class='hud-title'>🟢 Oportunități DCA</div><div class='hud-val' style='color:{th["c3"]};font-size:20px;'>{c_buy}</div><div class='hud-sub'>Active supravândute / în corecție</div></div>
        <div class='hud-box' style='border-left:3px solid {th["c1"]};padding:10px 14px;'><div class='hud-title'>🔵 Păstrează (Hold)</div><div class='hud-val' style='color:{th["c1"]};font-size:20px;'>{c_hold}</div><div class='hud-sub'>Poziții echilibrate în trend</div></div>
        <div class='hud-box' style='border-left:3px solid {th["c2"]};padding:10px 14px;'><div class='hud-title'>🔴 Supraîncălzite</div><div class='hud-val' style='color:{th["c2"]};font-size:20px;'>{c_sell}</div><div class='hud-sub'>RSI ≥ 75 — zonă de marcaj profit</div></div>
        <div class='hud-box' style='border-left:3px solid #a855f7;padding:10px 14px;'><div class='hud-title'>⚖️ Concentrare Ridicată</div><div class='hud-val' style='color:#c084fc;font-size:20px;'>{c_conc}</div><div class='hud-sub'>Poziții peste 15% din selecție</div></div>
    </div>
    """, unsafe_allow_html=True)

    f1, f2, f3 = st.columns((1.2, 1.2, 1.6))
    with f1:
        flt_plat = st.selectbox("Platformă", ["Toate", "XTB", "Kraken"], key="rec_plat", label_visibility="collapsed")
    with f2:
        flt_cls = st.selectbox("Clasă activ", ["Toate clasele", "Acțiuni", "ETF-uri", "Crypto", "Mărfuri / ETC"], key="rec_cls", label_visibility="collapsed")
    with f3:
        flt_act = st.selectbox("Filtru semnal", ["Toate semnalele", "🟢 Doar Cumpărare (DCA)", "🔴 Doar Supraîncălzite", "⚖️ Doar Concentrare"], key="rec_act", label_visibility="collapsed")

    df_view = all_df.copy()
    if flt_plat != "Toate": df_view = df_view[df_view["Platformă"] == flt_plat]
    if flt_cls != "Toate clasele": df_view = df_view[df_view["Clasă"] == flt_cls]
    if flt_act == "🟢 Doar Cumpărare (DCA)": df_view = df_view[df_view["Acțiune Recomandată"].str.contains("Cumpărare")]
    elif flt_act == "🔴 Doar Supraîncălzite": df_view = df_view[df_view["Acțiune Recomandată"].str.contains("Profit|Supracumpărat")]
    elif flt_act == "⚖️ Doar Concentrare": df_view = df_view[df_view["Acțiune Recomandată"].str.contains("Concentrare")]

    df_view = df_view.sort_values(["_ord", "Valoare piață"], ascending=[True, False]).reset_index(drop=True)
    cols_show = ["Platformă", "Clasă", "Tiker", "Companie", "Preț curent", "Mon.", "Valoare piață", "Rand. %", "Pond. Total %", "RSI (14)", "vs SMA 200 %", "Acțiune Recomandată", "Explicație Tehnică"]
    st.dataframe(stil_tabel(df_view[cols_show]), use_container_width=True, hide_index=True)

    wl_syms = [yf_sym(w) for w in get_watchlist() if yf_sym(w) not in set(base_df["Tiker"])]
    if wl_syms:
        st.markdown("<div class='hud-title' style='margin:12px 0 4px 0;'>👁️ Oportunități din Lista Urmărește (Nedeținute încă)</div>", unsafe_allow_html=True)
        wl_live = preload_info_live(wl_syms)
        wl_rows = list()
        for sym in wl_syms:
            dl = wl_live.get(sym)
            if dl:
                rsi_w = dl["rsi"]
                sma_w = parse_pct(dl["sma"])
                if rsi_w is not None and rsi_w <= 35: act_w = "🟢 Intrare Atractivă (RSI ≤ 35)"
                elif sma_w is not None and sma_w <= -10: act_w = "🟢 Preț Redus (Sub SMA 200)"
                elif rsi_w is not None and rsi_w >= 70: act_w = "🔴 Prea Scump Acum (RSI ≥ 70)"
                else: act_w = "⚪ Așteaptă Corecție"
                wl_rows.append({"Tiker": sym, "Companie": dl["nume"], "Preț curent": round(dl["p"], 4 if dl["p"] < 5 else 2), "Mon.": dl["mon"], "RSI (14)": rsi_w, "vs SMA 200 %": dl["sma"] or "—", "Recomandare Intrare": act_w})
        if wl_rows:
            st.dataframe(stil_tabel(pd.DataFrame(wl_rows)), use_container_width=True, hide_index=True)
