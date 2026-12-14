import re
import time
import feedparser
import numpy as np
import pandas as pd
import requests
import streamlit as st
import yfinance as yf
from utils import gh_get, gh_save, yf_sym

FIS_URM = "urmareste.csv"
BATCH_SIZE = 6
ETF_SET = {"SXR8.DE", "SXRV.DE", "SPYD.DE", "FGEA.DE", "VGWE.DE", "COPX.L", "URNU.DE", "SGLD.L", "ISLN.L", "EGLN.L", "4GLD.DE", "VBTC.DE", "VETH.DE", "VT0P.DE"}
REIT_BDC_SET = {"O", "VICI", "ARE", "MPW", "GLAD", "MAIN", "ARCC", "STAG", "PLD", "AMT", "EQIX", "SPG", "WPC", "NNN", "ADC"}
USD_UK_SET = {"SGLD.L", "ISLN.L", "COPX.L", "EGLN.L"}

@st.cache_data(ttl=600)
def stiri_fed(limit: int = 5):
    try:
        u = "https://" + "www.federalreserve.gov" + "/feeds/press_all.xml"
        feed = feedparser.parse(u)
        return [
            {"Data": e.get("published", "")[:16], "Comunicat Fed": e.get("title", ""), "Link": e.get("link", "")}
            for e in feed.entries[:limit]
        ]
    except Exception:
        return list()

@st.cache_data(ttl=604800)
def rezolva_tiker_si_isin(query: str) -> tuple[str, str]:
    q = query.strip().upper()
    is_isin = bool(re.match(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$", q))
    hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        u = "https://query2.finance." + "https://yahoo.com"
        r = requests.get(u, params={"q": q, "quotesCount": 6, "newsCount": 0}, headers=hdr, timeout=8)
        if r.status_code == 200:
            quotes = r.json().get("quotes", list())
            if quotes:
                if is_isin:
                    pref = next((x for x in quotes if str(x.get("symbol", "")).endswith((".DE", ".L", ".PA", ".MC", ".MI"))), quotes[0])
                    return str(pref.get("symbol", q)).upper(), q
                else:
                    sym_cautat = yf_sym(q)
                    match = next((x for x in quotes if str(x.get("symbol", "")).upper() == sym_cautat), quotes[0])
                    return sym_cautat, str(match.get("isin") or "—").upper()
    except Exception:
        pass
    return (q if is_isin else yf_sym(q)), (q if is_isin else "—")

@st.cache_data(ttl=60)
def _preturi_batch_1min(tikere_tuple: tuple) -> dict:
    if not tikere_tuple:
        return dict()
    out = dict()
    try:
        syms = list(tikere_tuple)
        data = yf.download(syms, period="5d", interval="1d", progress=False, group_by="ticker", threads=True)
        if data is None or data.empty:
            return out
        if len(syms) == 1:
            s = syms[0]
            if "Close" in data.columns:
                ser = data["Close"].dropna()
                if not ser.empty:
                    p = float(ser.iloc[-1])
                    if s.endswith(".L") and s not in USD_UK_SET and p > 100:
                        p /= 100.0
                    out[s] = p
        else:
            for s in syms:
                try:
                    if s in data.columns.get_level_values(0):
                        ser = data[s]["Close"].dropna()
                        if not ser.empty:
                            p = float(ser.iloc[-1])
                            if s.endswith(".L") and s not in USD_UK_SET and p > 100:
                                p /= 100.0
                            out[s] = p
                except Exception:
                    pass
    except Exception:
        pass
    return out

@st.cache_data(ttl=604800)
def _date_finviz(sym: str) -> dict:
    if "." in sym:
        return dict()
    try:
        u = "https://" + "finviz.com" + "/quote.ashx?t=" + sym.upper()
        hdr = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Referer": "https://" + "https://finviz.com",
        }
        r = requests.get(u, headers=hdr, timeout=10)
        if r.status_code != 200:
            return dict()
        html = r.text
        out = dict()
        tds = re.findall(r"<td[^>]*>(.*?)</td>", html, re.S)
        tds_clean = [re.sub(r"<[^>]+>", "", x).strip() for x in tds]
        kv = dict()
        for i in range(len(tds_clean) - 1):
            if tds_clean[i] in ("P/E", "Forward P/E", "PEG", "P/S", "P/B", "Target Price", "Inst Own", "Dividend %", "Payout", "Recom"):
                kv[tds_clean[i]] = tds_clean[i + 1]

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
        return dict()

@st.cache_data(ttl=604800)
def _date_tradingview(sym: str) -> dict:
    try:
        s_up = sym.upper()
        if s_up.endswith(".DE"):
            tv_sym, scanner = f"XETR:{s_up[:-3]}", "germany"
        elif s_up.endswith(".L"):
            tv_sym, scanner = f"LSE:{s_up[:-2]}", "uk"
        elif s_up.endswith(".PA"):
            tv_sym, scanner = f"EURONEXT:{s_up[:-3]}", "france"
        elif s_up.endswith(".MC"):
            tv_sym, scanner = f"BME:{s_up[:-3]}", "spain"
        elif s_up.endswith(".MI"):
            tv_sym, scanner = f"MIL:{s_up[:-3]}", "italy"
        elif "." not in s_up:
            tv_sym, scanner = None, "america"
        else:
            return dict()

        cols = [
            "name", "description", "sector", "industry",
            "price_earnings_ttm", "price_earnings_forward_fy",
            "price_sales_ratio", "price_book_fq",
            "price_target_1y", "price_target_1y_delta",
            "Recommend.All", "dividends_yield_current", "dividend_payout_ratio_ttm"
        ]
        u = "https://scanner." + "https://tradingview.com" + scanner + "/scan"
        if tv_sym:
            payload = {"symbols": {"tickers": [tv_sym]}, "columns": cols}
        else:
            payload = {
                "filter": [
                    {"left": "name", "operation": "equal", "right": s_up},
                    {"left": "exchange", "operation": "in_range", "right": ["NYSE", "NASDAQ", "AMEX"]}
                ],
                "columns": cols,
                "range": [0, 2]
            }
        r = requests.post(u, json=payload, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        if r.status_code != 200:
            return dict()
        data = r.json().get("data", list())
        if not data:
            return dict()
        d = data[0].get("d", list())
        if len(d) < len(cols):
            return dict()

        rec_val = d[10]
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
            "rec_key": rec_str,
            "div_yield_pct": float(d[11] or 0.0),
            "payout": float(d[12] or 0.0),
        }
    except Exception:
        return dict()

@st.cache_data(ttl=604800)
def _fundamente_7zile(sym: str) -> dict:
    tk = yf.Ticker(sym)
    fv = _date_finviz(sym)
    tv = _date_tradingview(sym)

    mcap = float(getattr(tk.fast_info, "market_cap", 0.0) or 0.0)
    shares = float(getattr(tk.fast_info, "shares", 0.0) or 0.0)
    cur_raw = str(getattr(tk.fast_info, "currency", "") or "")

    inc, bs, cf = pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    if sym.upper() not in ETF_SET:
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

    tot_debt = _val_fin(bs, ["Total Debt", "Long Term Debt"], 0)
    tot_cash = _val_fin(bs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"], 0)
    tot_eq = _val_fin(bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"], 0)

    ocf = _val_fin(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], 0)
    capex = abs(_val_fin(cf, ["Capital Expenditure", "Purchase Of PPE"], 0))
    fcf = (ocf - capex) if ocf != 0 else 0.0

    div_rate = 0.0
    try:
        divs_s = tk.dividends
        if divs_s is not None and not divs_s.empty:
            cut = divs_s.index.max() - pd.Timedelta(days=366)
            div_rate = float(divs_s[divs_s.index >= cut].sum())
    except Exception:
        pass

    return {
        "fv": fv, "tv": tv, "mcap": mcap, "shares": shares, "cur_raw": cur_raw,
        "rev_0": rev_0, "rev_1": rev_1, "net_0": net_0, "net_1": net_1, "op_inc_0": op_inc_0,
        "tot_debt": tot_debt, "tot_cash": tot_cash, "tot_eq": tot_eq, "fcf": fcf, "div_rate": div_rate,
    }

@st.cache_data(ttl=900)
def _tehnic_15min(sym: str) -> dict:
    try:
        df = yf.Ticker(sym).history(period="2y")
        if df.empty or len(df) < 30:
            return dict()
        close = df["Close"].dropna()
        high = df["High"].dropna()
        low = df["Low"].dropna()
        p_hist = float(close.iloc[-1])
        if sym.endswith(".L") and sym.upper() not in USD_UK_SET and p_hist > 100:
            close /= 100.0
            high /= 100.0
            low /= 100.0
            p_hist /= 100.0

        sma50 = float(close.rolling(50).mean().iloc[-1]) if len(close) >= 50 else p_hist
        sma200 = float(close.rolling(200).mean().iloc[-1]) if len(close) >= 200 else sma50
        ema200 = float(close.ewm(span=200, adjust=False).mean().iloc[-1])

        d = close.diff()
        rs = d.clip(lower=0).ewm(alpha=1/14, min_periods=14).mean() / (-d.clip(upper=0)).ewm(alpha=1/14, min_periods=14).mean()
        rsi = float((100 - 100 / (1 + rs)).iloc[-1]) if len(close) >= 15 else 50.0

        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        macd_line = ema12 - ema26
        macd_sig = macd_line.ewm(span=9, adjust=False).mean()

        return {
            "p_hist": p_hist,
            "sma50": sma50, "sma200": sma200, "ema200": ema200,
            "rsi": rsi,
            "macd": float(macd_line.iloc[-1]),
            "macd_sig": float(macd_sig.iloc[-1]),
            "suport": float(low.tail(60).min()),
            "rezistenta": float(high.tail(60).max()),
        }
    except Exception:
        return dict()

def analiza_completa_10cap(raw_sym: str, isin_cod: str = "—", pret_live: float = 0.0):
    sym = yf_sym(raw_sym)
    try:
        teh = _tehnic_15min(sym)
        if not teh:
            return None
        fund = _fundamente_7zile(sym)

        p = pret_live if pret_live > 0 else teh["p_hist"]
        fv = fund["fv"]
        tv = fund["tv"]
        mcap = fund["mcap"]
        shares = fund["shares"] or (mcap / p if p > 0 and mcap > 0 else 0.0)

        is_gbp_pence = False
        if sym.upper() in USD_UK_SET:
            mon = "USD"
        else:
            mon = str(fund["cur_raw"] or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD")))
            if mon == "GBp" or sym.endswith(".L"):
                mon = "GBP"
                is_gbp_pence = True

        nume = tv.get("nume") or sym
        sector = tv.get("sector") or "N/A"
        industrie = tv.get("industrie") or "N/A"

        rev_0, rev_1 = fund["rev_0"], fund["rev_1"]
        net_0, net_1 = fund["net_0"], fund["net_1"]
        op_inc_0 = fund["op_inc_0"]
        tot_debt, tot_cash, tot_eq = fund["tot_debt"], fund["tot_cash"], fund["tot_eq"]
        fcf = fund["fcf"]

        rev_growth = ((rev_0 - rev_1) / abs(rev_1)) if rev_1 != 0 else 0.0
        earn_growth = ((net_0 - net_1) / abs(net_1)) if net_1 != 0 else 0.0
        profit_margin = (net_0 / rev_0) if rev_0 > 0 else 0.0
        op_margin = (op_inc_0 / rev_0) if rev_0 > 0 else 0.0
        de_ratio = ((tot_debt / tot_eq) * 100) if tot_eq > 0 else 0.0

        pe_calc = (mcap / net_0) if (mcap > 0 and net_0 > 0) else 0.0
        if is_gbp_pence and pe_calc > 200:
            pe_calc /= 100.0
        pe = float(fv.get("pe") or tv.get("pe") or pe_calc)
        f_pe = float(fv.get("f_pe") or tv.get("f_pe") or 0.0)
        ps = float(fv.get("ps") or tv.get("ps") or (mcap / rev_0 if (mcap > 0 and rev_0 > 0) else 0.0))
        pb = float(fv.get("pb") or tv.get("pb") or (mcap / tot_eq if (mcap > 0 and tot_eq > 0) else 0.0))
        peg = float(fv.get("peg") or (pe / (earn_growth * 100) if (pe > 0 and earn_growth > 0.01) else 0.0))

        target_mean = float(fv.get("target_mean") or tv.get("target_mean") or 0.0)
        if is_gbp_pence and target_mean > p * 20:
            target_mean /= 100.0
        upside = ((target_mean - p) / p * 100) if (target_mean > 0 and p > 0) else 0.0

        div_rate = fund["div_rate"]
        if is_gbp_pence and div_rate > p * 0.5:
            div_rate /= 100.0
        if div_rate > 0 and p > 0:
            div_yield_pct = (div_rate / p) * 100
        else:
            div_yield_pct = float(fv.get("div_yield_pct") or tv.get("div_yield_pct") or 0.0)
            if div_yield_pct > 0 and p > 0:
                div_rate = p * (div_yield_pct / 100.0)

        eps = (net_0 / shares) if (shares > 0 and net_0 > 0) else (p / pe if pe > 0 else 0.0)
        payout = float(fv.get("payout") or tv.get("payout") or ((div_rate / eps * 100) if (div_rate > 0 and eps > 0) else 0.0))

        sma50, sma200, ema200 = teh["sma50"], teh["sma200"], teh["ema200"]
        rsi = teh["rsi"]
        macd_val, macd_s = teh["macd"], teh["macd_sig"]
        suport_60d, rezistenta_60d = teh["suport"], teh["rezistenta"]

        inst_pct = float(fv.get("inst_pct") or 0.0)
        rec_key = fv.get("rec_key") or tv.get("rec_key") or "N/A"
        is_etf = sym.upper() in ETF_SET
        base_tk = sym.split(".")[0].upper()
        is_reit_bdc = (base_tk in REIT_BDC_SET) or ("reit" in industrie.lower()) or ("real estate" in sector.lower()) or ("investment trusts" in industrie.lower())

        if is_etf:
            s_teh = 50.0
            if p > sma50: s_teh += 15.0
            else: s_teh -= 15.0
            if p > sma200: s_teh += 15.0
            else: s_teh -= 15.0
            if 35 <= rsi <= 65: s_teh += 10.0
            elif rsi < 30: s_teh += 15.0
            if macd_val > macd_s: s_teh += 10.0
            scor_total = max(0, min(100, int(round(s_teh))))
            concluzie = "📦 ETF / ETC (Evaluare tehnică)"
            tabel_8 = [
                {"Indicator": "Tip activ", "Evaluare": "Fond / Marfă (Fără bilanț)"},
                {"Indicator": "Momentum RSI / MACD", "Evaluare": f"RSI {rsi:.1f} | MACD {'Pozitiv' if macd_val > macd_s else 'Negativ'}"},
            ]
            riscuri_txt = ["Activ de tip ETF/ETC — evaluat pe tendință și costuri, nu pe bilanț contabil"]
        else:
            s_fin = 7.5
            if rev_growth > 0.05: s_fin += 3.5
            elif rev_growth < 0: s_fin -= 3.5
            if fcf > 0: s_fin += 4.0
            elif not is_reit_bdc: s_fin -= 4.0
            s_fin = max(0.0, min(15.0, s_fin))

            s_prof = 7.5
            if profit_margin > 0.15: s_prof += 4.0
            elif profit_margin > 0.05: s_prof += 2.0
            elif profit_margin < 0: s_prof -= 5.0
            if op_margin > 0.15: s_prof += 3.5
            s_prof = max(0.0, min(15.0, s_prof))

            s_dat = 5.0
            if tot_cash > tot_debt and tot_cash > 0: s_dat += 4.0
            elif de_ratio > (220 if is_reit_bdc else 150): s_dat -= 3.5
            elif de_ratio > (140 if is_reit_bdc else 80): s_dat -= 1.5
            else: s_dat += 2.0
            s_dat = max(0.0, min(10.0, s_dat))

            s_div = 5.0
            if div_yield_pct >= 3.0: s_div += 5.0
            elif div_yield_pct >= 1.5: s_div += 3.0
            elif div_yield_pct > 0: s_div += 1.5

            if is_reit_bdc:
                if 0 < payout <= 135: s_div += 4.5
                elif payout > 150: s_div -= 2.5
            else:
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
            if de_ratio > (200 if is_reit_bdc else 120):
                s_risc -= 2.0
                riscuri_txt.append("Grad ridicat de îndatorare")
            if rev_growth < 0:
                s_risc -= 2.0
                riscuri_txt.append("Scădere a veniturilor față de anul anterior")
            if net_0 < 0:
                s_risc -= 1.5
                riscuri_txt.append("Profit net negativ în ultimul exercițiu financiar")
            lim_pay = 140 if is_reit_bdc else 85
            if payout > lim_pay:
                s_risc -= 1.5
                riscuri_txt.append(f"Payout Ratio ridicat (>{lim_pay}%)")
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
            "ISIN": isin_cod or "—",
            "Companie": nume,
            "Sector": f"{sector} ({industrie})" if sector != "N/A" else ("ETF / ETC" if is_etf else "N/A"),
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
                "is_reit_bdc": is_reit_bdc,
                "rev_growth": rev_growth * 100,
                "profit_margin": profit_margin * 100,
                "op_margin": op_margin * 100,
                "fcf_mld": fcf / 1e9,
                "debt_mld": tot_debt / 1e9,
                "cash_mld": tot_cash / 1e9,
                "de_ratio": de_ratio,
                "net_neg": net_0 < 0,
                "pe": pe, "f_pe": f_pe, "ps": ps, "pb": pb, "peg": peg,
                "target_mean": target_mean,
                "div_rate": div_rate, "div_yield_pct": div_yield_pct, "payout": payout,
                "sma50": sma50, "sma200": sma200, "ema200": ema200,
                "macd": macd_val, "macd_sig": macd_s,
                "suport": suport_60d, "rezistenta": rezistenta_60d,
                "inst_pct": inst_pct, "rec_key": rec_key,
                "riscuri": riscuri_txt,
                "zona_acumulare_min": round(min(suport_60d, sma200 * 0.96), 2),
                "zona_acumulare_max": round(min(p, sma50), 2) if p > sma50 else round(p * 1.02, 2),
                "p_1y": round(p_1y, 2), "p_3y": round(p_3y, 2), "p_5y": round(p_5y, 2),
            }
        }
    except Exception:
        return None

def _stil_tabel_urm(df: pd.DataFrame):
    df = df.copy()
    for c in ("P/E", "Țintă 12L"):
        if c in df.columns:
            df[c] = df[c].apply(lambda x: f"{float(x):.2f}" if pd.notna(x) and str(x) != "None" else "—")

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
        "RSI (14)": "{:.1f}",
    })

def _render_fisa_10_capitole(item: dict):
    d = item["_detalii"]
    mon = item["Mon."]
    st.markdown(f"#### 📋 Analiză în 10 capitole: {item['Companie']} (`{item['Tiker']}` | ISIN: `{item['ISIN']}`) — Scor: **{item['Scor (0-100)']}/100** ({item['Concluzie']})")

    t8_map = {x["Indicator"]: x["Evaluare"] for x in d["tabel_8"]}
    pe_txt = f"{d['pe']:.2f}" if d["pe"] > 0 else ("N/A (Pierdere)" if d["net_neg"] else "N/A")
    fpe_txt = f"{d['f_pe']:.2f}" if d["f_pe"] > 0 else "N/A"
    peg_txt = f"{d['peg']:.2f}" if d["peg"] > 0 else "N/A"
    inst_txt = f"{d['inst_pct']:.1f}%" if d["inst_pct"] > 0 else "N/A"
    macd_st = "pozitiv" if d["macd"] > d["macd_sig"] else "negativ"

    if d["payout"] > 0:
        if d["is_reit_bdc"]:
            pay_txt = f"{d['payout']:.0f}% ({'normal pt. REIT/BDC' if d['payout'] <= 135 else 'ridicat'})"
        else:
            pay_txt = f"{d['payout']:.0f}% ({'sustenabil' if d['payout'] <= 70 else 'ridicat'})"
    elif d["div_rate"] > 0 and d["net_neg"]:
        pay_txt = "N/A (profit negativ)"
    else:
        pay_txt = "fără dividend"

    rand_5y = ((d["p_5y"] - item["Preț curent"]) / item["Preț curent"] * 100) if item["Preț curent"] > 0 else 0.0
    if d["target_mean"] > 0:
        persp_txt = f"Țintă 12L: {d['target_mean']:.2f} {mon} ({item['Potențial %']}) | Proiecție 3a: {d['p_3y']:.2f} {mon} | 5a: {d['p_5y']:.2f} {mon}"
    else:
        persp_txt = f"Țintă analiști indisponibilă | Proiecție conservatoare 3a: {d['p_3y']:.2f} {mon} | 5a: {d['p_5y']:.2f} {mon}"

    cap_rows = [
        {"Capitol": "1. Situație financiară", "Status / Scor": t8_map.get("1. Situație financiară", t8_map.get("Tip activ", "—")), "Analiză pe scurt (1 rând)": f"Venituri {d['rev_growth']:+.1f}% YoY | Marjă netă {d['profit_margin']:.1f}% | FCF {d['fcf_mld']:.2f} Mld {mon} | Datorii {d['debt_mld']:.2f} Mld {mon} (D/E {d['de_ratio']:.0f}%)"},
        {"Capitol": "2. Evaluarea acțiunii", "Status / Scor": t8_map.get("5. Evaluare bursieră", "—"), "Analiză pe scurt (1 rând)": f"P/E: {pe_txt} | Forward P/E: {fpe_txt} | PEG: {peg_txt} | P/S: {d['ps']:.2f} | P/B: {d['pb']:.2f}"},
        {"Capitol": "3. Dividende", "Status / Scor": t8_map.get("4. Dividende", "—"), "Analiză pe scurt (1 rând)": f"Dividend: {d['div_rate']:.2f} {mon}/an (Randament {d['div_yield_pct']:.2f}%) | Payout Ratio: {pay_txt}"},
        {"Capitol": "4. Analiză tehnică", "Status / Scor": t8_map.get("7. Analiză tehnică", t8_map.get("Momentum RSI / MACD", "—")), "Analiză pe scurt (1 rând)": f"Preț {item['Preț curent']} vs SMA50 {d['sma50']:.2f} / SMA200 {d['sma200']:.2f} | RSI {item['RSI (14)']} | MACD {macd_st} | Suport {d['suport']:.2f} / Rez. {d['rezistenta']:.2f}"},
        {"Capitol": "5. Management & Avantaj", "Status / Scor": t8_map.get("2. Profitabilitate", "—"), "Analiză pe scurt (1 rând)": f"Marjă operațională {d['op_margin']:.1f}% | Cash disponibil {d['cash_mld']:.2f} Mld {mon} vs Datorii {d['debt_mld']:.2f} Mld {mon}"},
        {"Capitol": "6. Perspective creștere", "Status / Scor": t8_map.get("6. Perspective", "—"), "Analiză pe scurt (1 rând)": persp_txt},
        {"Capitol": "7. Analiza sectorului", "Status / Scor": "Sector", "Analiză pe scurt (1 rând)": f"Încadrare: {item['Sector']} — evaluat pe orizont investițional de 5+ ani"},
        {"Capitol": "8. Analiza instituțională", "Status / Scor": f"Consens: {d['rec_key']}", "Analiză pe scurt (1 rând)": f"Deținere instituțională: {inst_txt} | Recomandare analiști: {d['rec_key']}"},
        {"Capitol": "9. Riscuri identificate", "Status / Scor": t8_map.get("8. Riscuri", "—"), "Analiză pe scurt (1 rând)": " ; ".join(d["riscuri"])},
        {"Capitol": "10. Strategie (5+ ani)", "Status / Scor": "Pondere 3–5%", "Analiză pe scurt (1 rând)": f"Zonă acumulare: {d['zona_acumulare_min']:.2f}–{d['zona_acumulare_max']:.2f} {mon} | Potențial 5a: {rand_5y:+.0f}% | Pondere: 3–5% (max 7% dacă scor ≥ 80)"},
    ]

    st.dataframe(pd.DataFrame(cap_rows), use_container_width=True, hide_index=True)
    st.caption("*Notă: Pragurile și proiecțiile reprezintă un cadru orientativ de analiză cantitativă, nu o garanție de randament sau recomandare financiară.*")

def render_urmareste():
    df_saved, sha = gh_get(FIS_URM)
    if not df_saved.empty and "Tiker" in df_saved.columns:
        df_saved["Tiker"] = df_saved["Tiker"].dropna().astype(str).str.strip()
        if "ISIN" not in df_saved.columns:
            df_saved["ISIN"] = "—"
        else:
            df_saved["ISIN"] = df_saved["ISIN"].fillna("—").astype(str).str.strip()
        lista_salvata = df_saved[["Tiker", "ISIN"]].to_dict("records")
    else:
        lista_salvata = list()

    c_in, c_add, c_del, c_ref = st.columns([3.2, 1.0, 1.1, 0.9])
    with c_in:
        nou_txt = st.text_input(
            "Adaugă ISIN sau tiker:",
            key="urm_input",
            label_visibility="collapsed",
            placeholder="Introdu ISIN (ex: US0378331005) sau tiker (ex: LYB, GLAD, RHM.DE)..."
        )
    with c_add:
        btn_add = st.button("➕ Adaugă", use_container_width=True)
    with c_del:
        sel_rows = st.session_state.get("tbl_urm_df", {}).get("selection", {}).get("rows", list())
        btn_del = st.button("🗑️ Șterge", use_container_width=True, disabled=(len(sel_rows) == 0))
    with c_ref:
        if st.button("🔄 Refresh", use_container_width=True, help="Reîmprospătează datele fundamentale (7 zile)"):
            _fundamente_7zile.clear()
            _date_finviz.clear()
            _date_tradingview.clear()
            _tehnic_15min.clear()
            _preturi_batch_1min.clear()
            st.session_state["urm_loaded_n"] = BATCH_SIZE
            st.rerun()

    if btn_add and nou_txt.strip():
        existente = {x["Tiker"] for x in lista_salvata}
        adaugate = list()
        for raw_item in nou_txt.split(","):
            if raw_item.strip():
                tk_res, isin_res = rezolva_tiker_si_isin(raw_item.strip())
                if tk_res not in existente:
                    lista_salvata.append({"Tiker": tk_res, "ISIN": isin_res})
                    existente.add(tk_res)
                    adaugate.append(f"{tk_res} ({isin_res})")
        if adaugate:
            if gh_save(FIS_URM, pd.DataFrame(lista_salvata), sha):
                gh_get.clear()
                st.session_state["urm_loaded_n"] = len(lista_salvata)
                st.success(f"✅ Adăugat în urmareste.csv: {', '.join(adaugate)}")
                st.rerun()
            else:
                st.error("❌ Eroare la salvarea în urmareste.csv pe GitHub.")
        else:
            st.info("ℹ️ Activul există deja în listă.")

    if lista_salvata:
        toate_tk = tuple(yf_sym(x["Tiker"]) for x in lista_salvata)
        preturi_live = _preturi_batch_1min(toate_tk)

        total_n = len(lista_salvata)
        loaded_n = min(total_n, max(BATCH_SIZE, st.session_state.get("urm_loaded_n", BATCH_SIZE)))

        modif_isin = False
        for row in lista_salvata[:loaded_n]:
            if not row.get("ISIN") or row["ISIN"] in ("—", "nan", "None"):
                _, isin_nou = rezolva_tiker_si_isin(row["Tiker"])
                if isin_nou != "—":
                    row["ISIN"] = isin_nou
                    modif_isin = True
        if modif_isin:
            gh_save(FIS_URM, pd.DataFrame(lista_salvata), sha)
            gh_get.clear()

        rezultate = list()
        for idx_r, row in enumerate(lista_salvata[:loaded_n]):
            sym_c = yf_sym(row["Tiker"])
            r = analiza_completa_10cap(sym_c, row.get("ISIN", "—"), preturi_live.get(sym_c, 0.0))
            if r:
                rezultate.append(r)
            if loaded_n < total_n and idx_r >= loaded_n - BATCH_SIZE:
                time.sleep(0.2)

        if rezultate:
            rezultate.sort(key=lambda x: x["Scor (0-100)"], reverse=True)
            cols_tabel = ["Tiker", "ISIN", "Companie", "Preț curent", "Mon.", "Scor (0-100)", "Concluzie", "P/E", "Divid. %", "Țintă 12L", "Potențial %", "RSI (14)"]
            df_res = pd.DataFrame([{k: x[k] for k in cols_tabel} for x in rezultate])

            if btn_del and sel_rows:
                de_sters = {df_res.iloc[i]["Tiker"] for i in sel_rows}
                lista_noua = [x for x in lista_salvata if yf_sym(x["Tiker"]) not in de_sters]
                if gh_save(FIS_URM, pd.DataFrame(lista_noua), sha):
                    gh_get.clear()
                    st.success(f"🗑️ Șters din urmareste.csv: {', '.join(de_sters)}")
                    st.rerun()
                else:
                    st.error("❌ Eroare la ștergerea din urmareste.csv.")

            if loaded_n < total_n:
                st.info(f"⏳ Încărcare eșalonată: **{loaded_n} / {total_n}** companii analizate (următorul lot de {BATCH_SIZE} se încarcă automat)...")
            else:
                st.caption("💡 Prețuri: **1 min** | Tehnic (RSI/SMA/MACD): **15 min** | Fundamente & Instituții: **7 zile** (cache). Selectează un rând pentru analiza în 10 capitole.")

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

        if loaded_n < total_n:
            st.session_state["urm_loaded_n"] = min(total_n, loaded_n + BATCH_SIZE)
            time.sleep(0.5)
            st.rerun()
    else:
        st.info("Lista `urmareste.csv` este goală. Introdu un **ISIN** (ex: `US0378331005`) sau un **Tiker** (ex: `LYB`) și apasă **➕ Adaugă**.")

    st.markdown("<hr style='border:none;border-top:1px solid #1e3a5f;margin:14px 0 8px 0;'>", unsafe_allow_html=True)
    st.markdown("##### 🏛️ Ultimele comunicate Rezerva Federală (Fed)")
    fed_list = stiri_fed(5)
    if fed_list:
        for s in fed_list:
            st.markdown(f"- **{s['Data']}** — [{s['Comunicat Fed']}]({s['Link']})")
