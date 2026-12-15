import re
import time
import feedparser
import pandas as pd
import requests
import streamlit as st
import yfinance as yf
from utils import gh_get, gh_save, yf_sym, calc_tehnic_baza, stil_tabel

FIS_URM = "urmareste.csv"
BATCH_SIZE = 6
ETF_SET = {"SXR8.DE", "SXRV.DE", "SPYD.DE", "FGEA.DE", "VGWE.DE", "COPX.L", "URNU.DE", "SGLD.L", "ISLN.L", "EGLN.L", "4GLD.DE", "VBTC.DE", "VETH.DE", "VT0P.DE"}
REIT_BDC_SET = {"O", "VICI", "ARE", "MPW", "GLAD", "MAIN", "ARCC", "STAG", "PLD", "AMT", "EQIX", "SPG", "WPC", "NNN", "ADC"}
USD_UK_SET = {"SGLD.L", "ISLN.L", "COPX.L", "EGLN.L"}

@st.cache_data(ttl=600)
def stiri_fed(limit: int = 5):
    try:
        u = "https://federalreserve.gov"
        feed = feedparser.parse(u)
        return [{"Data": e.get("published", "")[:16], "Comunicat Fed": e.get("title", ""), "Link": e.get("link", "")} for e in feed.entries[:limit]]
    except Exception:
        return list()

@st.cache_data(ttl=604800)
def _cauta_isin_openfigi(sym: str) -> str:
    try:
        base_tk = sym.split(".")[0].upper()
        exch_map = {".DE": "GY", ".L": "LN", ".PA": "FP", ".MC": "SM", ".MI": "IM", ".AS": "NA", ".SW": "SW"}
        exch = next((v for k, v in exch_map.items() if sym.upper().endswith(k)), "US")
        payload = [{"idType": "TICKER", "idValue": base_tk, "exchCode": exch}]
        r = requests.post("https://openfigi.com", json=payload, headers={"Content-Type": "application/json"}, timeout=6)
        if r.status_code == 200:
            data = r.json()
            if data and "data" in data[0] and data[0]["data"]:
                for item in data[0]["data"]:
                    if item.get("isin"):
                        return str(item["isin"]).upper()
    except Exception:
        pass
    return "—"

@st.cache_data(ttl=604800)
def rezolva_tiker_si_isin(query: str) -> tuple[str, str]:
    q = query.strip().upper()
    is_isin = bool(re.match(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$", q))
    hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    sym_out, isin_out = (q if is_isin else yf_sym(q)), (q if is_isin else "—")
    try:
        u = "https://yahoo.com"
        r = requests.get(u, params={"q": q, "quotesCount": 6, "newsCount": 0}, headers=hdr, timeout=8)
        if r.status_code == 200:
            quotes = r.json().get("quotes", list())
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
        try:
            isin_yf = getattr(yf.Ticker(sym_out), "isin", None)
            if isin_yf and str(isin_yf).strip() not in ("", "-", "None"):
                isin_out = str(isin_yf).strip().upper()
        except Exception:
            pass

    if isin_out == "—":
        isin_out = _cauta_isin_openfigi(sym_out)

    return sym_out, isin_out

@st.cache_data(ttl=60)
def _preturi_batch_1min(tikere_tuple: tuple) -> dict:
    if not tikere_tuple: return dict()
    out = dict()
    try:
        syms = list(tikere_tuple)
        data = yf.download(syms, period="5d", interval="1d", progress=False, group_by="ticker", threads=True)
        if data is None or data.empty: return out
        if len(syms) == 1:
            s = syms[0]
            if "Close" in data.columns:
                ser = data["Close"].dropna()
                if not ser.empty:
                    p = float(ser.iloc[-1])
                    if s.endswith(".L") and s not in USD_UK_SET and p > 100: p /= 100.0
                    out[s] = p
        else:
            for s in syms:
                try:
                    if s in data.columns.get_level_values(0):
                        ser = data[s]["Close"].dropna()
                        if not ser.empty:
                            p = float(ser.iloc[-1])
                            if s.endswith(".L") and s not in USD_UK_SET and p > 100: p /= 100.0
                            out[s] = p
                except Exception: pass
    except Exception: pass
    return out

@st.cache_data(ttl=604800)
def _date_finviz(sym: str) -> dict:
    if "." in sym: return dict()
    try:
        u = "https://finviz.com" + sym.upper()
        hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Referer": "https://finviz.com"}
        r = requests.get(u, headers=hdr, timeout=10)
        if r.status_code != 200: return dict()
        tds = re.findall(r"<td[^>]*>(.*?)</td>", r.text, re.S)
        tds_clean = [re.sub(r"<[^>]+>", "", x).strip() for x in tds]
        kv = {tds_clean[i]: tds_clean[i + 1] for i in range(len(tds_clean) - 1) if tds_clean[i] in ("P/E", "Forward P/E", "PEG", "P/S", "P/B", "Target Price", "Inst Own", "Dividend %", "Payout", "Recom")}
        def _f(key):
            try: return float(kv.get(key, "-").replace("%", "").replace(",", "").strip())
            except Exception: return 0.0
        out = {"pe": _f("P/E"), "f_pe": _f("Forward P/E"), "peg": _f("PEG"), "ps": _f("P/S"), "pb": _f("P/B"), "target_mean": _f("Target Price"), "inst_pct": _f("Inst Own"), "div_yield_pct": _f("Dividend %"), "payout": _f("Payout")}
        recom = _f("Recom")
        if recom > 0: out["rec_key"] = "STRONG_BUY" if recom <= 1.8 else ("BUY" if recom <= 2.6 else ("HOLD" if recom <= 3.4 else "SELL"))
        return out
    except Exception: return dict()

@st.cache_data(ttl=604800)
def _date_tradingview(sym: str) -> dict:
    try:
        s_up = sym.upper()
        if s_up.endswith(".DE"): tv_sym, scanner = f"XETR:{s_up[:-3]}", "germany"
        elif s_up.endswith(".L"): tv_sym, scanner = f"LSE:{s_up[:-2]}", "uk"
        elif s_up.endswith(".PA"): tv_sym, scanner = f"EURONEXT:{s_up[:-3]}", "france"
        elif s_up.endswith(".MC"): tv_sym, scanner = f"BME:{s_up[:-3]}", "spain"
        elif s_up.endswith(".MI"): tv_sym, scanner = f"MIL:{s_up[:-3]}", "italy"
        elif "." not in s_up: tv_sym, scanner = None, "america"
        else: return dict()

        cols = ["name", "description", "sector", "industry", "price_earnings_ttm", "price_earnings_forward_fy", "price_sales_ratio", "price_book_fq", "price_target_1y", "price_target_1y_delta", "Recommend.All", "dividends_yield_current", "dividend_payout_ratio_ttm"]
        u = f"https://tradingview.com{scanner}/scan"
        payload = {"symbols": {"tickers": [tv_sym]}, "columns": cols} if tv_sym else {"filter": [{"left": "name", "operation": "equal", "right": s_up}, {"left": "exchange", "operation": "in_range", "right": ["NYSE", "NASDAQ", "AMEX"]}], "columns": cols, "range": (0, 2)}
        r = requests.post(u, json=payload, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        if r.status_code != 200: return dict()
        data = r.json().get("data", list())
        if not data: return dict()
        d = data[0].get("d", list())
        if len(d) < len(cols): return dict()
        rec_val = d[10]
        rec_str = "N/A"
        if isinstance(rec_val, (int, float)): rec_str = "STRONG_BUY" if rec_val >= 0.5 else ("BUY" if rec_val >= 0.1 else ("HOLD" if rec_val > -0.1 else "SELL"))
        return {"nume": d[1] or "", "sector": d[2] or "", "industrie": d[3] or "", "pe": float(d[4] or 0.0), "f_pe": float(d[5] or 0.0), "ps": float(d[6] or 0.0), "pb": float(d[7] or 0.0), "target_mean": float(d[8] or 0.0), "rec_key": rec_str, "div_yield_pct": float(d[11] or 0.0), "payout": float(d[12] or 0.0)}
    except Exception: return dict()

@st.cache_data(ttl=604800)
def _fundamente_7zile(sym: str) -> dict:
    tk = yf.Ticker(sym)
    fv, tv = _date_finviz(sym), _date_tradingview(sym)
    try: inf = tk.info or {}
    except Exception: inf = {}

    if not tv.get("nume"): tv["nume"] = inf.get("longName") or inf.get("shortName") or sym
    if not tv.get("sector"): tv["sector"] = inf.get("sector") or ("ETF" if inf.get("quoteType") == "ETF" else "N/A")
    if not tv.get("industrie"): tv["industrie"] = inf.get("industry") or "N/A"
    if not fv.get("pe") and not tv.get("pe") and inf.get("trailingPE"): tv["pe"] = float(inf["trailingPE"])
    if not fv.get("f_pe") and not tv.get("f_pe") and inf.get("forwardPE"): tv["f_pe"] = float(inf["forwardPE"])
    if not fv.get("ps") and not tv.get("ps") and inf.get("priceToSalesTrailing12Months"): tv["ps"] = float(inf["priceToSalesTrailing12Months"])
    if not fv.get("pb") and not tv.get("pb") and inf.get("priceToBook"): tv["pb"] = float(inf["priceToBook"])
    if not fv.get("target_mean") and not tv.get("target_mean") and inf.get("targetMeanPrice"): tv["target_mean"] = float(inf["targetMeanPrice"])
    if not fv.get("div_yield_pct") and not tv.get("div_yield_pct") and inf.get("dividendYield"):
        dy = float(inf["dividendYield"])
        tv["div_yield_pct"] = dy if dy > 0.5 else dy * 100.0

    mcap = float(getattr(tk.fast_info, "market_cap", 0.0) or inf.get("marketCap") or 0.0)
    shares = float(getattr(tk.fast_info, "shares", 0.0) or inf.get("sharesOutstanding") or 0.0)
    cur_raw = str(getattr(tk.fast_info, "currency", "") or inf.get("currency") or "")

    inc, bs, cf = pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    if sym.upper() not in ETF_SET:
        try: inc = tk.financials if tk.financials is not None else pd.DataFrame()
        except Exception: pass
        try: bs = tk.balance_sheet if tk.balance_sheet is not None else pd.DataFrame()
        except Exception: pass
        try: cf = tk.cashflow if tk.cashflow is not None else pd.DataFrame()
        except Exception: pass

    def _val_fin(tbl, keys, col_idx=0):
        if tbl.empty or tbl.shape[1] <= col_idx: return 0.0
        for k in keys:
            if k in tbl.index:
                v = tbl.iloc[tbl.index.get_loc(k), col_idx]
                if pd.notna(v): return float(v)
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

    div_rate = float(inf.get("dividendRate") or 0.0)
    if div_rate == 0.0:
        try:
            divs_s = tk.dividends
            if divs_s is not None and not divs_s.empty:
                div_rate = float(divs_s[divs_s.index >= (divs_s.index.max() - pd.Timedelta(days=366))].sum())
        except Exception: pass

    return {"fv": fv, "tv": tv, "mcap": mcap, "shares": shares, "cur_raw": cur_raw, "rev_0": rev_0, "rev_1": rev_1, "net_0": net_0, "net_1": net_1, "op_inc_0": op_inc_0, "tot_debt": tot_debt, "tot_cash": tot_cash, "tot_eq": tot_eq, "fcf": fcf, "div_rate": div_rate}

@st.cache_data(ttl=900)
def _tehnic_15min(sym: str) -> dict:
    try:
        df = yf.Ticker(sym).history(period="2y")
        if df.empty or len(df) < 30: return dict()
        close, high, low = df["Close"].dropna(), df["High"].dropna(), df["Low"].dropna()
        if sym.endswith(".L") and sym.upper() not in USD_UK_SET and float(close.iloc[-1]) > 100:
            close /= 100.0; high /= 100.0; low /= 100.0
        teh = calc_tehnic_baza(close)
        teh["p_hist"] = teh["p"]
        teh["suport"] = float(low.tail(60).min())
        teh["rezistenta"] = float(high.tail(60).max())
        return teh
    except Exception: return dict()

def analiza_completa_10cap(raw_sym: str, isin_cod: str = "—", pret_live: float = 0.0):
    sym = yf_sym(raw_sym)
    try:
        teh = _tehnic_15min(sym)
        if not teh: return None
        fund = _fundamente_7zile(sym)

        p = pret_live if pret_live > 0 else teh["p_hist"]
        fv, tv = fund["fv"], fund["tv"]
        mcap = fund["mcap"]
        shares = fund["shares"] or (mcap / p if p > 0 and mcap > 0 else 0.0)

        is_gbp_pence = False
        if sym.upper() in USD_UK_SET:
            mon = "USD"
        else:
            mon = str(fund["cur_raw"] or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD")))
            if mon == "GBp" or sym.endswith(".L"):
                mon = "GBP"; is_gbp_pence = True

        nume = tv.get("nume") or sym
        sector = tv.get("sector") or "N/A"
        industrie = tv.get("industrie") or "N/A"

        rev_0, rev_1 = fund["rev_0"], fund["rev_1"]
        net_0, net_1 = fund["net_0"], fund["net_1"]
        op_inc_0, tot_debt, tot_cash, tot_eq, fcf = fund["op_inc_0"], fund["tot_debt"], fund["tot_cash"], fund["tot_eq"], fund["fcf"]

        rev_growth = ((rev_0 - rev_1) / abs(rev_1)) if rev_1 != 0 else 0.0
        earn_growth = ((net_0 - net_1) / abs(net_1)) if net_1 != 0 else 0.0
        profit_margin = (net_0 / rev_0) if rev_0 > 0 else 0.0
        op_margin = (op_inc_0 / rev_0) if rev_0 > 0 else 0.0
        de_ratio = ((tot_debt / tot_eq) * 100) if tot_eq > 0 else 0.0

        pe_calc = (mcap / net_0) if (mcap > 0 and net_0 > 0) else 0.0
        if is_gbp_pence and pe_calc > 200: pe_calc /= 100.0
        pe = float(fv.get("pe") or tv.get("pe") or pe_calc)
        f_pe = float(fv.get("f_pe") or tv.get("f_pe") or 0.0)
        ps = float(fv.get("ps") or tv.get("ps") or (mcap / rev_0 if (mcap > 0 and rev_0 > 0) else 0.0))
        pb = float(fv.get("pb") or tv.get("pb") or (mcap / tot_eq if (mcap > 0 and tot_eq > 0) else 0.0))
        peg = float(fv.get("peg") or (pe / (earn_growth * 100) if (pe > 0 and earn_growth > 0.01) else 0.0))

        target_mean = float(fv.get("target_mean") or tv.get("target_mean") or 0.0)
        if is_gbp_pence and target_mean > p * 20: target_mean /= 100.0
        upside = ((target_mean - p) / p * 100) if (target_mean > 0 and p > 0) else 0.0

        div_rate = fund["div_rate"]
        if is_gbp_pence and div_rate > p * 0.5: div_rate /= 100.0
        if div_rate > 0 and p > 0:
            div_yield_pct = (div_rate / p) * 100
        else:
            div_yield_pct = float(fv.get("div_yield_pct") or tv.get("div_yield_pct") or 0.0)
            if div_yield_pct > 0 and p > 0: div_rate = p * (div_yield_pct / 100.0)

        eps = (net_0 / shares) if (shares > 0 and net_0 > 0) else (p / pe if pe > 0 else 0.0)
        payout = float(fv.get("payout") or tv.get("payout") or ((div_rate / eps * 100) if (div_rate > 0 and eps > 0) else 0.0))

        sma50, sma200, ema200 = teh["sma50"], teh["sma200"], teh["ema200"]
        rsi, macd_val, macd_s = teh["rsi"], teh["macd"], teh["macd_sig"]
        suport_60d, rezistenta_60d = teh["suport"], teh["rezistenta"]

        inst_pct = float(fv.get("inst_pct") or 0.0)
        rec_key = fv.get("rec_key") or tv.get("rec_key") or "N/A"
        is_etf = sym.upper() in ETF_SET
        is_reit_bdc = (sym.split(".")[0].upper() in REIT_BDC_SET) or ("reit" in industrie.lower()) or ("real estate" in sector.lower())
        if is_etf:
            s_teh = 50.0 + (15.0 if p > sma50 else -15.0) + (15.0 if p > sma200 else -15.0) + (15.0 if rsi < 30 else (10.0 if 35 <= rsi <= 65 else 0.0)) + (10.0 if macd_val > macd_s else 0.0)
            scor_total = max(0, min(100, int(round(s_teh))))
            concluzie = "📦 ETF / ETC (Evaluare tehnică)"
            tabel_8 = [{"Indicator": "Tip activ", "Evaluare": "Fond / Marfă (Fără bilanț)"}, {"Indicator": "Momentum RSI / MACD", "Evaluare": f"RSI {rsi:.1f} | MACD {'Pozitiv' if macd_val > macd_s else 'Negativ'}"}]
            riscuri_txt = ["Activ de tip ETF/ETC — evaluat pe tendință și costuri, nu pe bilanț contabil"]
        else:
            s_fin = max(0.0, min(15.0, 7.5 + (3.5 if rev_growth > 0.05 else (-3.5 if rev_growth < 0 else 0.0)) + (4.0 if fcf > 0 else (-4.0 if not is_reit_bdc else 0.0))))
            s_prof = max(0.0, min(15.0, 7.5 + (4.0 if profit_margin > 0.15 else (2.0 if profit_margin > 0.05 else (-5.0 if profit_margin < 0 else 0.0))) + (3.5 if op_margin > 0.15 else 0.0)))
            s_dat = max(0.0, min(10.0, 5.0 + (4.0 if tot_cash > tot_debt > 0 else (-3.5 if de_ratio > (220 if is_reit_bdc else 150) else (-1.5 if de_ratio > (140 if is_reit_bdc else 80) else 2.0)))))
            s_div = 5.0 + (5.0 if div_yield_pct >= 3.0 else (3.0 if div_yield_pct >= 1.5 else (1.5 if div_yield_pct > 0 else 0.0)))
            if is_reit_bdc: s_div += (4.5 if 0 < payout <= 135 else (-2.5 if payout > 150 else 0.0))
            else: s_div += (5.0 if 0 < payout <= 70 else (-3.0 if (payout > 90 or (div_yield_pct > 0 and net_0 < 0)) else 0.0))
            s_div = max(0.0, min(15.0, s_div))

            s_eval = max(0.0, min(15.0, 7.5 + (4.0 if 0 < pe <= 16 else (1.5 if 16 < pe <= 25 else (-3.5 if pe > 35 else (-2.5 if net_0 < 0 else 0.0)))) + (3.5 if 0 < peg <= 1.5 else (-2.0 if peg > 2.5 else 0.0))))
            s_persp = max(0.0, min(10.0, 5.0 + (3.5 if upside >= 15 else (1.5 if upside > 0 else (-2.5 if upside < -5 else 0.0))) + (1.5 if rec_key in ("STRONG_BUY", "BUY") else 0.0)))
            s_teh = max(0.0, min(10.0, 5.0 + (1.5 if p > sma50 else -1.5) + (1.5 if p > sma200 else -1.5) + (1.5 if rsi < 30 else (1.0 if 35 <= rsi <= 65 else (-1.5 if rsi > 72 else 0.0))) + (1.0 if macd_val > macd_s else 0.0)))

            s_risc, riscuri_txt = 6.0, list()
            if de_ratio > (200 if is_reit_bdc else 120): s_risc -= 2.0; riscuri_txt.append("Grad ridicat de îndatorare")
            if rev_growth < 0: s_risc -= 2.0; riscuri_txt.append("Scădere a veniturilor față de anul anterior")
            if net_0 < 0: s_risc -= 1.5; riscuri_txt.append("Profit net negativ în ultimul exercițiu financiar")
            lim_pay = 140 if is_reit_bdc else 85
            if payout > lim_pay: s_risc -= 1.5; riscuri_txt.append(f"Payout Ratio ridicat (>{lim_pay}%)")
            if p < sma200: s_risc -= 1.0; riscuri_txt.append("Tendință descendentă pe termen lung (sub SMA 200)")
            if not riscuri_txt: riscuri_txt.append("Fără semnale majore de alertă financiară")
            s_risc = max(0.0, min(10.0, s_risc))

            scor_total = max(0, min(100, int(round(s_fin + s_prof + s_dat + s_div + s_eval + s_persp + s_teh + s_risc))))
            concluzie = "🟢 Companie foarte atractivă" if scor_total >= 80 else ("🟡 Companie bună" if scor_total >= 65 else ("🟠 Necesită atenție" if scor_total >= 50 else "🔴 Probleme / Risc ridicat"))
            _calif = lambda v, mx: f"Puternic ({v:.1f}/{mx:.0f})" if (v/mx) >= 0.75 else (f"Bun / Mediu ({v:.1f}/{mx:.0f})" if (v/mx) >= 0.5 else f"Slab ({v:.1f}/{mx:.0f})")
            tabel_8 = [
                {"Indicator": "1. Situație financiară", "Evaluare": _calif(s_fin, 15)}, {"Indicator": "2. Profitabilitate", "Evaluare": _calif(s_prof, 15)},
                {"Indicator": "3. Datorii", "Evaluare": _calif(s_dat, 10)}, {"Indicator": "4. Dividende", "Evaluare": _calif(s_div, 15)},
                {"Indicator": "5. Evaluare bursieră", "Evaluare": _calif(s_eval, 15)}, {"Indicator": "6. Perspective", "Evaluare": _calif(s_persp, 10)},
                {"Indicator": "7. Analiză tehnică", "Evaluare": _calif(s_teh, 10)}, {"Indicator": "8. Riscuri", "Evaluare": _calif(s_risc, 10)},
            ]

        cagr_est = max(0.04, min(0.15, (earn_growth if earn_growth > 0 else 0.06)))
        return {
            "Tiker": sym, "ISIN": isin_cod or "—", "Companie": nume,
            "Sector": f"{sector} ({industrie})" if sector != "N/A" else ("ETF / ETC" if is_etf else "N/A"),
            "Preț curent": round(p, 4 if p < 5 else 2), "Mon.": mon.upper(), "Scor (0-100)": scor_total, "Concluzie": concluzie,
            "P/E": round(pe, 2) if pe > 0 else None, "Divid. %": f"{div_yield_pct:.2f}%" if div_yield_pct > 0 else "0.00%",
            "Țintă 12L": round(target_mean, 2) if target_mean > 0 else None, "Potențial %": f"{upside:+.1f}%" if target_mean > 0 else "—", "RSI (14)": round(rsi, 1),
            "_detalii": {
                "tabel_8": tabel_8, "is_reit_bdc": is_reit_bdc, "rev_growth": rev_growth * 100, "profit_margin": profit_margin * 100, "op_margin": op_margin * 100,
                "fcf_mld": fcf / 1e9, "debt_mld": tot_debt / 1e9, "cash_mld": tot_cash / 1e9, "de_ratio": de_ratio, "net_neg": net_0 < 0,
                "pe": pe, "f_pe": f_pe, "ps": ps, "pb": pb, "peg": peg, "target_mean": target_mean, "div_rate": div_rate, "div_yield_pct": div_yield_pct, "payout": payout,
                "sma50": sma50, "sma200": sma200, "ema200": ema200, "macd": macd_val, "macd_sig": macd_s, "suport": suport_60d, "rezistenta": rezistenta_60d,
                "inst_pct": inst_pct, "rec_key": rec_key, "riscuri": riscuri_txt,
                "zona_acumulare_min": round(min(suport_60d, sma200 * 0.96), 2), "zona_acumulare_max": round(min(p, sma50), 2) if p > sma50 else round(p * 1.02, 2),
                "p_1y": round(target_mean if target_mean > 0 else p * (1 + cagr_est), 2), "p_3y": round(p * ((1 + cagr_est) ** 3), 2), "p_5y": round(p * ((1 + cagr_est) ** 5), 2),
            }
        }
    except Exception:
        return None

def _render_fisa_10_capitole(item: dict):
    d, mon = item["_detalii"], item["Mon."]
    st.markdown(f"#### 📋 Analiză în 10 capitole: {item['Companie']} (`{item['Tiker']}` | ISIN: `{item['ISIN']}`) — Scor: **{item['Scor (0-100)']}/100** ({item['Concluzie']})")
    t8_map = {x["Indicator"]: x["Evaluare"] for x in d["tabel_8"]}
    pe_txt = f"{d['pe']:.2f}" if d["pe"] > 0 else ("N/A (Pierdere)" if d["net_neg"] else "N/A")
    pay_txt = f"{d['payout']:.0f}%" if d["payout"] > 0 else ("N/A (profit negativ)" if (d["div_rate"] > 0 and d["net_neg"]) else "fără dividend")
    rand_5y = ((d["p_5y"] - item["Preț curent"]) / item["Preț curent"] * 100) if item["Preț curent"] > 0 else 0.0
    persp_txt = f"Țintă 12L: {d['target_mean']:.2f} {mon} ({item['Potențial %']}) | Proiecție 3a: {d['p_3y']:.2f} {mon} | 5a: {d['p_5y']:.2f} {mon}" if d["target_mean"] > 0 else f"Proiecție conservatoare 3a: {d['p_3y']:.2f} {mon} | 5a: {d['p_5y']:.2f} {mon}"

    cap_rows = [
        {"Capitol": "1. Situație financiară", "Status / Scor": t8_map.get("1. Situație financiară", "—"), "Analiză pe scurt": f"Venituri {d['rev_growth']:+.1f}% YoY | Marjă netă {d['profit_margin']:.1f}% | FCF {d['fcf_mld']:.2f} Mld {mon} | D/E {d['de_ratio']:.0f}%"},
        {"Capitol": "2. Evaluarea acțiunii", "Status / Scor": t8_map.get("5. Evaluare bursieră", "—"), "Analiză pe scurt": f"P/E: {pe_txt} | Forward P/E: {d['f_pe']:.2f} | PEG: {d['peg']:.2f} | P/S: {d['ps']:.2f} | P/B: {d['pb']:.2f}"},
        {"Capitol": "3. Dividende", "Status / Scor": t8_map.get("4. Dividende", "—"), "Analiză pe scurt": f"Dividend: {d['div_rate']:.2f} {mon}/an ({d['div_yield_pct']:.2f}%) | Payout: {pay_txt}"},
        {"Capitol": "4. Analiză tehnică", "Status / Scor": t8_map.get("7. Analiză tehnică", "—"), "Analiză pe scurt": f"Preț {item['Preț curent']} vs SMA50 {d['sma50']:.2f} / SMA200 {d['sma200']:.2f} | RSI {item['RSI (14)']} | Suport {d['suport']:.2f} / Rez. {d['rezistenta']:.2f}"},
        {"Capitol": "5. Management & Avantaj", "Status / Scor": t8_map.get("2. Profitabilitate", "—"), "Analiză pe scurt": f"Marjă op. {d['op_margin']:.1f}% | Cash {d['cash_mld']:.2f} Mld vs Datorii {d['debt_mld']:.2f} Mld {mon}"},
        {"Capitol": "6. Perspective creștere", "Status / Scor": t8_map.get("6. Perspective", "—"), "Analiză pe scurt": persp_txt},
        {"Capitol": "7. Analiza sectorului", "Status / Scor": "Sector", "Analiză pe scurt": f"{item['Sector']}"},
        {"Capitol": "8. Analiza instituțională", "Status / Scor": f"Consens: {d['rec_key']}", "Analiză pe scurt": f"Deținere inst.: {d['inst_pct']:.1f}% | Recomandare: {d['rec_key']}"},
        {"Capitol": "9. Riscuri identificate", "Status / Scor": t8_map.get("8. Riscuri", "—"), "Analiză pe scurt": " ; ".join(d["riscuri"])},
        {"Capitol": "10. Strategie (5+ ani)", "Status / Scor": "Pondere 3–5%", "Analiză pe scurt": f"Zonă acumulare: {d['zona_acumulare_min']:.2f}–{d['zona_acumulare_max']:.2f} {mon} | Potențial 5a: {rand_5y:+.0f}%"},
    ]
    st.dataframe(pd.DataFrame(cap_rows), use_container_width=True, hide_index=True)

def render_urmareste():
    df_saved, sha = gh_get(FIS_URM)
    if not df_saved.empty and "Tiker" in df_saved.columns:
        df_saved["Tiker"] = df_saved["Tiker"].dropna().astype(str).str.strip()
        df_saved["ISIN"] = df_saved["ISIN"].fillna("—").astype(str).str.strip() if "ISIN" in df_saved.columns else "—"
        lista_salvata = df_saved[["Tiker", "ISIN"]].to_dict("records")
    else:
        lista_salvata = list()

    c_in, c_add, c_del, c_ref = st.columns((3.2, 1.0, 1.1, 0.9))
    with c_in:
        nou_txt = st.text_input("Adaugă ISIN sau tiker:", key="urm_input", label_visibility="collapsed", placeholder="Introdu ISIN (ex: US0378331005) sau tiker (ex: LYB, GLAD, RHM.DE)...")
    with c_add:
        btn_add = st.button("➕ Adaugă", use_container_width=True)
    with c_del:
        sel_rows = st.session_state.get("tbl_urm_df", {}).get("selection", {}).get("rows", list())
        btn_del = st.button("🗑️ Șterge", use_container_width=True, disabled=(len(sel_rows) == 0))
    with c_ref:
        if st.button("🔄 Refresh", use_container_width=True):
            for fn in (_fundamente_7zile, _date_finviz, _date_tradingview, _tehnic_15min, _preturi_batch_1min, rezolva_tiker_si_isin, _cauta_isin_openfigi): fn.clear()
            st.session_state["urm_loaded_n"] = BATCH_SIZE
            st.rerun()

    if btn_add and nou_txt.strip():
        existente = {x["Tiker"] for x in lista_salvata}
        adaugate = list()
        for raw_item in nou_txt.split(","):
            if raw_item.strip():
                tk_res, isin_res = rezolva_tiker_si_isin(raw_item.strip())
                if tk_res not in existente:
                    lista_salvata.append({"Tiker": tk_res, "ISIN": isin_res}); existente.add(tk_res); adaugate.append(f"{tk_res} ({isin_res})")
        if adaugate and gh_save(FIS_URM, pd.DataFrame(lista_salvata), sha):
            gh_get.clear(); st.session_state["urm_loaded_n"] = len(lista_salvata); st.rerun()

    if lista_salvata:
        preturi_live = _preturi_batch_1min(tuple(yf_sym(x["Tiker"]) for x in lista_salvata))
        total_n = len(lista_salvata)
        loaded_n = min(total_n, max(BATCH_SIZE, st.session_state.get("urm_loaded_n", BATCH_SIZE)))

        rezultate = list()
        isin_actualizat = False
        for idx_r, row in enumerate(lista_salvata[:loaded_n]):
            sym_c = yf_sym(row["Tiker"])
            isin_curent = row.get("ISIN", "—")
            if not isin_curent or isin_curent in ("—", "None", "nan"):
                _, isin_nou = rezolva_tiker_si_isin(sym_c)
                if isin_nou and isin_nou != "—":
                    row["ISIN"] = isin_nou
                    isin_curent = isin_nou
                    isin_actualizat = True
            r = analiza_completa_10cap(sym_c, isin_curent, preturi_live.get(sym_c, 0.0))
            if r: rezultate.append(r)
            if loaded_n < total_n and idx_r >= loaded_n - BATCH_SIZE: time.sleep(0.2)

        if isin_actualizat:
            if gh_save(FIS_URM, pd.DataFrame(lista_salvata), sha):
                gh_get.clear()

        if rezultate:
            rezultate.sort(key=lambda x: x["Scor (0-100)"], reverse=True)
            cols_tabel = ["Tiker", "ISIN", "Companie", "Preț curent", "Mon.", "Scor (0-100)", "Concluzie", "P/E", "Divid. %", "Țintă 12L", "Potențial %", "RSI (14)"]
            df_res = pd.DataFrame([{k: x[k] for k in cols_tabel} for x in rezultate])

            if btn_del and sel_rows:
                de_sters = {df_res.iloc[i]["Tiker"] for i in sel_rows}
                lista_noua = [x for x in lista_salvata if yf_sym(x["Tiker"]) not in de_sters]
                if gh_save(FIS_URM, pd.DataFrame(lista_noua), sha):
                    gh_get.clear(); st.rerun()

            st.dataframe(stil_tabel(df_res), use_container_width=True, hide_index=True, on_select="rerun", selection_mode="single-row", key="tbl_urm_df")

            if len(sel_rows) > 0:
                idx_sel = sel_rows[0]
                if idx_sel < len(rezultate):
                    st.markdown("<hr style='border:none;border-top:1px solid #26436c;margin:14px 0;'>", unsafe_allow_html=True)
                    _render_fisa_10_capitole(rezultate[idx_sel])

        if loaded_n < total_n:
            st.session_state["urm_loaded_n"] = min(total_n, loaded_n + BATCH_SIZE)
            time.sleep(0.5); st.rerun()
    else:
        st.info("Lista `urmareste.csv` este goală. Introdu un **ISIN** sau un **Tiker** și apasă **➕ Adaugă**.")

    st.markdown("<hr style='border:none;border-top:1px solid #1e3a5f;margin:14px 0 8px 0;'>", unsafe_allow_html=True)
    st.markdown("##### 🏛️ Ultimele comunicate Rezerva Federală (Fed)")
    for s in stiri_fed(5):
        st.markdown(f"- **{s['Data']}** — [{s['Comunicat Fed']}]({s['Link']})")
