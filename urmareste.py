import re
from concurrent.futures import ThreadPoolExecutor
import feedparser, pandas as pd, requests, streamlit as st, yfinance as yf
from utils import gh_get, gh_save, yf_sym, stil_tabel, USD_UK_SET
from motor_analiza import analiza_unificata_100 as analiza_unificata_activ, istoric_batch_100 as _istoric_batch_2y

FIS_URM = "urmareste.csv"

@st.cache_data(ttl=600)
def stiri_fed(limit: int = 5):
    try:
        u = "https://" + ".".join(["www", "federalreserve", "gov"]) + "/feeds/press_all.xml"
        feed = feedparser.parse(u)
        return [{"Data": e.get("published", "")[:16], "Comunicat Fed": e.get("title", ""), "Link": e.get("link", "")} for e in feed.entries[:limit]]
    except Exception:
        return []

def _populeaza_isin_batch(lista_salvata: list) -> bool:
    lipsa = [x for x in lista_salvata if not x.get("ISIN") or x["ISIN"] in ("—", "None", "nan")]
    if not lipsa:
        return False

    groups = {"america": [], "germany": [], "uk": [], "france": [], "spain": [], "italy": []}
    map_tv = {}
    for x in lipsa:
        s_up = yf_sym(x["Tiker"]).upper()
        if s_up.endswith(".DE"):
            groups["germany"].append(f"XETR:{s_up[:-3]}")
            map_tv[f"XETR:{s_up[:-3]}"] = x
        elif s_up.endswith(".L"):
            groups["uk"].append(f"LSE:{s_up[:-2]}")
            map_tv[f"LSE:{s_up[:-2]}"] = x
        elif s_up.endswith(".PA"):
            groups["france"].append(f"EURONEXT:{s_up[:-3]}")
            map_tv[f"EURONEXT:{s_up[:-3]}"] = x
        elif s_up.endswith(".MC"):
            groups["spain"].append(f"BME:{s_up[:-3]}")
            map_tv[f"BME:{s_up[:-3]}"] = x
        elif s_up.endswith(".MI"):
            groups["italy"].append(f"MIL:{s_up[:-3]}")
            map_tv[f"MIL:{s_up[:-3]}"] = x
        elif "." not in s_up:
            for ex in ("NYSE", "NASDAQ", "AMEX"):
                groups["america"].append(f"{ex}:{s_up}")
                map_tv[f"{ex}:{s_up}"] = x

    schimbat = False
    for scanner, tks in groups.items():
        if not tks:
            continue
        try:
            u = "https://" + ".".join(["scanner", "tradingview", "com"]) + f"/{scanner}/scan"
            r = requests.post(u, json={"symbols": {"tickers": tks}, "columns": ["isin"]}, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            if r.status_code == 200:
                for row in r.json().get("data", []):
                    sym_ret = row.get("s", "")
                    vals = row.get("d", [])
                    if sym_ret in map_tv and vals and vals[0]:
                        map_tv[sym_ret]["ISIN"] = str(vals[0]).upper()
                        schimbat = True
        except Exception:
            pass
    return schimbat

@st.cache_data(ttl=604800)
def rezolva_tiker_si_isin(query: str) -> tuple[str, str]:
    q = query.strip().upper()
    is_isin = bool(re.match(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$", q))
    hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    sym_out, isin_out = (q if is_isin else yf_sym(q)), (q if is_isin else "—")
    try:
        u = "https://" + ".".join(["query2", "finance", "yahoo", "com"]) + "/v1/finance/search"
        r = requests.get(u, params={"q": q, "quotesCount": 6, "newsCount": 0}, headers=hdr, timeout=6)
        if r.status_code == 200:
            quotes = r.json().get("quotes", [])
            if quotes:
                if is_isin:
                    pref = next((x for x in quotes if str(x.get("symbol", "")).endswith((".DE", ".L", ".PA", ".MC", ".MI"))), quotes[0])
                    sym_out = str(pref.get("symbol", q)).upper()
                else:
                    match = next((x for x in quotes if str(x.get("symbol", "")).upper() == sym_out), quotes[0])
                    if match.get("isin"):
                        isin_out = str(match["isin"]).upper()
    except Exception:
        pass

    if isin_out == "—":
        tmp = [{"Tiker": sym_out, "ISIN": "—"}]
        if _populeaza_isin_batch(tmp):
            isin_out = tmp[0]["ISIN"]

    return sym_out, isin_out

@st.cache_data(ttl=600)
def _istoric_batch_2y(tikere_tuple: tuple) -> dict:
    if not tikere_tuple:
        return {}
    out = {}
    syms = list(tikere_tuple)
    try:
        data = yf.download(syms, period="2y", interval="1d", progress=False, group_by="ticker", threads=True)
        if data is None or data.empty:
            return out

        def _proc_df(df_s, s):
            if df_s is None or df_s.empty or "Close" not in df_s.columns:
                return None
            df_c = df_s[["Close", "High", "Low"]].dropna()
            if len(df_c) < 15:
                return None
            close, high, low = df_c["Close"], df_c["High"], df_c["Low"]
            if s.endswith(".L") and s.upper() not in USD_UK_SET and float(close.iloc[-1]) > 100:
                close, high, low = close / 100.0, high / 100.0, low / 100.0
            teh = calc_tehnic_baza(close, high, low)
            teh["suport"] = float(low.tail(60).min())
            teh["rezistenta"] = float(high.tail(60).max())
            return teh

        if len(syms) == 1:
            res = _proc_df(data, syms[0])
            if res:
                out[syms[0]] = res
        else:
            lvl0 = set(data.columns.get_level_values(0))
            for s in syms:
                if s in lvl0:
                    res = _proc_df(data[s], s)
                    if res:
                        out[s] = res
    except Exception:
        pass
    return out
def _render_fisa_10_capitole(item: dict):
    sym, mon, raw = item["Tiker"], item["Mon."], item["_raw"]
    teh, bil = raw["teh"], raw.get("bil", {})

    rev_0, rev_1 = bil.get("rev_0", 0.0), bil.get("rev_1", 0.0)
    net_0, net_1 = bil.get("net_0", 0.0), bil.get("net_1", 0.0)
    op_0, mcap = bil.get("op_0", 0.0), bil.get("mcap", 0.0)
    tot_debt, tot_cash, tot_eq = bil.get("tot_debt", 0.0), bil.get("tot_cash", 0.0), bil.get("tot_eq", 0.0)
    curr_ratio, fcf = bil.get("curr_ratio", 0.0), bil.get("fcf", 0.0)
    f_score, z_score = raw.get("f_score"), raw.get("z_score")
    roic, dcf_ps, marja_dcf = raw.get("roic", 0.0), raw.get("dcf_ps", 0.0), raw.get("marja_dcf")

    rev_growth = ((rev_0 - rev_1) / abs(rev_1) * 100) if rev_1 != 0 else raw.get("rev_g", 0.0)
    earn_growth = ((net_0 - net_1) / abs(net_1)) if net_1 != 0 else 0.0
    profit_margin = (net_0 / rev_0 * 100) if rev_0 > 0 else 0.0
    op_margin = (op_0 / rev_0 * 100) if rev_0 > 0 else 0.0
    de_ratio = ((tot_debt / tot_eq) * 100) if tot_eq > 0 else 0.0
    fcf_yield = (fcf / mcap * 100) if (mcap > 0 and fcf != 0) else 0.0
    net_debt = tot_debt - tot_cash

    riscuri_txt = []
    if f_score is not None and f_score <= 3:
        riscuri_txt.append(f"Piotroski F-Score slab ({f_score}/9)")
    if z_score is not None and not raw["is_reit_bdc"] and z_score < 1.81:
        riscuri_txt.append(f"Altman Z-Score în zonă de stres ({z_score})")
    if de_ratio > (200 if raw["is_reit_bdc"] else 120):
        riscuri_txt.append(f"Îndatorare ridicată (D/E {de_ratio:.0f}%)")
    if curr_ratio > 0 and curr_ratio < 1.0 and not raw["is_reit_bdc"]:
        riscuri_txt.append(f"Lichiditate curentă sub 1.0 ({curr_ratio:.2f})")
    if raw.get("div_trap"):
        riscuri_txt.append("Risc ridicat de tăiere a dividendului (Dividend Trap)")
    if rev_growth < 0:
        riscuri_txt.append("Scădere venituri YoY")
    if item["Preț curent"] < teh["sma200"]:
        riscuri_txt.append("Sub media pe 200 zile (trend descendent)")
    if not riscuri_txt:
        riscuri_txt.append("Fără semnale majore de alertă financiară")

    cagr_est = max(0.05, min(0.15, (earn_growth if earn_growth > 0 else 0.07)))
    p_3y = round(item["Preț curent"] * ((1 + cagr_est) ** 3), 2)
    p_5y = round(item["Preț curent"] * ((1 + cagr_est) ** 5), 2)
    rand_5y = ((p_5y - item["Preț curent"]) / item["Preț curent"] * 100) if item["Preț curent"] > 0 else 0.0

    t1_lo, t1_hi = round(teh["suport"], 2), round(item["Preț curent"], 2)
    t2_lo = round(teh["suport"] * 0.90, 2)

    st.markdown(f"#### 📋 Analiză Profundă în 10 Capitole: {item['Companie']} (`{sym}` | ISIN: `{item['ISIN']}`) — Scor: **{item['Scor (0-100)']}/100** ({item['Concluzie']})")

    pe_txt = f"{raw['pe']:.2f}" if raw["pe"] > 0 else ("N/A (Pierdere)" if net_0 < 0 else "N/A")
    fpe_txt = f"{raw['f_pe']:.2f}" if raw.get("f_pe", 0) > 0 else "—"
    peg_txt = f"{raw['peg']:.2f}" if raw.get("peg", 0) > 0 else "—"
    dcf_txt = f"{dcf_ps:.2f} {mon} ({marja_dcf:+.1f}%)" if (dcf_ps > 0 and marja_dcf is not None) else "—"
    pio_txt = f"{f_score}/9" if f_score is not None else "—"
    alt_txt = f"{z_score:.2f}" if z_score is not None else "—"
    roic_txt = f"{roic:.1f}%" if roic != 0 else (f"{raw['roe']:.1f}% ROE" if raw.get("roe", 0) != 0 else "—")
    pay_txt = f"{raw['payout']:.0f}%" if raw["payout"] > 0 else ("N/A (profit negativ)" if (raw["div_rate"] > 0 and net_0 < 0) else "fără dividend")
    cash_status = f"Cash net: {abs(net_debt)/1e9:.2f} Mld {mon}" if net_debt < 0 else f"Datorie netă: {net_debt/1e9:.2f} Mld {mon}"
    persp_txt = f"Țintă 12L: {raw['target_mean']:.2f} {mon} ({item['Potențial %']}) | Proiecție 3a: {p_3y:.2f} {mon} | 5a: {p_5y:.2f} {mon}" if raw["target_mean"] > 0 else f"Proiecție 3a: {p_3y:.2f} {mon} | 5a: {p_5y:.2f} {mon}"

    cap_rows = [
        {"Capitol": "1. Sănătate Bilanț", "Status / Scor": f"Piotroski {pio_txt}", "Analiză pe scurt": f"Piotroski F-Score: {pio_txt} | Altman Z-Score: {alt_txt} | Venituri {rev_growth:+.1f}% YoY | FCF {fcf/1e9:.2f} Mld {mon} ({fcf_yield:.1f}% Yield) | Lichiditate: {curr_ratio:.2f}"},
        {"Capitol": "2. Evaluare & DCF", "Status / Scor": f"DCF {marja_dcf:+.0f}%" if marja_dcf is not None else f"Fwd P/E {fpe_txt}", "Analiză pe scurt": f"Valoare Intrinsecă DCF: {dcf_txt} | P/E: {pe_txt} | Forward P/E: {fpe_txt} | PEG: {peg_txt} | P/S: {raw['ps']:.2f} | P/B: {raw['pb']:.2f}"},
        {"Capitol": "3. Dividende", "Status / Scor": f"{raw['div_yield_pct']:.2f}%", "Analiză pe scurt": f"Dividend: {raw['div_rate']:.2f} {mon}/an ({raw['div_yield_pct']:.2f}%) | Payout: {pay_txt} | Status: {'⚠️ Risc Tăiere' if raw.get('div_trap') else 'Sustenabil'}"},
        {"Capitol": "4. Analiză Tehnică & Risc", "Status / Scor": f"Sharpe {teh.get('sharpe', 0):.2f}", "Analiză pe scurt": f"Preț {item['Preț curent']} vs SMA50 {teh['sma50']:.2f} / SMA200 {teh['sma200']:.2f} | Suport {teh['suport']:.2f} / Rez. {teh['rezistenta']:.2f} | Max Drawdown 2Y: {teh.get('mdd_pct', 0):.1f}% | vs S&P 3L: {raw.get('rel_sp500', 0):+.1f}%"},
        {"Capitol": "5. Management & Moat", "Status / Scor": f"ROIC {roic_txt}", "Analiză pe scurt": f"ROIC: {roic_txt} | Marjă netă: {profit_margin:.1f}% | Marjă op.: {op_margin:.1f}% | {cash_status} (D/E {de_ratio:.0f}%)"},
        {"Capitol": "6. Perspective creștere", "Status / Scor": item["Potențial %"], "Analiză pe scurt": persp_txt},
        {"Capitol": "7. Analiza sectorului", "Status / Scor": item["Clasă"], "Analiză pe scurt": f"{item['Sector']}"},
        {"Capitol": "8. Analiza instituțională", "Status / Scor": raw["rec_key"], "Analiză pe scurt": f"Consens analiști: {raw['rec_key']} | Deținere inst.: {raw['inst_pct']:.1f}%"},
        {"Capitol": "9. Riscuri identificate", "Status / Scor": f"{len(riscuri_txt)} alerte" if riscuri_txt[0] != "Fără semnale majore de alertă financiară" else "OK", "Analiză pe scurt": " ; ".join(riscuri_txt)},
        {"Capitol": "10. Strategie (5+ ani)", "Status / Scor": item["Acțiune Recomandată"], "Analiză pe scurt": f"Tranșa 1 (curentă): {t1_lo}–{t1_hi} {mon} | Tranșa 2 (corecție): {t2_lo}–{t1_lo} {mon} | Potențial 5a: {rand_5y:+.0f}%"},
    ]
    st.dataframe(pd.DataFrame(cap_rows), use_container_width=True, hide_index=True)

def render_urmareste():
    df_saved, sha = gh_get(FIS_URM)
    if not df_saved.empty and "Tiker" in df_saved.columns:
        df_saved["Tiker"] = df_saved["Tiker"].dropna().astype(str).str.strip()
        df_saved["ISIN"] = df_saved["ISIN"].fillna("—").astype(str).str.strip() if "ISIN" in df_saved.columns else "—"
        lista_salvata = df_saved[["Tiker", "ISIN"]].to_dict("records")
    else:
        lista_salvata = []

    if lista_salvata and _populeaza_isin_batch(lista_salvata):
        if gh_save(FIS_URM, pd.DataFrame(lista_salvata), sha):
            gh_get.clear()
            st.rerun()

    c_in, c_add, c_del, c_ref = st.columns((3.2, 1.0, 1.1, 0.9))
    with c_in:
        nou_txt = st.text_input("Adaugă ISIN sau tiker:", key="urm_input", label_visibility="collapsed", placeholder="Introdu ISIN (ex: US0378331005) sau tiker (ex: LYB, GLAD, RHM.DE)...")
    with c_add:
        btn_add = st.button("➕ Adaugă", use_container_width=True)
    with c_del:
        sel_rows = st.session_state.get("tbl_urm_df", {}).get("selection", {}).get("rows", [])
        btn_del = st.button("🗑️ Șterge", use_container_width=True, disabled=(len(sel_rows) == 0))
    with c_ref:
        if st.button("🔄 Refresh", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    if btn_add and nou_txt.strip():
        existente = {x["Tiker"] for x in lista_salvata}
        adaugate = []
        for raw_item in nou_txt.split(","):
            if raw_item.strip():
                tk_res, isin_res = rezolva_tiker_si_isin(raw_item.strip())
                if tk_res not in existente:
                    lista_salvata.append({"Tiker": tk_res, "ISIN": isin_res})
                    existente.add(tk_res)
                    adaugate.append(f"{tk_res} ({isin_res})")
        if adaugate and gh_save(FIS_URM, pd.DataFrame(lista_salvata), sha):
            gh_get.clear()
            st.rerun()

    if lista_salvata:
        syms_tuple = tuple(sorted({yf_sym(x["Tiker"]) for x in lista_salvata}))
        teh_map = _istoric_batch_2y(syms_tuple)

        def _proc_row(row):
            sym_c = yf_sym(row["Tiker"])
            return analiza_unificata_activ(sym_c, row.get("ISIN", "—"), teh_map.get(sym_c), 0.0)

        with ThreadPoolExecutor(max_workers=4) as ex:
            rezultate = [r for r in ex.map(_proc_row, lista_salvata) if r is not None]

        if rezultate:
            rezultate.sort(key=lambda x: x["Scor (0-100)"], reverse=True)
            cols_tabel = ["Tiker", "ISIN", "Companie", "Preț curent", "Mon.", "Scor (0-100)", "Piotroski", "Concluzie", "Fwd P/E", "Val. DCF", "Marjă DCF %", "Divid. %", "Potențial %", "RSI (14)", "Acțiune Recomandată"]
            df_res = pd.DataFrame([{k: x.get(k) for k in cols_tabel} for x in rezultate])

            if btn_del and sel_rows:
                de_sters = {df_res.iloc[i]["Tiker"] for i in sel_rows}
                lista_noua = [x for x in lista_salvata if yf_sym(x["Tiker"]) not in de_sters]
                if gh_save(FIS_URM, pd.DataFrame(lista_noua), sha):
                    gh_get.clear()
                    st.rerun()

            st.dataframe(stil_tabel(df_res), use_container_width=True, hide_index=True, on_select="rerun", selection_mode="single-row", key="tbl_urm_df")

            if len(sel_rows) > 0:
                idx_sel = sel_rows[0]
                if idx_sel < len(rezultate):
                    st.divider()
                    _render_fisa_10_capitole(rezultate[idx_sel])
    else:
        st.info("Lista `urmareste.csv` este goală. Introdu un **ISIN** sau un **Tiker** și apasă **➕ Adaugă**.")

    st.divider()
    st.markdown("##### 🏛️ Ultimele comunicate Rezerva Federală (Fed)")
    for s in stiri_fed(5):
        st.markdown(f"- **{s['Data']}** — [{s['Comunicat Fed']}]({s['Link']})")
