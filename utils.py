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
    r = requests.get(URL + f, headers=HDR, timeout=10)
    return (pd.read_csv(io.StringIO(base64.b64decode(r.json()["content"]).decode())), r.json()["sha"]) if r.status_code == 200 else (pd.DataFrame(), None)

def gh_save(f, df, sha=None):
    p = {"message": f"Update {f}", "content": base64.b64encode(df.to_csv(index=False).encode()).decode()}
    if sha: p["sha"] = sha
    return requests.put(URL + f, json=p, headers=HDR, timeout=10).status_code in (200, 201)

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

def _extrage_div_anual(sym: str, tk, inf: dict, p_ref: float, mon: str) -> float:
    div_val = float(inf.get("dividendRate") or inf.get("trailingAnnualDividendRate") or 0.0)

    if div_val <= 0 and p_ref > 0:
        dy = float(inf.get("dividendYield") or inf.get("trailingAnnualDividendYield") or 0.0)
        if dy > 0:
            div_val = p_ref * (dy / 100.0 if dy > 0.5 else dy)

    if div_val <= 0:
        try:
            divs = tk.dividends
            if divs is not None and not divs.empty:
                cutoff = pd.Timestamp.now(tz=divs.index.tz) - pd.Timedelta(days=366) if getattr(divs.index, "tz", None) else pd.Timestamp.now() - pd.Timedelta(days=366)
                ultimul_an = divs[divs.index >= cutoff]
                if not ultimul_an.empty:
                    div_val = float(ultimul_an.sum())
        except Exception:
            pass

    if (mon == "GBp" or sym.upper().endswith(".L")) and sym.upper() not in USD_UK_SET:
        if p_ref > 100 and div_val > 2:
            div_val /= 100.0

    if div_val <= 0:
        try:
            s_up = sym.upper()
            sc_map = {".DE": ("XETR", "germany"), ".L": ("LSE", "uk"), ".PA": ("EURONEXT", "france"), ".MC": ("BME", "spain"), ".MI": ("MIL", "italy")}
            ext = next((k for k in sc_map if s_up.endswith(k)), None)
            tickers, scanner = ([f"{sc_map[ext][0]}:{s_up[:-len(ext)]}"], sc_map[ext][1]) if ext else ([f"NYSE:{s_up}", f"NASDAQ:{s_up}", f"AMEX:{s_up}"], "america")
            u = "https://" + ".".join(["scanner", "tradingview", "com"]) + f"/{scanner}/scan"
            r = requests.post(u, json={"symbols": {"tickers": tickers}, "columns": ["dividends_per_share_fq", "dividends_yield_current", "close"]}, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
            if r.status_code == 200 and r.json().get("data"):
                d = r.json()["data"][0].get("d", [])
                dps = float(d[0] or 0.0)
                dy_tv = float(d[1] or 0.0)
                cl_tv = float(d[2] or p_ref or 0.0)
                if dps > 0:
                    div_val = dps
                elif dy_tv > 0 and cl_tv > 0:
                    div_val = cl_tv * (dy_tv / 100.0)
        except Exception:
            pass

    return round(div_val, 4)

@st.cache_data(ttl=86400)
def _meta_simbol_24h(sym: str) -> dict:
    try:
        tk = yf.Ticker(sym)
        inf = tk.info or {}
        nume = inf.get("longName") or inf.get("shortName") or sym
        sec = inf.get("sector") or ("ETF" if inf.get("quoteType") == "ETF" else "Acțiuni")
        mon = str(inf.get("currency") or "")
        p_ref = float(inf.get("currentPrice") or inf.get("regularMarketPrice") or inf.get("previousClose") or 0.0)
        div_val = _extrage_div_anual(sym, tk, inf, p_ref, mon)
        return {"nume": nume, "sec": sec, "mon": mon, "div": div_val}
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
        div_ps = float(meta.get("div") or 0.0)
        if sym.upper() in USD_UK_SET:
            m = "USD"
        else:
            m = meta["mon"] or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD"))
            if m == "GBp" or (sym.endswith(".L") and p > 100):
                p /= 100.0
                if div_ps > 0:
                    div_ps /= 100.0
                cl, hi, lo = cl / 100.0, hi / 100.0, lo / 100.0
                m = "GBP"
        teh = calc_tehnic_baza(cl, hi, lo)
        rez[sym] = {
            "nume": meta["nume"], "sec": meta["sec"], "mon": m.upper(), "p": p,
            "rsi": teh["rsi"] if len(cl) >= 15 else None,
            "sma50": teh["sma50_pct"], "sma": teh["sma_pct"],
            "macd_txt": teh["macd_txt"], "atr_pct": teh["atr_pct"],
            "pos_52": teh["pos_52"], "div": div_ps,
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
        div_ps = float(meta.get("div") or 0.0)
        if sym.upper() in USD_UK_SET: m = "USD"
        else:
            m = meta["mon"] or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD"))
            if m == "GBp" or (sym.endswith(".L") and p > 100):
                p /= 100.0
                if div_ps > 0:
                    div_ps /= 100.0
                cl_l /= 100.0; hi /= 100.0; lo /= 100.0; m = "GBP"
        teh = calc_tehnic_baza(cl_l, hi, lo)
        return {
            "nume": meta["nume"], "sec": meta["sec"], "mon": m.upper(), "p": p,
            "rsi": teh["rsi"] if len(cl_l) >= 15 else None,
            "sma50": teh["sma50_pct"], "sma": teh["sma_pct"],
            "macd_txt": teh["macd_txt"], "atr_pct": teh["atr_pct"],
            "pos_52": teh["pos_52"], "div": div_ps,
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
                elif nume in ("Div. %", "YoC %") and v_num is not None and v_num > 0:
                    color, weight = th["c3"], "700"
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
        elif c in ("Div. %", "YoC %"): fmt[c] = lambda x: (f"{x:.2f}%" if isinstance(x, (int, float)) and pd.notna(x) else (str(x) if pd.notna(x) and str(x).strip() else "0.00%"))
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
