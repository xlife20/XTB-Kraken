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

# --- 2. CURS ISTORIC & TABEL PORTOFOLIU PE GITHUB ---
@st.cache_data(ttl=3600)
def get_curs_istoric_eur(moneda, data_tr):
    moneda = moneda.upper().strip()
    if moneda == "EUR":
        return 1.0
    factor = 0.01 if moneda == "GBX" else 1.0
    cod_yf = "GBP" if moneda == "GBX" else moneda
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

def detecteaza_moneda(simbol):
    s = str(simbol).upper().strip()
    for suf, mon in [(".US", "USD"), (".UK", "GBX"), (".CH", "CHF"), (".PL", "PLN"), (".DK", "DKK"), (".SE", "SEK")]:
        if s.endswith(suf):
            return mon
    return "EUR"

def actualizeaza_tabel_portofoliu():
    randuri = list()
    df_xtb, _ = github_get_csv("date_xtb.csv")
    if not df_xtb.empty and "_tip_raport" in df_xtb.columns:
        for _, row in df_xtb[df_xtb["_tip_raport"] == "XTB Open"].iterrows():
            simbol = str(row.get("Symbol", "")).strip()
            vol = pd.to_numeric(str(row.get("Volume", 0)).replace(",", "."), errors="coerce") or 0.0
            pret = pd.to_numeric(str(row.get("Open price", 0)).replace(",", "."), errors="coerce") or 0.0
            if vol > 0:
                curs = get_curs_istoric_eur(detecteaza_moneda(simbol), row.get("Open time", datetime.now()))
                randuri.append({
                    "Platforma": "XTB", "Cont": row.get("_cont", "XTB"), "Simbol": simbol,
                    "Cantitate": vol, "Cost_Investit_EUR": round(vol * pret * curs, 2),
                    "Data": str(row.get("Open time", ""))[:10]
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

@st.cache_data(ttl=120)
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

    df_port, _ = github_get_csv("portofoliu_activ.csv")
    if df_port.empty and (not df_xtb.empty or not df_krk.empty):
        df_port = actualizeaza_tabel_portofoliu()
    inv_tot = float(pd.to_numeric(df_port["Cost_Investit_EUR"], errors="coerce").fillna(0).sum()) if not df_port.empty else 0.0
    return dep_xtb + dep_krk, inv_tot

# --- 3. BANDA DE SUS ---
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
        "<style>.stApp{background:#0b111e;color:#f1f5f9;}.block-container{padding:0.6rem 1rem!important;max-width:100%!important;}"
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
        f"<div class='wrap'>{indici}"
        f"<div class='box'>"
        f"<div class='hdr'><span>🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</span></div>"
        f"<div class='row'><span>🇺🇸 Wall Street:</span>{get_status(es, 930, 1320)}</div>"
        f"<div class='row'><span>🇪🇺 Europa / Madrid:</span>{get_status(es, 540, 1050)}</div>"
        f"<div class='row'><span>₿ Piața Crypto:</span><span class='st-grn'>● DESCHIS</span></div>"
        f"</div>{c_dep}{c_inv}</div>"
    )
    st.markdown(css + html, unsafe_allow_html=True)

# --- 4. IMPORT FIȘIERE ---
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
        chei = ["position", "symbol", "open price", "close price", "profit", "volume", "type", "time", "id", "comment", "amount", "txid", "asset"]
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
    if "open" in sl or ("position" in cols and "close price" not in cols and "symbol" in cols):
        return "XTB Open", "date_xtb.csv"
    if "closed" in sl or ("position" in cols and "close price" in cols):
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

# --- 5. INTERFAȚĂ & BUTON IMPORT ---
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

# --- 6. BUTOANELE b1 (CU TABEL XTB), b2, b3 + LINII ALBE ---
linie_alba = "<hr style='border: none; border-top: 2px solid #ffffff; margin: 12px 0;'>"
st.markdown(linie_alba, unsafe_allow_html=True)

if st.button("b1", key="btn_b1"):
    st.session_state.arata_b1 = not st.session_state.arata_b1
    st.rerun()

if st.session_state.arata_b1:
    df_xtb_viz, _ = github_get_csv("date_xtb.csv")
    if not df_xtb_viz.empty:
        df_xtb_viz = df_xtb_viz.drop(columns=["_hash_unic"], errors="ignore")
        filtru = st.radio(
            "Secțiune XTB:",
            ["Poziții Deschise (XTB Open)", "Poziții Închise (XTB Closed)", "Operațiuni Cash (XTB Cash)", "Toate"],
            horizontal=True,
        )
        if filtru != "Toate" and "_tip_raport" in df_xtb_viz.columns:
            tip_cautat = filtru.split("(")[1].replace(")", "")
            df_xtb_viz = df_xtb_viz[df_xtb_viz["_tip_raport"] == tip_cautat]
        df_xtb_viz = df_xtb_viz.dropna(axis=1, how="all")
        st.dataframe(df_xtb_viz, use_container_width=True, hide_index=True)
    else:
        st.info("Nu există încă date în `date_xtb.csv`.")

st.markdown(linie_alba, unsafe_allow_html=True)
st.button("b2", key="btn_b2")

st.markdown(linie_alba, unsafe_allow_html=True)
st.button("b3", key="btn_b3")

st.markdown(linie_alba, unsafe_allow_html=True)
