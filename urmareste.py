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
    lipsa = [x for x in lista_salvata if not x.get("ISIN") or x["ISIN"] in ("-", "None", "nan")]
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
                for item in r.json().get("data", []):
                    s_tv = item.get("s", "")
                    isin_v = str((item.get("d") or [""])[0] or "").strip().upper()
                    if len(isin_v) == 12 and s_tv in map_tv and map_tv[s_tv].get("ISIN") != isin_v:
                        map_tv[s_tv]["ISIN"] = isin_v
                        schimbat = True
        except Exception:
            pass
    return schimbat

def rezolva_tiker_si_isin(cod_brut: str):
    cod = cod_brut.strip().upper()
    if not cod:
        return "", ""
    if re.match(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$", cod):
        try:
            u = "https://" + ".".join(["query2", "finance", "yahoo", "com"]) + f"/v1/finance/search?q={cod}&quotesCount=5"
            r = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            if r.status_code == 200:
                qs = r.json().get("quotes", [])
                if qs:
                    best = next((q["symbol"] for q in qs if str(q.get("symbol", "")).endswith((".DE", ".L", ".PA", ".AS", ".MC", ".MI"))), qs[0]["symbol"])
                    return yf_sym(best), cod
        except Exception:
            pass
        return cod, cod
    sym = yf_sym(cod)
    isin_g = ""
    try:
        s_up = sym.upper()
        sc_map = {".DE": ("XETR", "germany"), ".L": ("LSE", "uk"), ".PA": ("EURONEXT", "france"), ".MC": ("BME", "spain"), ".MI": ("MIL", "italy")}
        ext = next((k for k in sc_map if s_up.endswith(k)), None)
        tickers, scanner = ([f"{sc_map[ext][0]}:{s_up[:-len(ext)]}"], sc_map[ext][1]) if ext else ([f"NYSE:{s_up}", f"NASDAQ:{s_up}", f"AMEX:{s_up}"], "america")
        u = "https://" + ".".join(["scanner", "tradingview", "com"]) + f"/{scanner}/scan"
        r = requests.post(u, json={"symbols": {"tickers": tickers}, "columns": ["isin"]}, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
        if r.status_code == 200 and r.json().get("data"):
            cand = str((r.json()["data"][0].get("d") or [""])[0] or "").strip().upper()
            if len(cand) == 12:
                isin_g = cand
    except Exception:
        pass
    return sym, isin_g

def _render_fisa_10_capitole(row):
    raw = row.get("_raw") or {}
    teh, bil, macro = raw.get("teh") or {}, raw.get("bil") or {}, raw.get("macro") or {}
    sym, nume, mon = row["Tiker"], row["Companie"], row["Mon."]
    p, cls, is_etf = row["Preț curent"], row["Clasă"], raw.get("is_etf", False)
    st.markdown(f"### 📋 Fișă Completă (Analiză 100 Pct) — **{nume}** (`{sym}`)")
    st.info(f"**Decizie Motor 100 Pct:** {row['Acțiune Recomandată']}  |  **Calitate:** {row['Concluzie']} (**{row['Scor (0-100)']}/100**)  |  **Ordin Limită Optim:** `{teh.get('limit_buy', p)} {mon}`  |  **Trailing Stop (2.5×ATR):** `{teh.get('trailing_stop', '—')} {mon}`")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 1. Sănătate Bilanț & Antifraudă")
        if is_etf:
            st.write("Activ de tip fond/indice/crypto — evaluat pe trend, lichiditate, risc și fluxuri de capital.")
        else:
            f_s, z_s, bm = raw.get("f_score"), raw.get("z_score"), raw.get("beneish_m")
            bm_txt = f"`{bm}` ({'⚠️ Risc manipulare' if bm > -1.78 else '✅ Curat'})" if bm is not None else "N/A"
            st.write(f"- **Piotroski F-Score:** `{f_s}/9` | **Altman Z:** `{z_s if z_s is not None else 'N/A'}`")
            st.write(f"- **Beneish M-Score (Antifraudă):** {bm_txt}")
            st.write(f"- **Calitate Profit (OCF vs Net):** {'✅ Susținut de cash' if bil.get('accruals_ok') else '⚠️ Cash slab'} | **Conversie FCF/EBITDA:** `{bil.get('fcf_ebitda', 0)}%`")
            st.write(f"- **Acoperire Dobânzi (EBIT/Int):** `{bil.get('int_cov', 0)}x` | **Cost Mediu Datorie:** `{bil.get('cost_debt_pct', 0)}%`")
            st.write(f"- **Diluție Acționari:** `{bil.get('dilutie_pct', 0):+.2f}%` | **Buyback Yield:** `{bil.get('buyback_yield', 0):.2f}%` | **Goodwill:** `{bil.get('goodwill_pct', 0)}%`")

        st.markdown("#### 2. Evaluare Intrinsecă & Magic Formula")
        if is_etf:
            st.write("Multiplii contabili și DCF nu se aplică fondurilor/mărfurilor/crypto.")
        else:
            dcf = raw.get("dcf_ps", 0)
            st.write(f"- **P/E:** `{row['P/E'] or 'N/A'}` | **Forward P/E:** `{row['Fwd P/E'] or 'N/A'}` | **PEG:** `{raw.get('peg') or 'N/A'}` | **EV/EBITDA:** `{raw.get('ev_ebitda') or 'N/A'}`")
            st.write(f"- **Magic Formula:** Earnings Yield `{bil.get('magic_ey', 0)}%` · Return on Capital `{bil.get('magic_roc', 0)}%`")
            st.write(f"- **Valoare Intrinsecă DCF (5 ani):** `{f'{dcf} {mon}' if dcf > 0 else 'N/A'}` (Marjă: **{row['Marjă DCF %']}**)")
            tinta_12l = row["Țintă 12L"]
            st.write(f"- **Țintă Analiști 12L:** `{f'{tinta_12l} {mon}' if tinta_12l else 'N/A'}` (**{row['Potențial %']}**, Consens: **{raw.get('rec_key')}**)")

        st.markdown("#### 3. Dividende & Randament Total")
        dy = raw.get("div_yield_pct", 0.0)
        tot_sh_yield = round(dy + bil.get("buyback_yield", 0.0), 2)
        if dy > 0:
            st.write(f"- **Dividend Yield:** `{dy:.2f}%` | **Buyback Yield:** `{bil.get('buyback_yield', 0):.2f}%` -> **Total Shareholder Yield:** `{tot_sh_yield:.2f}%`")
            st.write(f"- **Payout Ratio:** `{raw.get('payout', 0):.1f}%` {'🚨 **CAPCANĂ DE DIVIDEND**' if raw.get('div_trap') else '✅ Sustenabil'}")
        else:
            st.write(f"- Compania nu distribuie dividende (Total Shareholder Yield din răscumpărări: `{tot_sh_yield:.2f}%`).")

        st.markdown("#### 4. Analiză Tehnică, Volum & Smart Money")
        st.write(f"- **SMA 50 / 200 / Weekly:** `{row['vs SMA 50 %']}` / `{row['vs SMA 200 %']}` / `{'🟢 Bull' if teh.get('weekly_bull') else '🔴 Bear'}`")
        st.write(f"- **RSI (14):** `{row['RSI (14)']}` ({teh.get('rsi_div', 'Neutru')}) | **MACD:** `{row['MACD']}` | **ADX Trend:** `{teh.get('adx', 0)}`")
        st.write(f"- **Smart Money:** Chaikin Money Flow `{teh.get('cmf_20', 0):+.2f}` | **OBV:** `{'🟢 Acumulare' if teh.get('obv_bull') else '🔴 Distribuție'}` | **RVOL:** `{teh.get('rvol', 1.0)}x`")
        st.write(f"- **Suport / Volume Profile (POC) / Rezistență:** `{teh.get('suport', 0):.2f}` / **`{teh.get('poc_price', 0):.2f}`** / `{teh.get('rezistenta', 0):.2f} {mon}`")

        st.markdown("#### 5. Eficiență Operațională & Inovare")
        st.write(f"- **ROIC:** `{raw.get('roic', 0):.1f}%` | **ROE:** `{raw.get('roe', 0):.1f}%` | **Creștere Venituri:** `{raw.get('rev_g', 0):+.1f}%`")
        st.write(f"- **R&D / Venituri:** `{bil.get('rd_pct', 0)}%` | **Growth vs Maintenance CapEx:** `{bil.get('capex_dep_ratio', 1.0)}x`")

    with c2:
        st.markdown("#### 6. Proiecții de Preț pe 3 și 5 Ani")
        g_est = max(0.04, min(0.18, (raw.get("rev_g", 8.0) / 100.0) if raw.get("rev_g", 0) > 0 else 0.08))
        p3_b, p5_b = round(p * ((1 + g_est) ** 3), 2), round(p * ((1 + g_est) ** 5), 2)
        st.write(f"- **La 3 Ani:** Conservator `{round(p * ((1 + g_est * 0.6) ** 3), 2)} {mon}` | Bază **`{p3_b} {mon}`** | Optimist `{round(p * ((1 + g_est * 1.35) ** 3), 2)} {mon}`")
        st.write(f"- **La 5 Ani:** Conservator `{round(p * ((1 + g_est * 0.6) ** 5), 2)} {mon}` | Bază **`{p5_b} {mon}`** | Optimist `{round(p * ((1 + g_est * 1.35) ** 5), 2)} {mon}`")

        st.markdown("#### 7. Context Macro & Sezonalitate")
        st.write(f"- **Regim Piață:** S&P 500 `{'🟢 Bull' if macro.get('sp500_bull') else '🔴 Bear'}` ({macro.get('sp500_3m', 0):+.1f}% 3L) | **VIX:** `{macro.get('vix', 18)}` | **US 10Y:** `{macro.get('us10y', 4.2)}%`")
        st.write(f"- **Forță Relativă vs S&P 500:** `{raw.get('rel_sp500', 0):+.1f}%` | **Sezonalitate Lună Curentă:** `{teh.get('sez_luna', 0):+.1f}%`")

        st.markdown("#### 8. Flux Instituțional, Insideri & Short")
        st.write(f"- **Deținere Instituțională:** `{raw.get('inst_pct', 0):.1f}%` | **Tranzacții Insideri:** `{raw.get('insider_tx', 0):+.1f}%`")
        st.write(f"- **Short Interest (Pariuri pe scădere):** `{raw.get('short_flt', 0):.1f}%` {'⚠️ Short ridicat' if raw.get('short_flt', 0) > 12 else '✅ Normal'}")

        st.markdown("#### 9. Metrici de Risc & Volatilitate")
        st.write(f"- **Sharpe Ratio:** `{teh.get('sharpe', 0)}` | **Sortino Ratio (Downside):** `{teh.get('sortino', 0)}` | **Beta:** `{raw.get('beta', 1.0):.2f}`")
        st.write(f"- **Max Drawdown:** `{teh.get('mdd_pct', 0):.1f}%` | **ATR Zilnic:** `{teh.get('atr_pct', '—')}` | **Squeeze Volatilitate:** `{'🔥 ACTIV' if teh.get('squeeze_on') else 'Nu'}`")

        st.markdown("#### 10. Plan de Execuție & Tranșe")
        sup = teh.get("suport", p * 0.92)
        t1 = teh.get("limit_buy", round(p * 0.99, 2))
        t2 = round(min(sup, p * 0.93), 2)
        st.write(f"- **Tranșa 1 (50% capital):** Ordin Limită la **`{t1} {mon}`** (`Preț - 0.35×ATR`)")
        st.write(f"- **Tranșa 2 (50% capital):** Ordin Limită pe suport/POC la **`{t2} {mon}`**")
        st.write(f"- **Protecție Capital (Trailing Stop-Loss):** **`{teh.get('trailing_stop', '—')} {mon}`** (`2.5×ATR`)")

def render_urmareste():
    df_urm, sha_urm = gh_get(FIS_URM)
    lista_salvata = []
    if not df_urm.empty and "Tiker" in df_urm.columns:
        for _, r in df_urm.iterrows():
            t = str(r.get("Tiker", "")).strip()
            if t and t.lower() != "nan":
                isin_v = str(r.get("ISIN", "")).strip()
                lista_salvata.append({"Tiker": t, "ISIN": "" if isin_v in ("-", "None", "nan") else isin_v})

    c1, c2, c3, c4 = st.columns([4, 1.2, 1.2, 1.2])
    nou = c1.text_input("Tiker sau ISIN", placeholder="Introdu ISIN (ex: US0378331005) sau tiker (ex: LYB, GLAD, RHM.DE)...", label_visibility="collapsed")
    if c2.button("➕ Adaugă", use_container_width=True) and nou.strip():
        sym, isin_g = rezolva_tiker_si_isin(nou)
        if sym and not any(x["Tiker"] == sym for x in lista_salvata):
            lista_salvata.append({"Tiker": sym, "ISIN": isin_g})
            gh_save(FIS_URM, pd.DataFrame(lista_salvata), sha_urm)
            st.cache_data.clear()
            st.rerun()

    sel_del = st.session_state.get("urm_sel_tiker", "")
    if c3.button("🗑️ Șterge", use_container_width=True, disabled=not sel_del):
        lista_noua = [x for x in lista_salvata if x["Tiker"] != sel_del]
        gh_save(FIS_URM, pd.DataFrame(lista_noua), sha_urm)
        st.session_state["urm_sel_tiker"] = ""
        st.cache_data.clear()
        st.rerun()
    if c4.button("🔄 Refresh", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    if lista_salvata:
        if _populeaza_isin_batch(lista_salvata):
            gh_save(FIS_URM, pd.DataFrame(lista_salvata), sha_urm)

        syms = [x["Tiker"] for x in lista_salvata]
        hist_map = _istoric_batch_2y(tuple(syms))

        def _proc(item):
            sym, isin_cod = item["Tiker"], item["ISIN"]
            teh = hist_map.get(sym)
            if not teh:
                return None
            return analiza_unificata_activ(sym, isin_cod, teh, pondere_pct=0.0)

        with ThreadPoolExecutor(max_workers=6) as ex:
            rows = [r for r in ex.map(_proc, lista_salvata) if r is not None]

        if rows:
            df = pd.DataFrame(rows).sort_values(["_ord", "Scor (0-100)", "RSI (14)"], ascending=[True, False, True]).reset_index(drop=True)
            cols_vis = [c for c in df.columns if c not in ("_ord", "_raw")]
            ev = st.dataframe(
                stil_tabel(df[cols_vis]),
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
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
                row_sel = df.iloc[ev.selection.rows[0]]
                st.session_state["urm_sel_tiker"] = row_sel["Tiker"]
                st.markdown("---")
                _render_fisa_10_capitole(row_sel)

    st.markdown("---")
    st.markdown("### 🏛️ Ultimele comunicate Rezerva Federală (Fed)")
    fed = stiri_fed(5)
    if fed:
        for item in fed:
            st.markdown(f"- **{item['Data']}** — {item['Comunicat Fed']}")
