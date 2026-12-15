import pandas as pd, streamlit as st
from utils import gh_get, cur_xtb, prep_kr, info_live, yf_sym, stil_tabel
from xtb import tbl_xtb
from kraken import tbl_kraken
from ui_components import get_active_theme

def _clasifica_activ(row):
    tk = str(row["Tiker"]).upper()
    nm = str(row["Companie"]).lower()
    sec = str(row.get("Sector", "")).upper()
    if row["Platformă"] == "Kraken" or any(k in tk for k in ("BTC", "ETH", "SOL", "XRP", "ADA", "DOT", "LINK", "BTCE", "ETHE", "VBTC", "VETH", "21XB", "21XE")) or any(w in nm for w in ("bitcoin", "ethereum", "crypto", "solana")):
        return "Crypto"
    if any(w in nm.upper() for w in ("ETC", "PHYSICAL GOLD", "PHYSICAL SILVER", "GOLD", "SILVER", "COMMODIT")) or tk in ("SGLD.L", "SSLN.L", "PHAU.L", "PHAG.L", "4GLD.DE"):
        return "Mărfuri / ETC"
    if sec == "ETF" or any(w in nm.upper() for w in ("ETF", "ETN", "ISHARES", "VANGUARD", "INVESCO", "WISDOMTREE", "AMUNDI", "XTRACKERS", "SPDR")):
        return "ETF-uri"
    return "Acțiuni"

def _act_din_text(s):
    try: return float(str(s).split("•")[0].replace("act.", "").strip())
    except Exception: return 0.0

def _parse_sma(s):
    try:
        v = str(s).replace("%", "").replace("+", "").strip()
        return float(v) if v not in ("", "—", "None", "nan") else None
    except Exception: return None

def _analiza_pozitie(row):
    th = get_active_theme()
    rsi = row["RSI (14)"] if pd.notna(row["RSI (14)"]) else None
    sma = _parse_sma(row["vs SMA 200 %"])
    rand = _parse_sma(row["Rand. %"]) or 0.0
    pond = _parse_sma(row["Pond. Total %"]) or 0.0
    if pond >= 15.0:
        return "⚖️ Risc Concentrare", f"Deține {pond:.1f}% din portofoliu — evită suplimentarea acum", "#a855f7", "2. Echilibrare"
    if rsi is not None and rsi <= 30:
        if sma is not None and sma < -12:
            return "🟢 Cumpărareputernică", f"Supravândut sever (RSI {rsi:.1f}) și {sma:.1f}% sub SMA 200", th["c3"], "1. Oportunități"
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
    raw_x, _ = gh_get("date_xtb.csv")
    raw_k, _ = gh_get("date_kraken.csv")
    dx, dk = cur_xtb(raw_x), prep_kr(raw_k)
    tx, tk = tbl_xtb(dx), tbl_kraken(dk)

    frames = list()
    if not tx.empty:
        x_sub = tx[["Tiker", "Companie", "Sector", "Preț curent", "Mon.", "Valoare investită", "Valoare piață", "Profit / Pierdere", "Rand. %", "RSI (14)", "vs SMA 200 %"]].copy()
        x_sub["Platformă"] = "XTB"
        frames.append(x_sub)
    if not tk.empty:
        k_sub = tk[["Tiker", "Monedă / Activ", "Preț curent", "Valoare investită", "Valoare piață", "Profit / Pierdere", "Rand. %", "RSI (14)", "vs SMA 200 %"]].copy()
        k_sub = k_sub.rename(columns={"Monedă / Activ": "Companie"})
        k_sub["Mon."] = "EUR"
        k_sub["Sector"] = "Crypto"
        k_sub["Platformă"] = "Kraken"
        frames.append(k_sub)

    if not frames:
        st.info("Nu există încă date în portofoliu. Importă rapoartele XTB sau Kraken pentru a genera recomandări automate.")
        return

    all_df = pd.concat(frames, ignore_index=True)
    tot_pia = float(all_df["Valoare piață"].sum()) or 1.0
    all_df["Pond. Total %"] = all_df["Valoare piață"].apply(lambda x: f"{(x / tot_pia * 100):.2f}%")
    all_df["Clasă"] = all_df.apply(_clasifica_activ, axis=1)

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
        <div class='hud-box' style='border-left:3px solid #a855f7;padding:10px 14px;'><div class='hud-title'>⚖️ Concentrare Ridicată</div><div class='hud-val' style='color:#c084fc;font-size:20px;'>{c_conc}</div><div class='hud-sub'>Poziții peste 15% din portofoliu</div></div>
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

    wl_syms = [yf_sym(w) for w in st.session_state.get("watchlist", list()) if yf_sym(w) not in set(all_df["Tiker"])]
    if wl_syms:
        st.markdown(f"<div class='hud-title' style='margin:12px 0 4px 0;'>👁️ Oportunități din Lista Urmărește (Nedeținute încă)</div>", unsafe_allow_html=True)
        wl_rows = list()
        for sym in wl_syms:
            dl = info_live(sym)
            if dl:
                rsi_w = dl["rsi"]
                sma_w = _parse_sma(dl["sma"])
                if rsi_w is not None and rsi_w <= 35: act_w = "🟢 Intrare Atractivă (RSI ≤ 35)"
                elif sma_w is not None and sma_w <= -10: act_w = "🟢 Preț Redus (Sub SMA 200)"
                elif rsi_w is not None and rsi_w >= 70: act_w = "🔴 Prea Scump Acum (RSI ≥ 70)"
                else: act_w = "⚪ Așteaptă Corecție"
                wl_rows.append({"Tiker": sym, "Companie": dl["nume"], "Preț curent": round(dl["p"], 4 if dl["p"] < 5 else 2), "Mon.": dl["mon"], "RSI (14)": rsi_w, "vs SMA 200 %": dl["sma"] or "—", "Recomandare Intrare": act_w})
        if wl_rows:
            st.dataframe(stil_tabel(pd.DataFrame(wl_rows)), use_container_width=True, hide_index=True)
