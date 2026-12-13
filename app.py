import base64, hashlib, io, time, zipfile
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd, requests, streamlit as st, yfinance as yf

st.set_page_config(page_title="XTB & Kraken Live", page_icon="🏦", layout="wide")
URL = f"https://{'.'.join(['api', 'github', 'com'])}/repos/{st.secrets.get('GITHUB_REPO', 'xlife20/XTB-Kraken')}/contents/"
HDR = {"Authorization": f"token {st.secrets.get('GITHUB_TOKEN', '')}", "Accept": "application/vnd.github.v3+json"}

@st.cache_data(ttl=300)
def gh_get(f):
    r = requests.get(URL + f, headers=HDR)
    return (pd.read_csv(io.StringIO(base64.b64decode(r.json()["content"]).decode())), r.json()["sha"]) if r.status_code == 200 else (pd.DataFrame(), None)

def gh_save(f, df, sha=None):
    p = {"message": f"Update {f}", "content": base64.b64encode(df.to_csv(index=False).encode()).decode()}
    if sha: p["sha"] = sha
    return requests.put(URL + f, json=p, headers=HDR).status_code in (200, 201)

def num(s): return pd.to_numeric(s.astype(str).str.replace(",", "."), errors="coerce").fillna(0.0)

def amp(df, tip):
    ks = ["Position", "ID", "Ticker", "Symbol", "Type", "Volume", "Open Price", "Open price", "Open Time (UTC)", "Open time", "Time", "Amount", "Comment", "txid"]
    cs = [c for c in ks if c in df.columns] or [c for c in df.columns if not str(c).startswith("_")]
    return [hashlib.md5(f"{tip}|{'|'.join(x.strip() for x in r)}".encode()).hexdigest() for r in df[cs].fillna("").astype(str).values.tolist()]

def cur_xtb(df):
    if df.empty or "_tip_raport" not in df.columns: return df
    out = []
    for tip, g in df.groupby("_tip_raport", sort=False):
        g = g.copy()
        if tip == "XTB Open":
            dts = [c for c in g.columns if "open time" in str(c).lower()]
            if dts:
                ok = pd.Series(False, index=g.index)
                for c in dts: ok |= g[c].notna() & g[c].astype(str).str.strip().ne("") & g[c].astype(str).str.lower().ne("nan")
                g = g[ok]
        if not g.empty:
            g["_k"] = amp(g, tip); out.append(g.drop_duplicates("_k", keep="last").drop(columns=["_k"]))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=df.columns)

@st.cache_data(ttl=55)
def fx_live():
    c = {"EUR": 1.0, "USD": 0.92, "GBP": 1.17, "CHF": 1.06, "PLN": 0.23}
    for m in ["USD", "GBP", "CHF", "PLN", "DKK", "SEK"]:
        try:
            tk = yf.Ticker(f"EUR{m}=X"); p = getattr(tk.fast_info, "last_price", None)
            if not p or p <= 0:
                d = tk.history(period="1d", interval="1m")["Close"]; p = float(d.iloc[-1]) if not d.empty else 0.0
            if p and p > 0: c[m] = 1.0 / float(p)
        except Exception: pass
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

def yf_sym(s):
    s = str(s).strip().upper()
    for k, v in {".US": "", ".UK": ".L", ".ES": ".MC", ".IT": ".MI", ".FR": ".PA", ".NL": ".AS", ".CH": ".SW", ".PL": ".WA"}.items():
        if s.endswith(k): return s[:-len(k)] + v
    return s

@st.cache_data(ttl=55)
def info_live(sym):
    try:
        tk = yf.Ticker(sym); cl = tk.history(period="1y")["Close"].dropna()
        if cl.empty: return None
        p_live = getattr(tk.fast_info, "last_price", None)
        p = float(p_live) if (p_live and p_live > 0) else float(cl.iloc[-1])
        cl_live = pd.concat([cl.iloc[:-1], pd.Series([p], index=[cl.index[-1]])]); d = cl_live.diff()
        rs = d.clip(lower=0).ewm(alpha=1/14, min_periods=14).mean() / (-d.clip(upper=0)).ewm(alpha=1/14, min_periods=14).mean()
        rsi = round(float((100 - 100 / (1 + rs)).iloc[-1]), 1) if len(cl_live) >= 15 else None
        sma = f"{((p - float(cl_live.rolling(200).mean().iloc[-1])) / float(cl_live.rolling(200).mean().iloc[-1]) * 100):+.2f}%" if len(cl_live) >= 200 else ""
        try: inf = tk.info or {}
        except Exception: inf = {}
        m = str(inf.get("currency") or getattr(tk.fast_info, "currency", "") or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD")))
        if m == "GBp" or (sym.endswith(".L") and p > 100): p /= 100.0; m = "GBP"
        return {"nume": inf.get("longName") or inf.get("shortName") or sym, "sec": inf.get("sector") or ("ETF" if inf.get("quoteType") == "ETF" else "Acțiuni"), "mon": m.upper(), "p": p, "rsi": rsi, "sma": sma, "div": float(inf.get("dividendRate") or 0.0)}
    except Exception: return None

def open_xtb(df):
    df = cur_xtb(df)
    op = df[df["_tip_raport"] == "XTB Open"].copy() if not df.empty and "_tip_raport" in df.columns else pd.DataFrame()
    if op.empty: return op
    op["v"] = num(op["Volume"])
    op["pr"] = num(op["Open price"]) if "Open price" in op.columns else (num(op["Open Price"]) if "Open Price" in op.columns else 0.0)
    op["pu"] = (num(op["Value"]) - num(op["Net Profit"])).clip(lower=0) if ("Value" in op.columns and "Net Profit" in op.columns) else 0.0
    return op[op["v"] > 0]

@st.cache_data(ttl=55)
def tbl_xtb(df):
    df = cur_xtb(df); op = open_xtb(df)
    if op.empty: return pd.DataFrame()
    divs = {}
    if not df.empty and "_tip_raport" in df.columns:
        cx = df[df["_tip_raport"] == "XTB Cash"]
        for _, r in cx[cx["Type"].astype(str).str.lower().str.contains("divident|dividend|withholding")].iterrows():
            k = str(r.get("Comment", "")).upper().split()[0] if str(r.get("Comment", "")).split() else ""
            if k: divs[k] = divs.get(k, 0.0) + (pd.to_numeric(str(r["Amount"]).replace(",", "."), errors="coerce") or 0.0)
    c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1])
    c_in = next((c for c in op.columns if "instrument" in str(c).lower()), None)
    dts = [c for c in op.columns if "open time" in str(c).lower()]
    fx, rows = fx_live(), []
    for sym, g in op.groupby(c_tk, sort=False):
        ss = str(sym).strip(); yfs = yf_sym(ss); act = float(g["v"].sum()); pm = float((g["v"] * g["pr"]).sum() / act)
        dl = info_live(yfs) or {"nume": yfs, "sec": "Acțiuni", "mon": "GBP" if ss.upper().endswith(".UK") else ("USD" if ss.upper().endswith(".US") else "EUR"), "p": pm, "rsi": None, "sma": "", "div": 0.0}
        if ss.upper().endswith(".UK") and dl["mon"] == "GBP" and pm > dl["p"] * 20: pm /= 100.0
        ri = str(g[c_in].dropna().iloc[0]).strip() if (c_in and not g[c_in].dropna().empty) else ""
        comp = ri if (ri and ri.lower() != "nan") else dl["nume"]
        inv = sum(float(r["pu"]) if r["pu"] > 0 else float(r["v"] * r["pr"]) * fx_ist(dl["mon"], next((r[c] for c in dts if pd.notna(r[c])), datetime.now())) for _, r in g.iterrows())
        pia = act * dl["p"] * fx.get(dl["mon"], 1.0); dv = max(0.0, divs.get(ss.upper(), 0.0)); da = act * dl["div"] * fx.get(dl["mon"], 1.0); prof = pia - inv
        rows.append({"Tiker": yfs, "Companie": comp, "Sector": dl["sec"], "Acțiuni": round(act, 4), "Preț mediu": round(pm, 4 if pm < 5 else 2), "RSI (14)": dl["rsi"], "vs SMA 200 %": dl["sma"], "Preț curent": round(dl["p"], 4 if dl["p"] < 5 else 2), "Mon.": dl["mon"], "Valoare investită": round(inv, 2), "Valoare piață": round(pia, 2), "Divid.": round(dv, 2), "Divid. / an (Est.)": round(da, 2), "Div. %": f"{(dl['div']/dl['p']*100):.2f}%" if dl["p"] and dl["div"] else "", "YoC %": f"{(dl['div']/pm*100):.2f}%" if pm and dl["div"] else "", "Profit / Pierdere": round(prof, 2), "Rand. %": f"{(prof/inv*100):+.2f}%" if inv else "+0.00%", "_r": pia})
    res = pd.DataFrame(rows)
    if not res.empty:
        tot = res["_r"].sum(); res["Pond. %"] = res["_r"].apply(lambda x: f"+{(x/tot*100):.2f}%" if tot else "+0.00%")
        res = res.sort_values("_r", ascending=False).drop(columns=["_r"]).reset_index(drop=True)
    return res

@st.cache_data(ttl=55)
def tbl_div(df):
    df = cur_xtb(df)
    if df.empty or "_tip_raport" not in df.columns: return pd.DataFrame(), pd.DataFrame()
    cx = df[(df["_tip_raport"] == "XTB Cash") & (df["Type"].astype(str).str.lower().str.contains("divident|dividend|withholding"))].copy()
    if cx.empty: return pd.DataFrame(), pd.DataFrame()
    c_dt = next((c for c in cx.columns if any(w in str(c).lower() for w in ["time", "date", "data"]) and cx[c].notna().any()), None)
    op, nmap = open_xtb(df), {}
    if not op.empty:
        c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1])
        c_in = next((c for c in op.columns if "instrument" in str(c).lower()), None)
        if c_in:
            for _, r in op.iterrows():
                k = str(r[c_tk]).strip().upper()
                if k and k not in nmap and pd.notna(r[c_in]): nmap[k] = str(r[c_in]).strip()
    luni = {1:"Ian", 2:"Feb", 3:"Mar", 4:"Apr", 5:"Mai", 6:"Iun", 7:"Iul", 8:"Aug", 9:"Sep", 10:"Oct", 11:"Noi", 12:"Dec"}
    grp, det = {}, {}
    for _, r in cx.iterrows():
        comm = str(r.get("Comment", "")).strip(); raw_tk = str(r.get("Ticker", "")).strip().upper()
        parts = [p for p in comm.split() if p.lower() != "corr"]
        tk = raw_tk if (raw_tk and raw_tk != "NAN") else (parts[0].upper() if parts else "")
        yfs = yf_sym(tk) if tk else ""; amt = float(pd.to_numeric(str(r["Amount"]).replace(",", "."), errors="coerce") or 0.0)
        dt_s = str(r[c_dt]).strip() if (c_dt and pd.notna(r[c_dt])) else ""
        if dt_s.lower() == "nan": dt_s = ""
        if tk not in nmap and yfs: dl = info_live(yfs); nmap[tk] = dl["nume"] if dl else yfs
        grp.setdefault(yfs, {"Tiker": yfs, "Companie": nmap.get(tk, yfs), "Net (€)": 0.0}); grp[yfs]["Net (€)"] += amt
        dt_p = pd.to_datetime(dt_s, errors="coerce")
        zi_sort = dt_p.strftime("%Y-%m-%d") if pd.notna(dt_p) else (dt_s[:10] if dt_s else comm)
        zi_fmt = f"{dt_p.day:02d} {luni[dt_p.month]} {dt_p.year}" if pd.notna(dt_p) else zi_sort
        dk = (zi_sort, yfs)
        det.setdefault(dk, {"_s": zi_sort, "_an": int(dt_p.year) if pd.notna(dt_p) else 0, "_lu": int(dt_p.month) if pd.notna(dt_p) else 0, "Data": zi_fmt, "Tiker": yfs, "Brut (€)": 0.0, "Impozit (€)": 0.0, "Net (€)": 0.0})
        if "withholding" in str(r["Type"]).lower() or amt < 0: det[dk]["Impozit (€)"] += amt
        else: det[dk]["Brut (€)"] += amt
        det[dk]["Net (€)"] += amt
    r_sum = pd.DataFrame([{"Tiker": v["Tiker"], "Companie": v["Companie"], "Net (€)": round(v["Net (€)"], 2)} for v in grp.values()]).sort_values("Net (€)", ascending=False).reset_index(drop=True)
    r_det = pd.DataFrame([{k: (round(v, 2) if isinstance(v, float) else v) for k, v in item.items()} for item in det.values()])
    if not r_det.empty: r_det = r_det.sort_values("_s", ascending=False).drop(columns=["_s"]).reset_index(drop=True)
    return r_sum, r_det

XTB_TABS = ["Active Totale", "Acțiuni", "ETF", "ETC", "Active crypto", "Plan Investitii", "Urmareste", "Dividente"]

def fil_xtb(df_raw, tab):
    if tab == "Dividente": return tbl_div(df_raw)[0]
    t = tbl_xtb(df_raw)
    if t.empty or tab == "Active Totale": return t
    op = open_xtb(df_raw)
    c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1]) if not op.empty else None
    cry_m = t["Tiker"].apply(lambda x: any(k in str(x).upper() for k in {"BTC", "ETH", "SOL", "XRP", "ADA", "DOT", "LINK", "BTCE", "ETHE", "VBTC", "VETH", "21XB", "21XE"})) | t["Companie"].str.lower().str.contains("bitcoin|ethereum|crypto|solana")
    etc_m = ~cry_m & (t["Companie"].str.upper().str.contains("ETC|PHYSICAL GOLD|PHYSICAL SILVER|SGLD|SSLN|PHAU|PHAG|4GLD|GOLD|SILVER|COMMODIT|WISDOMTREE PHYSICAL") | t["Tiker"].str.upper().isin(["SGLD.L", "SSLN.L", "PHAU.L", "PHAG.L", "4GLD.DE"]))
    etf_m = ~cry_m & ~etc_m & ((t["Sector"] == "ETF") | t["Companie"].str.upper().str.contains("ETF|ETN|ISHARES|VANGUARD|INVESCO|WISDOMTREE|AMUNDI|XTRACKERS|SPDR"))
    if tab == "Active crypto": return t[cry_m].reset_index(drop=True)
    if tab == "ETC": return t[etc_m].reset_index(drop=True)
    if tab == "ETF": return t[etf_m].reset_index(drop=True)
    if tab == "Acțiuni": return t[~cry_m & ~etc_m & ~etf_m].reset_index(drop=True)
    if tab == "Plan Investitii" and not op.empty and c_tk:
        c_cm = next((c for c in op.columns if "comment" in str(c).lower() or "plan" in str(c).lower()), None)
        return t[t["Tiker"].isin({yf_sym(str(r[c_tk]).strip()) for _, r in op.iterrows() if "plan" in str(r.get(c_cm, "")).lower()})].reset_index(drop=True) if c_cm else t.iloc[0:0]
    if tab == "Urmareste":
        wl = st.session_state.get("watchlist", [])
        if not wl: return pd.DataFrame(columns=["Tiker", "Companie", "Preț curent", "Mon.", "RSI (14)", "vs SMA 200 %"])
        rows = []
        for s in wl:
            yfs = yf_sym(s); dl = info_live(yfs)
            if dl: rows.append({"Tiker": yfs, "Companie": dl["nume"], "Preț curent": round(dl["p"], 4 if dl["p"] < 5 else 2), "Mon.": dl["mon"], "RSI (14)": dl["rsi"], "vs SMA 200 %": dl["sma"]})
        return pd.DataFrame(rows)
    return t

def prep_kr(df):
    df = df.drop_duplicates("txid", keep="last").copy() if "txid" in df.columns else df.copy()
    df["amt"] = num(df["amount"]); df["fee_n"] = num(df["fee"]) if "fee" in df.columns else 0.0
    df["mon"] = df["asset"].astype(str).str.upper().str.strip().str.replace(".F", "", regex=False).str.replace(".S", "", regex=False).replace({"XXBT": "BTC", "XBT": "BTC", "XETH": "ETH", "XXRP": "XRP", "ZEUR": "EUR"})
    return df

@st.cache_data(ttl=55)
def tbl_kraken(df):
    if df.empty or "type" not in df.columns: return pd.DataFrame()
    df = prep_kr(df); earn, stoc = {}, {}
    for _, r in df[df["type"].astype(str).str.lower().isin(["staking", "earn", "reward"])].iterrows():
        if r["mon"] != "EUR" and r["amt"] > 0: earn[r["mon"]] = earn.get(r["mon"], 0.0) + float(r["amt"])
    tr = df[df["type"].astype(str).str.lower() == "trade"].sort_values("time") if "time" in df.columns else df[df["type"].astype(str).str.lower() == "trade"]
    if not tr.empty and "refid" in tr.columns:
        for _, g in tr.groupby("refid", sort=False):
            er, cr = g[g["mon"] == "EUR"], g[g["mon"] != "EUR"]
            if not er.empty and not cr.empty:
                en = float(er["amt"].sum() - er["fee_n"].sum())
                for _, r in cr.iterrows():
                    m, c = r["mon"], float(r["amt"]); stoc.setdefault(m, {"c": 0.0, "v": 0.0})
                    if c > 0: stoc[m]["c"] += c; stoc[m]["v"] += abs(en)
                    elif c < 0 and stoc[m]["c"] > 0: p = min(1.0, abs(c) / stoc[m]["c"]); stoc[m]["v"] *= (1.0 - p); stoc[m]["c"] = max(0.0, stoc[m]["c"] + c)
    for m, ec in earn.items(): stoc.setdefault(m, {"c": 0.0, "v": 0.0}); stoc[m]["c"] += ec
    nm = {"BTC": "Bitcoin EUR", "ETH": "Ethereum EUR", "SOL": "Solana EUR", "XRP": "XRP EUR", "ADA": "Cardano EUR", "DOT": "Polkadot EUR", "LINK": "Chainlink EUR"}
    rows = []
    for m, inf in stoc.items():
        if inf["c"] <= 1e-5: continue
        tk = f"{m}-EUR"; dl = info_live(tk) or {"nume": nm.get(m, f"{m} EUR"), "p": 0.0, "rsi": None, "sma": ""}
        pc, ci, cc = dl["p"], inf["v"], max(0.0, inf["c"] - earn.get(m, 0.0)); pm = (ci / cc) if cc > 0 else 0.0; vp = inf["c"] * pc; pr = vp - ci
        rows.append({"Tiker": tk, "Monedă / Activ": nm.get(m, f"{m} EUR"), "Cantit.": round(inf["c"], 6), "RSI (14)": dl["rsi"], "vs SMA 200 %": dl["sma"], "Preț mediu": round(pm, 4 if pm < 5 else 2), "Preț curent": round(pc, 4 if pc < 5 else 2), "Valoare investită": round(ci, 2), "Valoare piață": round(vp, 2), "Recomp. Earn": round(earn.get(m, 0.0), 4), "Profit / Pierdere": round(pr, 2), "Rand. %": f"{(pr/ci*100):+.2f}%" if ci > 0 else "+0.00%", "_r": vp})
    res = pd.DataFrame(rows)
    if not res.empty:
        tot = res["_r"].sum(); res["Pond. %"] = res["_r"].apply(lambda x: f"+{(x/tot*100):.2f}%" if tot > 0 else "+0.00%")
        res = res.sort_values("_r", ascending=False).drop(columns=["_r"]).reset_index(drop=True)
    return res

KR_TABS = ["Portofoliu", "BTC-EUR", "ETH-EUR", "SOL-EUR", "XRP-EUR", "Depunere"]
LUNI = {1:"Ian", 2:"Feb", 3:"Mar", 4:"Apr", 5:"Mai", 6:"Iun", 7:"Iul", 8:"Aug", 9:"Sep", 10:"Oct", 11:"Noi", 12:"Dec"}

def fmt_dt(raw):
    p = pd.to_datetime(str(raw), errors="coerce")
    return (p.strftime("%Y-%m-%d %H:%M"), f"{p.day:02d} {LUNI[p.month]} {p.year}") if pd.notna(p) else (str(raw), str(raw)[:10])

@st.cache_data(ttl=55)
def tbl_kraken_ist(df, pair):
    if df.empty or "type" not in df.columns: return pd.DataFrame()
    df, mt, rows = prep_kr(df), pair.split("-")[0].upper(), []
    tr = df[df["type"].astype(str).str.lower() == "trade"]
    if not tr.empty and "refid" in tr.columns:
        for _, g in tr.groupby("refid", sort=False):
            cr, er = g[g["mon"] == mt], g[g["mon"] == "EUR"]
            if not cr.empty:
                cant = float(cr["amt"].sum()); ev = abs(float(er["amt"].sum())) if not er.empty else 0.0; fv = float(er["fee_n"].sum()) if not er.empty else float(cr["fee_n"].sum())
                zs, zf = fmt_dt(cr["time"].iloc[0] if "time" in cr.columns else ""); pr = (ev / abs(cant)) if abs(cant) > 0 else 0.0
                rows.append({"_s": zs, "Data": zf, "Tip": "Cumpărare" if cant > 0 else "Vânzare", "Cantitate": round(abs(cant), 6), "Preț (€)": round(pr, 4 if pr < 5 else 2), "Taxă (€)": round(fv, 2), "Total (€)": round(ev + fv if cant > 0 else ev - fv, 2)})
    dl = info_live(pair); pc = dl["p"] if dl else 0.0
    for _, r in df[(df["type"].astype(str).str.lower().isin(["staking", "earn", "reward"])) & (df["mon"] == mt) & (df["amt"] > 0)].iterrows():
        zs, zf = fmt_dt(r.get("time", "")); cr = float(r["amt"])
        rows.append({"_s": zs, "Data": zf, "Tip": "Recompensă Earn", "Cantitate": round(cr, 6), "Preț (€)": round(pc, 4 if pc < 5 else 2), "Taxă (€)": 0.0, "Total (€)": round(cr * pc, 2)})
    res = pd.DataFrame(rows)
    return res.sort_values("_s", ascending=False).drop(columns=["_s"]).reset_index(drop=True) if not res.empty else res

@st.cache_data(ttl=55)
def tbl_kraken_dep(df):
    if df.empty or "type" not in df.columns: return pd.DataFrame()
    df = prep_kr(df); deps = df[(df["type"].astype(str).str.lower() == "deposit") & (df["amt"] > 0)]; rows = []
    for _, r in deps.iterrows():
        m, cant, fee = r["mon"], float(r["amt"]), float(r["fee_n"]); zs, zf = fmt_dt(r.get("time", ""))
        ve = (cant - fee) if m == "EUR" else cant * ((info_live(f"{m}-EUR") or {}).get("p", 0.0))
        rows.append({"_s": zs, "Data": zf, "Tip": "Depunere EUR" if m == "EUR" else f"Transfer {m}", "Activ": m, "Cantitate": round(cant, 2 if m == "EUR" else 6), "Taxă (€)": round(fee, 2), "Valoare (€)": round(ve, 2)})
    res = pd.DataFrame(rows)
    return res.sort_values("_s", ascending=False).drop(columns=["_s"]).reset_index(drop=True) if not res.empty else res

@st.cache_data(ttl=55)
def spark_7d(pairs_t):
    out = {}
    try:
        raw = yf.download(list(pairs_t), period="7d", interval="1h", group_by="ticker", progress=False, threads=True)
        for p in pairs_t:
            try:
                cl = raw[p]["Close"].dropna() if len(pairs_t) > 1 else raw["Close"].dropna()
                if len(cl) >= 2:
                    v = cl.values.tolist(); mn, mx = min(v), max(v); rng = (mx - mn) or 1.0
                    out[p] = {"pts": " ".join(f"{i*(100/(len(v)-1)):.1f},{26-((x-mn)/rng)*22:.1f}" for i, x in enumerate(v)), "chg": (v[-1] - v[0]) / v[0] * 100}
            except Exception: pass
    except Exception: pass
    return out

def kraken_cards_html(dk):
    tk_df, pairs = tbl_kraken(dk), ("BTC-EUR", "ETH-EUR", "SOL-EUR", "XRP-EUR")
    names = {"BTC-EUR": "Bitcoin", "ETH-EUR": "Ethereum", "SOL-EUR": "Solana", "XRP-EUR": "XRP"}
    sp_m = spark_7d(pairs); tot = float(tk_df["Valoare piață"].sum()) if not tk_df.empty else 0.0; cards = ""
    for p in pairs:
        row = tk_df[tk_df["Tiker"] == p].iloc[0] if (not tk_df.empty and p in tk_df["Tiker"].values) else None
        dl = info_live(p) or {"p": 0.0, "rsi": None, "sma": ""}
        pc = float(row["Preț curent"]) if row is not None else dl["p"]; pm = float(row["Preț mediu"]) if row is not None else 0.0
        cant = float(row["Cantit."]) if row is not None else 0.0; val = float(row["Valoare piață"]) if row is not None else 0.0; prof = float(row["Profit / Pierdere"]) if row is not None else 0.0
        rsi = row["RSI (14)"] if row is not None else dl["rsi"]; sma = row["vs SMA 200 %"] if row is not None else dl["sma"]
        pond = (val / tot * 100) if tot > 0 else 0.0; sp = sp_m.get(p, {"pts": "0,14 100,14", "chg": 0.0})
        cc = "#34d399" if sp["chg"] >= 0 else "#f87171"; cp = "#34d399" if prof >= 0 else "#f87171"; cr = "#34d399" if (rsi is not None and rsi < 30) else ("#f87171" if (rsi is not None and rsi > 70) else "#93c5fd")
        p_fmt = f"{pc:,.4f}" if pc < 5 else f"{pc:,.2f}"
        pm_fmt = f"{pm:,.4f}" if (0 < pm < 5) else f"{pm:,.2f}"
        rsi_txt = f"{rsi:.1f}" if rsi is not None else "—"
        cards += f"<div class='kc'><div class='kc-top'><div><span class='kc-sym'>{p.split('-')[0]}</span> <span class='kc-nm'>{names[p]}</span></div><div style='color:{cc};font-weight:700;font-size:11px;'>{'▲' if sp['chg']>=0 else '▼'} {sp['chg']:+.2f}%</div></div><div class='kc-mid'><div><div class='kc-p'>{p_fmt} €</div><div class='kc-sub'>Mediu: {pm_fmt} €</div></div><svg viewBox='0 0 100 28' class='kc-svg'><polyline fill='none' stroke='{cc}' stroke-width='2' points='{sp['pts']}'/></svg></div><div class='kc-ind'><span>RSI: <b style='color:{cr}'>{rsi_txt}</b></span><span>SMA200: <b>{sma or '—'}</b></span></div><div class='kc-bot'><div><span>Deținut</span><b>{cant:.5f}</b></div><div><span>Valoare</span><b>{val:,.2f} €</b></div><div><span>Profit</span><b style='color:{cp}'>{prof:+.2f} €</b></div></div><div class='kc-bar-wrap'><div class='kc-bar-lbl'><span>Pondere Kraken</span><span>{pond:.1f}%</span></div><div class='kc-bar-bg'><div class='kc-bar-fill' style='width:{min(100.0, pond):.1f}%;'></div></div></div></div>"
    return f"<style>.kc-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:4px;font-family:'Segoe UI',sans-serif;}}.kc{{background:#132238;border:1px solid #26436c;border-radius:8px;padding:10px 12px;display:flex;flex-direction:column;gap:6px;}}.kc-top,.kc-mid,.kc-bot,.kc-bar-lbl{{display:flex;justify-content:space-between;align-items:center;}}.kc-sym{{font-size:14px;font-weight:800;color:#facc15;}}.kc-nm{{font-size:11px;color:#94a3b8;margin-left:3px;}}.kc-p{{font-size:16px;font-weight:800;color:#f1f5f9;line-height:1.1;}}.kc-sub{{font-size:10.5px;color:#93c5fd;margin-top:2px;}}.kc-svg{{width:95px;height:28px;overflow:visible;}}.kc-ind{{display:flex;justify-content:space-between;font-size:10.5px;color:#cbd5e1;background:#0b111e;padding:4px 8px;border-radius:5px;}}.kc-bot{{font-size:10.5px;border-top:1px solid #1e3a5f;padding-top:6px;}}.kc-bot div{{display:flex;flex-direction:column;}}.kc-bot span{{color:#94a3b8;font-size:9.5px;}}.kc-bot b{{color:#f1f5f9;font-size:11px;}}.kc-bar-lbl{{font-size:9.5px;color:#93c5fd;margin-bottom:2px;}}.kc-bar-bg{{width:100%;height:4px;background:#0b111e;border-radius:3px;overflow:hidden;}}.kc-bar-fill{{height:100%;background:linear-gradient(90deg,#3b82f6,#facc15);border-radius:3px;}}</style><div class='kc-grid'>{cards}</div>"

@st.cache_data(ttl=55)
def idx_html(tk, nm):
    try:
        tk_o = yf.Ticker(tk); c = tk_o.history(period="5d")["Close"]; p_live = getattr(tk_o.fast_info, "last_price", None)
        lp = float(p_live) if (p_live and p_live > 0) else float(c.iloc[-1]); p = (lp - c.iloc[-2]) / c.iloc[-2] * 100
        return f"<div class='idx'><div class='lbl'>{nm}</div><div class='val'>{lp:,.2f}</div><div class='pct' style='color:{'#10b981' if p>=0 else '#ef4444'}'>{'▲' if p>=0 else '▼'} {p:+.2f}%</div></div>"
    except Exception: return f"<div class='idx'><div class='lbl'>{nm}</div><div class='val'>—</div><div class='pct'>N/A</div></div>"

def refresh_live():
    for fn in (gh_get, fx_live, info_live, spark_7d, tbl_xtb, tbl_div, tbl_kraken, tbl_kraken_ist, tbl_kraken_dep, idx_html): fn.clear()

@st.fragment(run_every=60)
def header_live():
    now = time.time()
    if "t0" not in st.session_state or (now - st.session_state.t0) >= 59.0: st.session_state.t0 = now; refresh_live()
    el = max(0.0, min(59.9, now - st.session_state.t0)); es, us = datetime.now(ZoneInfo("Europe/Madrid")), datetime.now(ZoneInfo("America/New_York"))
    st_f = lambda a, b: "<span class='st-red'>● ÎNCHIS</span>" if es.weekday() >= 5 else ("<span class='st-yel'>● AȘTEPT</span>" if es.hour*60+es.minute < a else ("<span class='st-grn'>● DESCHIS</span>" if es.hour*60+es.minute <= b else "<span class='st-red'>● ÎNCHIS</span>"))
    dx = cur_xtb(gh_get("date_xtb.csv")[0]); dk = prep_kr(gh_get("date_kraken.csv")[0]) if not gh_get("date_kraken.csv")[0].empty else pd.DataFrame()
    cx = dx[dx["_tip_raport"] == "XTB Cash"] if (not dx.empty and "_tip_raport" in dx.columns) else pd.DataFrame()
    tc = cx["Type"].astype(str).str.lower() if not cx.empty else pd.Series(dtype=str)
    dep_x = float(num(cx[tc.str.contains("deposit")]["Amount"]).clip(lower=0).sum()) if not cx.empty else 0.0
    ret_x = float(abs(num(cx[tc.str.contains("withdraw|payout")]["Amount"]).sum())) if not cx.empty else 0.0
    div_x = float(num(cx[tc.str.contains("divident|dividend|withholding")]["Amount"]).sum()) if not cx.empty else 0.0
    dk_dep = tbl_kraken_dep(dk); dep_k = float(dk_dep["Valoare (€)"].sum()) if not dk_dep.empty else 0.0
    ret_k = float(abs(num(dk[(dk["type"].astype(str).str.lower() == "withdrawal") & (dk["mon"] == "EUR")]["amount"]).sum())) if not dk.empty else 0.0
    tx, tk = tbl_xtb(dx), tbl_kraken(dk)
    inv_x, inv_k = float(tx["Valoare investită"].sum()) if not tx.empty else 0.0, float(tk["Valoare investită"].sum()) if not tk.empty else 0.0
    earn_k = float((tk["Recomp. Earn"] * tk["Preț curent"]).sum()) if not tk.empty else 0.0
    px, pk = float(tx["Profit / Pierdere"].sum()) if not tx.empty else 0.0, float(((tk["Cantit."] - tk["Recomp. Earn"]) * tk["Preț curent"] - tk["Valoare investită"]).sum()) if not tk.empty else 0.0
    box = lambda t, s, v, c="#34d399", sg="": f"<div class='stat'><div class='lbl'>{t}</div><div class='pct' style='color:#94a3b8;margin:0.5px 0;'>{s}</div><div class='val' style='color:{c};font-weight:900;font-size:7px;margin:0;'>{sg}{v:,.2f} €</div></div>"
    if st.session_state.get("b1"): ch = f"{box('Depozit','XTB',dep_x)}{box('Retragere','XTB',ret_x,'#f87171','-' if ret_x>0 else '')}{box('Investit','XTB',inv_x)}{box('Profit','XTB',px,'#34d399' if px>=0 else '#f87171','+' if px>0 else '')}{box('Divident','Net XTB',div_x,'#34d399' if div_x>=0 else '#f87171')}"
    elif st.session_state.get("b2"): ch = f"{box('Depozit','Kraken',dep_k)}{box('Retragere','Kraken',ret_k,'#f87171','-' if ret_k>0 else '')}{box('Investit','Kraken',inv_k)}{box('EARN','Kraken',earn_k)}{box('Profit','Kraken',pk,'#34d399' if pk>=0 else '#f87171','+' if pk>0 else '')}"
    else: ch = f"{box('Depozit','XTB + Kraken',dep_x+dep_k)}{box('Retragere','XTB + Kraken',ret_x+ret_k,'#f87171','-' if (ret_x+ret_k)>0 else '')}{box('Investit','XTB + Kraken',inv_x+inv_k)}{box('Profit','XTB + Kraken',px+pk,'#34d399' if (px+pk)>=0 else '#f87171','+' if (px+pk)>0 else '')}"
    uid = int(st.session_state.t0 * 1000)
    css = f"<style>.stApp{{background:#0b111e;color:#f1f5f9;}}.block-container{{padding:0.6rem 1rem!important;max-width:100%!important;}}header[data-testid='stHeader']{{background:transparent;pointer-events:none;}}header[data-testid='stHeader'] *{{pointer-events:auto;}}.wrap{{display:flex;align-items:stretch;gap:5px;width:calc(100% - 175px);font-family:'Segoe UI',sans-serif;margin-bottom:4px;}}.idx,.box,.stat{{background:#132238;border:1px solid #26436c;border-radius:4px;padding:3px 6px;white-space:nowrap;display:flex;flex-direction:column;justify-content:center;box-sizing:border-box;}}.idx{{flex:0 0 68px;text-align:center;}}.box{{flex:0 0 auto;}}.stat{{flex:1 1 0;min-width:0;text-align:center;}}.lbl{{font-size:4.25px;font-weight:600;color:#93c5fd;line-height:1.1;}}.val{{font-size:5.5px;font-weight:700;margin:1px 0;line-height:1.1;}}.pct{{font-size:4.5px;font-weight:600;line-height:1.1;}}.hdr{{border-bottom:1px solid #1e3a5f;padding-bottom:1px;margin-bottom:1px;font-size:4.5px;font-weight:600;color:#cbd5e1;text-align:center;}}.row{{display:flex;justify-content:space-between;gap:6px;font-size:4.75px;padding:0.5px 0;}}.st-grn{{color:#34d399;font-weight:600;}}.st-red{{color:#f87171;font-weight:600;}}.st-yel{{color:#fbbf24;font-weight:600;}}.prog-bg{{width:calc(100% - 175px);height:2px;background:#1e293b;border-radius:2px;overflow:hidden;margin-bottom:8px;}}.prog-bar-{uid}{{height:100%;width:0%;background:linear-gradient(90deg,#3b82f6,#34d399);animation:load60-{uid} 60s linear -{el:.2f}s forwards;}}@keyframes load60-{uid}{{from{{width:0%;}}to{{width:100%;}}}}div.stButton>button{{background:#132238;color:#93c5fd;border:1px solid #26436c;border-radius:6px;font-size:12px;padding:4px 12px;}}button[kind='primary'],button[kind='primary'] *{{color:#facc15!important;border-color:#facc15!important;background:#132238!important;}}div.stButton>button[kind='tertiary'],div.stButton>button[kind='tertiary']:hover,div.stButton>button[kind='tertiary']:focus{{background:transparent!important;border:none!important;box-shadow:none!important;padding:0!important;min-height:0!important;height:auto!important;line-height:1.1!important;margin:-6px 0 -8px 2px!important;}}div.stButton>button[kind='tertiary'] p{{color:#f1f5f9!important;font-size:11px!important;font-weight:600!important;margin:0!important;white-space:nowrap!important;}}</style>"
    st.markdown(f"{css}<div class='wrap'>{idx_html('^GSPC','S&P 500')}{idx_html('^IXIC','NASDAQ')}{idx_html('^VIX','VIX')}<div class='box'><div class='hdr'>🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</div><div class='row'><span>🇺🇸 Wall Street:</span>{st_f(930,1320)}</div><div class='row'><span>🇪🇺 Europa / Madrid:</span>{st_f(540,1050)}</div><div class='row'><span>₿ Piața Crypto:</span><span class='st-grn'>● DESCHIS</span></div></div>{ch}</div><div class='prog-bg'><div class='prog-bar-{uid}'></div></div>", unsafe_allow_html=True)

def importa(fisiere):
    ext, msgs, ok_all = [], [], True
    for f in fisiere:
        b = f.read()
        ext += [(s, z.read(s)) for z in [zipfile.ZipFile(io.BytesIO(b))] for s in z.namelist() if not s.endswith("/") and s.split(".")[-1].lower() in ["csv", "xlsx", "xls", "xml"]] if f.name.lower().endswith(".zip") else [(f.name, b)]
    for nm, bd in ext:
        cnt, tbls = nm.split("/")[-1].split("_20")[0], []
        if nm.lower().endswith(".csv"): tbls = [("AUTO", pd.read_csv(io.BytesIO(bd)))]
        elif nm.lower().endswith(("xlsx", "xls")):
            ex = pd.ExcelFile(io.BytesIO(bd))
            for sh in ex.sheet_names:
                d = ex.parse(sh)
                for i in range(min(25, len(d))):
                    if sum(1 for k in ["position", "symbol", "ticker", "open price", "volume", "type", "id", "amount"] if k in [str(x).lower().strip() for x in d.iloc[i].values]) >= 3:
                        d.columns = d.iloc[i]; d = d.iloc[i+1:].loc[:, [c for c in d.columns if pd.notna(c) and not str(c).startswith("Unnamed")]].dropna(how="all")
                        d = d[~d[d.columns[0]].astype(str).str.lower().str.contains("total", na=False) & d[d.columns[0]].notna()]
                        if not d.empty: tbls.append((sh, d))
                        break
        for sh, dfn in tbls:
            cs, sl = [str(c).lower().strip() for c in dfn.columns], str(sh).lower()
            et, fis = ("KRAKEN", "date_kraken.csv") if "txid" in cs else (("XTB Cash", "date_xtb.csv") if "cash" in sl or "comment" in cs else (("XTB Open", "date_xtb.csv") if "open" in sl else (("XTB Closed", "date_xtb.csv") if "closed" in sl or "close price" in cs else ("NECUNOSCUT", ""))))
            if et == "NECUNOSCUT": continue
            dfn["_cont"], dfn["_tip_raport"] = cnt, et
            if fis == "date_xtb.csv": dfn = cur_xtb(dfn)
            dfv, sha = gh_get(fis)
            if not dfv.empty:
                dc = cur_xtb(dfv) if fis == "date_xtb.csv" else dfv
                comb = cur_xtb(pd.concat([dc, dfn[[c not in set(amp(dc, et)) for c in amp(dfn, et)]]], ignore_index=True)) if fis == "date_xtb.csv" else pd.concat([dc, dfn[[c not in set(amp(dc, et)) for c in amp(dfn, et)]]], ignore_index=True)
                ad = len(comb) - len(dc)
            else: comb, ad = dfn, len(dfn)
            if ad > 0:
                if gh_save(fis, comb, sha): msgs.append(f"✅ **{et}**: +{ad} achiziții noi salvate")
                else: ok_all = False; msgs.append(f"❌ Eroare salvare {fis}")
            else: msgs.append(f"ℹ️ **{et}**: Toate achizițiile există deja în listă (0 adăugate)")
    st.cache_data.clear(); st.session_state.pop("t0", None)
    return ok_all, msgs

def toggle(k):
    st.session_state[k] = not st.session_state.get(k, False)
    if k == "b1" and st.session_state.b1: st.session_state.xtb_tab = None
    if k == "b2" and st.session_state.b2: st.session_state.kr_tab = None
    if k in ("b1", "b2", "b3") and st.session_state[k]:
        for x in ("b1", "b2", "b3"):
            if x != k: st.session_state[x] = False

for k, v in [("imp", False), ("err", False), ("msg", []), ("b1", False), ("b2", False), ("b3", False), ("xtb_tab", None), ("kr_tab", None), ("watchlist", [])]: st.session_state.setdefault(k, v)
header_live()

btns = [("Portofoliu XTB", "b1"), ("Kraken", "b2"), ("Recomandat XTB", "b3"), ("⚠️ Eroare Import" if st.session_state.err else ("✖ Închide Import" if st.session_state.imp else "📥 Importă Fișiere"), "imp")]
if st.session_state.err: st.markdown("<style>div[data-testid='stHorizontalBlock'] div:last-child button,div[data-testid='stHorizontalBlock'] div:last-child button *{background:#7f1d1d!important;color:#fca5a5!important;border-color:#ef4444!important;}</style>", unsafe_allow_html=True)
for col, (lbl, k) in zip(st.columns(len(btns)), btns):
    with col: st.button(lbl, key=f"btn_{k}", type="primary" if st.session_state.get(k) else "secondary", use_container_width=True, on_click=lambda key=k: (st.session_state.update(imp=not st.session_state.imp, err=False) if key == "imp" else toggle(key)))

if st.session_state.msg:
    for m in st.session_state.msg: (st.success if m.startswith("✅") else (st.info if m.startswith("ℹ️") else st.error))(m)
    if not st.session_state.err: time.sleep(5); st.session_state.msg = []; st.rerun()

if st.session_state.imp:
    up = st.file_uploader("Fișiere XTB / Kraken:", type=["zip", "xlsx", "xls", "csv", "xml"], accept_multiple_files=True)
    if up and st.button(f"🚀 Salvează pe GitHub ({len(up)})", use_container_width=True):
        ok, ms = importa(up); st.session_state.msg, st.session_state.err, st.session_state.imp = ms, not ok, not ok; st.rerun()

@st.fragment
def zona_dividente(d_sum, d_det):
    c_st, c_dr = st.columns([1.05, 1])
    sel_rows = st.session_state.get("tbl_div_sum", {}).get("selection", {}).get("rows", [])
    sel_tk = d_sum.iloc[sel_rows[0]]["Tiker"] if sel_rows else None
    with c_st: st.dataframe(d_sum.style.format({"Net (€)": "{:.2f}"}).apply(lambda r: ["color: #facc15; font-weight: 700;" if (c == "Tiker" and r["Tiker"] == sel_tk) else "" for c in r.index], axis=1), use_container_width=True, hide_index=True, on_select="rerun", selection_mode="single-row", key="tbl_div_sum")
    with c_dr:
        if sel_tk: st.dataframe(d_det[d_det["Tiker"] == sel_tk].drop(columns=["Tiker", "_an", "_lu"]).reset_index(drop=True).style.format({"Brut (€)": "{:.2f}", "Impozit (€)": "{:.2f}", "Net (€)": "{:.2f}"}), use_container_width=True, hide_index=True)
        elif not d_det.empty:
            ani = sorted([int(a) for a in d_det["_an"].unique() if a >= 2025]); opt = st.selectbox("Vizualizare:", ["Dividente"] + [str(a) for a in ani], key="div_graf_sel", label_visibility="collapsed"); luni_ord = ["Ian", "Feb", "Mar", "Apr", "Mai", "Iun", "Iul", "Aug", "Sep", "Oct", "Noi", "Dec"]
            if opt == "Dividente": st.bar_chart(pd.DataFrame({"An": [str(a) for a in ani], "Net (€)": d_det[d_det["_an"] >= 2025].groupby("_an")["Net (€)"].sum().reindex(ani, fill_value=0.0).values}).set_index("An"), color="#34d399", height=280)
            else:
                sub_an = d_det[(d_det["_an"] == int(opt)) & (d_det["Brut (€)"] > 0)]
                st.bar_chart(pd.DataFrame({"Luna": pd.Categorical(luni_ord, categories=luni_ord, ordered=True), "Nr. Dividente": [int((sub_an["_lu"] == m).sum()) for m in range(1, 13)]}).set_index("Luna"), color="#facc15", height=280)

HR = "<hr style='border:none;border-top:2px solid #fff;margin:6px 0 12px 0;'>"
if st.session_state.b1:
    cur_t = st.session_state.get("xtb_tab")
    for col_t, tb in zip(st.columns(len(XTB_TABS)), XTB_TABS):
        with col_t: st.button(f"{'⭐' if cur_t == tb else '☆'} {tb}", key=f"xtb_t_{tb}", type="tertiary", on_click=lambda t=tb: st.session_state.update(xtb_tab=None if st.session_state.get("xtb_tab") == t else t))
    st.markdown(HR, unsafe_allow_html=True)
    if cur_t:
        if cur_t == "Urmareste":
            c1, c2 = st.columns([4, 1])
            with c1: nk = st.text_input("Adaugă tiker:", key="wl_in", label_visibility="collapsed", placeholder="Adaugă tiker la Urmărește (ex: AAPL.US, NVDA.US)...")
            with c2:
                if st.button("➕ Adaugă", use_container_width=True) and nk.strip():
                    if nk.strip().upper() not in st.session_state.watchlist: st.session_state.watchlist.append(nk.strip().upper())
                    st.rerun()
        dx, _ = gh_get("date_xtb.csv")
        if cur_t == "Dividente" and not dx.empty: zona_dividente(*tbl_div(dx))
        elif not dx.empty or cur_t == "Urmareste": st.dataframe(fil_xtb(dx, cur_t), use_container_width=True, hide_index=True)
if st.session_state.b2:
    cur_k = st.session_state.get("kr_tab")
    for col_k, kb in zip(st.columns(len(KR_TABS)), KR_TABS):
        with col_k: st.button(f"{'⭐' if cur_k == kb else '☆'} {kb}", key=f"kr_t_{kb}", type="tertiary", on_click=lambda t=kb: st.session_state.update(kr_tab=None if st.session_state.get("kr_tab") == t else t))
    st.markdown(HR, unsafe_allow_html=True); dk, _ = gh_get("date_kraken.csv")
    if cur_k:
        if not dk.empty: st.dataframe(tbl_kraken(dk) if cur_k == "Portofoliu" else (tbl_kraken_dep(dk) if cur_k == "Depunere" else tbl_kraken_ist(dk, cur_k)), use_container_width=True, hide_index=True)
    else: st.markdown(kraken_cards_html(dk), unsafe_allow_html=True)
if st.session_state.b3: st.markdown(HR, unsafe_allow_html=True); st.info("Secțiunea **Recomandat XTB** este pregătită.")
