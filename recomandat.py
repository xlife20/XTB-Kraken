from concurrent.futures import ThreadPoolExecutor
import pandas as pd, streamlit as st
from utils import gh_get, gh_save, yf_sym, parse_pct, preload_info_live, get_portofoliu_combinat, get_xtb_curat, clasifica_activ
from xtb import open_xtb
from urmareste import rezolva_tiker_si_isin, _istoric_batch_2y, analiza_rapida_tabel, _render_fisa_10_capitole
from ui_components import get_active_theme

FIS_REC = "recomandat_sel.csv"

def _analiza_pozitie(row):
    rsi = row["RSI (14)"] if pd.notna(row["RSI (14)"]) else None
    sma50 = parse_pct(row["vs SMA 50 %"])
    sma200 = parse_pct(row["vs SMA 200 %"])
    macd_poz = "Pozitiv" in str(row.get("MACD", ""))
    atr = parse_pct(row.get("ATR %"))
    pos52 = parse_pct(row.get("Poziție 52S %"))
    cls = str(row.get("Clasă", "Acțiuni"))

    scor_f = row.get("Scor (0-100)")
    scor_f = int(scor_f) if pd.notna(scor_f) else None
    pot_12l = parse_pct(row.get("Potențial %"))

    prag_sma200 = -20.0 if cls == "Crypto" else (-10.0 if cls == "ETF-uri" else -14.0)
    atr_txt = f" · ATR {atr:.1f}%" if atr is not None else ""
    pos_txt = f" · 52S: {pos52:.0f}%" if pos52 is not None else ""
    fund_txt = f" | Scor: {scor_f}/100" if scor_f is not None else ""
    if pot_12l is not None:
        fund_txt += f" (Țintă {pot_12l:+.0f}%)"

    # Verificare calitativă din Analiza 10 Capitole
    fund_slab = (scor_f is not None and scor_f < 50 and cls == "Acțiuni")
    fund_excelent = (scor_f is not None and scor_f >= 75) or (pot_12l is not None and pot_12l >= 15.0)

    # 1. Zona de supravânzare (RSI <= 30)
    if rsi is not None and rsi <= 30:
        if fund_slab:
            return (
                "🟡 Atenție (Scor Slab)",
                f"RSI {rsi:.1f} (ieftin tehnic), dar fundamentul e slab ({scor_f}/100) — risc de capcană{pos_txt}",
                "2. Watch DCA"
            )
        if macd_poz or (sma50 is not None and sma50 > -3):
            et = "🟢 Cumpărare Top (Tehnic + Fundament)" if fund_excelent else "🟢 Cumpărare Confirmată"
            return (et, f"RSI {rsi:.1f} + impuls MACD pozitiv{fund_txt}{pos_txt}{atr_txt}", "1. Oportunități")
        if sma200 is not None and sma200 <= prag_sma200:
            et = "🟢 Cumpărare Puternică (Treptat)"
            return (et, f"Supravândut sever (RSI {rsi:.1f}, {sma200:.1f}% sub SMA200){fund_txt}{pos_txt}", "1. Oportunități")
        return ("🟢 Cumpărare (DCA)", f"Zonă supravânzare (RSI {rsi:.1f}), acumulare treptată{fund_txt}{pos_txt}{atr_txt}", "1. Oportunități")

    # 2. Zona de reducere (Sub SMA200 sau aproape de minimul 52S)
    if (sma200 is not None and sma200 <= prag_sma200) or (pos52 is not None and pos52 <= 15.0):
        sma200_txt = f"{sma200:+.1f}% vs SMA200" if sma200 is not None else "aproape de minimul 52S"
        if fund_slab:
            return ("🟡 Reducere cu Risc (Scor Slab)", f"Preț redus ({sma200_txt}), dar Scor {scor_f}/100 — verifică bilanțul{pos_txt}", "2. Watch DCA")
        if macd_poz and (rsi is None or rsi <= 52):
            et = "🟢 Cumpărare Revenire (Fundament Solid)" if fund_excelent else "🟢 Cumpărare (Revenire)"
            return (et, f"Preț redus ({sma200_txt}) + MACD pozitiv{fund_txt}{pos_txt}", "1. Oportunități")
        if rsi is None or rsi <= 45:
            if fund_excelent and rsi is not None and rsi <= 38:
                return ("🟢 Acumulare Valoare (DCA)", f"Corecție ({sma200_txt}, RSI {rsi:.1f}) pe activ solid{fund_txt}{pos_txt}", "1. Oportunități")
            return ("🟡 Zonă Reducere (Așteaptă Confirmare)", f"Corecție ({sma200_txt}, RSI {rsi if rsi is not None else '—'}), MACD negativ{fund_txt}{pos_txt}", "2. Watch DCA")

    # 3. Zona supraîncălzită
    if (rsi is not None and rsi >= 75) or (pos52 is not None and pos52 >= 96 and rsi is not None and rsi >= 70):
        if not macd_poz:
            return ("🔴 Supraîncălzit (Pierde Impuls)", f"RSI ridicat ({rsi:.1f}) + MACD negativ — risc de corecție{fund_txt}{pos_txt}", "3. Supraîncălzite")
        return ("🟠 Supracumpărat", f"RSI ridicat ({rsi:.1f}) în trend puternic — evită cumpărarea la vârf{fund_txt}{pos_txt}{atr_txt}", "3. Supraîncălzite")

    # 4. Trend pozitiv
    if sma200 is not None and sma200 > 0 and sma50 is not None and sma50 > 0 and macd_poz:
        return ("🔵 Păstrează (Trend Puternic)", f"Peste SMA50 ({sma50:+.1f}%) și SMA200 ({sma200:+.1f}%) + MACD pozitiv{fund_txt}{pos_txt}", "4. Trend Pozitiv")
    if sma200 is not None and sma200 > 0:
        return ("🔵 Păstrează (Trend Sus)", f"Peste SMA200 ({sma200:+.1f}%), impuls neutru/slab{fund_txt}{pos_txt}{atr_txt}", "4. Trend Pozitiv")
    if sma50 is not None and sma50 > 0 and macd_poz:
        return ("🔵 Recuperare Timpurie", f"A trecut peste SMA50 ({sma50:+.1f}%) cu MACD pozitiv, încă sub SMA200{fund_txt}{pos_txt}", "4. Trend Pozitiv")

    return (
        "⚪ Păstrează / Monitorizează",
        f"Trend neutru (SMA50: {sma50:+.1f}% vs SMA200: {sma200:+.1f}%){fund_txt}{pos_txt}{atr_txt}" if (sma50 is not None and sma200 is not None) else f"Fără semnal extrem{fund_txt}",
        "5. Neutru"
    )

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
            "Clasă": clasifica_activ(sym, dl["nume"], dl["sec"], "XTB"),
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

    syms_tuple = tuple(sorted(all_df["Tiker"].unique().tolist()))
    teh_2y_map = _istoric_batch_2y(syms_tuple)
    with ThreadPoolExecutor(max_workers=4) as ex:
        fise_list = list(ex.map(lambda s: analiza_rapida_tabel(s, "—", teh_2y_map.get(s)), syms_tuple))
    fise_map = {f["Tiker"]: f for f in fise_list if f is not None}

    tot_pia = float(all_df["Valoare piață"].sum()) or 1.0
    all_df["Pond. Total %"] = all_df["Valoare piață"].apply(lambda x: f"{(x / tot_pia * 100):.2f}%")
    all_df["Scor (0-100)"] = all_df["Tiker"].apply(lambda t: fise_map.get(t, {}).get("Scor (0-100)"))
    all_df["Potențial %"] = all_df["Tiker"].apply(lambda t: fise_map.get(t, {}).get("Potențial %", "—"))

    all_df["vs SMA 50 %"] = all_df["Tiker"].apply(lambda t: live_all.get(t, {}).get("sma50", "—"))
    all_df["MACD"] = all_df["Tiker"].apply(lambda t: live_all.get(t, {}).get("macd_txt", "—"))
    all_df["ATR %"] = all_df["Tiker"].apply(lambda t: live_all.get(t, {}).get("atr_pct", "—"))
    all_df["Poziție 52S %"] = all_df["Tiker"].apply(lambda t: live_all.get(t, {}).get("pos_52", "—"))

    rez = all_df.apply(_analiza_pozitie, axis=1)
    all_df["Acțiune Recomandată"] = [r[0] for r in rez]
    all_df["Explicație Tehnică"] = [r[1] for r in rez]
    all_df["_ord"] = [r[2] for r in rez]

    df_view = all_df[pd.to_numeric(all_df["RSI (14)"], errors="coerce") <= 30.0].copy() if st.session_state.rec_rsi_30 else all_df.copy()
    nr_plan = int(df_view["Tiker"].isin(plan_set).sum())
    nr_actiuni = int((~df_view["Tiker"].isin(plan_set)).sum())

    with c_cnt:
        st.markdown(f"<div style='font-size:12px;line-height:1.35;color:{th['c1']};font-weight:600;'><div>📈 Acțiuni: <span style='color:#FFF;'>{nr_actiuni}</span></div><div>📅 Plan Investiții: <span style='color:#FFF;'>{nr_plan}</span></div></div>", unsafe_allow_html=True)

    df_view = df_view.sort_values(["_ord", "Valoare piață"], ascending=[True, False]).reset_index(drop=True)
    cols_show = ["Clasă", "Tiker", "Companie", "Preț curent", "Mon.", "Valoare piață", "Rand. %", "Pond. Total %", "Scor (0-100)", "Potențial %", "RSI (14)", "vs SMA 50 %", "vs SMA 200 %", "MACD", "Poziție 52S %", "Acțiune Recomandată"]
    st.session_state["export_rec_df"] = df_view[cols_show + ["Explicație Tehnică"]].copy()

    col_help = {
        "Clasă": "Categoria activului: Acțiuni, ETF-uri, Mărfuri / ETC sau Crypto.",
        "Tiker": "Simbolul bursier unic al activului (ex: AAPL, SXR8.DE).",
        "Companie": "Denumirea completă a companiei sau a fondului. Cele cu 🆕 sunt adăugate manual în simulare.",
        "Preț curent": "Ultimul preț de tranzacționare preluat live de pe bursă.",
        "Mon.": "Moneda în care este cotat activul la bursă (USD, EUR, GBP).",
        "Valoare piață": "Valoarea actuală în EUR a poziției tale (0.00 € pentru tikerele nedeținute adăugate manual).",
        "Rand. %": "Profitul sau pierderea procentuală a poziției tale față de suma investită.",
        "Pond. Total %": "Procentul pe care îl ocupă acest activ din valoarea totală a pozițiilor selectate în tabel.",
        "Scor (0-100)": "Scorul fundamental și tehnic calculat pe cele 10 capitole (≥80 Foarte atractivă, <50 Risc ridicat).",
        "Potențial %": "Diferența procentuală până la ținta medie a analiștilor pe 12 luni.",
        "RSI (14)": "Indicele de forță relativă pe 14 zile (0–100). Sub 30 = supravândut; Peste 70 = supracumpărat.",
        "vs SMA 50 %": "Distanța procentuală față de media ultimelor 50 de zile.",
        "vs SMA 200 %": "Distanța procentuală față de media ultimelor 200 de zile.",
        "MACD": "Impulsul trendului: Pozitiv = cumpărătorii preiau controlul; Negativ = presiune de scădere.",
        "Poziție 52S %": "Unde se află prețul între minimul (0%) și maximul (100%) ultimului an.",
        "Acțiune Recomandată": "Semnalul combinat (Tehnic + 10 Capitole). Pune cursorul pe orice rând pentru detalii.",
    }

    st.markdown(f"""
    <style>
    .rec-wrap {{ max-height: 460px; overflow-y: auto; overflow-x: hidden; border: 1px solid {th['c1']}44; border-radius: 8px; background: {th['surf']}; }}
    .rec-tbl {{ width: 100%; table-layout: auto; border-collapse: collapse; font-size: 11.5px; color: {th['txt']}; }}
    .rec-tbl thead th {{
        position: sticky; top: 0; z-index: 5; background: {th['surf2']}; color: #94a3b8;
        font-weight: 700; text-align: left; padding: 6px 5px; border-bottom: 1px solid {th['c1']}55;
        white-space: normal; line-height: 1.15; font-size: 10.5px; vertical-align: bottom;
    }}
    .rec-tbl tbody tr:nth-child(odd) {{ background: {th['surf']}; }}
    .rec-tbl tbody tr:nth-child(even) {{ background: {th['surf2']}; }}
    .rec-tbl tbody tr:hover {{ background: {th['c1']}18; }}
    .rec-tbl td {{ padding: 6px 5px; border-bottom: 1px solid #1e293b; white-space: nowrap; }}
    .rec-tbl td:nth-child(3) {{ max-width: 130px; overflow: hidden; text-overflow: ellipsis; }}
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
                v_num = float(s_val.replace("%", "").replace("+", "").replace(",", ".").strip())
            except Exception:
                v_num = None

            clr, fw = th["txt"], "400"
            if c == "Scor (0-100)" and v_num is not None:
                s_val = f"{int(v_num)}"
                fw = "800"
                if v_num >= 80: clr = th["c3"]
                elif v_num >= 65: clr = th["c1"]
                elif v_num >= 50: clr = "#fb923c"
                else: clr = th["c2"]
            elif c == "Potențial %" and v_num is not None:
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
            elif c == "Poziție 52S %" and v_num is not None:
                if v_num <= 20: clr, fw = th["c3"], "700"
                elif v_num >= 85: clr, fw = th["c2"], "700"
            elif c == "Rand. %" and v_num is not None:
                if v_num < 0: clr, fw = th["c2"], "700"
                elif v_num > 0: clr, fw = th["c3"], "700"

            if c == "Acțiune Recomandată":
                tip_txt = str(r["Explicație Tehnică"]).replace('"', "&quot;")
                cell_html = f"<span class='rec-tip' data-tip=\"{tip_txt}\">{s_val}</span>"
            else:
                cell_html = s_val

            tds.append(f"<td style='color:{clr};font-weight:{fw};'>{cell_html}</td>")
        trs.append(f"<tr>{''.join(tds)}</tr>")

    st.markdown(f"<div class='rec-wrap'><table class='rec-tbl'><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table></div>", unsafe_allow_html=True)

    tikere_disponibile = [t for t in df_view["Tiker"].tolist() if t in fise_map]
    if tikere_disponibile:
        st.markdown("<div style='margin-top:12px;'></div>", unsafe_allow_html=True)
        c_sel_lbl, c_sel_box = st.columns((1.4, 2.6))
        with c_sel_lbl:
            st.markdown("<div style='padding-top:6px;font-weight:700;font-size:13px;'>📋 Vezi Analiza în 10 Capitole:</div>", unsafe_allow_html=True)
        with c_sel_box:
            tk_fisa = st.selectbox(
                "Alege tiker:",
                options=["— Selectează un tiker din listă —"] + tikere_disponibile,
                format_func=lambda x: x if x.startswith("—") else f"{x} — {fise_map[x]['Companie']} (Scor: {fise_map[x]['Scor (0-100)']}/100)",
                key="rec_fisa_sel",
                label_visibility="collapsed"
            )
            if tk_fisa and tk_fisa in fise_map:
                _render_fisa_10_capitole(fise_map[tk_fisa])
