import io, zipfile
import pandas as pd, streamlit as st
from utils import gh_get, gh_save, amp, cur_xtb

def _extrage_free_funds(ex, nm):
    if "eur" not in nm.lower():
        return None
    try:
        d0 = ex.parse(ex.sheet_names[0], header=None)
        for r in range(min(30, len(d0))):
            for c in range(d0.shape[1]):
                txt = str(d0.iloc[r, c]).lower().strip()
                if any(k in txt for k in ("free funds", "fondos libres", "efectivo", "disponible", "fonduri")):
                    for dr in range(0, 4):
                        for dc in range(0, 6):
                            if r + dr < len(d0) and c + dc < d0.shape[1]:
                                raw_v = str(d0.iloc[r + dr, c + dc]).upper().replace("EUR", "").replace("\xa0", "").replace(" ", "").replace(",", ".")
                                val = pd.to_numeric(raw_v, errors="coerce")
                                if pd.notna(val) and float(val) > 0:
                                    return float(val)
    except Exception:
        pass
    return None

def importa(fisiere):
    ext, msgs, ok_all = list(), list(), True
    for f in fisiere:
        b = f.read()
        if f.name.lower().endswith(".zip"):
            z = zipfile.ZipFile(io.BytesIO(b))
            for s in z.namelist():
                if not s.endswith("/") and s.split(".")[-1].lower() in ("csv", "xlsx", "xls", "xml"):
                    ext.append((s, z.read(s)))
        else:
            ext.append((f.name, b))
    for nm, bd in ext:
        cnt = nm.split("/")[-1].split("_20")[0]
        tbls, ff_val = list(), None
        if nm.lower().endswith(".csv"):
            tbls = [("AUTO", pd.read_csv(io.BytesIO(bd)))]
        elif nm.lower().endswith(("xlsx", "xls")):
            ex = pd.ExcelFile(io.BytesIO(bd))
            ff_val = _extrage_free_funds(ex, nm)
            for sh in ex.sheet_names:
                d = ex.parse(sh)
                for i in range(min(25, len(d))):
                    vals = [str(x).lower().strip() for x in d.iloc[i].values]
                    keys = ("position", "symbol", "ticker", "open price", "volume", "type", "id", "amount")
                    if sum(1 for k in keys if k in vals) >= 3:
                        d.columns = d.iloc[i]
                        cols_ok = [c for c in d.columns if pd.notna(c) and not str(c).startswith("Unnamed")]
                        d = d.iloc[i+1:].loc[:, cols_ok].dropna(how="all")
                        d = d[~d[d.columns[0]].astype(str).str.lower().str.contains("total", na=False) & d[d.columns[0]].notna()]
                        if not d.empty:
                            tbls.append((sh, d))
                        break
        for sh, dfn in tbls:
            cs = [str(c).lower().strip() for c in dfn.columns]
            sl = str(sh).lower()
            if "txid" in cs:
                et, fis = "KRAKEN", "date_kraken.csv"
            elif "open" in sl:
                et, fis = "XTB Open", "date_xtb.csv"
            elif "closed" in sl or "close price" in cs:
                et, fis = "XTB Closed", "date_xtb.csv"
            elif "cash" in sl or "comment" in cs:
                et, fis = "XTB Cash", "date_xtb.csv"
            else:
                et, fis = "NECUNOSCUT", ""

            if et == "NECUNOSCUT":
                continue
            dfn["_cont"], dfn["_tip_raport"] = cnt, et
            if fis == "date_xtb.csv":
                dfn = cur_xtb(dfn)
            dfv, sha = gh_get(fis)
            if not dfv.empty:
                dc = cur_xtb(dfv) if fis == "date_xtb.csv" else dfv
                if et == "XTB Open":
                    # Inlocuieste complet pozitiile deschise vechi pentru acest cont
                    dc_rest = dc[~((dc["_tip_raport"] == "XTB Open") & (dc["_cont"] == cnt))]
                    comb = pd.concat([dc_rest, dfn], ignore_index=True)
                    ad = len(dfn)
                else:
                    existing = set(amp(dc, et))
                    nou = dfn[[c not in existing for c in amp(dfn, et)]]
                    comb = pd.concat([dc, nou], ignore_index=True)
                    if fis == "date_xtb.csv":
                        comb = cur_xtb(comb)
                    ad = len(comb) - len(dc)
            else:
                comb, ad = dfn, len(dfn)
            if fis == "date_xtb.csv" and ff_val is not None and not comb.empty:
                comb["_free_funds"] = ff_val
            if ad > 0 or (fis == "date_xtb.csv" and ff_val is not None):
                if gh_save(fis, comb, sha):
                    gh_get.clear()
                    if ad > 0:
                        verb = "actualizate" if et == "XTB Open" else "noi salvate"
                        msgs.append(f"✅ **{et}**: {ad} poziții {verb}")
                else:
                    ok_all = False
                    msgs.append(f"❌ Eroare salvare {fis}")
            else:
                msgs.append(f"ℹ️ **{et}**: Toate înregistrările există deja (0 adăugate)")
    st.cache_data.clear()
    st.session_state.pop("t0", None)
    return ok_all, msgs

def render_import():
    if st.session_state.imp:
        up = st.file_uploader("Fișiere XTB / Kraken:", type=("zip", "xlsx", "xls", "csv", "xml"), accept_multiple_files=True)
        if up and st.button(f"🚀 Salvează pe GitHub ({len(up)})", use_container_width=True):
            ok, ms = importa(up)
            st.session_state.msg = ms
            st.session_state.err = not ok
            st.session_state.imp = not ok
            st.rerun()
