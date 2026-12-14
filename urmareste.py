import feedparser
import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf
from utils import gh_get, gh_save, yf_sym

FIS_URM = "urmareste.csv"

@st.cache_data(ttl=600)
def stiri_fed(limit: int = 5):
    try:
        feed = feedparser.parse("https://federalreserve.gov")
        return [
            {"Data": e.get("published", "")[:16], "Comunicat Fed": e.get("title", ""), "Link": e.get("link", "")}
            for e in feed.entries[:limit]
        ]
    except Exception:
        return []

@st.cache_data(ttl=300)
def analiza_completa_10cap(raw_sym: str):
    sym = yf_sym(raw_sym)
    try:
        tk = yf.Ticker(sym)
        df = tk.history(period="2y")
        if df.empty or len(df) < 50:
            return None

        close = df["Close"].dropna()
        high = df["High"].dropna()
        low = df["Low"].dropna()
        vol = df["Volume"].dropna()

        p = float(getattr(tk.fast_info, "last_price", None) or close.iloc[-1])
        close = pd.concat([close.iloc[:-1], pd.Series([p], index=[close.index[-1]])])

        try:
            inf = tk.info or {}
        except Exception:
            inf = {}

        usd_uk = {"SGLD.L", "ISLN.L", "COPX.L"}
        if sym.upper() in usd_uk:
            mon = "USD"
        else:
            mon = str(inf.get("currency") or getattr(tk.fast_info, "currency", "") or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD")))
            if mon == "GBp" or (sym.endswith(".L") and p > 100):
                p /= 100.0
                close /= 100.0
                high /= 100.0
                low /= 100.0
                mon = "GBP"

        nume = inf.get("longName") or inf.get("shortName") or sym
        sector = inf.get("sector") or "N/A"
        industrie = inf.get("industry") or "N/A"

        # 1. Situatie financiara
        rev_growth = float(inf.get("revenueGrowth") or 0.0)
        earn_growth = float(inf.get("earningsGrowth") or 0.0)
        profit_margin = float(inf.get("profitMargins") or 0.0)
        op_margin = float(inf.get("operatingMargins") or 0.0)
        fcf = float(inf.get("freeCashflow") or 0.0)
        tot_debt = float(inf.get("totalDebt") or 0.0)
        tot_cash = float(inf.get("totalCash") or 0.0)
        de_ratio = float(inf.get("debtToEquity") or 0.0)

        fin_hist = []
        try:
            inc = tk.financials
            if inc is not None and not inc.empty:
                for col_dt in list(inc.columns)[:4]:
                    an = str(col_dt)[:4]
                    rev_v = inc.loc["Total Revenue", col_dt] if "Total Revenue" in inc.index else np.nan
                    net_v = inc.loc["Net Income", col_dt] if "Net Income" in inc.index else np.nan
                    fin_hist.append({
                        "An": an,
                        "Venituri (Mld)": round(float(rev_v) / 1e9, 2) if pd.notna(rev_v) else None,
                        "Profit Net (Mld)": round(float(net_v) / 1e9, 2) if pd.notna(net_v) else None,
                    })
        except Exception:
            pass

        # 2. Evaluarea actiunii
        pe = float(inf.get("trailingPE") or 0.0)
        f_pe = float(inf.get("forwardPE") or 0.0)
        ps = float(inf.get("priceToSalesTrailing12Months") or 0.0)
        pb = float(inf.get("priceToBook") or 0.0)
        peg = float(inf.get("pegRatio") or 0.0)
        target_mean = float(inf.get("targetMeanPrice") or 0.0)
        target_low = float(inf.get("targetLowPrice") or 0.0)
        target_high = float(inf.get("targetHighPrice") or 0.0)
        upside = ((target_mean - p) / p * 100) if (target_mean > 0 and p > 0) else 0.0

        # 3. Dividende
        div_rate = float(inf.get("dividendRate") or 0.0)
        div_yield = float(inf.get("dividendYield") or 0.0)
        if 0 < div_yield < 0.25:
            div_yield_pct = div_yield * 100
        else:
            div_yield_pct = (div_rate / p * 100) if (p > 0 and div_rate > 0) else 0.0
        payout = float(inf.get("payoutRatio") or 0.0) * 100

        # 4. Analiza tehnica
        sma50 = float(close.rolling(50).mean().iloc[-1]) if len(close) >= 50 else p
        sma200 = float(close.rolling(200).mean().iloc[-1]) if len(close) >= 200 else sma50
        ema200 = float(close.ewm(span=200, adjust=False).mean().iloc[-1])

        d = close.diff()
        rs = d.clip(lower=0).ewm(alpha=1/14, min_periods=14).mean() / (-d.clip(upper=0)).ewm(alpha=1/14, min_periods=14).mean()
        rsi = float((100 - 100 / (1 + rs)).iloc[-1]) if len(close) >= 15 else 50.0

        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        macd_line = ema12 - ema26
        macd_sig = macd_line.ewm(span=9, adjust=False).mean()
        macd_val = float(macd_line.iloc[-1])
        macd_s = float(macd_sig.iloc[-1])

        suport_60d = float(low.tail(60).min())
        rezistenta_60d = float(high.tail(60).max())
        vol_ult = float(vol.iloc[-1]) if not vol.empty else 0.0
        vol_med = float(vol.rolling(20).mean().iloc[-1]) if len(vol) >= 20 else vol_ult

        # 8. Institutional & Analisti
        inst_pct = float(inf.get("heldPercentInstitutions") or 0.0) * 100
        rec_key = str(inf.get("recommendationKey") or "N/A").upper()
        nr_analisti = int(inf.get("numberOfAnalystOpinions") or 0)

        # --- SCORING 0 - 100 (8 piloni) ---
        s_fin = 7.5
        if rev_growth > 0.05: s_fin += 3.5
        elif rev_growth < 0: s_fin -= 3.5
        if fcf > 0: s_fin += 4.0
        else: s_fin -= 4.0
        s_fin = max(0.0, min(15.0, s_fin))

        s_prof = 7.5
        if profit_margin > 0.15: s_prof += 4.0
        elif profit_margin > 0.05: s_prof += 2.0
        elif profit_margin < 0: s_prof -= 5.0
        if op_margin > 0.15: s_prof += 3.5
        s_prof = max(0.0, min(15.0, s_prof))

        s_dat = 5.0
        if tot_cash > tot_debt: s_dat += 4.0
        elif de_ratio > 150: s_dat -= 3.5
        elif de_ratio > 80: s_dat -= 1.5
        else: s_dat += 2.0
        s_dat = max(0.0, min(10.0, s_dat))

        s_div = 5.0
        if div_yield_pct >= 3.0: s_div += 5.0
        elif div_yield_pct >= 1.5: s_div += 3.0
        elif div_yield_pct > 0: s_div += 1.5
        if 0 < payout <= 70: s_div += 5.0
        elif payout > 90: s_div -= 3.0
        s_div = max(0.0, min(15.0, s_div))

        s_eval = 7.5
        if 0 < pe <= 16: s_eval += 4.0
        elif 16 < pe <= 25: s_eval += 1.5
        elif pe > 35: s_eval -= 3.5
        if 0 < peg <= 1.5: s_eval += 3.5
        elif peg > 2.5: s_eval -= 2.0
        s_eval = max(0.0, min(15.0, s_eval))

        s_persp = 5.0
        if upside >= 15: s_persp += 3.5
        elif upside > 0: s_persp += 1.5
        elif upside < -5: s_persp -= 2.5
        if rec_key in ("STRONG_BUY", "BUY"): s_persp += 1.5
        s_persp = max(0.0, min(10.0, s_persp))

        s_teh = 5.0
        if p > sma50: s_teh += 1.5
        else: s_teh -= 1.5
        if p > sma200: s_teh += 1.5
        else: s_teh -= 1.5
        if 35 <= rsi <= 65: s_teh += 1.0
        elif rsi < 30: s_teh += 1.5
        elif rsi > 72: s_teh -= 1.5
        if macd_val > macd_s: s_teh += 1.0
        s_teh = max(0.0, min(10.0, s_teh))

        s_risc = 6.0
        riscuri_txt = []
        if de_ratio > 120:
            s_risc -= 2.0
            riscuri_txt.append("Grad ridicat de îndatorare (D/E > 120%)")
        if rev_growth < 0:
            s_risc -= 2.0
            riscuri_txt.append("Scădere a veniturilor față de anul anterior")
        if payout > 85:
            s_risc -= 1.5
            riscuri_txt.append("Payout Ratio ridicat (>85%) - risc asupra dividendului")
        if p < sma200:
            s_risc -= 1.0
            riscuri_txt.append("Tendință descendentă pe termen lung (sub SMA 200)")
        if not riscuri_txt:
            riscuri_txt.append("Fără semnale majore de alertă financiară în indicatorii de bază")
        s_risc = max(0.0, min(10.0, s_risc))

        scor_total = int(round(s_fin + s_prof + s_dat + s_div + s_eval + s_persp + s_teh + s_risc))
        scor_total = max(0, min(100, scor_total))

        if scor_total >= 80:
            concluzie = "🟢 Companie foarte atractivă"
        elif scor_total >= 65:
            concluzie = "🟡 Companie bună"
        elif scor_total >= 50:
            concluzie = "🟠 Necesită atenție"
        else:
            concluzie = "🔴 Probleme / Risc ridicat"

        def _calif(v, mx):
            r = v / mx if mx else 0
            if r >= 0.75: return f"Puternic ({v:.1f}/{mx:.0f})"
            if r >= 0.50: return f"Bun / Mediu ({v:.1f}/{mx:.0f})"
            return f"Slab ({v:.1f}/{mx:.0f})"

        tabel_8 = [
            {"Indicator": "1. Situație financiară", "Evaluare": _calif(s_fin, 15)},
            {"Indicator": "2. Profitabilitate", "Evaluare": _calif(s_prof, 15)},
            {"Indicator": "3. Datorii", "Evaluare": _calif(s_dat, 10)},
            {"Indicator": "4. Dividende", "Evaluare": _calif(s_div, 15)},
            {"Indicator": "5. Evaluare bursieră", "Evaluare": _calif(s_eval, 15)},
            {"Indicator": "6. Perspective", "Evaluare": _calif(s_persp, 10)},
            {"Indicator": "7. Analiză tehnică", "Evaluare": _calif(s_teh, 10)},
            {"Indicator": "8. Riscuri", "Evaluare": _calif(s_risc, 10)},
        ]

        cagr_est = max(0.04, min(0.15, (earn_growth if earn_growth > 0 else 0.06)))
        p_1y = target_mean if target_mean > 0 else p * (1 + cagr_est)
        p_3y = p * ((1 + cagr_est) ** 3)
        p_5y = p * ((1 + cagr_est) ** 5)

        return {
            "Tiker": sym,
            "Companie": nume,
            "Sector": f"{sector} ({industrie})",
            "Preț curent": round(p, 4 if p < 5 else 2),
            "Mon.": mon.upper(),
            "Scor (0-100)": scor_total,
            "Concluzie": concluzie,
            "P/E": round(pe, 2) if pe > 0 else None,
            "Divid. %": f"{div_yield_pct:.2f}%" if div_yield_pct > 0 else "0.00%",
            "Țintă 12L": round(target_mean, 2) if target_mean > 0 else None,
            "Potențial %": f"{upside:+.1f}%" if target_mean > 0 else "—",
            "RSI (14)": round(rsi, 1),
            "_detalii": {
                "tabel_8": tabel_8,
                "fin_hist": fin_hist,
                "rev_growth": rev_growth * 100,
                "profit_margin": profit_margin * 100,
                "op_margin": op_margin * 100,
                "fcf_mld": fcf / 1e9,
                "debt_mld": tot_debt / 1e9,
                "cash_mld": tot_cash / 1e9,
                "de_ratio": de_ratio,
                "pe": pe, "f_pe": f_pe, "ps": ps, "pb": pb, "peg": peg,
                "target_low": target_low, "target_mean": target_mean, "target_high": target_high,
                "div_rate": div_rate, "div_yield_pct": div_yield_pct, "payout": payout,
                "sma50": sma50, "sma200": sma200, "ema200": ema200,
                "macd": macd_val, "macd_sig": macd_s,
                "suport": suport_60d, "rezistenta": rezistenta_60d,
                "vol_ult": vol_ult, "vol_med": vol_med,
                "inst_pct": inst_pct, "rec_key": rec_key, "nr_analisti": nr_analisti,
                "riscuri": riscuri_txt,
                "zona_acumulare_min": round(min(suport_60d, sma200 * 0.96), 2),
                "zona_acumulare_max": round(min(p, sma50), 2) if p > sma50 else round(p * 1.02, 2),
                "p_1y": round(p_1y, 2), "p_3y": round(p_3y, 2), "p_5y": round(p_5y, 2),
            }
        }
    except Exception:
        return None

def _stil_tabel_urm(df: pd.DataFrame):
    def _col(s):
        styles = []
        for v in s:
            if s.name == "Scor (0-100)" and pd.notna(v):
                val = int(v)
                if val >= 80: styles.append("color: #34d399; font-weight: 800;")
                elif val >= 65: styles.append("color: #facc15; font-weight: 800;")
                elif val >= 50: styles.append("color: #fb923c; font-weight: 800;")
                else: styles.append("color: #f87171; font-weight: 800;")
            elif s.name == "RSI (14)" and pd.notna(v):
                val = float(v)
                if val <= 30: styles.append("color: #34d399; font-weight: 700;")
                elif val >= 70: styles.append("color: #f87171; font-weight: 700;")
                else: styles.append("")
            else:
                styles.append("")
        return styles

    return df.style.apply(_col, axis=0).format({
        "Preț curent": lambda x: f"{x:.4f}" if x < 5 else f"{x:.2f}",
        "P/E": lambda x: f"{x:.2f}" if pd.notna(x) else "—",
        "Țintă 12L": lambda x: f"{x:.2f}" if pd.notna(x) else "—",
        "RSI (14)": "{:.1f}",
    }, na_rep="—")

def _render_fisa_10_capitole(item: dict):
    d = item["_detalii"]
    mon = item["Mon."]
    st.markdown(f"### 📋 Analiză completă: {item['Companie']} (`{item['Tiker']}`) — Scor: **{item['Scor (0-100)']}/100** ({item['Concluzie']})")
    st.caption(f"Sector: {item['Sector']} | Orizont: **5 ani sau mai mult** | Obiectiv: **Creștere și dividende**")

    c_t8, c_fin = st.columns([1, 1.3])
    with c_t8:
        st.markdown("#### Rezumat Evaluare (8 Piloni)")
        st.dataframe(pd.DataFrame(d["tabel_8"]), use_container_width=True, hide_index=True)
    with c_fin:
        st.markdown("#### 1. Situația financiară")
        st.markdown(f"- **Creștere venituri (YoY):** {d['rev_growth']:+.2f}% | **Marjă netă:** {d['profit_margin']:.2f}% | **Marjă operațională:** {d['op_margin']:.2f}%")
        st.markdown(f"- **Free Cash Flow:** {d['fcf_mld']:.2f} Mld {mon} | **Cash total:** {d['cash_mld']:.2f} Mld {mon} | **Datorii totale:** {d['debt_mld']:.2f} Mld {mon} (Debt/Equity: {d['de_ratio']:.1f}%)")
        if d["fin_hist"]:
            st.dataframe(pd.DataFrame(d["fin_hist"]), use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 2. Evaluarea acțiunii")
        st.markdown(f"- **P/E curent:** {d['pe']:.2f} | **Forward P/E:** {d['f_pe']:.2f} | **PEG Ratio:** {d['peg']:.2f}")
        st.markdown(f"- **P/S:** {d['ps']:.2f} | **P/B:** {d['pb']:.2f}")
        st.markdown(f"- **Preț țintă analiști:** Mediu **{d['target_mean']:.2f} {mon}** (Interval: {d['target_low']:.2f} – {d['target_high']:.2f} {mon})")

        st.markdown("#### 3. Dividende")
        st.markdown(f"- **Dividend anual / acțiune:** {d['div_rate']:.2f} {mon} (**Randament:** {d['div_yield_pct']:.2f}%)")
        st.markdown(f"- **Payout Ratio:** {d['payout']:.1f}% ({'Sustenabil' if 0 < d['payout'] <= 70 else ('Atenție - ridicat' if d['payout'] > 70 else 'Fără dividend')})")

        st.markdown("#### 4. Analiză tehnică")
        st.markdown(f"- **Preț curent:** {item['Preț curent']} {mon} | **RSI (14):** {item['RSI (14)']}")
        st.markdown(f"- **SMA 50:** {d['sma50']:.2f} | **SMA 200:** {d['sma200']:.2f} | **EMA 200:** {d['ema200']:.2f}")
        st.markdown(f"- **MACD:** {d['macd']:.2f} vs Semnal {d['macd_sig']:.2f} | **Suport 60z:** {d['suport']:.2f} | **Rezistență 60z:** {d['rezistenta']:.2f}")

    with c2:
        st.markdown("#### 5–7. Management, Sector & Perspective")
        st.markdown(f"- **Industrie / Sector:** {item['Sector']}")
        st.markdown(f"- **Tendință operațională:** Marjă operațională de **{d['op_margin']:.2f}%** și flux de numerar liber de **{d['fcf_mld']:.2f} Mld {mon}**.")

        st.markdown("#### 8. Analiza instituțională")
        st.markdown(f"- **Deținere instituțională:** {d['inst_pct']:.1f}% din acțiuni")
        st.markdown(f"- **Consens analiști ({d['nr_analisti']} opinii):** **{d['rec_key']}**")

        st.markdown("#### 9. Riscuri identificate")
        for r in d["riscuri"]:
            st.markdown(f"- ⚠️ {r}")

        st.markdown("#### 10. Strategia de investiție (Orizont 5+ ani)")
        st.markdown(f"- **Zonă orientativă de acumulare:** **{d['zona_acumulare_min']:.2f} – {d['zona_acumulare_max']:.2f} {mon}**")
        st.markdown(f"- **Proiecție orientativă preț:** 1 an: **{d['p_1y']:.2f} {mon}** | 3 ani: **{d['p_3y']:.2f} {mon}** | 5 ani: **{d['p_5y']:.2f} {mon}**")
        st.markdown(f"- **Pondere orientativă în portofoliu:** **3% – 5%** (max. 7% pentru companii cu scor ≥ 80)")
        st.caption("*Notă: Pragurile și proiecțiile reprezintă un cadru orientativ de analiză cantitativă, nu o garanție de randament sau recomandare financiară.*")

def render_urmareste():
    df_saved, sha = gh_get(FIS_URM)
    tikere = df_saved["Tiker"].dropna().astype(str).str.strip().tolist() if (not df_saved.empty and "Tiker" in df_saved.columns) else []

    c_in, c_add, c_del = st.columns([3.5, 1.1, 1.2])
    with c_in:
        nou_txt = st.text_input(
            "Adaugă tiker:",
            key="urm_input",
            label_visibility="collapsed",
            placeholder="Introdu tikerul companiei (ex: LYB.US, ARE.US, AAPL.US)..."
        )
    with c_add:
        btn_add = st.button("➕ Adaugă tiker", use_container_width=True)
    with c_del:
        sel_rows = st.session_state.get("tbl_urm_df", {}).get("selection", {}).get("rows", [])
        btn_del = st.button("🗑️ Șterge selectat", use_container_width=True, disabled=(len(sel_rows) == 0))

    if btn_add and nou_txt.strip():
        noi = [yf_sym(x.strip()) for x in nou_txt.split(",") if x.strip()]
        adaugate = [x for x in noi if x not in tikere]
        if adaugate:
            tikere.extend(adaugate)
            if gh_save(FIS_URM, pd.DataFrame({"Tiker": tikere}), sha):
                gh_get.clear()
                st.success(f"✅ Adăugat în urmareste.csv: {', '.join(adaugate)}")
                st.rerun()
            else:
                st.error("❌ Eroare la salvarea în urmareste.csv pe GitHub.")
        else:
            st.info("ℹ️ Simbolul există deja în listă.")

    if tikere:
        rezultate = []
        with st.spinner("Se rulează analiza completă în 10 capitole..."):
            for tk in tikere:
                r = analiza_completa_10cap(tk)
                if r:
                    rezultate.append(r)

        if rezultate:
            cols_tabel = ["Tiker", "Companie", "Preț curent", "Mon.", "Scor (0-100)", "Concluzie", "P/E", "Divid. %", "Țintă 12L", "Potențial %", "RSI (14)"]
            df_res = pd.DataFrame([{k: x[k] for k in cols_tabel} for x in rezultate])

            if btn_del and sel_rows:
                de_sters = {df_res.iloc[i]["Tiker"] for i in sel_rows}
                tikere_noi = [t for t in tikere if t not in de_sters]
                if gh_save(FIS_URM, pd.DataFrame({"Tiker": tikere_noi}), sha):
                    gh_get.clear()
                    st.success(f"🗑️ Șters din urmareste.csv: {', '.join(de_sters)}")
                    st.rerun()
                else:
                    st.error("❌ Eroare la ștergerea din urmareste.csv.")

            st.caption("💡 Selectează un rând din tabel pentru a vedea **analiza completă în 10 capitole** sau pentru a-l șterge.")
            st.dataframe(
                _stil_tabel_urm(df_res),
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="tbl_urm_df"
            )

            if sel_rows:
                idx = sel_rows[0]
                if idx < len(rezultate):
                    st.markdown("<hr style='border:none;border-top:1px solid #26436c;margin:14px 0;'>", unsafe_allow_html=True)
                    _render_fisa_10_capitole(rezultate[idx])
    else:
        st.info("Lista `urmareste.csv` este goală. Scrie un simbol (ex: `LYB.US`) și apasă **➕ Adaugă tiker** pentru a genera analiza în 10 capitole.")

    st.markdown("<hr style='border:none;border-top:1px solid #1e3a5f;margin:14px 0 8px 0;'>", unsafe_allow_html=True)
    st.markdown("##### 🏛️ Ultimele comunicate Rezerva Federală (Fed)")
    fed_list = stiri_fed(5)
    if fed_list:
        for s in fed_list:
            st.markdown(f"- **{s['Data']}** — [{s['Comunicat Fed']}]({s['Link']})")
