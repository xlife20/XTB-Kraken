import pandas as pd, streamlit as st
from utils import yf_sym, stil_tabel, parse_pct, get_watchlist, preload_info_live, get_portofoliu_combinat, get_xtb_curat
from xtb import open_xtb
from ui_components import get_active_theme

def _analiza_pozitie(row):
    th = get_active_theme()
    rsi = row["RSI (14)"] if pd.notna(row["RSI (14)"]) else None
    sma = parse_pct(row["vs SMA 200 %"])
    rand = parse_pct(row["Rand. %"]) or 0.0
    if rsi is not None and rsi <= 30:
        if sma is not None and sma < -12:
            return "🟢 Cumpărare Puternică", f"Supravândut sever (RSI {rsi:.1f}) și {sma:.1f}% sub SMA 200", th["c3"], "1. Oportunități"
        return "🟢 Cumpărare (DCA)", f"Zonă de supravânzare (RSI {rsi:.1f}) — preț atractiv pentru acumulare", th["c3"], "1. Oportunități"
    if sma is not None and sma <= -15 and (rsi is None or rsi < 42):
        return "🟢 Cumpărare (Retroceso)", f"Corecție majoră ({sma:.1f}% sub SMA 200) cu RSI {rsi if rsi is not None else '—'}", th["c3"], "1. Oportunități"
    if rsi is not None and rsi >= 75:
        if rand >= 20:
            return "🔴 Marcaj Profit Parțial", f"Supracumpărat (RSI {rsi:.1f}) cu profit +{rand:.1f}% — ia 15-25% profit", th["c2"], "2. Supraîncălzite"
        return "🟠 Supracumpărat", f"RSI ridicat ({rsi:.1f}) — așteaptă o corecție înainte de a cumpăra", "#fb923c", "2. Supraîncălzite"
    if sma is not None and sma > 0 and (rsi is None or 40 <= rsi <= 65):
        return "🔵 Păstrează (Trend Sus)", f"Trend pozitiv (+{sma:.1f}% peste SMA 200) și RSI echilibrat", th["c1"], "3. Trend Pozitiv"
    return "⚪ Păstrează / Monitorizează", "Fără semnal extrem — menține poziția actuală", "#94a3b8", "4. Neutru"

def _get_plan_tickers():
    dx = get_xtb_curat()
    op = open_xtb(dx)
    if op.empty:
        return set()
    c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1])
    c_pr = "Product" if "Product" in op.columns else next((c for c in op.columns if "comment" in str(c).lower() or "plan" in str(c).lower()), None)
    if not c_pr:
        return set()
    return {yf_sym(str(r[c_tk]).strip()) for _, r in op.iterrows() if "plan" in str(r.get(c_pr, "")).lower()}

def render_recomandat(hr):
    th = get_active_theme()
    st.markdown(hr, unsafe_allow_html=True)
    base_df = get_portofoliu_combinat()

    if base_df.empty:
        st.info("Nu există încă date în portofoliu. Importă rapoartele XTB sau Kraken pentru a genera recomandări automate.")
        return

    st.session_state.setdefault("rec_rsi_30", False)

    c_btn1, c_btn2, c_cnt = st.columns((1.3, 1.1, 2.6))
    with c_btn1:
        with st.popover("🧪 Selectează Portofoliu", use_container_width=True):
            mod_sim = st.radio(
                "Preset selecție:",
                ["Toate activele", "Selecție manuală"],
                key="sim_mod_rec",
                horizontal=True
            )
            toate_tk = base_df["Tiker"].tolist()
            sel_tk = st.multiselect(
                "Active incluse:",
                options=toate_tk,
                default=toate_tk,
                key=f"sim_ms_{mod_sim}",
                placeholder="Alege activele din portofoliu..."
            )

    prev_sel = st.session_state.get("rec_selected_tickers")
    if prev_sel != sel_tk:
        st.session_state["rec_selected_tickers"] = sel_tk
        st.rerun()

    with c_btn2:
        st.button(
            "🟢 RSI ≤ 30",
            key="btn_rec_rsi30",
            type="primary" if st.session_state.rec_rsi_30 else "secondary",
            use_container_width=True,
            on_click=lambda: st.session_state.update(rec_rsi_30=not st.session_state.rec_rsi_30)
        )

    plan_set = _get_plan_tickers()
    all_df = base_df[base_df["Tiker"].isin(sel_tk)].copy().reset_index(drop=True) if sel_tk else base_df.iloc[0:0].copy()

    if all_df.empty:
        with c_cnt:
            st.markdown(
                f"<div style='font-size:12px;line-height:1.35;color:{th['c1']};font-weight:600;'>"
                f"<div>📈 Acțiuni: <span style='color:#FFFFFF;'>0</span></div>"
                f"<div>📅 Plan Investiții: <span style='color:#FFFFFF;'>0</span></div>"
                f"</div>",
                unsafe_allow_html=True
            )
        st.warning("Selectează cel puțin un activ din butonul 🧪 Selectează Portofoliu.")
        return

    tot_pia = float(all_df["Valoare piață"].sum()) or 1.0
    all_df["Pond. Total %"] = all_df["Valoare piață"].apply(lambda x: f"{(x / tot_pia * 100):.2f}%")

    rez = all_df.apply(_analiza_pozitie, axis=1)
    all_df["Acțiune Recomandată"] = [r[0] for r in rez]
    all_df["Explicație Tehnică"] = [r[1] for r in rez]
    all_df["_ord"] = [r[3] for r in rez]

    df_view = all_df.copy()
    if st.session_state.rec_rsi_30:
        df_view = df_view[pd.to_numeric(df_view["RSI (14)"], errors="coerce") <= 30.0]

    nr_plan = int(df_view["Tiker"].isin(plan_set).sum())
    nr_actiuni = int((~df_view["Tiker"].isin(plan_set)).sum())

    with c_cnt:
        st.markdown(
            f"<div style='font-size:12px;line-height:1.35;color:{th['c1']};font-weight:600;'>"
            f"<div>📈 Acțiuni: <span style='color:#FFFFFF;'>{nr_actiuni}</span></div>"
            f"<div>📅 Plan Investiții: <span style='color:#FFFFFF;'>{nr_plan}</span></div>"
            f"</div>",
            unsafe_allow_html=True
        )

    df_view = df_view.sort_values(["_ord", "Valoare piață"], ascending=[True, False]).reset_index(drop=True)
    cols_show = ["Clasă", "Tiker", "Companie", "Preț curent", "Mon.", "Valoare piață", "Rand. %", "Pond. Total %", "RSI (14)", "vs SMA 200 %", "Acțiune Recomandată", "Explicație Tehnică"]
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
