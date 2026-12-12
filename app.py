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

# --- 1. BANDA STATUS BURSE (MODEL 5 COMPACT) ---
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
        f"</div></div>"
    )
    st.markdown(css + html, unsafe_allow_html=True)

# --- 2. SINCRONIZARE GITHUB (DOAR 2 CSV-URI: date_xtb.csv & date_kraken.csv) ---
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

# --- 3. PARSARE INTELIGENTĂ PE BAZA STRUCTURII REALE XTB & KRAKEN ---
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
                    mesaje.append(f"✅ **{eticheta}** (`{nume}`): +{adaugate} rânduri noi în `{fisier_tinta}` (Total: {len(df_final)}).")
                else:
                    are_eroare = True
                    mesaje.append(f"❌ **{eticheta}** (`{nume}`): {err_msg}")
            else:
                mesaje.append(f"ℹ️ **{eticheta}** (`{nume}`): Datele există deja în `{fisier_tinta}` (0 duplicate).")

    return (not are_eroare), mesaje

# --- 4. AFIȘARE INTERFAȚĂ & BUTON IMPORT MANUAL ---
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
                # --- 5. CELE 3 BENZI ORIZONTALE (b1, b2, b3) SUB BUTONUL DE IMPORT ---
@st.cache_data(ttl=120)
def incarca_date_portofoliu():
    df_xtb, _ = github_get_csv("date_xtb.csv")
    df_kraken, _ = github_get_csv("date_kraken.csv")
    return df_xtb, df_kraken

def afiseaza_benzi_dashboard():
    df_xtb, df_kraken = incarca_date_portofoliu()

    st.markdown("""<style>
    .banda-box {
        background: #132238;
        border: 1px solid #26436c;
        border-radius: 8px;
        padding: 12px 16px;
        margin-top: 10px;
        margin-bottom: 10px;
        width: 100%;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.35);
    }
    .banda-titlu {
        font-size: 12px;
        font-weight: 700;
        color: #93c5fd;
        margin-bottom: 8px;
        border-bottom: 1px solid #1e3a5f;
        padding-bottom: 4px;
    }
    </style>""", unsafe_allow_html=True)

    # --- BANDA 1 (b1) ---
    st.markdown("<div class='banda-box'><div class='banda-titlu'>📊 B1 — REZUMAT CONTURI (XTB + KRAKEN)</div>", unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Înregistrări XTB", len(df_xtb) if not df_xtb.empty else 0)
    c2.metric("Înregistrări Kraken", len(df_kraken) if not df_kraken.empty else 0)
    c3.metric("Conturi Active", "EUR + CRYPTO" if not df_xtb.empty else "—")
    c4.metric("Status Sincronizare", "🟢 Conectat" if (not df_xtb.empty or not df_kraken.empty) else "⏳ Fără date")
    st.markdown("</div>", unsafe_allow_html=True)

    # --- BANDA 2 (b2) ---
    st.markdown("<div class='banda-box'><div class='banda-titlu'>💼 B2 — POZIȚII & ACTIVE</div>", unsafe_allow_html=True)
    if not df_xtb.empty and "_tip_raport" in df_xtb.columns:
        df_open = df_xtb[df_xtb["_tip_raport"] == "XTB Open"].drop(columns=["_hash_unic", "_tip_raport"], errors="ignore")
        if not df_open.empty:
            st.dataframe(df_open, use_container_width=True, hide_index=True)
        else:
            st.caption("Nu există poziții deschise în XTB.")
    else:
        st.caption("Importă fișierele pentru a afișa datele în B2.")
    st.markdown("</div>", unsafe_allow_html=True)

    # --- BANDA 3 (b3) ---
    st.markdown("<div class='banda-box'><div class='banda-titlu'>📜 B3 — ISTORIC OPERAȚIUNI (XTB & KRAKEN)</div>", unsafe_allow_html=True)
    tab_xtb, tab_kraken = st.tabs(["🏦 XTB Istoric & Cash", "₿ Kraken Ledger"])
    with tab_xtb:
        if not df_xtb.empty:
            st.dataframe(df_xtb.drop(columns=["_hash_unic"], errors="ignore"), use_container_width=True, hide_index=True)
        else:
            st.caption("Nicio înregistrare XTB.")
    with tab_kraken:
        if not df_kraken.empty:
            st.dataframe(df_kraken.drop(columns=["_hash_unic"], errors="ignore"), use_container_width=True, hide_index=True)
        else:
            st.caption("Nicio înregistrare Kraken.")
    st.markdown("</div>", unsafe_allow_html=True)

afiseaza_benzi_dashboard()

