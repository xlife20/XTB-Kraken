import base64, hashlib, io, time, zipfile
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd, requests, streamlit as st, yfinance as yf

st.set_page_config(page_title="XTB & Kraken Live", page_icon="🏦", layout="wide")
URL_API = f"https://{'.'.join(['api', 'github', 'com'])}/repos/{st.secrets.get('GITHUB_REPO', 'xlife20/XTB-Kraken')}/contents/"
HDR = {"Authorization": f"token {st.secrets.get('GITHUB_TOKEN', '')}", "Accept": "application/vnd.github.v3+json"}

@st.cache_data(ttl=300)
def gh_get(f):
    r = requests.get(URL_API + f, headers=HDR)
    return (pd.read_csv(io.StringIO(base64.b64decode(r.json()["content"]).decode())), r.json()["sha"]) if r.status_code == 200 else (pd.DataFrame(), None)

def gh_save(f, df, sha=None):
    p = {"message": f"Update {f}", "content": base64.b64encode(df.to_csv(index=False).encode()).decode()}
    if sha: p["sha"] = sha
    return requests.put(URL_API + f, json=p, headers=HDR).status_code in (200, 201)

def num(s): return pd.to_numeric(s.astype(str).str.replace(",", "."), errors="coerce").fillna(0.0)

def amprenta_rand(df, tip):
    chei = ["Position", "ID", "Ticker", "Symbol", "Type", "Volume", "Open Price", "Open price", "Open Time (UTC)", "Open time", "Time", "Amount", "Comment", "txid"]
    cols = [c for c in chei if c in df.columns] or [c for c in df.columns if not str(c).startswith("_")]
    return [hashlib.md5(f"{tip}|{'|'.join(x.strip() for x in row)}".encode()).hexdigest() for row in df[cols].fillna("").astype(str).values.tolist()]

def curata_xtb(df):
    if df.empty or "_tip_raport" not in df.columns: return df
    parts = []
    for tip, g in df.groupby("_tip_raport", sort=False):
        g = g.copy()
        if tip == "XTB Open":
            dts = [c for c in g.columns if "open time" in str(c).lower()]
            if dts:
                ok = pd.Series(False, index=g.index)
                for cd in dts: ok |= g[cd].notna() & g[cd].astype(str).str.strip().ne("") & g[cd].astype(str).str.lower().ne("nan")
                g = g[ok]
        if not g.empty:
            g["_k"] = amprenta_rand(g, tip)
            parts.append(g.drop_duplicates(subset=["_k"], keep="last").drop(columns=["_k"]))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=df.columns)

@st.cache_data(ttl=300)
def curs_live():
    c = {"EUR": 1.0, "USD": 0.92, "GBP": 1.17, "CHF": 1.06, "PLN": 0.23}
    for m in ["USD", "GBP", "CHF", "PLN", "DKK", "SEK"]:
        try:
            d = yf.Ticker(f"EUR{m}=X").history(period="2d")["Close"]
            if not d.empty and d.iloc[-1] > 0: c[m] = 1.0 / float(d.iloc[-1])
        except Exception: pass
    return c

@st.cache_data(ttl=3600)
def curs_ist(mon, dt_str):
    mon = mon.upper().strip()
    if mon == "EUR": return 1.0
    try:
        dt = pd.to_datetime(dt_str)
        d = yf.Ticker(f"EUR{mon}=X").history(start=(dt - pd.Timedelta(days=4)).strftime("%Y-%m-%d"), end=(dt + pd.Timedelta(days=2)).strftime("%Y-%m-%d"))["Close"]
        if not d.empty and float(d.iloc[-1]) > 0: return 1.0 / float(d.iloc[-1])
    except Exception: pass
    return {"USD": 0.92, "GBP": 1.17, "CHF": 1.06, "PLN": 0.23}.get(mon, 1.0)

def yf_sym(s):
    s = str(s).strip().upper()
    for k, v in {".US": "", ".UK": ".L", ".ES": ".MC", ".IT": ".MI", ".FR": ".PA", ".NL": ".AS", ".CH": ".SW", ".PL": ".WA"}.items():
        if s.endswith(k): return s[:-len(k)] + v
    return s

@st.cache_data(ttl=300)
def info_live(sym):
    try:
        tk = yf.Ticker(sym); cl = tk.history(period="1y")["Close"].dropna()
        if cl.empty: return None
        p = float(cl.iloc[-1]); d = cl.diff()
        rs = d.clip(lower=0).ewm(alpha=1/14, min_periods=14).mean() / (-d.clip(upper=0)).ewm(alpha=1/14, min_periods=14).mean()
        rsi = round(float((100 - 100 / (1 + rs)).iloc[-1]), 1) if len(cl) >= 15 else None
        sma = f"{((p - float(cl.rolling(200).mean().iloc[-1])) / float(cl.rolling(200).mean().iloc[-1]) * 100):+.2f}%" if len(cl) >= 200 else ""
        inf = tk.info or {}; mon = str(inf.get("currency") or "EUR"); div = float(inf.get("dividendRate") or 0.0)
        if mon == "GBp": p /= 100.0; mon = "GBP"
        return {"nume": inf.get("longName") or inf.get("shortName") or sym, "sec": inf.get("sector") or ("ETF" if inf.get("quoteType") == "ETF" else "Acțiuni"), "mon": mon.upper(), "p": p, "rsi": rsi, "sma": sma, "div": div}
    except Exception: return None

def get_open_xtb(df):
    df = curata_xtb(df)
    op = df[df["_tip_raport"] == "XTB Open"].copy() if not df.empty and "_tip_raport" in df.columns else pd.DataFrame()
    if op.empty: return op
    op["v"] = num(op["Volume"]); op["pr"] = 0.0; op["pu"] = 0.0
    for c in [c for c in op.columns if "open" in str(c).lower() and "price" in str(c).lower()]: op["pr"] = op["pr"].where(op["pr"] > 0, num(op[c]))
    for c in [c for c in op.columns if any(k in str(c).lower() for k in ["purchase", "open value", "valor"])]: op["pu"] = op["pu"].where(op["pu"] > 0, num(op[c]))
    return op[op["v"] > 0]

@st.cache_data(ttl=300)
def tabel_xtb(df):
    df = curata_xtb(df); op = get_open_xtb(df)
    if op.empty: return pd.DataFrame()
    divs = {}
    for _, r in df[(df["_tip_raport"] == "XTB Cash") & (df["Type"].astype(str).str.lower().str.contains("divident|dividend|withholding"))].iterrows():
        k = str(r.get("Comment", "")).upper().split()[0] if str(r.get("Comment", "")).split() else ""
        if k: divs[k] = divs.get(k, 0.0) + (pd.to_numeric(str(r["Amount"]).replace(",", "."), errors="coerce") or 0.0)
    c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1])
    c_in = next((c for c in op.columns if "instrument" in str(c).lower()), None)
    dts = [c for c in op.columns if "open time" in str(c).lower()]
    fx, rows = curs_live(), []
    for sym, g in op.groupby(c_tk, sort=False):
        s_str = str(sym).strip(); yfs = yf_sym(s_str); act = float(g["v"].sum()); pm = float((g["v"] * g["pr"]).sum() / act)
        dl = info_live(yfs) or {"nume": yfs, "sec": "Acțiuni", "mon": "GBP" if s_str.upper().endswith(".UK") else ("USD" if s_str.upper().endswith(".US") else "EUR"), "p": pm, "rsi": None, "sma": "", "div": 0.0}
        if s_str.upper().endswith(".UK") and dl["mon"] == "GBP" and pm > dl["p"] * 20: pm /= 100.0
        raw_in = str(g[c_in].dropna().iloc[0]).strip() if (c_in and not g[c_in].dropna().empty) else ""
        comp = raw_in if (raw_in and raw_in.lower() != "nan") else dl["nume"]
        inv = float(g["pu"].sum()) if g["pu"].sum() > 0 else sum(float(r["v"] * r["pr"]) * curs_ist(dl["mon"], next((r[cd] for cd in dts if pd.notna(r[cd])), datetime.now())) for _, r in g.iterrows())
        pia = act * dl["p"] * fx.get(dl["mon"], 1.0); dv = max(0.0, divs.get(s_str.upper(), 0.0)); d_an = act * dl["div"] * fx.get(dl["mon"], 1.0); prof = pia - inv + dv
        rows.append({"Tiker": yfs, "Companie": comp, "Sector": dl["sec"], "Acțiuni": round(act, 4), "Preț mediu": round(pm, 4 if pm < 5 else 2), "RSI (14)": dl["rsi"], "vs SMA 200 %": dl["sma"], "Preț curent": round(dl["p"], 4 if dl["p"] < 5 else 2), "Mon.": dl["mon"], "Valoare investită": round(inv, 2), "Valoare piață": round(pia, 2), "Divid.": round(dv, 2), "Divid. / an (Est.)": round(d_an, 2), "Div. %": f"{(dl['div']/dl['p']*100):.2f}%" if dl["p"] and dl["div"] else "", "YoC %": f"{(dl['div']/pm*100):.2f}%" if pm and dl["div"] else "", "Profit / Pierdere": round(prof, 2), "Rand. %": f"{(prof/inv*100):+.2f}%" if inv else "+0.00%", "_r": pia})
    res = pd.DataFrame(rows)
    if not res.empty:
        tot = res["_r"].sum(); res["Pond. %"] = res["_r"].apply(lambda x: f"+{(x/tot*100):.2f}%" if tot else "+0.00%")
        res = res.sort_values("_r", ascending=False).drop(columns=["_r"]).reset_index(drop=True)
    return res

@st.cache_data(ttl=300)
def tabel_kraken(df):
    if df.empty or "type" not in df.columns: return pd.DataFrame()
    if "txid" in df.columns: df = df.drop_duplicates(subset=["txid"], keep="last").copy()
    df["amt"] = num(df["amount"]); df["fee_n"] = num(df["fee"]) if "fee" in df.columns else 0.0
    df["mon"] = df["asset"].astype(str).str.upper().str.strip().str.replace(".F", "", regex=False).str.replace(".S", "", regex=False).replace({"XXBT": "BTC", "XBT": "BTC", "XETH": "ETH", "XXRP": "XRP", "ZEUR": "EUR"})
    earn_map = {}
    for _, r in df[df["type"].astype(str).str.lower().isin(["staking", "earn", "reward"])].iterrows():
        if r["mon"] != "EUR" and r["amt"] > 0: earn_map[r["mon"]] = earn_map.get(r["mon"], 0.0) + float(r["amt"])
    tr = df[df["type"].astype(str).str.lower() == "trade"].copy()
    if "time" in tr.columns: tr = tr.sort_values("time")
    stoc = {}
    if not tr.empty and "refid" in tr.columns:
        for _, g in tr.groupby("refid", sort=False):
            eur_r, cry_r = g[g["mon"] == "EUR"], g[g["mon"] != "EUR"]
            if not eur_r.empty and not cry_r.empty:
                eur_net = float(eur_r["amt"].sum() - eur_r["fee_n"].sum())
                for _, cr in cry_r.iterrows():
                    m, cant = cr["mon"], float(cr["amt"])
                    stoc.setdefault(m, {"cant": 0.0, "cost": 0.0})
                    if cant > 0: stoc[m]["cant"] += cant; stoc[m]["cost"] += abs(eur_net)
                    elif cant < 0 and stoc[m]["cant"] > 0:
                        prop = min(1.0, abs(cant) / stoc[m]["cant"]); stoc[m]["cost"] *= (1.0 - prop); stoc[m]["cant"] = max(0.0, stoc[m]["cant"] + cant)
    for m, ec in earn_map.items(): stoc.setdefault(m, {"cant": 0.0, "cost": 0.0}); stoc[m]["cant"] += ec
    nmap = {"BTC": "Bitcoin EUR", "ETH": "Ethereum EUR", "SOL": "Solana EUR", "XRP": "XRP EUR", "ADA": "Cardano EUR", "DOT": "Polkadot EUR", "LINK": "Chainlink EUR"}
    rows = []
    for m, info in stoc.items():
        cant = info["cant"]
        if cant <= 0.00001: continue
        tk = f"{m}-EUR"; dl = info_live(tk) or {"nume": nmap.get(m, f"{m} EUR"), "p": 0.0, "rsi": None, "sma": ""}
        pcur, cinv = dl["p"], info["cost"]; ccump = max(0.0, cant - earn_map.get(m, 0.0))
        pmed = (cinv / ccump) if ccump > 0 else 0.0
        vpia = cant * pcur
        prof = vpia - cinv
        rows.append({
            "Tiker": tk, "Monedă / Activ": nmap.get(m, f"{m} EUR"), "Cantit.": round(cant, 6),
            "RSI (14)": dl["rsi"], "vs SMA 200 %": dl["sma"],
            "Preț mediu": round(pmed, 4 if pmed < 5 else 2), "Preț curent": round(pcur, 4 if pcur < 5 else 2),
            "Valoare investită": round(cinv, 2), "Valoare piață": round(vpia, 2),
            "Recomp. Earn": round(earn_map.get(m, 0.0), 4), "Profit / Pierdere": round(prof, 2),
            "Rand. %": f"{(prof/cinv*100):+.2f}%" if cinv > 0 else "+0.00%", "_r": vpia
        })
    res = pd.DataFrame(rows)
    if not res.empty:
        tot = res["_r"].sum()
        res["Pond. %"] = res["_r"].apply(lambda x: f"+{(x/tot*100):.2f}%" if tot > 0 else "+0.00%")
        res = res.sort_values("_r", ascending=False).drop(columns=["_r"]).reset_index(drop=True)
    return res

@st.cache_data(ttl=60)
def idx_html(tk, nm):
    try:
        c = yf.Ticker(tk).history(period="5d")["Close"]
        p = (c.iloc[-1] - c.iloc[-2]) / c.iloc[-2] * 100
        return f"<div class='idx'><div class='lbl'>{nm}</div><div class='val'>{c.iloc[-1]:,.2f}</div><div class='pct' style='color:{'#10b981' if p>=0 else '#ef4444'}'>{'▲' if p>=0 else '▼'} {p:+.2f}%</div></div>"
    except Exception:
        return f"<div class='idx'><div class='lbl'>{nm}</div><div class='val'>—</div><div class='pct'>N/A</div></div>"

@st.fragment(run_every=60)
def header_live():
    now = time.time()
    if "t0" not in st.session_state or (now - st.session_state.t0) >= 59.0:
        st.session_state.t0 = now
    el = max(0.0, min(59.9, now - st.session_state.t0))

    es, us = datetime.now(ZoneInfo("Europe/Madrid")), datetime.now(ZoneInfo("America/New_York"))
    st_f = lambda a, b: "<span class='st-red'>● ÎNCHIS</span>" if es.weekday() >= 5 else ("<span class='st-yel'>● AȘTEPT</span>" if es.hour*60+es.minute < a else ("<span class='st-grn'>● DESCHIS</span>" if es.hour*60+es.minute <= b else "<span class='st-red'>● ÎNCHIS</span>"))
    dx, _ = gh_get("date_xtb.csv")
    dx = curata_xtb(dx)
    dk, _ = gh_get("date_kraken.csv")
    if not dk.empty and "txid" in dk.columns:
        dk = dk.drop_duplicates(subset=["txid"], keep="last")

    has_xtb = not dx.empty and "_tip_raport" in dx.columns
    cash_x = dx[dx["_tip_raport"] == "XTB Cash"] if has_xtb else pd.DataFrame()
    t_cash = cash_x["Type"].astype(str).str.lower() if not cash_x.empty else pd.Series(dtype=str)

    dep_x = float(num(cash_x[t_cash.str.contains("deposit")]["Amount"]).clip(lower=0).sum()) if not cash_x.empty else 0.0
    ret_x = float(abs(num(cash_x[t_cash.str.contains("withdraw|payout")]["Amount"]).sum())) if not cash_x.empty else 0.0
    div_net_x = float(num(cash_x[t_cash.str.contains("divident|dividend|withholding")]["Amount"]).sum()) if not cash_x.empty else 0.0

    dep_k = float(num(dk[(dk["type"].astype(str).str.lower() == "deposit") & (dk["asset"].astype(str).str.upper().str.contains("EUR"))]["amount"]).clip(lower=0).sum()) if not dk.empty else 0.0
    ret_k = float(abs(num(dk[(dk["type"].astype(str).str.lower() == "withdrawal") & (dk["asset"].astype(str).str.upper().str.contains("EUR"))]["amount"]).sum())) if not dk.empty else 0.0

    op = get_open_xtb(dx)
    fx = curs_live()
    inv_x = 0.0
    if not op.empty:
        if op["pu"].sum() > 0:
            inv_x = float(op["pu"].sum())
        else:
            c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1])
            for _, r in op.iterrows():
                s = str(r[c_tk]).upper()
                mon = "GBP" if s.endswith(".UK") else ("USD" if s.endswith(".US") else "EUR")
                inv_x += float(r["v"] * r["pr"]) * fx.get(mon, 1.0)
    inv_k = max(0.0, float(-num(dk[(dk["type"].astype(str).str.lower() == "trade") & (dk["asset"].astype(str).str.upper().str.contains("EUR"))]["amount"]).sum())) if not dk.empty else 0.0

    tx = tabel_xtb(dx)
    tk = tabel_kraken(dk)
    prof_x = float((tx["Valoare piață"] - tx["Valoare investită"]).sum()) if not tx.empty else 0.0
    prof_k = float(((tk["Cantit."] - tk["Recomp. Earn"]) * tk["Preț curent"] - tk["Valoare investită"]).sum()) if not tk.empty else 0.0

    box = lambda t, sub, v, col="#34d399", sgn="": f"<div class='stat'><div class='lbl'>{t}</div><div class='pct' style='color:#94a3b8;margin:0.5px 0;'>{sub}</div><div class='val' style='color:{col};font-weight:900;font-size:7px;margin:0;'>{sgn}{v:,.2f} €</div></div>"

    if st.session_state.get("b1", False):
        casute_html = (
            f"{box('Depozit', 'XTB', dep_x)}"
            f"{box('Retragere', 'XTB', ret_x, '#f87171', '-' if ret_x > 0 else '')}"
            f"{box('Investit', 'XTB', inv_x)}"
            f"{box('Profit', 'XTB', prof_x, '#34d399' if prof_x >= 0 else '#f87171', '+' if prof_x > 0 else '')}"
            f"{box('Divident', 'Net XTB', div_net_x, '#34d399' if div_net_x >= 0 else '#f87171')}"
        )
    else:
        v_dep, v_ret, v_inv, v_prof = dep_x + dep_k, ret_x + ret_k, inv_x + inv_k, prof_x + prof_k
        casute_html = (
            f"{box('Depozit', 'XTB + Kraken', v_dep)}"
            f"{box('Retragere', 'XTB + Kraken', v_ret, '#f87171', '-' if v_ret > 0 else '')}"
            f"{box('Investit', 'XTB + Kraken', v_inv)}"
            f"{box('Profit', 'XTB + Kraken', v_prof, '#34d399' if v_prof >= 0 else '#f87171', '+' if v_prof > 0 else '')}"
        )

    uid = int(st.session_state.t0 * 1000)
    css = (
        "<style>.stApp{background:#0b111e;color:#f1f5f9;}.block-container{padding:0.6rem 1rem!important;max-width:100%!important;}"
        "header[data-testid='stHeader']{background:transparent;pointer-events:none;}header[data-testid='stHeader'] *{pointer-events:auto;}"
        ".wrap{display:flex;align-items:stretch;gap:5px;width:calc(100% - 175px);font-family:'Segoe UI',sans-serif;margin-bottom:4px;}"
        ".idx,.box,.stat{background:#132238;border:1px solid #26436c;border-radius:4px;padding:3px 6px;white-space:nowrap;display:flex;flex-direction:column;justify-content:center;box-sizing:border-box;}"
        ".idx{flex:0 0 68px;text-align:center;}.box{flex:0 0 auto;}.stat{flex:1 1 0;min-width:0;text-align:center;}"
        ".lbl{font-size:4.25px;font-weight:600;color:#93c5fd;line-height:1.1;}.val{font-size:5.5px;font-weight:700;margin:1px 0;line-height:1.1;}.pct{font-size:4.5px;font-weight:600;line-height:1.1;}"
        ".hdr{border-bottom:1px solid #1e3a5f;padding-bottom:1px;margin-bottom:1px;font-size:4.5px;font-weight:600;color:#cbd5e1;text-align:center;}"
        ".row{display:flex;justify-content:space-between;gap:6px;font-size:4.75px;padding:0.5px 0;}.st-grn{color:#34d399;font-weight:600;}.st-red{color:#f87171;font-weight:600;}.st-yel{color:#fbbf24;font-weight:600;}"
        ".prog-bg{width:calc(100% - 175px);height:2px;background:#1e293b;border-radius:2px;overflow:hidden;margin-bottom:8px;}"
        f".prog-bar-{uid}{{height:100%;width:0%;background:linear-gradient(90deg,#3b82f6,#34d399);animation:load60-{uid} 60s linear -{el:.2f}s forwards;}}"
        f"@keyframes load60-{uid}{{from{{width:0%;}}to{{width:100%;}}}}"
        "div.stButton>button{background:#132238;color:#93c5fd;border:1px solid #26436c;border-radius:6px;font-size:12px;padding:4px 12px;}</style>"
    )
    st.markdown(f"{css}<div class='wrap'>{idx_html('^GSPC','S&P 500')}{idx_html('^IXIC','NASDAQ')}{idx_html('^VIX','VIX')}<div class='box'><div class='hdr'>🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</div><div class='row'><span>🇺🇸 Wall Street:</span>{st_f(930,1320)}</div><div class='row'><span>🇪🇺 Europa / Madrid:</span>{st_f(540,1050)}</div><div class='row'><span>₿ Piața Crypto:</span><span class='st-grn'>● DESCHIS</span></div></div>{casute_html}</div><div class='prog-bg'><div class='prog-bar-{uid}'></div></div>", unsafe_allow_html=True)

def importa(fisiere):
    ext_l, msgs, ok_all = list(), list(), True
    for f in fisiere:
        b = f.read()
        if f.name.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                ext_l += [(s, z.read(s)) for s in z.namelist() if not s.endswith("/") and s.split(".")[-1].lower() in ["csv", "xlsx", "xls", "xml"]]
        else:
            ext_l.append((f.name, b))
    for nm, bd in ext_l:
        cnt = nm.split("/")[-1].split("_20")[0]
        tbls = list()
        if nm.lower().endswith(".csv"):
            tbls = [("AUTO", pd.read_csv(io.BytesIO(bd)))]
        elif nm.lower().endswith(("xlsx", "xls")):
            ex = pd.ExcelFile(io.BytesIO(bd))
            for sh in ex.sheet_names:
                d = ex.parse(sh)
                for i in range(min(25, len(d))):
                    if sum(1 for k in ["position", "symbol", "ticker", "open price", "volume", "type", "id", "amount"] if k in [str(x).lower().strip() for x in d.iloc[i].values]) >= 3:
                        d.columns = d.iloc[i]
                        d = d.iloc[i + 1:].loc[:, [c for c in d.columns if pd.notna(c) and not str(c).startswith("Unnamed")]].dropna(how="all")
                        d = d[~d[d.columns[0]].astype(str).str.lower().str.contains("total", na=False) & d[d.columns[0]].notna()]
                        if not d.empty:
                            tbls.append((sh, d))
                        break
        for sh, dfn in tbls:
            cs = [str(c).lower().strip() for c in dfn.columns]
            sl = str(sh).lower()
            et, fis = ("KRAKEN", "date_kraken.csv") if "txid" in cs else (("XTB Cash", "date_xtb.csv") if "cash" in sl or "comment" in cs else (("XTB Open", "date_xtb.csv") if "open" in sl else (("XTB Closed", "date_xtb.csv") if "closed" in sl or "close price" in cs else ("NECUNOSCUT", ""))))
            if et == "NECUNOSCUT":
                continue
            dfn["_cont"], dfn["_tip_raport"] = cnt, et
            if fis == "date_xtb.csv":
                dfn = curata_xtb(dfn)
            dfv, sha = gh_get(fis)
            if not dfv.empty:
                dfv_c = curata_xtb(dfv) if fis == "date_xtb.csv" else dfv
                chei_v = set(amprenta_rand(dfv_c, et))
                noi = dfn[[c not in chei_v for c in amprenta_rand(dfn, et)]]
                comb = curata_xtb(pd.concat([dfv_c, noi], ignore_index=True)) if fis == "date_xtb.csv" else pd.concat([dfv_c, noi], ignore_index=True)
                ad = len(comb) - len(dfv_c)
            else:
                comb, ad = dfn, len(dfn)
            if ad > 0:
                if gh_save(fis, comb, sha):
                    msgs.append(f"✅ **{et}**: +{ad} achiziții noi salvate")
                else:
                    ok_all = False
                    msgs.append(f"❌ Eroare salvare {fis}")
            else:
                msgs.append(f"ℹ️ **{et}**: Toate achizițiile există deja în listă (0 adăugate)")
    st.cache_data.clear()
    st.session_state.pop("t0", None)
    return ok_all, msgs

def toggle(k):
    st.session_state[k] = not st.session_state.get(k, False)

for k, v in [("imp", False), ("err", False), ("msg", list()), ("b1", False), ("b2", False), ("b3", False)]:
    st.session_state.setdefault(k, v)

header_live()

if st.session_state.err:
    st.markdown("<style>div.stButton>button:first-child{background:#7f1d1d!important;color:#fca5a5!important;border-color:#ef4444!important;}</style>", unsafe_allow_html=True)

st.button("⚠️ Eroare Import" if st.session_state.err else ("✖ Închide Import" if st.session_state.imp else "📥 Importă Fișiere"), on_click=lambda: st.session_state.update(imp=not st.session_state.imp, err=False))

if st.session_state.msg:
    for m in st.session_state.msg:
        (st.success if m.startswith("✅") else (st.info if m.startswith("ℹ️") else st.error))(m)
    if not st.session_state.err:
        time.sleep(5)
        st.session_state.msg = list()
        st.rerun()

if st.session_state.imp:
    up = st.file_uploader("Fișiere XTB / Kraken:", type=["zip", "xlsx", "xls", "csv", "xml"], accept_multiple_files=True)
    if up and st.button(f"🚀 Salvează pe GitHub ({len(up)})"):
        ok, ms = importa(up)
        st.session_state.msg, st.session_state.err, st.session_state.imp = ms, not ok, not ok
        st.rerun()

HR = "<hr style='border:none;border-top:2px solid #fff;margin:12px 0;'>"

st.markdown(HR, unsafe_allow_html=True)
st.button("b1", on_click=toggle, args=("b1",))
if st.session_state.b1:
    dx, _ = gh_get("date_xtb.csv")
    if not dx.empty:
        st.dataframe(tabel_xtb(dx), use_container_width=True, hide_index=True)

st.markdown(HR, unsafe_allow_html=True)
st.button("b2", on_click=toggle, args=("b2",))
if st.session_state.b2:
    dk, _ = gh_get("date_kraken.csv")
    if not dk.empty:
        st.dataframe(tabel_kraken(dk), use_container_width=True, hide_index=True)

st.markdown(HR, unsafe_allow_html=True)
st.button("b3", on_click=toggle, args=("b3",))
if st.session_state.b3:
    pass
st.markdown(HR, unsafe_allow_html=True)
