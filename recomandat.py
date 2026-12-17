from concurrent.futures import ThreadPoolExecutor
import pandas as pd, streamlit as st
from utils import gh_get, gh_save, yf_sym, preload_info_live, get_portofoliu_combinat, get_xtb_curat, clasifica_activ
from xtb import open_xtb
from urmareste import rezolva_tiker_si_isin
from motor_analiza import analiza_unificata_100 as analiza_unificata_activ, istoric_batch_100 as _istoric_batch_2y
from ui_components import get_active_theme

FIS_REC = "recomandat_sel.csv"

def _get_plan_tickers():
    op = open_xtb(get_xtb_curat())
    if op.empty:
        return set()
    c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1])
    c_pr = "Product" if "Product" in op.columns else next((c for c in op.columns if "comment" in str(c).lower() or "plan" in str(c).lower()), None)
    if not c_pr:
        return set()
    return {yf_sym(str(r[c_tk]).strip()) for _, r in op.iterrows() if "plan" in str(r.get(c_pr, "")).lower()}

def _build_manual_rows(manual_syms: list, live_map: dict) -> pd.DataFrame:
    if not manual_syms:
        return pd.DataFrame()
    rows = list()
    for sym in manual_syms:
        dl = live_map.get(sym)
        if not dl:
            continue
        p = float(dl["p"])
        rows.append({
            "Tiker": sym, "Companie": f"🆕 {dl['nume']}", "Sector": dl["sec"],
            "Preț curent": round(p, 4 if p < 5 else 2), "Mon.": dl["mon"],
            "Valoare investită": 0.0, "Valoare piață": 0.0, "Profit / Pierdere": 0.0,
            "Rand. %": "+0.00%", "RSI (14)": dl["rsi"], "vs SMA 200 %": dl["sma"],
            "Platformă": "SIM", "Clasă": clasifica_activ(sym, dl["nume"], dl["sec"], "XTB"), "Pondere %": "0.00%",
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

    st.session_state["rec_selected_tickers"] = lista_activa
    st.session_state.setdefault("rec_rsi_30", False)

    c_btn1, c_btn2, c_cnt = st.columns((1.3, 1.1, 2.6))
    with c_btn1:
        with st.popover("🧪 Selectează Portofoliu", use_container_width=True):
            st.markdown("<style>div[data-testid='stPopoverBody'] button[kind='primary']{background:linear-gradient(135deg,#b91c1c,#dc2626)!important;border-color:#ef4444!important;color:#FFF!important;}</style>", unsafe_allow_html=True)
            xtb_all_tk = xtb_df["Tiker"].tolist() if not xtb_df.empty else list()
            opt_adauga = [t for t in xtb_all_tk if t not in set(lista_activa)]

            c_in, c_add = st.columns((4, 1))
            with c_in:
                de_adaugat = st.multiselect("Adaugă:", options=opt_adauga, default=list(), accept_new_options=True, key="rec_add_ms", label_visibility="collapsed", placeholder="Alege din XTB sau scrie tiker nou...")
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
                de_sters = st.multiselect("Elimină:", options=lista_activa, default=list(), key="rec_del_ms", label_visibility="collapsed", placeholder="Selectează tikerele de eliminat...")
            with c_del:
                if st.button("➖", key="rec_btn_del", type="primary", disabled=(len(de_sters) == 0), use_container_width=True):
                    lista_noua = [t for t in lista_activa if t not in set(de_sters)]
                    if gh_save(FIS_REC, pd.DataFrame({"Tiker": lista_noua}), sha_rec):
                        gh_get.clear()
                        st.session_state["rec_selected_tickers"] = lista_noua
                        st.rerun()

    with c_btn2:
        st.button("🟢 RSI ≤ 30", key="btn_rec_rsi30", type="primary" if st.session_state.rec_rsi_30 else "secondary", use_container_width=True, on_click=lambda: st.session_state.update(rec_rsi_30=not st.session_state.rec_rsi_30))
    plan_set = _get_plan_tickers()
    live_all = preload_info_live(lista_activa)

    detinute_tk = [t for t in lista_activa if not xtb_map_df.empty and t in xtb_map_df.index]
    nedetinute_tk = [t for t in lista_activa if xtb_map_df.empty or t not in xtb_map_df.index]
    all_df = pd.concat([xtb_map_df.loc[detinute_tk].reset_index(drop=True) if detinute_tk else pd.DataFrame(), _build_manual_rows(nedetinute_tk, live_all)], ignore_index=True)

    if all_df.empty:
        with c_cnt:
            st.markdown(f"<div style='font-size:12px;line-height:1.35;color:{th['c1']};font-weight:600;'><div>📈 Acțiuni: <span style='color:#FFF;'>0</span></div><div>📅 Plan Investiții: <span style='color:#FFF;'>0</span></div></div>", unsafe_allow_html=True)
        st.warning("Lista ta este goală. Folosește butonul 🧪 Selectează Portofoliu pentru a adăuga tikere.")
        return

    tot_pia = float(all_df["Valoare piață"].sum()) or 1.0
    all_df["_pond_num"] = all_df["Valoare piață"].apply(lambda x: (x / tot_pia * 100))
    all_df["Pond. Total %"] = all_df["_pond_num"].apply(lambda x: f"{x:.2f}%")
    pond_map = dict(zip(all_df["Tiker"], all_df["_pond_num"]))

    syms_tuple = tuple(sorted(all_df["Tiker"].unique().tolist()))
    teh_2y_map = _istoric_batch_2y(syms_tuple)
    with ThreadPoolExecutor(max_workers=4) as ex:
        fise_list = list(ex.map(lambda s: analiza_unificata_activ(s, "—", teh_2y_map.get(s), pond_map.get(s, 0.0)), syms_tuple))
    fise_map = {f["Tiker"]: f for f in fise_list if f is not None}

    for col_k in ("Scor (0-100)", "Piotroski", "Marjă DCF %", "Potențial %", "vs SMA 50 %", "MACD", "Poziție 52S %", "Acțiune Recomandată", "Explicație Tehnică", "_ord"):
        all_df[col_k] = all_df["Tiker"].apply(lambda t: fise_map.get(t, {}).get(col_k, "—"))

    df_view = all_df[pd.to_numeric(all_df["RSI (14)"], errors="coerce") <= 30.0].copy() if st.session_state.rec_rsi_30 else all_df.copy()
    nr_plan = int(df_view["Tiker"].isin(plan_set).sum())
    nr_actiuni = int((~df_view["Tiker"].isin(plan_set)).sum())

    with c_cnt:
        st.markdown(f"<div style='font-size:12px;line-height:1.35;color:{th['c1']};font-weight:600;'><div>📈 Acțiuni: <span style='color:#FFF;'>{nr_actiuni}</span></div><div>📅 Plan Investiții: <span style='color:#FFF;'>{nr_plan}</span></div></div>", unsafe_allow_html=True)

    df_view = df_view.sort_values(["_ord", "Valoare piață"], ascending=[True, False]).reset_index(drop=True)
    cols_show = ["Clasă", "Tiker", "Companie", "Preț curent", "Mon.", "Valoare piață", "Rand. %", "Pond. Total %", "Scor (0-100)", "Piotroski", "Marjă DCF %", "Potențial %", "RSI (14)", "vs SMA 50 %", "vs SMA 200 %", "MACD", "Acțiune Recomandată"]
    st.session_state["export_rec_df"] = df_view[cols_show + ["Explicație Tehnică"]].copy()

    col_help = {
        "Clasă": "Categoria activului: Acțiuni, ETF-uri, Mărfuri / ETC sau Crypto.",
        "Tiker": "Simbolul bursier unic al activului.",
        "Companie": "Denumirea companiei sau a fondului.",
        "Preț curent": "Ultimul preț de tranzacționare preluat live.",
        "Mon.": "Moneda de cotare la bursă.",
        "Valoare piață": "Valoarea actuală în EUR a poziției tale.",
        "Rand. %": "Profitul sau pierderea procentuală a poziției.",
        "Pond. Total %": "Procentul din portofoliul selectat (≥20% declanșează alertă de concentrare).",
        "Scor (0-100)": "Scor profund (Piotroski, Altman Z, ROIC, DCF, Multipli, Tehnic).",
        "Piotroski": "Scorul de sănătate contabilă 0–9 (≥7 bilanț excelent, ≤3 risc).",
        "Marjă DCF %": "Diferența față de valoarea intrinsecă calculată prin Discounted Cash Flow.",
        "Potențial %": "Potențialul până la ținta medie a analiștilor pe 12 luni.",
        "RSI (14)": "Indicele de forță relativă pe 14 zile (≤30 supravândut, ≥70 supracumpărat).",
        "vs SMA 50 %": "Distanța față de media ultimelor 50 de zile.",
        "vs SMA 200 %": "Distanța față de media ultimelor 200 de zile.",
        "MACD": "Impulsul trendului pe termen scurt.",
        "Acțiune Recomandată": "Decizia finală (Tehnic + Bilanț + Risc Portofoliu). Pune cursorul pe rând pentru detalii.",
    }

    st.markdown(f"""
    <style>
    .rec-wrap {{ max-height: 480px; overflow-y: auto; overflow-x: hidden; border: 1px solid {th['c1']}44; border-radius: 8px; background: {th['surf']}; }}
    .rec-tbl {{ width: 100%; table-layout: auto; border-collapse: collapse; font-size: 11px; color: {th['txt']}; }}
    .rec-tbl thead th {{
        position: sticky; top: 0; z-index: 5; background: {th['surf2']}; color: #94a3b8;
        font-weight: 700; text-align: left; padding: 6px 4px; border-bottom: 1px solid {th['c1']}55;
        white-space: normal; line-height: 1.15; font-size: 10px; vertical-align: bottom;
    }}
    .rec-tbl tbody tr:nth-child(odd) {{ background: {th['surf']}; }}
    .rec-tbl tbody tr:nth-child(even) {{ background: {th['surf2']}; }}
    .rec-tbl tbody tr:hover {{ background: {th['c1']}18; }}
    .rec-tbl td {{ padding: 6px 4px; border-bottom: 1px solid #1e293b; white-space: nowrap; }}
    .rec-tbl td:nth-child(3) {{ max-width: 115px; overflow: hidden; text-overflow: ellipsis; }}
    .rec-tip {{ position: relative; cursor: help; border-bottom: 1px dotted #64748b; }}
    .rec-tip:hover::after {{
        content: attr(data-tip);
        position: fixed; left: 50%; top: 155px; transform: translateX(-50%);
        background: #0f172a; color: #f8fafc; border: 1px solid {th['c1']};
        padding: 7px 14px; border-radius: 6px; font-size: 12px; font-weight: 500;
        white-space: normal; max-width: 680px; z-index: 9999; box-shadow: 0 6px 20px rgba(0,0,0,0.65);
        pointer-events: none;
    }}
    </style>
    """, unsafe_allow_html=True)

    ths = ""
    for c in cols_show:
        tip_h = col_help.get(c, "").replace('"', "&quot;")
        ths += f"<th><span class='rec-tip' data-tip=\"{tip_h}\">{c}</span></th>"

    trs = []
    for _, r in df_view.iterrows():
        tds = []
        for c in cols_show:
            val = r[c]
            s_val = "—" if pd.isna(val) or str(val).strip() in ("", "None", "nan") else str(val).strip()
            try:
                v_num = float(s_val.replace("%", "").replace("+", "").replace(",", ".").split("/")[0].strip())
            except Exception:
                v_num = None

            clr, fw = th["txt"], "400"
            if c == "Scor (0-100)" and v_num is not None:
                s_val, fw = f"{int(v_num)}", "800"
                clr = th["c3"] if v_num >= 78 else (th["c1"] if v_num >= 62 else ("#fb923c" if v_num >= 48 else th["c2"]))
            elif c == "Piotroski" and v_num is not None:
                fw = "700"
                clr = th["c3"] if v_num >= 7 else (th["c1"] if v_num >= 5 else th["c2"])
            elif c in ("Potențial %", "Marjă DCF %", "Rand. %") and v_num is not None:
                if v_num > 0: clr, fw = th["c3"], "700"
                elif v_num < 0: clr, fw = th["c2"], "700"
            elif c == "RSI (14)" and v_num is not None:
                s_val = f"{v_num:.1f}"
                if v_num <= 30: clr, fw = th["c3"], "700"
                elif v_num >= 70: clr, fw = th["c2"], "700"
            elif c == "Preț curent" and v_num is not None:
                s_val = f"{v_num:.4f}" if v_num < 5 else f"{v_num:.2f}"
            elif c == "Valoare piață" and v_num is not None:
                s_val = f"{v_num:.2f}"
            elif "SMA" in c and v_num is not None:
                if v_num < 0: clr, fw = th["c2"], "700"
                elif v_num > 0: clr, fw = th["c3"], "700"
            elif c == "MACD":
                if "Pozitiv" in s_val: clr, fw = th["c3"], "700"
                elif "Negativ" in s_val: clr, fw = th["c2"], "700"

            if c == "Acțiune Recomandată":
                tip_txt = str(r["Explicație Tehnică"]).replace('"', "&quot;")
                cell_html = f"<span class='rec-tip' data-tip=\"{tip_txt}\">{s_val}</span>"
            else:
                cell_html = s_val

            tds.append(f"<td style='color:{clr};font-weight:{fw};'>{cell_html}</td>")
        trs.append(f"<tr>{''.join(tds)}</tr>")

    st.markdown(f"<div class='rec-wrap'><table class='rec-tbl'><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table></div>", unsafe_allow_html=True)
