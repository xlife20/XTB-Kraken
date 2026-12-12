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

def github_save_csv(filepath, df, sha=None, msg="Import manual CSV"):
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
    if r.status_code in (200, 201):
        return True, ""
    return False, f"Eroare GitHub ({r.status_code}): {r.json().get('message', 'Necunoscută')}"

# --- 2. CURS ISTORIC & CALCUL DEPOZIT / INVESTIT (XTB + KRAKEN) ---
@st.cache_data(ttl=3600)
def get_curs_istoric_eur(moneda, data_tranzactie):
    moneda = moneda.upper().strip()
    if moneda == "EUR":
        return 1.0

    factor = 0.01 if moneda == "GBX" else 1.0
    cod_yf = "GBP" if moneda == "GBX" else moneda

    try:
        dt = pd.to_datetime(data_tranzactie)
        start_dt = (dt - pd.Timedelta(days=4)).strftime("%Y-%m-%d")
        end_dt = (dt + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
        df_fx = yf.Ticker(f"EUR{cod_yf}=X").history(start=start_dt, end=end_dt)
        if not df_fx.empty:
            curs_eur_xxx = float(df_fx["Close"].iloc[-1])
            if curs_eur_xxx > 0:
                return factor / curs_eur_xxx
    except Exception:
        pass

    fallback = {"USD": 0.92, "GBP": 1.17, "GBX": 0.0117, "CHF": 1.06, "PLN": 0.23, "DKK": 0.134, "SEK": 0.088}
    return fallback.get(moneda, 1.0)

def detecteaza_moneda_simbol(simbol):
    s = str(simbol).upper().strip()
    if s.endswith(".US"):
        return "USD"
    if s.endswith(".UK"):
        return "GBX"
    if s.endswith(".CH"):
        return "CHF"
    if s.endswith(".PL"):
        return "PLN"
    if s.endswith(".DK"):
        return "DKK"
    if s.endswith(".SE"):
        return "SEK"
    return "EUR"

@st.cache_data(ttl=120)
def calculeaza_total_depuneri():
    total_xtb = 0.0
    total_kraken = 0.0

    df_xtb, _ = github_get_csv("date_xtb.csv")
    if not df_xtb.empty and "_tip_raport" in df_xtb.columns:
        df_cash = df_xtb[df_xtb["_tip_raport"] == "XTB Cash"]
        if not df_cash.empty and "Type" in df_cash.columns and "Amount" in df_cash.columns:
            dep_xtb = df_cash[df_cash["Type"].astype(str).str.lower().str.contains("deposit")]
            sume_xtb = pd.to_numeric(dep_xtb["Amount"].astype(str).str.replace(",", "."), errors="coerce").fillna(0)
            total_xtb = float(sume_xtb[sume_xtb > 0].sum())

    df_krk, _ = github_get_csv("date_kraken.csv")
    if not df_krk.empty and "type" in df_krk.columns and "amount" in df_krk.columns:
        dep_krk = df_krk[df_krk["type"].astype(str).str.lower() == "deposit"]
        if "asset" in dep_krk.columns:
            dep_krk = dep_krk[dep_krk["asset"].astype(str).str.upper().str.contains("EUR")]
        sume_krk = pd.to_numeric(dep_krk["amount"].astype(str).str.replace(",", "."), errors="coerce").fillna(0)
        total_kraken = float(sume_krk[sume_krk > 0].sum())

    return total_xtb + total_kraken

@st.cache_data(ttl=300)
def calculeaza_total_investit():
    investit_xtb = 0.0
    investit_kraken = 0.0

    # 1. XTB: Pozițiile deținute activ (XTB Open) convertite în EUR la data cumpărării
    df_xtb, _ = github_get_csv("date_xtb.csv")
    if not df_xtb.empty and "_tip_raport" in df_xtb.columns:
        df_open = df_xtb[df_xtb["_tip_raport"] == "XTB Open"]
        if not df_open.empty and "Volume" in df_open.columns and "Open price" in df_open.columns:
            for _, row in df_open.iterrows():
                vol = pd.to_numeric(str(row["Volume"]).replace(",", "."), errors="coerce") or 0.0
                pret = pd.to_numeric(str(row["Open price"]).replace(",", "."), errors="coerce") or 0.0
                val_locala = vol * pret
                moneda = detecteaza_moneda_simbol(row.get("Symbol", ""))
                data_deschidere = row.get("Open time", datetime.now())
                curs_la_data = get_curs_istoric_eur(moneda, data_deschidere)
                investit_xtb += val_locala * curs_la_data

    # 2. KRAKEN: Cumpărări minus Vânzări convertite în EUR la data fiecărei tranzacții
    df_krk, _ = github_get_csv("date_kraken.csv")
    if not df_krk.empty and "type" in df_krk.columns and "amount" in df_krk.columns:
        tranzactii = df_krk[df_krk["type"].astype(str).str.lower() == "trade"].copy()
        if not tranzactii.empty:
            tranzactii["amount_num"] = pd.to_numeric(
                tranzactii["amount"].astype(str).str.replace(",", "."), errors="coerce"
            ).fillna(0.0)
            tranzactii["asset_clean"] = tranzactii["asset"].astype(str).str.upper().str.strip()

            if "refid" in tranzactii.columns:
                for _, grup in tranzactii.groupby("refid"):
                    eur_rows = grup[grup["asset_clean"].isin(["ZEUR", "EUR"])]
                    if not eur_rows.empty:
                        investit_kraken += float(-eur_rows["amount_num"].sum())
                    else:
                        data_tr = grup["time"].iloc[0] if "time" in grup.columns else datetime.now()
                        for _, r in grup.iterrows():
                            mon = r["asset_clean"].replace(".F", "").replace(".S", "")
                            if mon.startswith("X") and len(mon) == 4:
                                mon = mon[1:]
                            if mon == "XBT":
                                mon = "BTC"
                            try:
                                dt = pd.to_datetime(data_tr)
                                df_p = yf.Ticker(f"{mon}-EUR").history(
                                    start=(dt - pd.Timedelta(days=2)).strftime("%Y-%m-%d"),
                                    end=(dt + pd.Timedelta(days=2)).strftime("%Y-%m-%d"),
                                )
                                pret_eur = float(df_p["Close"].iloc[-1]) if not df_p.empty else 0.0
                                investit_kraken += float(r["amount_num"]) * pret_eur
                            except Exception:
                                pass
            else:
                eur_rows = tranzactii[tranzactii["asset_clean"].isin(["ZEUR", "EUR"])]
                investit_kraken = float(-eur_rows["amount_num"].sum())

    return max(0.0, investit_xtb + max(0.0, investit_kraken))

# --- 3. BANDA STATUS BURSE + DEPOZIT + INVESTIT ---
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

def get_status(acum_es, start_m, end_m):
    if acum_es.weekday() >= 5:
        return "<span class='st-red'>● ÎNCHIS</span>"
    m = acum_es.hour * 60 + acum_es.minute
    if m < start_m:
        return "<span class='st-yel'>● AȘTEPT</span>"
    if m <= end_m:
        return "<span class='st-grn'>● DESCHIS</span>"
    return "<span class='st-red'>● ÎNCHIS</span>"

@st.fragment(run_every=60)
def casuta_status_burse():
    es = datetime.now(ZoneInfo("Europe/Madrid"))
    us = datetime.now(ZoneInfo("America/New_York"))
    ws_html = get_status(es, 15 * 60 + 30, 22 * 60)
    eu_html = get_status(es, 9 * 60, 17 * 60 + 30)
    indici = (
        get_indice("^GSPC", "S&P 500")
        + get_indice("^IXIC", "NASDAQ")
        + get_indice("^VIX", "VIX")
    )

    total_depus = calculeaza_total_depuneri()
    casuta_deposit = (
        f"<div class='idx'>"
        f"<div class='lbl'>Depozit</div>"
        f"<div class='pct' style='color:#94a3b8; margin:0.5px 0;'>XTB + Kraken</div>"
        f"<div class='val' style='color:#34d399; font-weight:900; font-size:7px; margin:0;'>{total_depus:,.2f} €</div>"
        f"</div>"
    )

    total_investit = calculeaza_total_investit()
    casuta_investit = (
        f"<div class='idx'>"
        f"<div class='lbl'>Investit</div>"
        f"<div class='pct' style='color:#94a3b8; margin:0.5px 0;'>XTB + Kraken</div>"
        f"<div class='val' style='color:#34d399; font-weight:900; font-size:7px; margin:0;'>{total_investit:,.2f} €</div>"
        f"</div>"
    )

    css = (
        "<style>"
        ".stApp { background:#0b111e; color:#f1f5f9; }"
        ".block-container { padding:0.6rem 1rem !important; max-width:100% !important; }"
        "header[data-testid='stHeader'] { background:transparent; }"
        ".wrap { display:flex; align-items:stretch; gap:3px; width:fit-content; font-family:'Segoe UI',sans-serif; color:#f1f5f9; margin-bottom:10px; }"
        ".idx { background:#132238; border:1px solid #26436c; border-radius:4px; padding:3px 5px; width:fit-content; text-align:center; display:flex; flex-direction:column; justify-content:center; white-space:nowrap; }"
        ".lbl { font-size:4.25px; font-weight:600; color:#93c5fd; line-height:1.1; }"
        ".val { font-size:5.5px; font-weight:700; margin:1px 0; line-height:1.1; }"
        ".pct { font-size:4.5px; font-weight:600; line-height:1.1; }"
        ".box { background:#132238; border:1px solid #26436c; border-radius:4px; padding:3px 5px; width:fit-content; display:flex; flex-direction:column; justify-content:space-between; }"
        ".hdr { display:flex; justify-content:center; border-bottom:1px solid #1e3a5f; padding-bottom:1px; margin-bottom:1px; font-size:4.5px; font-weight:600; color:#cbd5e1; white-space:nowrap; line-height:1.1; }"
        ".row { display:flex; justify-content:space-between; align-items:center; gap:6px; font-size:4.75px; font-weight:400; padding:0.5px 0; white-space:nowrap; line-height:1.1; }"
        ".st-grn { color:#34d399; font-weight:600; }"
        ".st-red { color:#f87171; font-weight:600; }"
        ".st-yel { color:#fbbf24; font-weight:600; }"
        "div.stButton > button { background-color:#132238; color:#93c5fd; border:1px solid #26436c; border-radius:6px; font-size:12px; padding:4px 12px; }"
        "div.stButton > button:hover { border-color:#3b82f6; color:#ffffff; }"
        "</style>"
    )

    html = (
        f"<div class='wrap'>{indici}"
        f"<div class='box'>"
        f"<div class='hdr'><span>🕒 {es:%H:%M} 🇪🇸 | {us:%H:%M} 🇺🇸</span></div>"
        f"<div class='row'><span>🇺🇸 Wall Street:</span>{ws_html}</div>"
        f"<div class='row'><span>🇪🇺 Europa / Madrid:</span>{eu_html}</div>"
        f"<div class='row'><span>₿ Piața Crypto:</span><span class='st-grn'>● DESCHIS</span></div>"
        f"</div>"
        f"{casuta_deposit}"
        f"{casuta_investit}"
        f"</div>"
    )
    st.markdown(css + html, unsafe_allow_html=True)

# --- 4. PARSARE INTELIGENTĂ PE BAZA STRUCTURII REALE XTB & KRAKEN ---
def curata_tabel_xtb(df):
    df = df.loc[:, [c for c in df.columns if pd.notna(c) and not str(c).startswith("Unnamed")]]
    df = df.dropna(how="all").reset_index(drop=True)
    if df.empty:
        return df
    prima_col = df.columns[0]
    df = df[~df[prima_col].astype(str).str.lower().str.contains("total", na=False)]
    df = df[df[prima_col].notna()].reset_index(drop=True)
    return df

def citeste_tabel(nume_fisier, continut_bytes):
    ext = nume_fisier.lower().split(".")[-1]
    if ext == "csv":
        for sep in [",", ";", "\t"]:
            try:
                df = pd.read_csv(io.BytesIO(continut_bytes), sep=sep)
                if len(df.columns) > 1:
                    return [(nume_fisier, "AUTO", df)]
            except Exception:
                pass
    elif ext in ["xlsx", "xls"]:
        excel = pd.ExcelFile(io.BytesIO(continut_bytes))
        rezultate = list()
        cuvinte_cheie = [
            "position", "symbol", "open price", "close price", "profit", "volume", "type", "time",
            "id", "comment", "amount", "posición", "símbolo", "precio", "beneficio", "importe",
            "txid", "refid", "aclass", "asset", "wallet", "fee"
        ]
        for sheet in excel.sheet_names:
            df = excel.parse(sheet)
            for i in range(min(25, len(df))):
                row_vals = [str(x).lower().strip() for x in df.iloc[i].values]
                if sum(1 for k in cuvinte_cheie if k in row_vals) >= 3:
                    df.columns = df.iloc[i]
                    df = curata_tabel_xtb(df.iloc[i + 1:])
                    if not df.empty:
                        rezultate.append((f"{nume_fisier} [{sheet}]", sheet, df))
                    break
        return rezultate
    elif ext == "xml":
        return [(nume_fisier, "AUTO", pd.read_xml(io.BytesIO(continut_bytes)))]
    return list()

def identifica_destinatie(df, sheet_name):
    cols = [str(c).lower().strip() for c in df.columns]
    s_low = str(sheet_name).lower()

    if "txid" in cols and "asset" in cols:
        return "KRAKEN", "date_kraken.csv"
    if "cash" in s_low or ("id" in cols and "comment" in cols and "amount" in cols):
        return "XTB Cash", "date_xtb.csv"
    if "open" in s_low or ("position" in cols and "close price" not in cols and "symbol" in cols):
        return "XTB Open", "date_xtb.csv"
    if "closed" in s_low or ("position" in cols and "close price" in cols):
        return "XTB Closed", "date_xtb.csv"

    return "NECUNOSCUT", ""

def genereaza_amprenta(df, sursa_extra=""):
    df_tmp = df.copy()
    df_tmp.columns = [f"col_{i}_{str(c)}" for i, c in enumerate(df_tmp.columns)]
    return (
        df_tmp.fillna("")
        .astype(str)
        .apply(
            lambda r: hashlib.md5(f"{sursa_extra}|{'|'.join(r.values)}".encode("utf-8")).hexdigest(),
            axis=1,
        )
    )

def proceseaza_fisiere(fisiere_incarcate):
    extrase = list()
    mesaje = list()
    are_eroare = False

    try:
        for f in fisiere_incarcate:
            raw = f.read()
            if f.name.lower().endswith(".zip"):
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    for sub in z.namelist():
                        if not sub.endswith("/") and sub.lower().split(".")[-1] in ["csv", "xlsx", "xls", "xml"]:
                            extrase.append((sub, z.read(sub)))
            else:
                extrase.append((f.name, raw))
    except Exception as e:
        return False, [f"❌ Eroare la citirea arhivei/fișierului: {e}"]

    if not extrase:
        return False, ["❌ Nu s-au găsit fișiere valide în selecție."]

    for nume_brut, b_data in extrase:
        try:
            tabele = citeste_tabel(nume_brut, b_data)
        except Exception as e:
            are_eroare = True
            mesaje.append(f"❌ Eroare la parsarea `{nume_brut}`: {e}")
            continue

        cont_tag = nume_brut.split("/")[-1].split("_20")[0]

        for nume, sheet_name, df_nou in tabele:
            if df_nou.empty:
                continue

            eticheta, fisier_tinta = identifica_destinatie(df_nou, sheet_name)
            if eticheta == "NECUNOSCUT":
                are_eroare = True
                mesaje.append(f"❌ Format nerecunoscut pentru `{nume}`.")
                continue

            df_nou["_cont"] = cont_tag
            df_nou["_tip_raport"] = eticheta
            df_nou["_hash_unic"] = genereaza_amprenta(df_nou, f"{cont_tag}_{eticheta}")

            df_vechi, sha = github_get_csv(fisier_tinta)
            if not df_vechi.empty and "_hash_unic" in df_vechi.columns:
                deja_existente = set(df_vechi["_hash_unic"])
                randuri_noi = df_nou[~df_nou["_hash_unic"].isin(deja_existente)]
                df_final = pd.concat([df_vechi, randuri_noi], ignore_index=True)
                adaugate = len(randuri_noi)
            else:
                df_final = df_nou
                adaugate = len(df_nou)

            if adaugate > 0:
                ok, err_msg = github_save_csv(fisier_tinta, df_final, sha, f"Import {eticheta}: +{adaugate} randuri")
                if ok:
                    st.cache_data.clear()
                    mesaje.append(f"✅ **{eticheta}** (`{nume}`): +{adaugate} rânduri noi în `{fisier_tinta}` (Total: {len(df_final)}).")
                else:
                    are_eroare = True
                    mesaje.append(f"❌ **{eticheta}** (`{nume}`): {err_msg}")
            else:
                mesaje.append(f"ℹ️ **{eticheta}** (`{nume}`): Datele există deja în `{fisier_tinta}` (0 duplicate).")

    return (not are_eroare), mesaje

# --- 5. AFIȘARE INTERFAȚĂ & BUTON IMPORT MANUAL ---
casuta_status_burse()

if "arata_import" not in st.session_state:
    st.session_state.arata_import = False
if "eroare_import" not in st.session_state:
    st.session_state.eroare_import = False
if "mesaje_import" not in st.session_state:
    st.session_state.mesaje_import = list()

if st.session_state.eroare_import:
    st.markdown(
        "<style>div.stButton > button:first-child { background-color:#7f1d1d !important; color:#fca5a5 !important; border:1px solid #ef4444 !important; }</style>",
        unsafe_allow_html=True,
    )
    label_btn = "⚠️ Eroare Import (Închide)" if st.session_state.arata_import else "⚠️ Eroare Import — Reîncearcă"
else:
    label_btn = "✖ Închide Import" if st.session_state.arata_import else "📥 Importă Fișiere"

if st.button(label_btn):
    st.session_state.arata_import = not st.session_state.arata_import
    if not st.session_state.arata_import:
        st.session_state.eroare_import = False
    st.rerun()

if st.session_state.mesaje_import:
    for msg in st.session_state.mesaje_import:
        if msg.startswith("✅"):
            st.success(msg)
        elif msg.startswith("ℹ️"):
            st.info(msg)
        else:
            st.error(msg)
    if not st.session_state.eroare_import:
        time.sleep(5)
        st.session_state.mesaje_import = list()
        st.rerun()

if st.session_state.arata_import:
    fisiere = st.file_uploader(
        "Selectează unul sau mai multe fișiere (ZIP, XLSX, XLS, CSV, XML) din XTB sau Kraken:",
        type=["zip", "xlsx", "xls", "csv", "xml"],
        accept_multiple_files=True,
    )
    if fisiere:
        if st.button(f"🚀 Salvează pe GitHub ({len(fisiere)} fișiere)"):
            with st.spinner("Procesez fișierele, elimin duplicatele și salvez pe GitHub..."):
                succes, mesaje = proceseaza_fisiere(fisiere)
                st.session_state.mesaje_import = mesaje
            if succes:
                st.session_state.eroare_import = False
                st.session_state.arata_import = False
            else:
                st.session_state.eroare_import = True
                st.session_state.arata_import = True
            st.rerun()

# --- 6. CELE 3 BUTOANE (b1, b2, b3) CU LINII ALBE (NEATINSE) ---
linie_alba = "<hr style='border: none; border-top: 2px solid #ffffff; margin: 12px 0;'>"

st.markdown(linie_alba, unsafe_allow_html=True)
st.button("b1", key="btn_b1")

st.markdown(linie_alba, unsafe_allow_html=True)
st.button("b2", key="btn_b2")

st.markdown(linie_alba, unsafe_allow_html=True)
st.button("b3", key="btn_b3")

st.markdown(linie_alba, unsafe_allow_html=True)
