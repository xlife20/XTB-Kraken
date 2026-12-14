import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf
from utils import gh_get, gh_save, yf_sym

FIS_URM = "urmareste.csv"

@st.cache_data(ttl=120)
def analiza_tiker(raw_sym: str):
    sym = yf_sym(raw_sym)
    try:
        tk = yf.Ticker(sym)
        df = tk.history(period="1y")
        if df.empty or len(df) < 30:
            return None

        close = df["Close"].dropna()
        vol = df["Volume"].dropna()
        p = float(getattr(tk.fast_info, "last_price", None) or close.iloc[-1])
        close = pd.concat([close.iloc[:-1], pd.Series([p], index=[close.index[-1]])])

        try:
            inf = tk.info or {}
        except Exception:
            inf = {}

        usd_uk = {"SGLD.L", "ISLN.L", "COPX.L"}
        if sym.upper() in usd_uk:
            mon = "USD"
        else:
            mon = str(inf.get("currency") or getattr(tk.fast_info, "currency", "") or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD")))
            if mon == "GBp" or (sym.endswith(".L") and p > 100):
                p /= 100.0
                close = close / 100.0
                mon = "GBP"

        nume = inf.get("longName") or inf.get("shortName") or sym

        # Indicatori tehnici (fara dependente externe suplimentare)
        sma50 = float(close.rolling(50).mean().iloc[-1]) if len(close) >= 50 else p
        sma200 = float(close.rolling(200).mean().iloc[-1]) if len(close) >= 200 else sma50

        d = close.diff()
        rs = d.clip(lower=0).ewm(alpha=1/14, min_periods=14).mean() / (-d.clip(upper=0)).ewm(alpha=1/14, min_periods=14).mean()
        rsi = float((100 - 100 / (1 + rs)).iloc[-1]) if len(close) >= 15 else 50.0

        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        macd_line = ema12 - ema26
        macd_sig = macd_line.ewm(span=9, adjust=False).mean()
        macd_val = float(macd_line.iloc[-1])
        macd_s = float(macd_sig.iloc[-1])

        vol_ult = float(vol.iloc[-1]) if not vol.empty else 0.0
        vol_med = float(vol.rolling(20).mean().iloc[-1]) if len(vol) >= 20 else vol_ult

        ret_1d = close.pct_change().dropna()
        volat_20 = float(ret_1d.tail(20).std() * np.sqrt(252)) if len(ret_1d) >= 20 else 0.25
        max_52 = float(close.tail(252).max())

        # Calcul Scor 1-10
        scor = 5.0
        motive = []

        if p > sma50:
            scor += 1.0
            motive.append("+1 Peste SMA50")
        else:
            scor -= 1.0
            motive.append("-1 Sub SMA50")

        if sma50 > sma200:
            scor += 1.0
            motive.append("+1 Golden Cross")
        else:
            scor -= 1.0
            motive.append("-1 Death Cross")

        if 40 <= rsi <= 70:
            scor += 1.0
            motive.append("+1 RSI optim")
        elif rsi > 70:
            scor -= 0.5
            motive.append("-0.5 RSI supracumpărat")
        else:
            scor -= 0.5
            motive.append("-0.5 RSI slab")

        if macd_val > macd_s:
            scor += 1.0
            motive.append("+1 MACD pozitiv")
        else:
            scor -= 1.0
            motive.append("-1 MACD negativ")

        if vol_med > 0 and vol_ult > vol_med:
            scor += 0.5
            motive.append("+0.5 Volum ridicat")
        else:
            scor -= 0.5
            motive.append("-0.5 Volum scăzut")

        if volat_20 < 0.35:
            scor += 0.5
            motive.append("+0.5 Volatilitate mică")
        else:
            scor -= 0.5
            motive.append("-0.5 Volatilitate mare")

        if p >= max_52 * 0.95:
            scor += 0.5
            motive.append("+0.5 Aproape max 52s")
        elif p <= max_52 * 0.70:
            scor -= 0.5
            motive.append("-0.5 >30% sub max 52s")

        scor_final = int(round(max(1, min(10, scor))))
        dist_52 = ((p - max_52) / max_52 * 100) if max_52 else 0.0

        return {
            "Tiker": sym,
            "Companie": nume,
            "Preț curent": round(p, 4 if p < 5 else 2),
            "Mon.": mon.upper(),
            "Scor (1-10)": scor_final,
            "RSI (14)": round(rsi, 1),
            "SMA 50": round(sma50, 2),
            "SMA 200": round(sma200, 2),
            "vs Max 52s": f"{dist_52:+.1f}%",
            "Detalii Scor": " | ".join(motive)
        }
    except Exception:
        return None

def _stil_urmareste(df: pd.DataFrame):
    def _col(s):
        styles = []
        for v in s:
            if s.name == "Scor (1-10)" and pd.notna(v):
                val = int(v)
                if val >= 8:
                    styles.append("color: #34d399; font-weight: 800;")
                elif val >= 5:
                    styles.append("color: #facc15; font-weight: 800;")
                else:
                    styles.append("color: #f87171; font-weight: 800;")
            elif s.name == "RSI (14)" and pd.notna(v):
                val = float(v)
                if val <= 30:
                    styles.append("color: #34d399; font-weight: 700;")
                elif val >= 70:
                    styles.append("color: #f87171; font-weight: 700;")
                else:
                    styles.append("")
            else:
                styles.append("")
        return styles

    return df.style.apply(_col, axis=0).format({
        "Preț curent": lambda x: f"{x:.4f}" if x < 5 else f"{x:.2f}",
        "RSI (14)": "{:.1f}",
        "SMA 50": "{:.2f}",
        "SMA 200": "{:.2f}",
    })

def render_urmareste():
    df_saved, sha = gh_get(FIS_URM)
    tikere = df_saved["Tiker"].dropna().astype(str).str.strip().tolist() if (not df_saved.empty and "Tiker" in df_saved.columns) else []

    c_in, c_add, c_del = st.columns([3.5, 1.1, 1.2])
    with c_in:
        nou_txt = st.text_input(
            "Adaugă tiker:",
            key="urm_input",
            label_visibility="collapsed",
            placeholder="Scrie unul sau mai multe tikere (ex: AAPL.US, NVDA.US, RHM.DE)..."
        )
    with c_add:
        btn_add = st.button("➕ Adaugă tiker", use_container_width=True)
    with c_del:
        sel_rows = st.session_state.get("tbl_urm_df", {}).get("selection", {}).get("rows", [])
        btn_del = st.button("🗑️ Șterge selectat", use_container_width=True, disabled=(len(sel_rows) == 0))

    if btn_add and nou_txt.strip():
        noi = [yf_sym(x.strip()) for x in nou_txt.split(",") if x.strip()]
        adaugate = [x for x in noi if x not in tikere]
        if adaugate:
            tikere.extend(adaugate)
            if gh_save(FIS_URM, pd.DataFrame({"Tiker": tikere}), sha):
                gh_get.clear()
                st.success(f"✅ Adăugat: {', '.join(adaugate)}")
                st.rerun()
            else:
                st.error("❌ Eroare la salvarea în urmareste.csv pe GitHub.")
        else:
            st.info("ℹ️ Simbolul există deja în listă.")

    if not tikere:
        st.info("Lista ta de urmărire este goală. Introdu un tiker (ex: `AAPL.US`) și apasă **➕ Adaugă tiker**.")
        return

    rows = []
    with st.spinner("Se actualizează analiza tehnică..."):
        for tk in tikere:
            rez = analiza_tiker(tk)
            if rez:
                rows.append(rez)
            else:
                rows.append({
                    "Tiker": tk,
                    "Companie": "Date indisponibile",
                    "Preț curent": 0.0,
                    "Mon.": "—",
                    "Scor (1-10)": 1,
                    "RSI (14)": 0.0,
                    "SMA 50": 0.0,
                    "SMA 200": 0.0,
                    "vs Max 52s": "—",
                    "Detalii Scor": "Simbol invalid sau fără date pe Yahoo Finance"
                })

    df_res = pd.DataFrame(rows)

    if btn_del and sel_rows:
        de_sters = {df_res.iloc[i]["Tiker"] for i in sel_rows}
        tikere_noi = [t for t in tikere if t not in de_sters]
        if gh_save(FIS_URM, pd.DataFrame({"Tiker": tikere_noi}), sha):
            gh_get.clear()
            st.success(f"🗑️ Șters: {', '.join(de_sters)}")
            st.rerun()
        else:
            st.error("❌ Eroare la ștergerea din urmareste.csv.")

    st.dataframe(
        _stil_urmareste(df_res),
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="tbl_urm_df"
    )
