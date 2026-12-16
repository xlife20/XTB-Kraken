import re
from concurrent.futures import ThreadPoolExecutor
import feedparser
import pandas as pd
import requests
import streamlit as st
import yfinance as yf
from utils import gh_get, gh_save, yf_sym, calc_tehnic_baza, stil_tabel

FIS_URM = "urmareste.csv"
ETF_SET = {"SXR8.DE", "SXRV.DE", "SPYD.DE", "FGEA.DE", "VGWE.DE", "COPX.L", "URNU.DE", "SGLD.L", "ISLN.L", "EGLN.L", "4GLD.DE", "VBTC.DE", "VETH.DE", "VT0P.DE"}
REIT_BDC_SET = {"O", "VICI", "ARE", "MPW", "GLAD", "MAIN", "ARCC", "STAG", "PLD", "AMT", "EQIX", "SPG", "WPC", "NNN", "ADC"}
USD_UK_SET = {"SGLD.L", "ISLN.L", "COPX.L", "EGLN.L"}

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
                close = close / 100.0
                high = high / 100.0
                low = low / 100.0
            teh = calc_tehnic_baza(close)
            teh["p_hist"] = teh["p"]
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

@st.cache_data(ttl=604800)
def _date_finviz(sym: str) -> dict:
    if "." in sym:
        return {}
    try:
        u = "https://" + ".".join(["finviz", "com"]) + "/quote.ashx?t=" + sym.upper()
        hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Referer": "https://" + ".".join(["finviz", "com"])}
        r = requests.get(u, headers=hdr, timeout=7)
        if r.status_code != 200:
            return {}
        tds = re.findall(r"<td[^>]*>(.*?)</td>", r.text, re.S)
        tds_clean = [re.sub(r"<[^>]+>", "", x).strip() for x in tds]
        kv = {tds_clean[i]: tds_clean[i + 1] for i in range(len(tds_clean) - 1) if tds_clean[i] in ("P/E", "Forward P/E", "PEG", "P/S", "P/B", "Target Price", "Inst Own", "Dividend %", "Payout", "Recom")}

        def _f(key):
            try:
                return float(kv.get(key, "-").replace("%", "").replace(",", "").strip())
            except Exception:
                return 0.0

        out = {
            "pe": _f("P/E"), "f_pe": _f("Forward P/E"), "peg": _f("PEG"), "ps": _f("P/S"), "pb": _f("P/B"),
            "target_mean": _f("Target Price"), "inst_pct": _f("Inst Own"), "div_yield_pct": _f("Dividend %"), "payout": _f("Payout")
        }
        recom = _f("Recom")
        if recom > 0:
            out["rec_key"] = "STRONG_BUY" if recom <= 1.8 else ("BUY" if recom <= 2.6 else ("HOLD" if recom <= 3.4 else "SELL"))
        return out
    except Exception:
        return {}

@st.cache_data(ttl=604800)
def _date_tradingview(sym: str) -> dict:
    try:
        s_up = sym.upper()
        if s_up.endswith(".DE"):
            tickers, scanner = [f"XETR:{s_up[:-3]}"], "germany"
        elif s_up.endswith(".L"):
            tickers, scanner = [f"LSE:{s_up[:-2]}"], "uk"
        elif s_up.endswith(".PA"):
            tickers, scanner = [f"EURONEXT:{s_up[:-3]}"], "france"
        elif s_up.endswith(".MC"):
            tickers, scanner = [f"BME:{s_up[:-3]}"], "spain"
        elif s_up.endswith(".MI"):
            tickers, scanner = [f"MIL:{s_up[:-3]}"], "italy"
        elif "." not in s_up:
            tickers, scanner = [f"NYSE:{s_up}", f"NASDAQ:{s_up}", f"AMEX:{s_up}"], "america"
        else:
            return {}

        cols = ["name", "description", "sector", "industry", "price_earnings_ttm", "price_earnings_forward_fy", "price_sales_ratio", "price_book_fq", "price_target_average", "Recommend.All", "dividends_yield_current", "dividend_payout_ratio_ttm"]
        u = "https://" + ".".join(["scanner", "tradingview", "com"]) + f"/{scanner}/scan"
        r = requests.post(u, json={"symbols": {"tickers": tickers}, "columns": cols}, headers={"User-Agent": "Mozilla/5.0"}, timeout=7)
        if r.status_code != 200:
            return {}
        data = r.json().get("data", [])
        if not data:
            return {}
        d = data[0].get("d", [])
        if len(d) < len(cols):
            return {}
        rec_val = d[9]
        rec_str = "N/A"
        if isinstance(rec_val, (int, float)):
            rec_str = "STRONG_BUY" if rec_val >= 0.5 else ("BUY" if rec_val >= 0.1 else ("HOLD" if rec_val > -0.1 else "SELL"))
        return {
            "nume": d[1] or "", "sector": d[2] or "", "industrie": d[3] or "",
            "pe": float(d[4] or 0.0), "f_pe": float(d[5] or 0.0), "ps": float(d[6] or 0.0), "pb": float(d[7] or 0.0),
            "target_mean": float(d[8] or 0.0), "rec_key": rec_str, "div_yield_pct": float(d[10] or 0.0), "payout": float(d[11] or 0.0)
        }
    except Exception:
        return {}

@st.cache_data(ttl=604800)
def _fundamente_rapide_7zile(sym: str) -> dict:
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_fv = ex.submit(_date_finviz, sym)
        f_tv = ex.submit(_date_tradingview, sym)
        fv, tv = f_fv.result(), f_tv.result()

    cur_raw = ""
    if not tv:
        try:
            cur_raw = str(getattr(yf.Ticker(sym).fast_info, "currency", "") or "")
        except Exception:
            pass
    return {"fv": fv, "tv": tv, "cur_raw": cur_raw}

@st.cache_data(ttl=604800)
def _bilant_detaliat_7zile(sym: str) -> dict:
    if sym.upper() in ETF_SET:
        return {}
    tk = yf.Ticker(sym)
    mcap = float(getattr(tk.fast_info, "market_cap", 0.0) or 0.0)
    shares = float(getattr(tk.fast_info, "shares", 0.0) or 0.0)

    def _get_df(attr):
        try:
            val = getattr(tk, attr)
            return val if val is not None else pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    with ThreadPoolExecutor(max_workers=3) as ex:
        f_inc = ex.submit(_get_df, "financials")
        f_bs = ex.submit(_get_df, "balance_sheet")
        f_cf = ex.submit(_get_df, "cashflow")
        inc, bs, cf = f_inc.result(), f_bs.result(), f_cf.result()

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

    return {
        "mcap": mcap, "shares": shares, "rev_0": rev_0, "rev_1": rev_1,
        "net_0": net_0, "net_1": net_1, "op_inc_0": op_inc_0,
        "tot_debt": tot_debt, "tot_cash": tot_cash, "tot_eq": tot_eq, "fcf": fcf
    }

def analiza_rapida_tabel(raw_sym: str, isin_cod: str, teh: dict):
    sym = yf_sym(raw_sym)
    if not teh:
        return None
    fund = _fundamente_rapide_7zile(sym)
    p = teh["p_hist"]
    fv, tv = fund["fv"], fund["tv"]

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

    pe = float(fv.get("pe") or tv.get("pe") or 0.0)
    f_pe = float(fv.get("f_pe") or tv.get("f_pe") or 0.0)
    ps = float(fv.get("ps") or tv.get("ps") or 0.0)
    pb = float(fv.get("pb") or tv.get("pb") or 0.0)
    peg = float(fv.get("peg") or 0.0)

    target_mean = float(fv.get("target_mean") or tv.get("target_mean") or 0.0)
    if is_gbp_pence and target_mean > p * 20:
        target_mean /= 100.0
    upside = ((target_mean - p) / p * 100) if (target_mean > 0 and p > 0) else 0.0

    div_yield_pct = float(fv.get("div_yield_pct") or tv.get("div_yield_pct") or 0.0)
    div_rate = (p * (div_yield_pct / 100.0)) if (div_yield_pct > 0 and p > 0) else 0.0
    payout = float(fv.get("payout") or tv.get("payout") or 0.0)

    sma50, sma200 = teh["sma50"], teh["sma200"]
    rsi, macd_val, macd_s = teh["rsi"], teh["macd"], teh["macd_sig"]
    inst_pct = float(fv.get("inst_pct") or 0.0)
    rec_key = fv.get("rec_key") or tv.get("rec_key") or "N/A"
    is_etf = sym.upper() in ETF_SET
    is_reit_bdc = (sym.split(".")[0].upper() in REIT_BDC_SET) or ("reit" in industrie.lower()) or ("real estate" in sector.lower())

    if is_etf:
        s_teh = 50.0 + (15.0 if p > sma50 else -15.0) + (15.0 if p > sma200 else -15.0) + (15.0 if rsi < 30 else (10.0 if 35 <= rsi <= 65 else 0.0)) + (10.0 if macd_val > macd_s else 0.0)
        scor_total = max(0, min(100, int(round(s_teh))))
        concluzie = "📦 ETF / ETC (Evaluare tehnică)"
    else:
        s_div = 10.0 + (10.0 if div_yield_pct >= 3.0 else (6.0 if div_yield_pct >= 1.5 else (3.0 if div_yield_pct > 0 else 0.0)))
        if is_reit_bdc:
            s_div += (8.0 if 0 < payout <= 135 else (-5.0 if payout > 150 else 0.0))
        else:
            s_div += (10.0 if 0 < payout <= 70 else (-6.0 if payout > 90 else 0.0))
        s_div = max(0.0, min(25.0, s_div))

        s_eval = max(0.0, min(30.0, 15.0 + (8.0 if 0 < pe <= 16 else (3.0 if 16 < pe <= 25 else (-7.0 if pe > 35 else 0.0))) + (7.0 if 0 < peg <= 1.5 else (-4.0 if peg > 2.5 else 0.0))))
        s_persp = max(0.0, min(25.0, 12.0 + (8.0 if upside >= 15 else (4.0 if upside > 0 else (-6.0 if upside < -5 else 0.0))) + (5.0 if rec_key in ("STRONG_BUY", "BUY") else 0.0)))
        s_teh = max(0.0, min(20.0, 10.0 + (3.0 if p > sma50 else -3.0) + (3.0 if p > sma200 else -3.0) + (3.0 if rsi < 30 else (2.0 if 35 <= rsi <= 65 else (-3.0 if rsi > 72 else 0.0))) + (1.0 if macd_val > macd_s else 0.0)))

        scor_total = max(0, min(100, int(round(s_div + s_eval + s_persp + s_teh))))
        concluzie = "🟢 Companie foarte atractivă" if scor_total >= 80 else ("🟡 Companie bună" if scor_total >= 65 else ("🟠 Necesită atenție" if scor_total >= 50 else "🔴 Probleme / Risc ridicat"))

    return {
        "Tiker": sym, "ISIN": isin_cod or "—", "Companie": nume,
        "Sector": f"{sector} ({industrie})" if sector != "N/A" else ("ETF / ETC" if is_etf else "N/A"),
        "Preț curent": round(p, 4 if p < 5 else 2), "Mon.": mon.upper(), "Scor (0-100)": scor_total, "Concluzie": concluzie,
        "P/E": round(pe, 2) if pe > 0 else None, "Divid. %": f"{div_yield_pct:.2f}%" if div_yield_pct > 0 else "0.00%",
        "Țintă 12L": round(target_mean, 2) if target_mean > 0 else None, "Potențial %": f"{upside:+.1f}%" if target_mean > 0 else "—", "RSI (14)": round(rsi, 1),
        "_raw": {
            "teh": teh, "pe": pe, "f_pe": f_pe, "ps": ps, "pb": pb, "peg": peg, "target_mean": target_mean,
            "div_rate": div_rate, "div_yield_pct": div_yield_pct, "payout": payout, "inst_pct": inst_pct,
            "rec_key": rec_key, "is_etf": is_etf, "is_reit_bdc": is_reit_bdc
        }
    }

def _render_fisa_10_capitole(item: dict):
    sym, mon, raw = item["Tiker"], item["Mon."], item["_raw"]
    teh = raw["teh"]
    bil = _bilant_detaliat_7zile(sym)

    rev_0, rev_1 = bil.get("rev_0", 0.0), bil.get("rev_1", 0.0)
    net_0, net_1 = bil.get("net_0", 0.0), bil.get("net_1", 0.0)
    op_inc_0, tot_debt, tot_cash, tot_eq, fcf = bil.get("op_inc_0", 0.0), bil.get("tot_debt", 0.0), bil.get("tot_cash", 0.0), bil.get("tot_eq", 0.0), bil.get("fcf", 0.0)

    rev_growth = ((rev_0 - rev_1) / abs(rev_1) * 100) if rev_1 != 0 else 0.0
    earn_growth = ((net_0 - net_1) / abs(net_1)) if net_1 != 0 else 0.0
    profit_margin = (net_0 / rev_0 * 100) if rev_0 > 0 else 0.0
    op_margin = (op_inc_0 / rev_0 * 100) if rev_0 > 0 else 0.0
    de_ratio = ((tot_debt / tot_eq) * 100) if tot_eq > 0 else 0.0

    riscuri_txt = []
    if de_ratio > (200 if raw["is_reit_bdc"] else 120):
        riscuri_txt.append("Grad ridicat de îndatorare")
    if rev_growth < 0:
        riscuri_txt.append("Scădere a veniturilor față de anul anterior")
    if net_0 < 0:
        riscuri_txt.append("Profit net negativ în ultimul exercițiu financiar")
    lim_pay = 140 if raw["is_reit_bdc"] else 85
    if raw["payout"] > lim_pay:
        riscuri_txt.append(f"Payout Ratio ridicat (>{lim_pay}%)")
    if item["Preț curent"] < teh["sma200"]:
        riscuri_txt.append("Tendință descendentă pe termen lung (sub SMA 200)")
    if not riscuri_txt:
        riscuri_txt.append("Fără semnale majore de alertă financiară")

    cagr_est = max(0.04, min(0.15, (earn_growth if earn_growth > 0 else 0.06)))
    p_3y = round(item["Preț curent"] * ((1 + cagr_est) ** 3), 2)
    p_5y = round(item["Preț curent"] * ((1 + cagr_est) ** 5), 2)
    rand_5y = ((p_5y - item["Preț curent"]) / item["Preț curent"] * 100) if item["Preț curent"] > 0 else 0.0
    z_min = round(min(teh["suport"], teh["sma200"] * 0.96), 2)
    z_max = round(min(item["Preț curent"], teh["sma50"]), 2) if item["Preț curent"] > teh["sma50"] else round(item["Preț curent"] * 1.02, 2)

    st.markdown(f"#### 📋 Analiză în 10 capitole: {item['Companie']} (`{sym}` | ISIN: `{item['ISIN']}`) — Scor: **{item['Scor (0-100)']}/100** ({item['Concluzie']})")
    pe_txt = f"{raw['pe']:.2f}" if raw["pe"] > 0 else ("N/A (Pierdere)" if net_0 < 0 else "N/A")
    pay_txt = f"{raw['payout']:.0f}%" if raw["payout"] > 0 else ("N/A (profit negativ)" if (raw["div_rate"] > 0 and net_0 < 0) else "fără dividend")
    persp_txt = f"Țintă 12L: {raw['target_mean']:.2f} {mon} ({item['Potențial %']}) | Proiecție 3a: {p_3y:.2f} {mon} | 5a: {p_5y:.2f} {mon}" if raw["target_mean"] > 0 else f"Proiecție conservatoare 3a: {p_3y:.2f} {mon} | 5a: {p_5y:.2f} {mon}"

    cap_rows = [
        {"Capitol": "1. Situație financiară", "Status / Scor": "Bilanț", "Analiză pe scurt": f"Venituri {rev_growth:+.1f}% YoY | Marjă netă {profit_margin:.1f}% | FCF {fcf/1e9:.2f} Mld {mon} | D/E {de_ratio:.0f}%"},
        {"Capitol": "2. Evaluarea acțiunii", "Status / Scor": "Multipli", "Analiză pe scurt": f"P/E: {pe_txt} | Forward P/E: {raw['f_pe']:.2f} | PEG: {raw['peg']:.2f} | P/S: {raw['ps']:.2f} | P/B: {raw['pb']:.2f}"},
        {"Capitol": "3. Dividende", "Status / Scor": f"{raw['div_yield_pct']:.2f}%", "Analiză pe scurt": f"Dividend: {raw['div_rate']:.2f} {mon}/an ({raw['div_yield_pct']:.2f}%) | Payout: {pay_txt}"},
        {"Capitol": "4. Analiză tehnică", "Status / Scor": f"RSI {item['RSI (14)']}", "Analiză pe scurt": f"Preț {item['Preț curent']} vs SMA50 {teh['sma50']:.2f} / SMA200 {teh['sma200']:.2f} | Suport {teh['suport']:.2f} / Rez. {teh['rezistenta']:.2f}"},
        {"Capitol": "5. Management & Avantaj", "Status / Scor": f"Marjă {op_margin:.1f}%", "Analiză pe scurt": f"Marjă op. {op_margin:.1f}% | Cash {tot_cash/1e9:.2f} Mld vs Datorii {tot_debt/1e9:.2f} Mld {mon}"},
        {"Capitol": "6. Perspective creștere", "Status / Scor": item["Potențial %"], "Analiză pe scurt": persp_txt},
        {"Capitol": "7. Analiza sectorului", "Status / Scor": "Sector", "Analiză pe scurt": f"{item['Sector']}"},
        {"Capitol": "8. Analiza instituțională", "Status / Scor": raw["rec_key"], "Analiză pe scurt": f"Deținere inst.: {raw['inst_pct']:.1f}% | Recomandare: {raw['rec_key']}"},
        {"Capitol": "9. Riscuri identificate", "Status / Scor": "Alerte", "Analiză pe scurt": " ; ".join(riscuri_txt)},
        {"Capitol": "10. Strategie (5+ ani)", "Status / Scor": "Pondere 3–5%", "Analiză pe scurt": f"Zonă acumulare: {z_min:.2f}–{z_max:.2f} {mon} | Potențial 5a: {rand_5y:+.0f}%"},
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
            for fn in (gh_get, _fundamente_rapide_7zile, _bilant_detaliat_7zile, _date_finviz, _date_tradingview, _istoric_batch_2y, rezolva_tiker_si_isin):
                fn.clear()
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
            return analiza_rapida_tabel(sym_c, row.get("ISIN", "—"), teh_map.get(sym_c))

        with ThreadPoolExecutor(max_workers=12) as ex:
            rezultate = [r for r in ex.map(_proc_row, lista_salvata) if r is not None]

        if rezultate:
            rezultate.sort(key=lambda x: x["Scor (0-100)"], reverse=True)
            cols_tabel = ["Tiker", "ISIN", "Companie", "Preț curent", "Mon.", "Scor (0-100)", "Concluzie", "P/E", "Divid. %", "Țintă 12L", "Potențial %", "RSI (14)"]
            df_res = pd.DataFrame([{k: x[k] for k in cols_tabel} for x in rezultate])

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
