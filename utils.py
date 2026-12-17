import base64, hashlib, io, re
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd, requests, streamlit as st, yfinance as yf

URL = f"https://{'.'.join(['api', 'github', 'com'])}/repos/{st.secrets.get('GITHUB_REPO', 'xlife20/XTB-Kraken')}/contents/"
HDR = {"Authorization": f"token {st.secrets.get('GITHUB_TOKEN', '')}", "Accept": "application/vnd.github.v3+json"}
LUNI = {1:"Ian",2:"Feb",3:"Mar",4:"Apr",5:"Mai",6:"Iun",7:"Iul",8:"Aug",9:"Sep",10:"Oct",11:"Noi",12:"Dec"}
USD_UK_SET = {"SGLD.L", "ISLN.L", "COPX.L", "EGLN.L"}
ETF_SET_UNIV = {"SXR8.DE", "SXRV.DE", "SPYD.DE", "FGEA.DE", "VGWE.DE", "COPX.L", "URNU.DE", "SGLD.L", "ISLN.L", "EGLN.L", "4GLD.DE", "VBTC.DE", "VETH.DE", "VT0P.DE", "LYP6.DE"}
REIT_BDC_UNIV = {"O", "VICI", "ARE", "MPW", "GLAD", "MAIN", "ARCC", "STAG", "PLD", "AMT", "EQIX", "SPG", "WPC", "NNN", "ADC"}

@st.cache_data(ttl=300)
def gh_get(f):
    r = requests.get(URL + f, headers=HDR)
    return (pd.read_csv(io.StringIO(base64.b64decode(r.json()["content"]).decode())), r.json()["sha"]) if r.status_code == 200 else (pd.DataFrame(), None)

def gh_save(f, df, sha=None):
    p = {"message": f"Update {f}", "content": base64.b64encode(df.to_csv(index=False).encode()).decode()}
    if sha: p["sha"] = sha
    return requests.put(URL + f, json=p, headers=HDR).status_code in (200, 201)

def num(s):
    return pd.to_numeric(s.astype(str).str.replace(",", "."), errors="coerce").fillna(0.0)

def fmt_dt(raw):
    p = pd.to_datetime(str(raw), errors="coerce")
    return (p.strftime("%Y-%m-%d %H:%M"), f"{p.day:02d} {LUNI[p.month]} {p.year}") if pd.notna(p) else (str(raw), str(raw)[:10])

def amp(df, tip):
    if tip == "XTB Open": ks = ["_cont", "Instrument/Position", "Position", "Position ID", "Ticker"]
    elif tip == "XTB Cash": ks = ["_cont", "ID", "Time", "Type", "Amount"]
    else: ks = ["_cont", "Position ID", "ID", "Ticker", "Symbol", "Type", "Volume", "Open Price", "Open Time (UTC)", "Time", "Amount", "txid"]
    cs = [c for c in ks if c in df.columns] or [c for c in df.columns if not str(c).startswith("_")]
    return [hashlib.md5(f"{tip}|{'|'.join(x.strip() for x in r)}".encode()).hexdigest() for r in df[cs].fillna("").astype(str).values.tolist()]

def cur_xtb(df):
    if df.empty or "_tip_raport" not in df.columns: return df
    out = list()
    for tip, g in df.groupby("_tip_raport", sort=False):
        g = g.copy()
        if tip == "XTB Open":
            dts = [c for c in g.columns if "open time" in str(c).lower()]
            if dts: g = g[pd.concat([g[c].notna() & g[c].astype(str).str.strip().ne("") & g[c].astype(str).str.lower().ne("nan") for c in dts], axis=1).any(axis=1)]
        if not g.empty:
            g["_k"] = amp(g, tip)
            out.append(g.drop_duplicates("_k", keep="last").drop(columns=["_k"]))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=df.columns)

def prep_kr(df):
    if df.empty: return df
    df = df.drop_duplicates("txid", keep="last").copy() if "txid" in df.columns else df.copy()
    df["amt"] = num(df["amount"]); df["fee_n"] = num(df["fee"]) if "fee" in df.columns else 0.0
    df["mon"] = df["asset"].astype(str).str.upper().str.strip().str.replace(".F","",regex=False).str.replace(".S","",regex=False).replace({"XXBT":"BTC","XBT":"BTC","XETH":"ETH","XXRP":"XRP","ZEUR":"EUR"})
    return df

@st.cache_data(ttl=300)
def get_xtb_curat():
    raw_x, _ = gh_get("date_xtb.csv")
    return cur_xtb(raw_x)

@st.cache_data(ttl=300)
def get_kraken_curat():
    raw_k, _ = gh_get("date_kraken.csv")
    return prep_kr(raw_k)

def yf_sym(s):
    s = str(s).strip().upper()
    for k, v in {".US":"",".UK":".L",".ES":".MC",".IT":".MI",".FR":".PA",".NL":".AS",".CH":".SW",".PL":".WA"}.items():
        if s.endswith(k): return s[:-len(k)] + v
    return s

def calc_tehnic_baza(close: pd.Series, high: pd.Series = None, low: pd.Series = None) -> dict:
    p = float(close.iloc[-1])
    sma50 = float(close.rolling(50).mean().iloc[-1]) if len(close) >= 50 else p
    sma200 = float(close.rolling(200).mean().iloc[-1]) if len(close) >= 200 else sma50
    ema200 = float(close.ewm(span=200, adjust=False).mean().iloc[-1])
    d = close.diff()
    rs = d.clip(lower=0).ewm(alpha=1/14, min_periods=14).mean() / (-d.clip(upper=0)).ewm(alpha=1/14, min_periods=14).mean()
    rsi = round(float((100 - 100 / (1 + rs)).iloc[-1]), 1) if len(close) >= 15 else 50.0
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    macd_sig = macd.ewm(span=9, adjust=False).mean()
    m_val, m_s = float(macd.iloc[-1]), float(macd_sig.iloc[-1])

    sma50_pct = f"{((p - sma50) / sma50 * 100):+.2f}%" if len(close) >= 50 and sma50 > 0 else "—"
    sma_pct = f"{((p - sma200) / sma200 * 100):+.2f}%" if len(close) >= 200 and sma200 > 0 else ""

    h_ser = high if (high is not None and not high.empty) else close
    l_ser = low if (low is not None and not low.empty) else close
    prev_c = close.shift(1)
    tr = pd.concat([(h_ser - l_ser), (h_ser - prev_c).abs(), (l_ser - prev_c).abs()], axis=1).max(axis=1)
    atr_val = float(tr.rolling(14).mean().iloc[-1]) if len(close) >= 15 else float(tr.mean())
    atr_pct = f"{(atr_val / p * 100):.2f}%" if p > 0 and pd.notna(atr_val) else "—"

    lo_52 = float(l_ser.tail(252).min())
    hi_52 = float(h_ser.tail(252).max())
    pos_52 = f"{((p - lo_52) / (hi_52 - lo_52) * 100):.0f}%" if hi_52 > lo_52 else "50%"

    roll_max = close.cummax()
    mdd_pct = round(float(((close - roll_max) / roll_max).min() * 100), 1)
    rets = close.tail(252).pct_change().dropna()
    sharpe = round(float(((rets.mean() * 252 - 0.03) / (rets.std() * np.sqrt(252)))), 2) if (len(rets) > 30 and rets.std() > 0) else 0.0
    ret_3m = round(float((p - float(close.iloc[-63])) / float(close.iloc[-63]) * 100), 1) if len(close) >= 63 else 0.0

    return {
        "p": p, "sma50": sma50, "sma200": sma200, "ema200": ema200,
        "rsi": rsi, "sma50_pct": sma50_pct, "sma_pct": sma_pct,
        "macd": m_val, "macd_sig": m_s,
        "macd_txt": "🟢 Pozitiv" if m_val > m_s else "🔴 Negativ",
        "atr_pct": atr_pct, "pos_52": pos_52,
        "mdd_pct": mdd_pct, "sharpe": sharpe, "ret_3m": ret_3m
    }
@st.cache_data(ttl=300)
def fx_live():
    c = {"EUR": 1.0, "USD": 0.92, "GBP": 1.17, "CHF": 1.06, "PLN": 0.23}
    monede = ["USD", "GBP", "CHF", "PLN", "DKK", "SEK"]
    tickers = [f"EUR{m}=X" for m in monede]
    try:
        data = yf.download(tickers, period="2d", interval="1d", progress=False, group_by="ticker", threads=True)
        if data is not None and not data.empty:
            lvl0 = set(data.columns.get_level_values(0))
            for m, tk in zip(monede, tickers):
                try:
                    if tk in lvl0:
                        ser = data[tk]["Close"].dropna()
                        if not ser.empty and float(ser.iloc[-1]) > 0:
                            c[m] = 1.0 / float(ser.iloc[-1])
                except Exception:
                    pass
    except Exception:
        pass
    return c

@st.cache_data(ttl=3600)
def fx_ist(m, dt_s):
    m = m.upper().strip()
    if m == "EUR": return 1.0
    try:
        dt = pd.to_datetime(dt_s)
        d = yf.Ticker(f"EUR{m}=X").history(start=(dt - pd.Timedelta(days=4)).strftime("%Y-%m-%d"), end=(dt + pd.Timedelta(days=2)).strftime("%Y-%m-%d"))["Close"]
        if not d.empty and float(d.iloc[-1]) > 0: return 1.0 / float(d.iloc[-1])
    except Exception: pass
    return {"USD": 0.92, "GBP": 1.17, "CHF": 1.06, "PLN": 0.23}.get(m, 1.0)

@st.cache_data(ttl=86400)
def _meta_simbol_24h(sym: str) -> dict:
    try:
        tk = yf.Ticker(sym)
        inf = tk.info or {}
        return {
            "nume": inf.get("longName") or inf.get("shortName") or sym,
            "sec": inf.get("sector") or ("ETF" if inf.get("quoteType") == "ETF" else "Acțiuni"),
            "mon": str(inf.get("currency") or ""),
            "div": float(inf.get("dividendRate") or 0.0),
        }
    except Exception:
        return {"nume": sym, "sec": "Acțiuni", "mon": "", "div": 0.0}

@st.cache_data(ttl=300)
def _istoric_batch_1y(syms_tuple: tuple) -> dict:
    if not syms_tuple:
        return {}
    out = {}
    syms = list(syms_tuple)
    try:
        data = yf.download(syms, period="1y", interval="1d", progress=False, group_by="ticker", threads=True)
        if data is None or data.empty:
            return out
        if len(syms) == 1:
            s = syms[0]
            if "Close" in data.columns:
                df_c = data[["Close", "High", "Low"]].dropna()
                if not df_c.empty:
                    out[s] = df_c
        else:
            lvl0 = set(data.columns.get_level_values(0))
            for s in syms:
                if s in lvl0 and "Close" in data[s].columns:
                    df_c = data[s][["Close", "High", "Low"]].dropna()
                    if not df_c.empty:
                        out[s] = df_c
    except Exception:
        pass
    return out

def preload_info_live(syms_list: list) -> dict:
    unice = tuple(sorted({yf_sym(s) for s in syms_list if s}))
    if not unice:
        return {}
    hist_map = _istoric_batch_1y(unice)
    with ThreadPoolExecutor(max_workers=4) as ex:
        metas = dict(zip(unice, ex.map(_meta_simbol_24h, unice)))

    rez = {}
    for sym in unice:
        df_c = hist_map.get(sym)
        if df_c is None or df_c.empty:
            continue
        cl, hi, lo = df_c["Close"], df_c["High"], df_c["Low"]
        p = float(cl.iloc[-1])
        meta = metas.get(sym, {"nume": sym, "sec": "Acțiuni", "mon": "", "div": 0.0})
        if sym.upper() in USD_UK_SET:
            m = "USD"
        else:
            m = meta["mon"] or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD"))
            if m == "GBp" or (sym.endswith(".L") and p > 100):
                p /= 100.0
                cl, hi, lo = cl / 100.0, hi / 100.0, lo / 100.0
                m = "GBP"
        teh = calc_tehnic_baza(cl, hi, lo)
        rez[sym] = {
            "nume": meta["nume"], "sec": meta["sec"], "mon": m.upper(), "p": p,
            "rsi": teh["rsi"] if len(cl) >= 15 else None,
            "sma50": teh["sma50_pct"], "sma": teh["sma_pct"],
            "macd_txt": teh["macd_txt"], "atr_pct": teh["atr_pct"],
            "pos_52": teh["pos_52"], "div": meta["div"],
        }
    return rez

@st.cache_data(ttl=300)
def info_live(sym):
    try:
        res_batch = preload_info_live([sym])
        if sym in res_batch:
            return res_batch[sym]
        tk = yf.Ticker(sym)
        hist = tk.history(period="1y")[["Close", "High", "Low"]].dropna()
        if hist.empty: return None
        cl, hi, lo = hist["Close"], hist["High"], hist["Low"]
        p = float(getattr(tk.fast_info, "last_price", None) or cl.iloc[-1])
        cl_l = pd.concat([cl.iloc[:-1], pd.Series([p], index=[cl.index[-1]])])
        meta = _meta_simbol_24h(sym)
        if sym.upper() in USD_UK_SET: m = "USD"
        else:
            m = meta["mon"] or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD"))
            if m == "GBp" or (sym.endswith(".L") and p > 100):
                p /= 100.0; cl_l /= 100.0; hi /= 100.0; lo /= 100.0; m = "GBP"
        teh = calc_tehnic_baza(cl_l, hi, lo)
        return {
            "nume": meta["nume"], "sec": meta["sec"], "mon": m.upper(), "p": p,
            "rsi": teh["rsi"] if len(cl_l) >= 15 else None,
            "sma50": teh["sma50_pct"], "sma": teh["sma_pct"],
            "macd_txt": teh["macd_txt"], "atr_pct": teh["atr_pct"],
            "pos_52": teh["pos_52"], "div": meta["div"],
        }
    except Exception:
        return None

def stil_tabel(df):
    if df is None or df.empty: return df
    from ui_components import get_active_theme
    th = get_active_theme()

    def _style_rows(row):
        bg = th["surf"] if (row.name % 2 == 0) else th["surf2"]
        res = list()
        for col_name, val in row.items():
            nume = str(col_name)
            color, weight = th["txt"], "400"
            if pd.notna(val) and str(val).strip() not in ("", "—", "None", "nan"):
                s_val = str(val).strip()
                try: v_num = float(s_val.replace("%", "").replace("+", "").replace(",", ".").split("/")[0].strip())
                except Exception: v_num = None
                if "RSI" in nume and v_num is not None:
                    if v_num <= 30: color, weight = th["c3"], "700"
                    elif v_num >= 70: color, weight = th["c2"], "700"
                elif "SMA" in nume and v_num is not None:
                    if v_num < 0: color, weight = th["c2"], "700"
                    elif v_num > 0: color, weight = th["c3"], "700"
                elif nume == "MACD":
                    if "Pozitiv" in s_val: color, weight = th["c3"], "700"
                    elif "Negativ" in s_val: color, weight = th["c2"], "700"
                elif nume == "Poziție 52S %" and v_num is not None:
                    if v_num <= 20: color, weight = th["c3"], "700"
                    elif v_num >= 85: color, weight = th["c2"], "700"
                elif nume in ("Profit / Pierdere", "Rand. %", "Potențial %", "Marjă DCF %", "Brut (€)", "Impozit (€)", "Net (€)") and v_num is not None:
                    if v_num < 0: color, weight = th["c2"], "700"
                    elif v_num > 0: color, weight = th["c3"], "700"
                elif nume == "Piotroski" and v_num is not None:
                    weight = "700"
                    color = th["c3"] if v_num >= 7 else (th["c1"] if v_num >= 5 else th["c2"])
                elif nume == "Scor (0-100)" and v_num is not None:
                    weight = "800"
                    if v_num >= 78: color = th["c3"]
                    elif v_num >= 62: color = th["c1"]
                    elif v_num >= 48: color = "#fb923c"
                    else: color = th["c2"]
            res.append(f"background-color: {bg}; color: {color}; font-weight: {weight};")
        return res

    styler = df.style.apply(_style_rows, axis=1)
    fmt = {}
    for c in df.columns:
        if c == "RSI (14)": fmt[c] = lambda x: f"{x:.1f}" if isinstance(x, (int, float)) and pd.notna(x) else (str(x) if pd.notna(x) else "—")
        elif c in ("P/E", "Fwd P/E", "Țintă 12L", "Val. DCF"): fmt[c] = lambda x: f"{float(x):.2f}" if isinstance(x, (int, float)) and pd.notna(x) else "—"
        elif c in ("Valoare investită", "Valoare piață", "Profit / Pierdere", "Divid.", "Divid. / an (Est.)", "Taxă (€)", "Total (€)", "Valoare (€)", "Brut (€)", "Impozit (€)", "Net (€)"): fmt[c] = lambda x: f"{x:.2f}" if isinstance(x, (int, float)) and pd.notna(x) else str(x)
        elif c in ("Preț mediu", "Preț curent", "Preț (€)"): fmt[c] = lambda x: (f"{x:.4f}" if x < 5 else f"{x:.2f}") if isinstance(x, (int, float)) and pd.notna(x) else str(x)
        elif c in ("Acțiuni", "Recomp. Earn"): fmt[c] = lambda x: f"{x:.4f}".rstrip("0").rstrip(".") if isinstance(x, (int, float)) and pd.notna(x) else str(x)
        elif c in ("Cantit.", "Cantitate"): fmt[c] = lambda x: f"{x:.6f}".rstrip("0").rstrip(".") if isinstance(x, (int, float)) and pd.notna(x) else str(x)
    return styler.format(fmt, na_rep="—") if fmt else styler

def clasifica_activ(tiker: str, companie: str = "", sector: str = "", platforma: str = "XTB") -> str:
    tk = str(tiker).upper().strip()
    nm = str(companie).lower()
    sec = str(sector).upper()
    etf_cunoscute = {"SPYD.DE", "SXR8.DE", "FGEA.DE", "VGWE.DE", "SXRV.DE", "COPX.L", "URNU.DE", "EUNL.DE", "VWCE.DE", "QDVE.DE", "IUSN.DE", "LYP6.DE"}
    if platforma == "Kraken" or any(k in tk for k in ("BTC", "ETH", "SOL", "XRP", "ADA", "DOT", "LINK", "BTCE", "ETHE", "VBTC", "VETH", "21XB", "21XE", "VT0P")) or any(w in nm for w in ("bitcoin", "ethereum", "crypto", "solana")):
        return "Crypto"
    if any(w in nm.upper() for w in ("ETC", "PHYSICAL GOLD", "PHYSICAL SILVER", "GOLD", "SILVER", "COMMODIT")) or tk in ("SGLD.L", "SSLN.L", "PHAU.L", "PHAG.L", "4GLD.DE", "EGLN.L", "ISLN.L"):
        return "Mărfuri / ETC"
    if tk in etf_cunoscute or sec == "ETF" or any(w in nm.upper() for w in ("ETF", "ETN", "ISHARES", "VANGUARD", "INVESCO", "WISDOMTREE", "AMUNDI", "XTRACKERS", "SPDR")):
        return "ETF-uri"
    return "Acțiuni"

def parse_pct(s):
    try:
        v = str(s).replace("%", "").replace("+", "").replace(",", ".").strip()
        return float(v) if v not in ("", "—", "None", "nan") else None
    except Exception:
        return None

def get_watchlist() -> list:
    df_urm, _ = gh_get("urmareste.csv")
    if not df_urm.empty and "Tiker" in df_urm.columns:
        return [str(x).strip() for x in df_urm["Tiker"].dropna().tolist() if str(x).strip()]
    return list()

@st.cache_data(ttl=300)
def get_portofoliu_combinat():
    from xtb import tbl_xtb
    from kraken import tbl_kraken
    dx, dk = get_xtb_curat(), get_kraken_curat()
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
        return pd.DataFrame()

    all_df = pd.concat(frames, ignore_index=True)
    all_df["Clasă"] = all_df.apply(lambda r: clasifica_activ(r["Tiker"], r["Companie"], r.get("Sector", ""), r["Platformă"]), axis=1)
    tot_pia = float(all_df["Valoare piață"].sum()) or 1.0
    all_df["Pondere %"] = all_df["Valoare piață"].apply(lambda x: f"{(x / tot_pia * 100):.2f}%")
    return all_df
@st.cache_data(ttl=3600)
def _sp500_ret_3m() -> float:
    try:
        c = yf.Ticker("^GSPC").history(period="6mo")["Close"].dropna()
        if len(c) >= 63:
            return round(float((c.iloc[-1] - c.iloc[-63]) / c.iloc[-63] * 100), 1)
    except Exception:
        pass
    return 0.0

@st.cache_data(ttl=604800)
def get_bilant_profund_7zile(sym: str) -> dict:
    if sym.upper() in ETF_SET_UNIV:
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

    def _v(tbl, keys, col_idx=0):
        if tbl.empty or tbl.shape[1] <= col_idx:
            return 0.0
        for k in keys:
            if k in tbl.index:
                val = tbl.iloc[tbl.index.get_loc(k), col_idx]
                if pd.notna(val):
                    return float(val)
        return 0.0

    rev_0, rev_1 = _v(inc, ["Total Revenue", "Operating Revenue"], 0), _v(inc, ["Total Revenue", "Operating Revenue"], 1)
    gp_0, gp_1 = _v(inc, ["Gross Profit"], 0), _v(inc, ["Gross Profit"], 1)
    op_0 = _v(inc, ["Operating Income", "EBIT"], 0)
    net_0, net_1 = _v(inc, ["Net Income", "Net Income Common Stockholders"], 0), _v(inc, ["Net Income", "Net Income Common Stockholders"], 1)
    tax_0, pre_tax_0 = _v(inc, ["Tax Provision"], 0), _v(inc, ["Pretax Income"], 0)

    ass_0, ass_1 = _v(bs, ["Total Assets"], 0), _v(bs, ["Total Assets"], 1)
    ca_0, ca_1 = _v(bs, ["Current Assets", "Total Current Assets"], 0), _v(bs, ["Current Assets", "Total Current Assets"], 1)
    cl_0, cl_1 = _v(bs, ["Current Liabilities", "Total Current Liabilities"], 0), _v(bs, ["Current Liabilities", "Total Current Liabilities"], 1)
    ltd_0, ltd_1 = _v(bs, ["Long Term Debt"], 0), _v(bs, ["Long Term Debt"], 1)
    tot_debt = _v(bs, ["Total Debt", "Long Term Debt"], 0)
    tot_cash = _v(bs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"], 0)
    tot_eq = _v(bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"], 0)
    ret_earn = _v(bs, ["Retained Earnings"], 0)
    sh_0, sh_1 = _v(bs, ["Ordinary Shares Number", "Share Issued"], 0), _v(bs, ["Ordinary Shares Number", "Share Issued"], 1)

    ocf_0 = _v(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], 0)
    capex_0 = abs(_v(cf, ["Capital Expenditure", "Purchase Of PPE"], 0))
    fcf_0 = (ocf_0 - capex_0) if ocf_0 != 0 else 0.0

    f_score = 0
    if ass_0 > 0:
        roa_0 = net_0 / ass_0
        roa_1 = (net_1 / ass_1) if ass_1 > 0 else 0.0
        if roa_0 > 0: f_score += 1
        if ocf_0 > 0: f_score += 1
        if roa_0 > roa_1: f_score += 1
        if ocf_0 > net_0: f_score += 1
        if (ltd_0 / ass_0) <= ((ltd_1 / ass_1) if ass_1 > 0 else (ltd_0 / ass_0)): f_score += 1
        cr_0 = (ca_0 / cl_0) if cl_0 > 0 else 0.0
        cr_1 = (ca_1 / cl_1) if cl_1 > 0 else 0.0
        if cr_0 >= cr_1 and cr_0 > 0: f_score += 1
        if sh_0 <= sh_1 or sh_1 == 0: f_score += 1
        gm_0 = (gp_0 / rev_0) if rev_0 > 0 else 0.0
        gm_1 = (gp_1 / rev_1) if rev_1 > 0 else 0.0
        if gm_0 >= gm_1 and gm_0 > 0: f_score += 1
        at_0 = rev_0 / ass_0
        at_1 = (rev_1 / ass_1) if ass_1 > 0 else 0.0
        if at_0 >= at_1 and at_0 > 0: f_score += 1

    z_score = None
    tot_liab = _v(bs, ["Total Liabilities Net Minority Interest", "Total Liabilities"], 0)
    if ass_0 > 0 and tot_liab > 0 and mcap > 0:
        wc = ca_0 - cl_0
        z_score = round(1.2 * (wc / ass_0) + 1.4 * (ret_earn / ass_0) + 3.3 * (op_0 / ass_0) + 0.6 * (mcap / tot_liab) + 1.0 * (rev_0 / ass_0), 2)

    eff_tax = max(0.0, min(0.35, (tax_0 / pre_tax_0))) if pre_tax_0 > 0 else 0.21
    nopat = op_0 * (1.0 - eff_tax)
    inv_cap = tot_eq + tot_debt - tot_cash
    roic = round((nopat / inv_cap * 100), 1) if inv_cap > 0 else 0.0

    dcf_per_share = 0.0
    sh_use = shares if shares > 0 else sh_0
    if fcf_0 > 0 and sh_use > 0:
        rev_g = ((rev_0 - rev_1) / abs(rev_1)) if rev_1 != 0 else 0.06
        g_rate = max(0.03, min(0.14, rev_g if rev_g > 0 else 0.06))
        wacc, g_term = 0.095, 0.025
        pv_fcf = sum((fcf_0 * ((1 + g_rate) ** t)) / ((1 + wacc) ** t) for t in range(1, 6))
        tv_5 = (fcf_0 * ((1 + g_rate) ** 5) * (1 + g_term)) / (wacc - g_term)
        pv_tv = tv_5 / ((1 + wacc) ** 5)
        eq_val = pv_fcf + pv_tv + tot_cash - tot_debt
        if eq_val > 0:
            dcf_per_share = round(eq_val / sh_use, 2)

    return {
        "mcap": mcap, "rev_0": rev_0, "rev_1": rev_1, "net_0": net_0, "net_1": net_1, "op_0": op_0,
        "tot_debt": tot_debt, "tot_cash": tot_cash, "tot_eq": tot_eq, "fcf": fcf_0,
        "curr_ratio": round((ca_0 / cl_0), 2) if cl_0 > 0 else 0.0,
        "f_score": f_score if ass_0 > 0 else None,
        "z_score": z_score, "roic": roic, "dcf_ps": dcf_per_share
    }

@st.cache_data(ttl=604800)
def _fundamente_complete_7zile(sym: str) -> dict:
    fv, tv, yf_ex = {}, {}, {}
    if "." not in sym:
        try:
            u = "https://" + ".".join(["finviz", "com"]) + "/quote.ashx?t=" + sym.upper()
            r = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            if r.status_code == 200:
                tds = [re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", r.text, re.S)]
                kv = {tds[i]: tds[i + 1] for i in range(len(tds) - 1) if tds[i] in ("P/E", "Forward P/E", "PEG", "P/S", "P/B", "Target Price", "Inst Own", "Dividend %", "Payout", "ROE")}
                def _f(k):
                    try: return float(kv.get(k, "-").replace("%", "").replace(",", "").strip())
                    except Exception: return 0.0
                fv = {"pe": _f("P/E"), "f_pe": _f("Forward P/E"), "peg": _f("PEG"), "ps": _f("P/S"), "pb": _f("P/B"), "target_mean": _f("Target Price"), "inst_pct": _f("Inst Own"), "div_yield_pct": _f("Dividend %"), "payout": _f("Payout"), "roe": _f("ROE")}
        except Exception:
            pass

    try:
        s_up = sym.upper()
        sc_map = {".DE": ("XETR", "germany"), ".L": ("LSE", "uk"), ".PA": ("EURONEXT", "france"), ".MC": ("BME", "spain"), ".MI": ("MIL", "italy")}
        ext = next((k for k in sc_map if s_up.endswith(k)), None)
        if ext:
            tickers, scanner = [f"{sc_map[ext][0]}:{s_up[:-len(ext)]}"], sc_map[ext][1]
        elif "." not in s_up:
            tickers, scanner = [f"NYSE:{s_up}", f"NASDAQ:{s_up}", f"AMEX:{s_up}"], "america"
        else:
            tickers, scanner = [], ""
        if tickers:
            cols = ["name", "description", "sector", "industry", "price_earnings_ttm", "price_earnings_forward_fy", "price_sales_ratio", "price_book_fq", "price_target_average", "dividends_yield_current", "dividend_payout_ratio_ttm", "return_on_equity", "total_revenue_yoy_growth_ttm"]
            u = "https://" + ".".join(["scanner", "tradingview", "com"]) + f"/{scanner}/scan"
            r = requests.post(u, json={"symbols": {"tickers": tickers}, "columns": cols}, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            if r.status_code == 200 and r.json().get("data"):
                d = r.json()["data"][0].get("d", [])
                if len(d) >= len(cols):
                    tv = {"nume": d[1] or "", "sector": d[2] or "", "industrie": d[3] or "", "pe": float(d[4] or 0.0), "f_pe": float(d[5] or 0.0), "ps": float(d[6] or 0.0), "pb": float(d[7] or 0.0), "target_mean": float(d[8] or 0.0), "div_yield_pct": float(d[9] or 0.0), "payout": float(d[10] or 0.0), "roe": float(d[11] or 0.0), "rev_g": float(d[12] or 0.0)}
    except Exception:
        pass

    try:
        inf = yf.Ticker(sym).info or {}
        e_ts = inf.get("earningsTimestamp") or inf.get("earningsTimestampStart")
        zile_earn = None
        if e_ts:
            diff = (datetime.fromtimestamp(int(e_ts), tz=timezone.utc) - datetime.now(timezone.utc)).days
            if 0 <= diff <= 30:
                zile_earn = diff
        yf_ex = {
            "cur": str(inf.get("currency") or ""),
            "pe": float(inf.get("trailingPE") or 0.0),
            "f_pe": float(inf.get("forwardPE") or 0.0),
            "peg": float(inf.get("trailingPegRatio") or inf.get("pegRatio") or 0.0),
            "roe": float(inf.get("returnOnEquity") or 0.0) * 100.0,
            "rev_g": float(inf.get("revenueGrowth") or 0.0) * 100.0,
            "earn_g": float(inf.get("earningsGrowth") or 0.0) * 100.0,
            "target_mean": float(inf.get("targetMeanPrice") or 0.0),
            "rec_key": str(inf.get("recommendationKey") or "").upper().replace("_", " "),
            "zile_earn": zile_earn
        }
    except Exception:
        pass

    return {"fv": fv, "tv": tv, "yf": yf_ex}

def analiza_unificata_activ(raw_sym: str, isin_cod: str, teh: dict, pondere_pct: float = 0.0) -> dict:
    sym = yf_sym(raw_sym)
    if not teh:
        return None
    fund = _fundamente_complete_7zile(sym)
    fv, tv, yf_ex = fund["fv"], fund["tv"], fund["yf"]
    p = teh["p"]

    is_gbp_pence = False
    if sym.upper() in USD_UK_SET:
        mon = "USD"
    else:
        mon = str(yf_ex.get("cur") or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD")))
        if mon == "GBp" or sym.endswith(".L"):
            mon = "GBP"
            is_gbp_pence = True

    nume = tv.get("nume") or sym
    sector = tv.get("sector") or "N/A"
    industrie = tv.get("industrie") or "N/A"
    cls = clasifica_activ(sym, nume, sector, "XTB")
    is_etf = (sym.upper() in ETF_SET_UNIV) or (cls in ("ETF-uri", "Mărfuri / ETC", "Crypto"))
    is_reit_bdc = (sym.split(".")[0].upper() in REIT_BDC_UNIV) or ("reit" in industrie.lower()) or ("real estate" in sector.lower())

    bil = {} if is_etf else get_bilant_profund_7zile(sym)

    pe = float(fv.get("pe") or tv.get("pe") or yf_ex.get("pe") or 0.0)
    f_pe = float(fv.get("f_pe") or tv.get("f_pe") or yf_ex.get("f_pe") or 0.0)
    ps = float(fv.get("ps") or tv.get("ps") or 0.0)
    pb = float(fv.get("pb") or tv.get("pb") or 0.0)
    peg = float(fv.get("peg") or yf_ex.get("peg") or 0.0)
    if peg <= 0 and pe > 0 and yf_ex.get("earn_g", 0.0) > 1.0:
        peg = round(pe / yf_ex["earn_g"], 2)

    roe = float(tv.get("roe") or fv.get("roe") or yf_ex.get("roe") or 0.0)
    rev_g = float(tv.get("rev_g") or yf_ex.get("rev_g") or 0.0)
    roic = bil.get("roic", 0.0)
    f_score = bil.get("f_score")
    z_score = bil.get("z_score")
    dcf_ps = bil.get("dcf_ps", 0.0)
    if is_gbp_pence and dcf_ps > p * 20:
        dcf_ps /= 100.0
    marja_dcf = ((dcf_ps - p) / p * 100) if (dcf_ps > 0 and p > 0) else None

    target_mean = float(fv.get("target_mean") or tv.get("target_mean") or yf_ex.get("target_mean") or 0.0)
    if is_gbp_pence and target_mean > p * 20:
        target_mean /= 100.0
    upside = ((target_mean - p) / p * 100) if (target_mean > 0 and p > 0) else 0.0

    div_yield_pct = float(fv.get("div_yield_pct") or tv.get("div_yield_pct") or 0.0)
    div_rate = (p * (div_yield_pct / 100.0)) if (div_yield_pct > 0 and p > 0) else 0.0
    payout = float(fv.get("payout") or tv.get("payout") or 0.0)
    inst_pct = float(fv.get("inst_pct") or 0.0)

    rec_yf = yf_ex.get("rec_key", "")
    if rec_yf in ("STRONG BUY", "BUY", "HOLD", "SELL", "UNDERPERFORM"):
        rec_key = "STRONG_BUY" if rec_yf == "STRONG BUY" else ("SELL" if rec_yf == "UNDERPERFORM" else rec_yf)
    elif upside >= 20:
        rec_key = "STRONG_BUY"
    elif upside >= 8:
        rec_key = "BUY"
    else:
        rec_key = "HOLD"

    sma50, sma200 = teh["sma50"], teh["sma200"]
    rsi, macd_val, macd_s = teh["rsi"], teh["macd"], teh["macd_sig"]
    macd_poz = macd_val > macd_s
    sma50_p = parse_pct(teh.get("sma50_pct"))
    sma200_p = parse_pct(teh.get("sma_pct"))
    pos52_p = parse_pct(teh.get("pos_52"))
    sp500_3m = _sp500_ret_3m()
    rel_sp500 = round(teh.get("ret_3m", 0.0) - sp500_3m, 1)

    div_trap = (not is_etf and div_yield_pct >= 6.0 and (payout > (140 if is_reit_bdc else 90) or bil.get("fcf", 0.0) < 0 or rev_g < -3.0))

    if is_etf:
        s_teh = 55.0 + (12.0 if p > sma50 else -10.0) + (13.0 if p > sma200 else -10.0) + (15.0 if rsi <= 32 else (10.0 if 32 < rsi <= 65 else -5.0)) + (5.0 if macd_poz else 0.0)
        if div_yield_pct >= 2.0: s_teh += 5.0
        if rel_sp500 > 2.0: s_teh += 4.0
        scor_total = max(0, min(100, int(round(s_teh))))
        concluzie = "📦 ETF / ETC / Crypto"
    else:
        s_bil = 12.0
        if f_score is not None:
            s_bil += (8.0 if f_score >= 7 else (3.0 if f_score >= 5 else -7.0))
        if z_score is not None and not is_reit_bdc:
            s_bil += (5.0 if z_score >= 3.0 else (0.0 if z_score >= 1.81 else -8.0))
        s_bil = max(0.0, min(25.0, s_bil))

        cal_ret = roic if roic != 0 else roe
        s_cal = 12.0 + (7.0 if cal_ret >= 15 else (3.0 if cal_ret >= 8 else (-5.0 if cal_ret < 0 else 0.0))) + (6.0 if rev_g >= 10 else (3.0 if rev_g > 0 else (-4.0 if rev_g < -5 else 0.0)))
        s_cal = max(0.0, min(25.0, s_cal))

        pe_eval = f_pe if f_pe > 0 else pe
        s_eval = 12.0 + (6.0 if 0 < pe_eval <= 18 else (3.0 if 18 < pe_eval <= 28 else (-4.0 if pe_eval > 40 else 0.0))) + (4.0 if 0 < peg <= 1.5 else (2.0 if 1.5 < peg <= 2.2 else (-3.0 if peg > 2.8 else 0.0)))
        if marja_dcf is not None:
            s_eval += (5.0 if marja_dcf >= 15 else (2.0 if marja_dcf > 0 else (-3.0 if marja_dcf < -25 else 0.0)))
        s_eval = max(0.0, min(25.0, s_eval))

        s_pt = 12.0 + (5.0 if upside >= 15 else (2.0 if upside > 0 else (-4.0 if upside < -5 else 0.0))) + (3.0 if rec_key in ("STRONG_BUY", "BUY") else 0.0)
        s_pt += (3.0 if p > sma200 else -2.0) + (2.0 if rsi <= 32 else (-2.0 if rsi >= 72 else 0.0)) + (1.0 if rel_sp500 > 0 else 0.0)
        if div_trap: s_pt -= 7.0
        s_pt = max(0.0, min(25.0, s_pt))

        scor_total = max(0, min(100, int(round(s_bil + s_cal + s_eval + s_pt))))
        concluzie = "🟢 Companie de elită" if scor_total >= 78 else ("🟡 Companie solidă" if scor_total >= 62 else ("🟠 Necesită atenție" if scor_total >= 48 else "🔴 Risc ridicat"))

    prag_sma200 = -20.0 if cls == "Crypto" else (-10.0 if cls in ("ETF-uri", "Mărfuri / ETC") else -14.0)
    zile_e = yf_ex.get("zile_earn")
    earn_warn = f" · ⚠️ Raportare în {zile_e}z" if zile_e is not None and zile_e <= 7 else ""
    rs_txt = f" · vs S&P: {rel_sp500:+.1f}%" if abs(rel_sp500) >= 3.0 else ""
    pio_txt = f" · F-Score: {f_score}/9" if f_score is not None else ""
    fund_txt = f" | Scor: {scor_total}/100{pio_txt}" + (f" (Țintă {upside:+.0f}%)" if target_mean > 0 else "")

    fund_slab = (not is_etf and (scor_total < 48 or div_trap or (z_score is not None and not is_reit_bdc and z_score < 1.81)))
    fund_excelent = (scor_total >= 75) or (upside >= 15.0 and (f_score is None or f_score >= 6))
    supraexpus = (pondere_pct >= 20.0)

    if supraexpus and ((rsi is not None and rsi <= 35) or (sma200_p is not None and sma200_p <= prag_sma200)):
        actiune, expl, ordine = "🟡 Deja Supraexpus (>20%)", f"Preț atractiv, dar ocupă deja {pondere_pct:.1f}% din portofoliu{fund_txt}", "2. Watch DCA"
    elif div_trap:
        actiune, expl, ordine = "🔴 Capcană Dividend", f"Randament {div_yield_pct:.1f}% nesustenabil (Payout/FCF slab){fund_txt}{earn_warn}", "3. Supraîncălzite"
    elif rsi is not None and rsi <= 30:
        if fund_slab:
            actiune, expl, ordine = "🟡 Atenție (Bilanț Slab)", f"RSI {rsi:.1f} (ieftin tehnic), dar bilanț/scor slab{fund_txt}{earn_warn}", "2. Watch DCA"
        elif macd_poz or (sma50_p is not None and sma50_p > -3):
            actiune = "🟢 Cumpărare Top" if fund_excelent else "🟢 Cumpărare Confirmată"
            expl, ordine = f"RSI {rsi:.1f} + impuls MACD pozitiv{fund_txt}{rs_txt}{earn_warn}", "1. Oportunități"
        elif sma200_p is not None and sma200_p <= prag_sma200:
            actiune, expl, ordine = "🟢 Cumpărare Puternică (Treptat)", f"Supravândut sever (RSI {rsi:.1f}, {sma200_p:.1f}% sub SMA200){fund_txt}{rs_txt}{earn_warn}", "1. Oportunități"
        else:
            actiune, expl, ordine = "🟢 Cumpărare (DCA)", f"Zonă supravânzare (RSI {rsi:.1f}), acumulare în tranșe{fund_txt}{rs_txt}{earn_warn}", "1. Oportunități"
    elif (sma200_p is not None and sma200_p <= prag_sma200) or (pos52_p is not None and pos52_p <= 15.0):
        s200_t = f"{sma200_p:+.1f}% vs SMA200" if sma200_p is not None else "aproape de minimul 52S"
        if fund_slab:
            actiune, expl, ordine = "🟡 Reducere cu Risc (Bilanț Slab)", f"Preț redus ({s200_t}), dar bilanț/scor slab{fund_txt}{earn_warn}", "2. Watch DCA"
        elif macd_poz and (rsi is None or rsi <= 52):
            actiune = "🟢 Cumpărare Revenire (Solid)" if fund_excelent else "🟢 Cumpărare (Revenire)"
            expl, ordine = f"Preț redus ({s200_t}) + MACD pozitiv{fund_txt}{rs_txt}{earn_warn}", "1. Oportunități"
        elif fund_excelent and rsi is not None and rsi <= 40:
            actiune, expl, ordine = "🟢 Acumulare Valoare (DCA)", f"Corecție ({s200_t}, RSI {rsi:.1f}) pe activ solid{fund_txt}{rs_txt}{earn_warn}", "1. Oportunități"
        else:
            actiune, expl, ordine = "🟡 Zonă Reducere (Așteaptă Confirmare)", f"Corecție ({s200_t}, RSI {rsi:.1f}), MACD negativ{fund_txt}{rs_txt}{earn_warn}", "2. Watch DCA"
    elif (rsi is not None and rsi >= 75) or (pos52_p is not None and pos52_p >= 96 and rsi is not None and rsi >= 70):
        if not macd_poz:
            actiune, expl, ordine = "🔴 Supraîncălzit (Pierde Impuls)", f"RSI ridicat ({rsi:.1f}) + MACD negativ — risc de corecție{fund_txt}{rs_txt}", "3. Supraîncălzite"
        else:
            actiune, expl, ordine = "🟠 Supracumpărat", f"RSI ridicat ({rsi:.1f}) în trend puternic — evită cumpărarea la vârf{fund_txt}{rs_txt}", "3. Supraîncălzite"
    elif sma200_p is not None and sma200_p > 0 and sma50_p is not None and sma50_p > 0 and macd_poz:
        actiune, expl, ordine = "🔵 Păstrează (Trend Puternic)", f"Peste SMA50 ({sma50_p:+.1f}%) și SMA200 ({sma200_p:+.1f}%) + MACD pozitiv{fund_txt}{rs_txt}", "4. Trend Pozitiv"
    elif sma200_p is not None and sma200_p > 0:
        actiune, expl, ordine = "🔵 Păstrează (Trend Sus)", f"Peste SMA200 ({sma200_p:+.1f}%), impuls neutru/slab{fund_txt}{rs_txt}", "4. Trend Pozitiv"
    elif sma50_p is not None and sma50_p > 0 and macd_poz:
        actiune, expl, ordine = "🔵 Recuperare Timpurie", f"A trecut peste SMA50 ({sma50_p:+.1f}%) cu MACD pozitiv, încă sub SMA200{fund_txt}{rs_txt}", "4. Trend Pozitiv"
    else:
        actiune, expl, ordine = "⚪ Păstrează / Monitorizează", f"Trend neutru (SMA50: {teh.get('sma50_pct', '—')} vs SMA200: {teh.get('sma_pct', '—')}){fund_txt}{rs_txt}{earn_warn}", "5. Neutru"

    return {
        "Clasă": cls, "Tiker": sym, "ISIN": isin_cod or "—", "Companie": nume,
        "Sector": f"{sector} ({industrie})" if sector != "N/A" else cls,
        "Preț curent": round(p, 4 if p < 5 else 2), "Mon.": mon.upper(),
        "Scor (0-100)": scor_total, "Concluzie": concluzie,
        "Piotroski": f"{f_score}/9" if f_score is not None else "—",
        "P/E": round(pe, 2) if pe > 0 else None, "Fwd P/E": round(f_pe, 2) if f_pe > 0 else None,
        "Val. DCF": dcf_ps if dcf_ps > 0 else None,
        "Marjă DCF %": f"{marja_dcf:+.1f}%" if marja_dcf is not None else "—",
        "Divid. %": f"{div_yield_pct:.2f}%" if div_yield_pct > 0 else "0.00%",
        "Țintă 12L": round(target_mean, 2) if target_mean > 0 else None,
        "Potențial %": f"{upside:+.1f}%" if target_mean > 0 else "—",
        "RSI (14)": round(rsi, 1),
        "vs SMA 50 %": teh.get("sma50_pct", "—"), "vs SMA 200 %": teh.get("sma_pct", "—"),
        "MACD": teh.get("macd_txt", "—"), "Poziție 52S %": teh.get("pos_52", "—"),
        "Acțiune Recomandată": actiune, "Explicație Tehnică": expl, "_ord": ordine,
        "_raw": {
            "teh": teh, "bil": bil, "pe": pe, "f_pe": f_pe, "ps": ps, "pb": pb, "peg": peg,
            "roe": roe, "roic": roic, "rev_g": rev_g, "f_score": f_score, "z_score": z_score,
            "dcf_ps": dcf_ps, "marja_dcf": marja_dcf, "rel_sp500": rel_sp500, "div_trap": div_trap,
            "target_mean": target_mean, "div_rate": div_rate, "div_yield_pct": div_yield_pct,
            "payout": payout, "inst_pct": inst_pct, "rec_key": rec_key, "is_etf": is_etf, "is_reit_bdc": is_reit_bdc
        }
    }
