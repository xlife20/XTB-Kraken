import base64
from datetime import datetime
import hashlib
import io
import time
from zoneinfo import ZoneInfo
import zipfile
import pandas as pd
import requests
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="XTB & Kraken Live", page_icon="🏦", layout="wide")

# --- 1. SINCRONIZARE GITHUB ---
def github_get_csv(filepath):
    token = st.secrets.get("GITHUB_TOKEN", "")
    repo = st.secrets.get("GITHUB_REPO", "xlife20/XTB-Kraken")
    if not token:
        return pd.DataFrame(), None
    domeniu = ".".join(["api", "github", "com"])
    url = f"https://{domeniu}/repos/{repo}/contents/{filepath}"
    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
    r = requests.get(url, headers=headers)
    if r.status_code == 200:
        data = r.json()
        content = base64.b64decode(data["content"]).decode("utf-8")
        return pd.read_csv(io.StringIO(content)), data["sha"]
    return pd.DataFrame(), None

def github_save_csv(filepath, df, sha=None, msg="Actualizare CSV"):
    token = st.secrets.get("GITHUB_TOKEN", "")
    repo = st.secrets.get("GITHUB_REPO", "xlife20/XTB-Kraken")
    if not token:
        return False, "Lipsește GITHUB_TOKEN în Streamlit Secrets!"
    domeniu = ".".join(["api", "github", "com"])
    url = f"https://{domeniu}/repos/{repo}/contents/{filepath}"
    headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    payload = {"message": msg, "content": base64.b64encode(csv_bytes).decode("utf-8")}
    if sha:
        payload["sha"] = sha
    r = requests.put(url, json=payload, headers=headers)
    return (True, "") if r.status_code in (200, 201) else (False, f"Eroare GitHub ({r.status_code})")

# --- 2. CURSURI VALUTARE & DATE LIVE YAHOO FINANCE ---
@st.cache_data(ttl=3600)
def get_curs_istoric_eur(moneda, data_tr):
    moneda = moneda.upper().strip()
    if moneda == "EUR":
        return 1.0
    factor = 0.01 if moneda in ("GBX", "GBP_PENCE") else 1.0
    cod_yf = "GBP" if moneda in ("GBX", "GBP_PENCE") else moneda
    try:
        dt = pd.to_datetime(data_tr)
        df_fx = yf.Ticker(f"EUR{cod_yf}=X").history(
            start=(dt - pd.Timedelta(days=4)).strftime("%Y-%m-%d"),
            end=(dt + pd.Timedelta(days=2)).strftime("%Y-%m-%d"),
        )
        if not df_fx.empty and float(df_fx["Close"].iloc[-1]) > 0:
            return factor / float(df_fx["Close"].iloc[-1])
    except Exception:
        pass
    fallback = {"USD": 0.92, "GBP": 1.17, "GBX": 0.0117, "CHF": 1.06, "PLN": 0.23, "DKK": 0.134, "SEK": 0.088}
    return fallback.get(moneda, 1.0)

@st.cache_data(ttl=300)
def get_curs_live_eur():
    cursuri = {"EUR": 1.0}
    for mon in ["USD", "GBP", "CHF", "PLN", "DKK", "SEK"]:
        try:
            df = yf.Ticker(f"EUR{mon}=X").history(period="2d")
            if not df.empty and float(df["Close"].iloc[-1]) > 0:
                cursuri[mon] = 1.0 / float(df["Close"].iloc[-1])
        except Exception:
            pass
    cursuri.setdefault("USD", 0.92)
    cursuri.setdefault("GBP", 1.17)
    cursuri.setdefault("CHF", 1.06)
    cursuri.setdefault("PLN", 0.23)
    return cursuri

def xtb_to_yf_ticker(simbol_xtb):
    s = str(simbol_xtb).strip().upper()
    if s.endswith(".US"):
        return s[:-3]
    mapa = {".UK": ".L", ".ES": ".MC", ".IT": ".MI", ".FR": ".PA", ".NL": ".AS", ".CH": ".SW", ".PL": ".WA", ".DK": ".CO", ".SE": ".ST"}
    for suf_xtb, suf_yf in mapa.items():
        if s.endswith(suf_xtb):
            return s[: -len(suf_xtb)] + suf_yf
    return s

@st.cache_data(ttl=300)
def get_date_live_activ(yf_sym):
    try:
        tk = yf.Ticker(yf_sym)
        hist = tk.history(period="1y")
        if hist.empty:
            return None
        close = hist["Close"].dropna()
        pret_curent = float(close.iloc[-1])

        rsi_val = None
        if len(close) >= 15:
            delta = close.diff()
            gain = delta.clip(lower=0).ewm(alpha=1 / 14, min_periods=14).mean()
            loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, min_periods=14).mean()
            rs = gain / loss
            rsi_val = float((100 - (100 / (1 + rs))).iloc[-1])

        sma200_pct = None
        if len(close) >= 200:
            sma200 = float(close.rolling(200).mean().iloc[-1])
            if sma200 > 0:
                sma200_pct = ((pret_curent - sma200) / sma200) * 100

        info = tk.info or {}
        nume = info.get("shortName") or info.get("longName") or yf_sym
        sector = info.get("sector") or ("ETF" if info.get("quoteType") == "ETF" else "Acțiuni / Altele")
        mon_yf = str(info.get("currency") or "EUR")
        div_rate = float(info.get("dividendRate") or 0.0)

        if mon_yf == "GBp":
            pret_curent = pret_curent / 100.0
            div_rate = div_rate / 100.0
            mon_yf = "GBP"

        return {
            "nume": nume, "sector": sector, "moneda": mon_yf.upper(),
            "pret": pret_curent, "rsi": rsi_val, "sma200_pct": sma200_pct, "div_rate": div_rate
        }
    except Exception:
        return None

def construieste_tabel_xtb_real(df_xtb):
    df_open = df_xtb[df_xtb["_tip_raport"] == "XTB Open"].copy() if "_tip_raport" in df_xtb.columns else pd.DataFrame()
    if df_open.empty:
        return pd.DataFrame()

    dividende_reale = {}
    if "_tip_raport" in df_xtb.columns:
        df_cash = df_xtb[df_xtb["_tip_raport"] == "XTB Cash"].copy()
        if not df_cash.empty and "Type" in df_cash.columns and "Amount" in df_cash.columns:
            t_low = df_cash["Type"].astype(str).str.lower()
            df_div = df_cash[t_low.str.contains("divident|dividend|withholding")].copy()
            df_div["amt"] = pd.to_numeric(df_div["Amount"].astype(str).str.replace(",", "."), errors="coerce").fillna(0.0)
            for _, r in df_div.iterrows():
                comm = str(r.get("Comment", "")).upper()
                sim_c = comm.split()[0] if comm.split() else ""
                if sim_c:
                    dividende_reale[sim_c] = dividende_reale.get(sim_c, 0.0) + float(r["amt"])

    cursuri_live = get_curs_live_eur()
    randuri = list()

    col_ticker = next((c for c in df_open.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), df_open.columns[1])
    col_inst = next((c for c in df_open.columns if "instrument" in str(c).lower()), col_ticker)

    cols_pret = [c for c in df_open.columns if "open" in str(c).lower() and "price" in str(c).lower()]
    if not cols_pret:
        cols_pret = [c for c in df_open.columns if "price" in str(c).lower() and "close" not in str(c).lower() and "market" not in str(c).lower()]
    cols_purch = [c for c in df_open.columns if any(k in str(c).lower() for k in ["purchase", "open value", "valor"])]

    df_open["vol_num"] = pd.to_numeric(df_open["Volume"].astype(str).str.replace(",", "."), errors="coerce").fillna(0.0)
    df_open["pret_num"] = 0.0
    for cp in cols_pret:
        s_p = pd.to_numeric(df_open[cp].astype(str).str.replace(",", "."), errors="coerce").fillna(0.0)
        df_open["pret_num"] = df_open["pret_num"].where(df_open["pret_num"] > 0, s_p)

    df_open["purch_num"] = 0.0
    for cv in cols_purch:
        s_v = pd.to_numeric(df_open[cv].astype(str).str.replace(",", "."), errors="coerce").fillna(0.0)
        df_open["purch_num"] = df_open["purch_num"].where(df_open["purch_num"] > 0, s_v)
    col_purch = "purch_num" if cols_purch else None

    df_open = df_open[df_open["vol_num"] > 0]

    for sim_xtb, grup in df_open.groupby(col_ticker, sort=False):
        sim_xtb_str = str(sim_xtb).strip()
        yf_sym = xtb_to_yf_ticker(sim_xtb_str)
        actiuni = float(grup["vol_num"].sum())
        pret_mediu = float((grup["vol_num"] * grup["pret_num"]).sum() / actiuni)
        nume_xtb = str(grup[col_inst].iloc[0]).strip()

        date_live = get_date_live_activ(yf_sym)
        if date_live:
            companie = nume_xtb if nume_xtb and nume_xtb != "nan" else date_live["nume"]
            sector = date_live["sector"]
            moneda = date_live["moneda"]
            pret_curent = date_live["pret"]
            rsi_val = date_live["rsi"]
            sma200_pct = date_live["sma200_pct"]
            div_an_unit = date_live["div_rate"]
        else:
            companie = nume_xtb if nume_xtb and nume_xtb != "nan" else yf_sym
            sector = "Acțiuni / Altele"
            moneda = "USD" if sim_xtb_str.upper().endswith(".US") else ("GBP" if sim_xtb_str.upper().endswith(".UK") else "EUR")
            pret_curent, rsi_val, sma200_pct, div_an_unit = pret_mediu, None, None, 0.0

        if sim_xtb_str.upper().endswith(".UK") and moneda == "GBP" and pret_mediu > pret_curent * 20:
            pret_mediu = pret_mediu / 100.0

        if col_purch and grup["purch_num"].sum() > 0:
            val_investita_eur = float(grup["purch_num"].sum())
        else:
            mon_ist = "GBX" if (sim_xtb_str.upper().endswith(".UK") and moneda == "GBP") else moneda
            val_investita_eur = sum(
                float(r["vol_num"] * r["pret_num"]) * get_curs_istoric_eur(mon_ist, r.get("Open Time (UTC)", datetime.now()))
                for _, r in grup.iterrows()
            )

        curs_acum = cursuri_live.get(moneda, 1.0)
        val_piata_eur = actiuni * pret_curent * curs_acum
        div_incasat = max(0.0, dividende_reale.get(sim_xtb_str.upper(), 0.0))
        div_an_est_eur = actiuni * div_an_unit * curs_acum

        div_pct = (div_an_unit / pret_curent * 100) if (pret_curent > 0 and div_an_unit > 0) else None
        yoc_pct = (div_an_unit / pret_mediu * 100) if (pret_mediu > 0 and div_an_unit > 0) else None

        profit_eur = val_piata_eur - val_investita_eur + div_incasat
        rand_pct = (profit_eur / val_investita_eur * 100) if val_investita_eur > 0 else 0.0

        randuri.append({
            "Tiker": yf_sym,
            "Companie": companie,
            "Sector": sector,
            "Acțiuni": round(actiuni, 4),
            "Preț mediu": round(pret_mediu, 4 if pret_mediu < 5 else 2),
            "RSI (14)": round(rsi_val, 1) if rsi_val is not None else None,
            "vs SMA 200 %": f"{sma200_pct:+.2f}%" if sma200_pct is not None else "",
            "Preț curent": round(pret_curent, 4 if pret_curent < 5 else 2),
            "Mon.": moneda,
            "Valoare investită": round(val_investita_eur, 2),
            "Valoare piață": round(val_piata_eur, 2),
            "Divid.": round(div_incasat, 2),
            "Divid. / an (Est.)": round(div_an_est_eur, 2),
            "Div. %": f"{div_pct:.2f}%" if div_pct is not None else "",
            "YoC %": f"{yoc_pct:.2f}%" if yoc_pct is not None else "",
            "Profit / Pierdere": round(profit_eur, 2),
            "Rand. %": f"{rand_pct:+.2f}%",
            "_val_piata_raw": val_piata_eur,
        })

    df_rez = pd.DataFrame(randuri)
    if not df_rez.empty:
        total_piata = df_rez["_val_piata_raw"].sum()
        df_rez["Pond. %"] = df_rez["_val_piata_raw"].apply(lambda x: f"+{(x / total_piata * 100):.2f}%" if total_piata > 0 else "+0.00%")
        df_rez = df_rez.sort_values(by="_val_piata_raw", ascending=False).drop(columns=["_val_piata_raw"]).reset_index(drop=True)
    return df_rez

# --- 3. TABEL PORTOFOLIU ACTIV & SUME HEADER ---
def actualizeaza_tabel_portofoliu():
    randuri = list()
    df_xtb, _ = github_get_csv("date_xtb.csv")
    if not df_xtb.empty and "_tip_raport" in df_xtb.columns:
        df_open = df_xtb[df_xtb["_tip_raport"] == "XTB Open"].copy()
        col_ticker = next((c for c in df_open.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), "Ticker")
        cols_purch = [c for c in df_open.columns if any(k in str(c).lower() for k in ["purchase", "open value", "valor"])]
        for _, row in df_open.iterrows():
            simbol = str(row.get(col_ticker, "")).strip()
            vol = pd.to_numeric(str(row.get("Volume", 0)).replace(",", "."), errors="coerce") or 0.0
            if vol > 0:
                cost_eur = 0.0
                for cv in cols_purch:
                    val_c = pd.to_numeric(str(row.get(cv, 0)).replace(",", "."), errors="coerce") or 0.0
                    if val_c > 0:
                        cost_eur = val_c
                        break
                randuri.append({
                    "Platforma": "XTB", "Cont": row.get("_cont", "XTB"), "Simbol": simbol,
                    "Cantitate": vol, "Cost_Investit_EUR": round(float(cost_eur), 2),
                    "Data": str(row.get("Open Time (UTC)", ""))[:10]
                })

    df_krk, _ = github_get_csv("date_kraken.csv")
    if not df_krk.empty and "type" in df_krk.columns and "refid" in df_krk.columns:
        tr = df_krk[df_krk["type"].astype(str).str.lower() == "trade"].copy()
        if not tr.empty:
            tr["amt"] = pd.to_numeric(tr["amount"].astype(str).str.replace(",", "."), errors="coerce").fillna(0.0)
            tr["mon"] = tr["asset"].astype(str).str.upper().str.strip().str.replace(".F", "", regex=False).str.replace(".S", "", regex=False)
            stoc = {}
            for _, grup in tr.groupby("refid", sort=False):
                eur_r = grup[grup["mon"].isin(["ZEUR", "EUR"])]
                cry_r = grup[~grup["mon"].isin(["ZEUR", "EUR"])]
                if not eur_r.empty and not cry_r.empty:
                    eur_val = float(eur_r["amt"].sum())
                    for _, cr in cry_r.iterrows():
                        m, cant = cr["mon"], float(cr["amt"])
                        stoc.setdefault(m, {"cant": 0.0, "cost": 0.0})
                        if cant > 0:
                            stoc[m]["cant"] += cant
                            stoc[m]["cost"] += abs(eur_val)
                        elif cant < 0 and stoc[m]["cant"] > 0:
                            prop = min(1.0, abs(cant) / stoc[m]["cant"])
                            stoc[m]["cost"] *= (1.0 - prop)
                            stoc[m]["cant"] = max(0.0, stoc[m]["cant"] + cant)
            for m, info in stoc.items():
                if info["cant"] > 0.00001 and info["cost"] > 0.01:
                    randuri.append({
                        "Platforma": "Kraken", "Cont": "Kraken Pro", "Simbol": m,
                        "Cantitate": round(info["cant"], 6), "Cost_Investit_EUR": round(info["cost"], 2),
                        "Data": "Cumulat"
                    })

    df_port = pd.DataFrame(randuri)
    _, sha = github_get_csv("portofoliu_activ.csv")
    github_save_csv("portofoliu_activ.csv", df_port, sha, "Actualizare portofoliu_activ.csv")
    return df_port

def get_sume_header():
    dep_xtb, dep_krk = 0.0, 0.0
    df_xtb, _ = github_get_csv("date_xtb.csv")
    if not df_xtb.empty and "_tip_raport" in df_xtb.columns:
        dc = df_xtb[df_xtb["_tip_raport"] == "XTB Cash"]
        if not dc.empty and "Type" in dc.columns and "Amount" in dc.columns:
            d = dc[dc["Type"].astype(str).str.lower().str.contains("deposit")]
            s = pd.to_numeric(d["Amount"].astype(str).str.replace(",", "."), errors="coerce").fillna(0)
            dep_xtb = float(s[s > 0].sum())

    df_krk, _ = github_get_csv("date_kraken.csv")
    if not df_krk.empty and "type" in df_krk.columns and "amount" in df_krk.columns:
        d = df_krk[df_krk["type"].astype(str).str.lower() == "deposit"]
        if "asset" in d.columns:
            d = d[d["asset"].astype(str).str.upper().str.contains("EUR")]
        s = pd.to_numeric(d["amount"].astype(str).str.replace(",", "."), errors="coerce").fillna(0)
        dep_krk = float(s[s > 0].sum())

    inv_xtb = 0.0
    if not df_xtb.empty and "_tip_raport" in df_xtb.columns:
        df_open = df_xtb[df_xtb["_tip_raport"] == "XTB Open"].copy()
        cols_purch = [c for c in df_open.columns if any(k in str(c).lower() for k in ["purchase", "open value", "valor"])]
        if cols_purch:
            s_tot = pd.Series(0.0, index=df_open.index)
            for cv in cols_purch:
                s_v = pd.to_numeric(df_open[cv].astype(str).str.replace(",", "."), errors="coerce").fillna(0.0)
                s_tot = s_tot.where(s_tot > 0, s_v)
            inv_xtb = float(s_tot.sum())

    inv_krk = 0.0
    if not df_krk.empty and "type" in df_krk.columns and "amount" in df_krk.columns:
        tr = df_krk[df_krk["type"].astype(str).str.lower() == "trade"]
        if "asset" in tr.columns:
            tr = tr[tr["asset"].astype(str).str.upper().str.contains("EUR")]
        s_tr = pd.to_numeric(tr["amount"].astype(str).str.replace(",", "."), errors="coerce").fillna(0)
        inv_krk = max(0.0, float(-s_tr.sum()))

    return dep_xtb + dep_krk, inv_xtb + inv_krk

# --- 4. BANDA DE SUS ---
@st.cache_data(ttl=60)
def get_indice(ticker, nume):
    try:
        df = yf.Ticker(ticker).history(period="5d")
        pret, ieri = df["Close"].iloc[-1], df["Close"].iloc[-2]
        pct = (pret - ieri) / ieri * 100
        col, ic = ("#10b981", "▲") if pct >= 0 else ("#ef4444", "▼")
        return f"<div class='idx'><div class='lbl'>{nume}</div><div class='val'>{pret:,.2f}</div><div class='pct' style='color:{col}'>{ic} {pct:+.2f}%</div></div>"
    except Exception:
        return f"<div class='idx'><div class='lbl'>{nume}</div><div class='val'>—</div><div class='pct'>N/A</div></div>"

def get_status(es, start_m, end_m):
    if es.weekday() >= 5:
        return "<span class='st-red'>● ÎNCHIS</span>"
    m = es.hour * 60 + es.minute
    return "<span class='st-yel'>● AȘTEPT</span>" if m < start_m else ("<span class='st-grn'>● DESCHIS</span>" if m <= end_m else "<span class='st-red'>● ÎNCHIS</span>")

@st.fragment(run_every=60)
def casuta_status_burse():
    es = datetime.now(ZoneInfo("Europe/Madrid"))
    us = datetime.now(ZoneInfo("America/New_York"))
    indici = get_indice("^GSPC", "S&P 500") + get_indice("^IXIC", "NASDAQ") + get_indice("^VIX", "VIX")
    tot_dep, tot_inv = get_sume_header()

    c_dep = f"<div class='idx'><div class='lbl'>Depozit</div><div class='pct' style='color:#94a3b8;margin:0.5px 0;'>XTB + Kraken</div><div class='val' style='color:#34d399;font-weight:900;font-size:7px;margin:0;'>{tot_dep:,.2f} €</div></div>"
    c_inv = f"<div class='idx'><div class='lbl'>Investit</div><div class='pct' style='color:#94a3b8;margin:0.5px 0;'>XTB + Kraken</div><div class='val' style='color:#34d399;font-weight:900;font-size:7px;margin:0;'>{tot_inv:,.2f} €</div></div>"

    css = (
        "<style>"
        ".stApp{background:#0b111e;color:#f1f5f9;}.block-container{padding:0.6rem 1rem!important;max-width:100%!important;}"
        "header[data-testid='stHeader']{background:transparent;}.wrap{display:flex;align-items:stretch;gap:3px;width:fit-content;font-family:'Segoe UI',sans-serif;color:#f1f5f9;margin-bottom:10px;}"
        ".idx{background:#132238;border:1px solid #26436c;border-radius:4px;padding:3px 5px;width:fit-content;text-align:center;display:flex;flex-direction:column;justify-content:center;white-space:nowrap;}"
        ".lbl{font-size:4.25px;font-weight:600;color:#93c5fd;line-height:1.1;}.val{font-size:5.5px;font-weight:700;margin:1px 0;line-height:1.1;}.pct{font-size:4.5px;font-weight:600;line-height:1.1;}"
        ".box{background:#132238;border:1px solid #26436c;border-radius:4px;padding:3px 5px;width:fit-content;display:flex;flex-direction:column;justify-content:space-between;}"
        ".hdr{display:flex;justify-content:center;border-bottom:1px solid #1e3a5f;padding-bottom:1px;margin-bottom:1px;font-size:4.5px;font-weight:600;color:#cbd5e1;white-space:nowrap;line-height:1.1;}"
        ".row{display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:4.75px;padding:0.5px 0;white-space:nowrap;line-height:1.1;}"
        ".st-grn{color:#34d399;font-weight:600;}.st-red{color:#f87171;font-weight:600;}.st-yel{color:#fbbf24;font-weight:600;}"
        "div.stButton>button{background-color:#132238;color:#93c5fd;border:1px solid #26436c;border-radius:6px;font-size:12px;padding:4px 12px;}"
        "div.stButton>button:hover{border-color:#3b82f6;color:#ffffff;}"
        "</style>"
    )
    html = (
        f"<div class='wrap'>{indici}<div class='box'><div class='hdr'><span>🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</span></div>"
        f"<div class='row'><span>🇺🇸 Wall Street:</span>{get_status(es, 930, 1320)}</div>"
        f"<div class='row'><span>🇪🇺 Europa / Madrid:</span>{get_status(es, 540, 1050)}</div>"
        f"<div class='row'><span>₿ Piața Crypto:</span><span class='st-grn'>● DESCHIS</span></div></div>{c_dep}{c_inv}</div>"
    )
    st.markdown(css + html, unsafe_allow_html=True)

# --- 5. IMPORT FIȘIERE ---
def curata_tabel_xtb(df):
    df = df.loc[:, [c for c in df.columns if pd.notna(c) and not str(c).startswith("Unnamed")]].dropna(how="all").reset_index(drop=True)
    if not df.empty:
        df = df[~df[df.columns[0]].astype(str).str.lower().str.contains("total", na=False)]
        df = df[df[df.columns[0]].notna()].reset_index(drop=True)
    return df

def citeste_tabel(nume_fisier, b_data):
    ext = nume_fisier.lower().split(".")[-1]
    if ext == "csv":
        for sep in [",", ";", "\t"]:
            try:
                df = pd.read_csv(io.BytesIO(b_data), sep=sep)
                if len(df.columns) > 1:
                    return [(nume_fisier, "AUTO", df)]
            except Exception:
                pass
    elif ext in ["xlsx", "xls"]:
        excel = pd.ExcelFile(io.BytesIO(b_data))
        rez = list()
        chei = ["position", "symbol", "ticker", "open price", "close price", "profit", "volume", "type", "time", "id", "comment", "amount", "txid", "asset"]
        for sh in excel.sheet_names:
            df = excel.parse(sh)
            for i in range(min(25, len(df))):
                rv = [str(x).lower().strip() for x in df.iloc[i].values]
                if sum(1 for k in chei if k in rv) >= 3:
                    df.columns = df.iloc[i]
                    df = curata_tabel_xtb(df.iloc[i + 1:])
                    if not df.empty:
                        rez.append((f"{nume_fisier} [{sh}]", sh, df))
                    break
        return rez
    elif ext == "xml":
        return [(nume_fisier, "AUTO", pd.read_xml(io.BytesIO(b_data)))]
    return list()

def identifica_destinatie(df, sheet):
    cols = [str(c).lower().strip() for c in df.columns]
    sl = str(sheet).lower()
    if "txid" in cols and "asset" in cols:
        return "KRAKEN", "date_kraken.csv"
    if "cash" in sl or ("id" in cols and "comment" in cols and "amount" in cols):
        return "XTB Cash", "date_xtb.csv"
    if "open" in sl or (("position" in cols or "ticker" in cols) and "close price" not in cols):
        return "XTB Open", "date_xtb.csv"
    if "closed" in sl or (("position" in cols or "ticker" in cols) and "close price" in cols):
        return "XTB Closed", "date_xtb.csv"
    return "NECUNOSCUT", ""

def proceseaza_fisiere(fisiere):
    extrase, mesaje, err = list(), list(), False
    try:
        for f in fisiere:
            raw = f.read()
            if f.name.lower().endswith(".zip"):
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    for sub in z.namelist():
                        if not sub.endswith("/") and sub.lower().split(".")[-1] in ["csv", "xlsx", "xls", "xml"]:
                            extrase.append((sub, z.read(sub)))
            else:
                extrase.append((f.name, raw))
    except Exception as e:
        return False, [f"❌ Eroare arhivă: {e}"]

    for nb, bd in extrase:
        tabele = citeste_tabel(nb, bd)
        cont = nb.split("/")[-1].split("_20")[0]
        for nume, sh, df_n in tabele:
            et, fis = identifica_destinatie(df_n, sh)
            if et == "NECUNOSCUT":
                err = True
                mesaje.append(f"❌ Format nerecunoscut: `{nume}`")
                continue
            df_n["_cont"], df_n["_tip_raport"] = cont, et
            tmp = df_n.copy()
            tmp.columns = [f"c{i}_{c}" for i, c in enumerate(tmp.columns)]
            df_n["_hash_unic"] = tmp.fillna("").astype(str).apply(lambda r: hashlib.md5(f"{cont}_{et}|{'|'.join(r.values)}".encode()).hexdigest(), axis=1)

            df_v, sha = github_get_csv(fis)
            if not df_v.empty and "_hash_unic" in df_v.columns:
                noi = df_n[~df_n["_hash_unic"].isin(set(df_v["_hash_unic"]))]
                df_f = pd.concat([df_v, noi], ignore_index=True)
                ad = len(noi)
            else:
                df_f, ad = df_n, len(df_n)

            if ad > 0:
                ok, em = github_save_csv(fis, df_f, sha, f"Import {et}: +{ad}")
                if ok:
                    mesaje.append(f"✅ **{et}**: +{ad} rânduri noi în `{fis}`")
                else:
                    err = True
                    mesaje.append(f"❌ {em}")
            else:
                mesaje.append(f"ℹ️ **{et}**: 0 duplicate")

    if not err:
        actualizeaza_tabel_portofoliu()
        st.cache_data.clear()
    return (not err), mesaje

# --- 6. INTERFAȚĂ & BUTON IMPORT ---
casuta_status_burse()
for k, v in [("arata_import", False), ("eroare_import", False), ("mesaje_import", list()), ("arata_b1", False)]:
    st.session_state.setdefault(k, v)

if st.session_state.eroare_import:
    st.markdown("<style>div.stButton>button:first-child{background-color:#7f1d1d!important;color:#fca5a5!important;border:1px solid #ef4444!important;}</style>", unsafe_allow_html=True)
    lbl_imp = "⚠️ Eroare Import (Închide)" if st.session_state.arata_import else "⚠️ Eroare Import — Reîncearcă"
else:
    lbl_imp = "✖ Închide Import" if st.session_state.arata_import else "📥 Importă Fișiere"

if st.button(lbl_imp, key="btn_imp"):
    st.session_state.arata_import = not st.session_state.arata_import
    if not st.session_state.arata_import:
        st.session_state.eroare_import = False
    st.rerun()

if st.session_state.mesaje_import:
    for m in st.session_state.mesaje_import:
        (st.success if m.startswith("✅") else (st.info if m.startswith("ℹ️") else st.error))(m)
    if not st.session_state.eroare_import:
        time.sleep(5)
        st.session_state.mesaje_import = list()
        st.rerun()

if st.session_state.arata_import:
    fis_up = st.file_uploader("Selectează fișierele (ZIP, XLSX, XLS, CSV, XML):", type=["zip", "xlsx", "xls", "csv", "xml"], accept_multiple_files=True)
    if fis_up and st.button(f"🚀 Salvează pe GitHub ({len(fis_up)} fișiere)", key="btn_save"):
        with st.spinner("Procesez și actualizez tabelele pe GitHub..."):
            ok, msgs = proceseaza_fisiere(fis_up)
            st.session_state.mesaje_import = msgs
            st.session_state.eroare_import = not ok
            st.session_state.arata_import = not ok
            st.rerun()

# --- 7. BUTOANELE b1 (TABEL PORTOFOLIU XTB REAL), b2, b3 + LINII ALBE ---
linie_alba = "<hr style='border: none; border-top: 2px solid #ffffff; margin: 12px 0;'>"
st.markdown(linie_alba, unsafe_allow_html=True)

if st.button("b1", key="btn_b1"):
    st.session_state.arata_b1 = not st.session_state.arata_b1
    st.rerun()

if st.session_state.arata_b1:
    df_xtb_raw, _ = github_get_csv("date_xtb.csv")
    if not df_xtb_raw.empty:
        with st.spinner("Calculez indicatorii live și datele reale XTB..."):
            df_tabel_xtb = construieste_tabel_xtb_real(df_xtb_raw)
        if not df_tabel_xtb.empty:
            st.dataframe(df_tabel_xtb, use_container_width=True, hide_index=True)
        else:
            st.info("Nu există poziții deschise în `date_xtb.csv`.")
    else:
        st.info("Nu există încă date în `date_xtb.csv`.")

st.markdown(linie_alba, unsafe_allow_html=True)
st.button("b2", key="btn_b2")

st.markdown(linie_alba, unsafe_allow_html=True)
st.button("b3", key="btn_b3")

st.markdown(linie_alba, unsafe_allow_html=True)
