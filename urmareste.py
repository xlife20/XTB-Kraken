import re
import feedparser
import numpy as np
import pandas as pd
import requests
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
def _date_finviz(sym: str) -> dict:
    if "." in sym:
        return {}
    try:
        url = f"https://finviz.com{sym.upper()}"
        hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        r = requests.get(url, headers=hdr, timeout=8)
        if r.status_code != 200:
            return {}
        html = r.text
        out = {}

        sec_m = re.findall(r'class="tab-link"[^>]*>([^<]+)</a>', html)
        if len(sec_m) >= 2:
            out["sector"] = sec_m[0].strip()
            out["industrie"] = sec_m[1].strip()

        pairs = re.findall(r'<td[^>]*class="snapshot-td2-cp"[^>]*>(.*?)</td>\s*<td[^>]*class="snapshot-td2"[^>]*>(.*?)</td>', html, re.S)
        kv = {}
        for k, v in pairs:
            k_clean = re.sub(r"<[^>]+>", "", k).strip()
            v_clean = re.sub(r"<[^>]+>", "", v).strip()
            kv[k_clean] = v_clean

        def _f(key):
            val = kv.get(key, "-").replace("%", "").replace(",", "").strip()
            try:
                return float(val)
            except Exception:
                return 0.0

        out["pe"] = _f("P/E")
        out["f_pe"] = _f("Forward P/E")
        out["peg"] = _f("PEG")
        out["ps"] = _f("P/S")
        out["pb"] = _f("P/B")
        out["target_mean"] = _f("Target Price")
        out["inst_pct"] = _f("Inst Own")
        out["div_yield_pct"] = _f("Dividend %")
        out["payout"] = _f("Payout")
        recom = _f("Recom")
        if recom > 0:
            if recom <= 1.8: out["rec_key"] = "STRONG_BUY"
            elif recom <= 2.6: out["rec_key"] = "BUY"
            elif recom <= 3.4: out["rec_key"] = "HOLD"
            else: out["rec_key"] = "SELL"
        return out
    except Exception:
        return {}

@st.cache_data(ttl=300)
def _date_tradingview(sym: str) -> dict:
    try:
        s_up = sym.upper()
        if s_up.endswith(".DE"):
            tv_sym = f"XETR:{s_up[:-3]}"
            scanner = "germany"
        elif s_up.endswith(".L"):
            tv_sym = f"LSE:{s_up[:-2]}"
            scanner = "uk"
        elif s_up.endswith(".PA"):
            tv_sym = f"EURONEXT:{s_up[:-3]}"
            scanner = "france"
        elif s_up.endswith(".MC"):
            tv_sym = f"BME:{s_up[:-3]}"
            scanner = "spain"
        elif "." not in s_up:
            tv_sym = None
            scanner = "america"
        else:
            return {}

        cols = [
            "name", "description", "sector", "industry",
            "price_earnings_ttm", "price_earnings_forward_fy",
            "price_sales_ratio", "price_book_fq",
            "price_target_average", "price_target_low", "price_target_high",
            "Recommend.All", "dividends_yield", "dividend_payout_ratio_ttm"
        ]
        url = f"https://tradingview.com{scanner}/scan"
        if tv_sym:
            payload = {"symbols": {"tickers": [tv_sym]}, "columns": cols}
        else:
            payload = {
                "filter": [{"left": "name", "operation": "equal", "right": s_up}],
                "columns": cols,
                "range": [0, 3]
            }
        r = requests.post(url, json=payload, timeout=8)
        if r.status_code != 200:
            return {}
        data = r.json().get("data", [])
        if not data:
            return {}
        d = data[0].get("d", [])
        if len(d) < len(cols):
            return {}

        rec_val = d[11]
        rec_str = "N/A"
        if isinstance(rec_val, (int, float)):
            if rec_val >= 0.5: rec_str = "STRONG_BUY"
            elif rec_val >= 0.1: rec_str = "BUY"
            elif rec_val > -0.1: rec_str = "HOLD"
            else: rec_str = "SELL"

        return {
            "nume": d[1] or "",
            "sector": d[2] or "",
            "industrie": d[3] or "",
            "pe": float(d[4] or 0.0),
            "f_pe": float(d[5] or 0.0),
            "ps": float(d[6] or 0.0),
            "pb": float(d[7] or 0.0),
            "target_mean": float(d[8] or 0.0),
            "target_low": float(d[9] or 0.0),
            "target_high": float(d[10] or 0.0),
            "rec_key": rec_str,
            "div_yield_pct": float(d[12] or 0.0),
            "payout": float(d[13] or 0.0),
        }
    except Exception:
        return {}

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
        mcap = float(getattr(tk.fast_info, "market_cap", 0.0) or 0.0)
        shares = float(getattr(tk.fast_info, "shares", 0.0) or (mcap / p if p > 0 and mcap > 0 else 0.0))

        try:
            inf = tk.info or {}
        except Exception:
            inf = {}

        fv = _date_finviz(sym)
        tv = _date_tradingview(sym)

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

        nume = inf.get("longName") or inf.get("shortName") or tv.get("nume") or sym
        sector = inf.get("sector") or fv.get("sector") or tv.get("sector") or "N/A"
        industrie = inf.get("industry") or fv.get("industrie") or tv.get("industrie") or "N/A"

        inc, bs, cf = pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
        try: inc = tk.financials if tk.financials is not None else pd.DataFrame()
        except Exception: pass
        try: bs = tk.balance_sheet if tk.balance_sheet is not None else pd.DataFrame()
        except Exception: pass
        try: cf = tk.cashflow if tk.cashflow is not None else pd.DataFrame()
        except Exception: pass

        def _val_fin(tbl, keys, col_idx=0):
            if tbl.empty or tbl.shape[1] <= col_idx:
                return 0.0
            for k in keys:
                if k in tbl.index:
                    v = tbl.iloc[tbl.index.get_loc(k), col_idx]
                    if pd.notna(v):
                        return float(v)
            return 0.0

        rev_0 = _val_fin(inc, ["Total Revenue", "Operating Revenue"], 0)
        rev_1 = _val_fin(inc, ["Total Revenue", "Operating Revenue"], 1)
        net_0 = _val_fin(inc, ["Net Income", "Net Income Common Stockholders"], 0)
        net_1 = _val_fin(inc, ["Net Income", "Net Income Common Stockholders"], 1)
        op_inc_0 = _val_fin(inc, ["Operating Income", "EBIT"], 0)

        tot_debt = float(inf.get("totalDebt") or _val_fin(bs, ["Total Debt", "Long Term Debt"], 0))
        tot_cash = float(inf.get("totalCash") or _val_fin(bs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"], 0))
        tot_eq = _val_fin(bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"], 0)

        ocf = _val_fin(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], 0)
        capex = abs(_val_fin(cf, ["Capital Expenditure", "Purchase Of PPE"], 0))
        fcf = float(inf.get("freeCashflow") or (ocf - capex if ocf != 0 else 0.0))

        rev_growth = float(inf.get("revenueGrowth") or ((rev_0 - rev_1) / abs(rev_1) if rev_1 != 0 else 0.0))
        earn_growth = float(inf.get("earningsGrowth") or ((net_0 - net_1) / abs(net_1) if net_1 != 0 else 0.0))
        profit_margin = float(inf.get("profitMargins") or (net_0 / rev_0 if rev_0 > 0 else 0.0))
        op_margin = float(inf.get("operatingMargins") or (op_inc_0 / rev_0 if rev_0 > 0 else 0.0))
        de_ratio = float(inf.get("debtToEquity") or ((tot_debt / tot_eq * 100) if tot_eq > 0 else 0.0))

        fin_hist = list()
        if not inc.empty:
            for i in range(min(4, inc.shape[1])):
                an = str(inc.columns[i])[:4]
                rv = _val_fin(inc, ["Total Revenue", "Operating Revenue"], i)
                nt = _val_fin(inc, ["Net Income", "Net Income Common Stockholders"], i)
                fin_hist.append({
                    "An": an,
                    "Venituri (Mld)": round(rv / 1e9, 2) if rv != 0 else None,
                    "Profit Net (Mld)": round(nt / 1e9, 2) if nt != 0 else None,
                })

        pe = float(inf.get("trailingPE") or fv.get("pe") or tv.get("pe") or (mcap / net_0 if (mcap > 0 and net_0 > 0) else 0.0))
        f_pe = float(inf.get("forwardPE") or fv.get("f_pe") or tv.get("f_pe") or 0.0)
        ps = float(inf.get("priceToSalesTrailing12Months") or fv.get("ps") or tv.get("ps") or (mcap / rev_0 if (mcap > 0 and rev_0 > 0) else 0.0))
        pb = float(inf.get("priceToBook") or fv.get("pb") or tv.get("pb") or (mcap / tot_eq if (mcap > 0 and tot_eq > 0) else 0.0))
        peg = float(inf.get("pegRatio") or fv.get("peg") or (pe / (earn_growth * 100) if (pe > 0 and earn_growth > 0.01) else 0.0))

        target_mean = float(inf.get("targetMeanPrice") or fv.get("target_mean") or tv.get("target_mean") or 0.0)
        target_low = float(inf.get("targetLowPrice") or tv.get("target_low") or 0.0)
        target_high = float(inf.get("targetHighPrice") or tv.get("target_high") or 0.0)
        if target_mean == 0.0:
            try:
                apt = tk.analyst_price_targets
                if isinstance(apt, dict):
                    target_mean = float(apt.get("mean") or 0.0)
                    target_low = float(apt.get("low") or 0.0)
                    target_high = float(apt.get("high") or 0.0)
            except Exception:
                pass
        upside = ((target_mean - p) / p * 100) if (target_mean > 0 and p > 0) else 0.0

        div_rate = float(inf.get("dividendRate") or 0.0)
        if div_rate == 0.0:
            try:
                divs_s = tk.dividends
                if divs_s is not None and not divs_s.empty:
                    cut = divs_s.index.max() - pd.Timedelta(days=366)
                    div_rate = float(divs_s[divs_s.index >= cut].sum())
            except Exception:
                pass

        div_yield = float(inf.get("dividendYield") or 0.0)
        if 0 < div_yield < 0.25:
            div_yield_pct = div_yield * 100
        elif div_rate > 0 and p > 0:
            div_yield_pct = (div_rate / p) * 100
        else:
            div_yield_pct = float(fv.get("div_yield_pct") or tv.get("div_yield_pct") or 0.0)

        if div_rate == 0.0 and div_yield_pct > 0 and p > 0:
            div_rate = p * (div_yield_pct / 100.0)

        eps = (net_0 / shares) if (shares > 0 and net_0 > 0) else (p / pe if pe > 0 else 0.0)
        payout = float(inf.get("payoutRatio") or 0.0) * 100
        if payout == 0.0:
            payout = float(fv.get("payout") or tv.get("payout") or ((div_rate / eps * 100) if (div_rate > 0 and eps > 0) else 0.0))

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

        inst_pct = float(inf.get("heldPercentInstitutions") or 0.0) * 100
        if inst_pct == 0.0:
            inst_pct = float(fv.get("inst_pct") or 0.0)

        rec_key = str(inf.get("recommendationKey") or "").upper()
        if not rec_key or rec_key == "NONE":
            rec_key = fv.get("rec_key") or tv.get("rec_key") or "N/A"

        nr_analisti = int(inf.get("numberOfAnalystOpinions") or 0)
        if nr_analisti == 0:
            try:
                rs_df = tk.recommendations_summary
                if rs_df is not None and not rs_df.empty:
                    r0 = rs_df.iloc[0]
                    tot_op = int(r0.get("strongBuy", 0) + r0.get("buy", 0) + r0.get("hold", 0) + r0.get("sell", 0) + r0.get("strongSell", 0))
                    if tot_op > 0:
                        nr_analisti = tot_op
            except Exception:
                pass

        # --- SCORING 0 - 100 ---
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
        if tot_cash > tot_debt and tot_cash > 0: s_dat += 4.0
        elif de_ratio > 150: s_dat -= 3.5
        elif de_ratio > 80: s_dat -= 1.5
        else: s_dat += 2.0
        s_dat = max(0.0, min(10.0, s_dat))

        s_div = 5.0
        if div_yield_pct >= 3.0: s_div += 5.0
        elif div_yield_pct >= 1.5: s_div += 3.0
        elif div_yield_pct > 0: s_div += 1.5
        if 0 < payout <= 70: s_div += 5.0
        elif payout > 90 or (div_yield_pct > 0 and net_0 < 0): s_div -= 3.0
        s_div = max(0.0, min(15.0, s_div))

        s_eval = 7.5
        if 0 < pe <= 16: s_eval += 4.0
        elif 16 < pe <= 25: s_eval += 1.5
        elif pe > 35: s_eval -= 3.5
        elif net_0 < 0: s_eval -= 2.5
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
        riscuri_txt = list()
        if de_ratio > 120:
            s_risc -= 2.0
            riscuri_txt.append("Grad ridicat de îndatorare (D/E > 120%)")
        if rev_growth < 0:
            s_risc -= 2.0
            riscuri_txt.append("Scădere a veniturilor față de anul anterior")
        if net_0 < 0:
            s_risc -= 1.5
            riscuri_txt.append("Profit net negativ în ultimul exercițiu financiar")
        if payout > 85:
            s_risc -= 1.5
            riscuri_txt.append("Payout Ratio ridicat (>85%) - risc asupra dividendului")
        if p < sma200:
            s_risc -= 1.0
            riscuri_txt.append("Tendință descendentă pe termen lung (sub SMA 200)")
        if not riscuri_txt:
            riscuri_txt.append("Fără semnale majore de alertă financiară în indicatorii de bază")
        s_risc = max(0.0, min(10.0, s_risc))

        scor_total = max(0, min(100, int(round(s_fin + s_prof + s_dat + s_div + s_eval + s_persp + s_teh + s_risc))))

        if scor_total >= 80: concluzie = "🟢 Companie foarte atractivă"
        elif scor_total >= 65: concluzie = "🟡 Companie bună"
        elif scor_total >= 50: concluzie = "🟠 Necesită atenție"
        else: concluzie = "🔴 Probleme / Risc ridicat"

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
            "Sector": f"{sector} ({industrie})" if sector != "N/A" else "N/A",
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
                "net_neg": net_0 < 0,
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
        styles = list()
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
        "P/E": lambda x: f"{x:.2f}" if pd.notna(x) else "N/A",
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
        pe_txt = f"{d['pe']:.2f}" if d["pe"] > 0 else ("N/A (Pierdere)" if d["net_neg"] else "N/A")
        fpe_txt = f"{d['f_pe']:.2f}" if d["f_pe"] > 0 else "N/A"
        peg_txt = f"{d['peg']:.2f}" if d["peg"] > 0 else "N/A"
        st.markdown(f"- **P/E curent:** {pe_txt} | **Forward P/E:** {fpe_txt} | **PEG Ratio:** {peg_txt}")
        st.markdown(f"- **P/S:** {d['ps']:.2f} | **P/B:** {d['pb']:.2f}")
        if d["target_mean"] > 0:
            int_txt = f" (Interval: {d['target_low']:.2f} – {d['target_high']:.2f} {mon})" if (d["target_low"] > 0 and d["target_high"] > 0) else ""
            st.markdown(f"- **Preț țintă analiști:** Mediu **{d['target_mean']:.2f} {mon}**{int_txt}")
        else:
            st.markdown("- **Preț țintă analiști:** Indisponibil")

        st.markdown("#### 3. Dividende")
        st.markdown(f"- **Dividend anual / acțiune:** {d['div_rate']:.2f} {mon} (**Randament:** {d['div_yield_pct']:.2f}%)")
        if d["payout"] > 0:
            pay_txt = f"{d['payout']:.1f}% ({'Sustenabil' if d['payout'] <= 70 else 'Atenție - ridicat'})"
        elif d["div_rate"] > 0 and d["net_neg"]:
            pay_txt = "N/A (Profit contabil negativ — plătit din cashflow)"
        else:
            pay_txt = "Fără dividend"
        st.markdown(f"- **Payout Ratio:** {pay_txt}")

        st.markdown("#### 4. Analiză tehnică")
        st.markdown(f"- **Preț curent:** {item['Preț curent']} {mon} | **RSI (14):** {item['RSI (14)']}")
        st.markdown(f"- **SMA 50:** {d['sma50']:.2f} | **SMA 200:** {d['sma200']:.2f} | **EMA 200:** {d['ema200']:.2f}")
        st.markdown(f"- **MACD:** {d['macd']:.2f} vs Semnal {d['macd_sig']:.2f} | **Suport 60z:** {d['suport']:.2f} | **Rezistență 60z:** {d['rezistenta']:.2f}")

    with c2:
        st.markdown("#### 5–7. Management, Sector & Perspective")
        st.markdown(f"- **Industrie / Sector:** {item['Sector']}")
        st.markdown(f"- **Tendință operațională:** Marjă operațională de **{d['op_margin']:.2f}%** și flux de numerar liber de **{d['fcf_mld']:.2f} Mld {mon}**.")

        st.markdown("#### 8. Analiza instituțională")
        inst_txt = f"{d['inst_pct']:.1f}% din acțiuni" if d["inst_pct"] > 0 else "Indisponibil"
        op_txt = f" ({d['nr_analisti']} opinii)" if d["nr_analisti"] > 0 else ""
        st.markdown(f"- **Deținere instituțională:** {inst_txt}")
        st.markdown(f"- **Consens analiști{op_txt}:** **{d['rec_key']}**")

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
    tikere = df_saved["Tiker"].dropna().astype(str).str.strip().tolist() if (not df_saved.empty and "Tiker" in df_saved.columns) else list()

    c_in, c_add, c_del = st.columns([3.5, 1.1, 1.2])
    with c_in:
        nou_txt = st.text_input(
            "Adaugă tiker:",
            key="urm_input",
            label_visibility="collapsed",
            placeholder="Introdu tikerul companiei (ex: LYB.US, ARE.US, AAPL.US, RHM.DE)..."
        )
    with c_add:
        btn_add = st.button("➕ Adaugă tiker", use_container_width=True)
    with c_del:
        sel_rows = st.session_state.get("tbl_urm_df", {}).get("selection", {}).get("rows", list())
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
        rezultate = list()
        with st.spinner("Se rulează analiza multi-sursă (Yahoo + Finviz + TradingView)..."):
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
