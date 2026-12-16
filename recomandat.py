import pandas as pd, streamlit as st
from utils import gh_get, gh_save, yf_sym, stil_tabel, parse_pct, get_watchlist, preload_info_live, get_portofoliu_combinat, get_xtb_curat, clasifica_activ
from xtb import open_xtb
from urmareste import rezolva_tiker_si_isin
from ui_components import get_active_theme

FIS_REC = "recomandat_sel.csv"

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

def _build_manual_rows(manual_syms: list) -> pd.DataFrame:
    if not manual_syms:
        return pd.DataFrame()
    live_map = preload_info_live(manual_syms)
    rows = list()
    for sym in manual_syms:
        dl = live_map.get(sym)
        if not dl:
            continue
        p = float(dl["p"])
        cls = clasifica_activ(sym, dl["nume"], dl["sec"], "XTB")
        rows.append({
            "Tiker": sym,
            "Companie": f"🆕 {dl['nume']}",
            "Sector": dl["sec"],
            "Preț curent": round(p, 4 if p < 5 else 2),
            "Mon.": dl["mon"],
            "Valoare investită": 0.0,
            "Valoare piață": 0.0,
            "Profit / Pierdere": 0.0,
            "Rand. %": "+0.00%",
            "RSI (14)": dl["rsi"],
            "vs SMA 200 %": dl["sma"],
            "Platformă": "SIM",
            "Clasă": cls,
            "Pondere %": "0.00%",
        })
    return pd.DataFrame(rows)

def render_recomandat(hr):
    th = get_active_theme()
    st.markdown(hr, unsafe_allow_html=True)

    comb_df = get_portofoliu_combinat()
    xtb_df = comb_df[comb_df["Platformă"] == "XTB"].copy().reset_index(drop=True) if not comb_df.empty else pd.DataFrame()
    xtb_map_df = xtb_df.set_index("Tiker", drop=False) if not xtb_df.empty else pd.DataFrame()

    df_rec_saved, sha_rec = gh_get(FIS_REC)
    if df_rec_saved.empty or "Tiker" not in df_rec_saved.columns:
        lista_activa = xtb_df["Tiker"].tolist() if not xtb_df.empty else list()
        if lista_activa:
            gh_save(FIS_REC, pd.DataFrame({"Tiker": lista_activa}), sha_rec)
            gh_get.clear()
    else:
        lista_activa = [str(x).strip() for x in df_rec_saved["Tiker"].dropna().tolist() if str(x).strip()]

    if st.session_state.get("rec_selected_tickers") != lista_activa:
        st.session_state["rec_selected_tickers"] = lista_activa
        st.rerun()

    st.session_state.setdefault("rec_rsi_30", False)

    c_btn1, c_btn2, c_cnt = st.columns((1.3, 1.1, 2.6))
    with c_btn1:
        with st.popover("🧪 Selectează Portofoliu", use_container_width=True):
            st.markdown("""
            <style>
            div[data-testid="stPopoverBody"] button[kind="primary"] {
                background: linear-gradient(135deg, #b91c1c, #dc2626) !important;
                border-color: #ef4444 !important;
                color: #FFFFFF !important;
            }
            </style>
            """, unsafe_allow_html=True)

            xtb_all_tk = xtb_df["Tiker"].tolist() if not xtb_df.empty else list()
            opt_adauga = [t for t in xtb_all_tk if t not in set(lista_activa)]

            c_in, c_add = st.columns((4, 1))
            with c_in:
                de_adaugat = st.multiselect(
                    "Adaugă tikere:",
                    options=opt_adauga,
                    default=list(),
                    accept_new_options=True,
                    key="rec_add_ms",
                    label_visibility="collapsed",
                    placeholder="Alege din XTB sau scrie tiker nou..."
                )
            with c_add:
                if st.button("➕", key="rec_btn_add_tk", disabled=(len(de_adaugat) == 0), use_container_width=True):
                    schimbat = False
                    for item in de_adaugat:
                        for part in str(item).split(","):
                            if part.strip():
                                sym_res, _ = rezolva_tiker_si_isin(part.strip())
                                if sym_res not in lista_activa:
                                    lista_activa.append(sym_res)
                                    schimbat = True
                    if schimbat and gh_save(FIS_REC, pd.DataFrame({"Tiker": lista_activa}), sha_rec):
                        gh_get.clear()
                        st.session_state["rec_selected_tickers"] = lista_activa
                        st.rerun()

            c_out, c_del = st.columns((4, 1))
            with c_out:
                de_sters = st.multiselect(
                    "Elimină tikere:",
                    options=lista_activa,
                    default=list(),
                    key="rec_del_ms",
                    label_visibility="collapsed",
                    placeholder="Selectează tikerele de eliminat..."
                )
            with c_del:
                if st.button("➖", key="rec_btn_del", type="primary", disabled=(len(de_sters) == 0), use_container_width=True):
                    lista_noua = [t for t in lista_activa if t not in set(de_sters)]
                    if gh_save(FIS_REC, pd.DataFrame({"Tiker": lista_noua}), sha_rec):
                        gh_get.clear()
                        st.session_state["rec_selected_tickers"] = lista_noua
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

    detinute_tk = [t for t in lista_activa if not xtb_map_df.empty and t in xtb_map_df.index]
    nedetinute_tk = [t for t in lista_activa if xtb_map_df.empty or t not in xtb_map_df.index]

    df_det = xtb_map_df.loc[detinute_tk].reset_index(drop=True) if detinute_tk else pd.DataFrame()
    df_nedet = _build_manual_rows(nedetinute_tk)
    all_df = pd.concat([df_det, df_nedet], ignore_index=True)

    if all_df.empty:
        with c_cnt:
            st.markdown(
                f"<div style='font-size:12px;line-height:1.35;color:{th['c1']};font-weight:600;'>"
                f"<div>📈 Acțiuni: <span style='color:#FFFFFF;'>0</span></div>"
                f"<div>📅 Plan Investiții: <span style='color:#FFFFFF;'>0</span></div>"
                f"</div>",
                unsafe_allow_html=True
            )
        st.warning("Lista ta este goală. Folosește butonul 🧪 Selectează Portofoliu pentru a adăuga tikere.")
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

    wl_syms = [yf_sym(w) for w in get_watchlist() if yf_sym(w) not in set(all_df["Tiker"])]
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
