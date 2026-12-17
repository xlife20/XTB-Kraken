import io, zipfile
from datetime import datetime
import pandas as pd, streamlit as st
from utils import gh_get, gh_save, amp, cur_xtb, get_xtb_curat, get_kraken_curat, get_portofoliu_combinat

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

def _get_tabel_pagina_curenta():
    df_act = st.session_state.get("active_export_df")
    nm_act = st.session_state.get("active_export_name")
    if df_act is not None and not df_act.empty and nm_act:
        return df_act, nm_act

    from xtb import fil_xtb, tbl_div
    from kraken import tbl_kraken, tbl_kraken_dep
    if st.session_state.get("b1"):
        sub = st.session_state.get("xtb_tab") or "Active Totale"
        dx = get_xtb_curat()
        if sub == "Dividente":
            return tbl_div(dx)[0], "XTB_Dividente"
        return fil_xtb(dx, sub), f"XTB_{sub.replace(' ', '_')}"
    if st.session_state.get("b2"):
        sub_k = st.session_state.get("kr_tab") or "Portofoliu"
        dk = get_kraken_curat()
        if sub_k == "Depunere":
            return tbl_kraken_dep(dk), "Kraken_Depunere"
        tk_df = tbl_kraken(dk)
        if sub_k != "Portofoliu" and not tk_df.empty and "Tiker" in tk_df.columns:
            tk_df = tk_df[tk_df["Tiker"] == sub_k].reset_index(drop=True)
        return tk_df, f"Kraken_{sub_k.replace('-', '_')}"
    if st.session_state.get("b3"):
        df_rec = st.session_state.get("export_rec_df")
        if df_rec is not None and not df_rec.empty:
            return df_rec, "Recomandat_XTB_Portofoliu"
        comb = get_portofoliu_combinat()
        return (comb[comb["Platformă"] == "XTB"] if not comb.empty else pd.DataFrame()), "Recomandat_XTB"
    return get_portofoliu_combinat(), "Portofoliu_Total_Acasa"

def render_import():
    if st.session_state.imp:
        c_imp, c_exp = st.columns((1.5, 1))
        with c_imp:
            up = st.file_uploader("📥 Importă Fișiere XTB / Kraken:", type=("zip", "xlsx", "xls", "csv", "xml"), accept_multiple_files=True)
            if up and st.button(f"🚀 Salvează pe GitHub ({len(up)})", use_container_width=True):
                ok, ms = importa(up)
                st.session_state.msg = ms
                st.session_state.err = not ok
                st.session_state.imp = not ok
                st.rerun()
        with c_exp:
            df_exp, nume_pag = _get_tabel_pagina_curenta()
            st.markdown(f"<div style='font-size:12px;color:#94a3b8;margin-bottom:8px;'>📤 <b>Export Tabel Activ:</b> <span style='color:#38BDF8;'>{nume_pag.replace('_', ' ')}</span></div>", unsafe_allow_html=True)
            if df_exp is not None and not df_exp.empty:
                csv_bytes = df_exp.to_csv(index=False, sep=";").encode("utf-8-sig")
                data_az = datetime.now().strftime("%Y-%m-%d")
                st.download_button(
                    label=f"⬇️ Descarcă CSV ({len(df_exp)} rânduri)",
                    data=csv_bytes,
                    file_name=f"{nume_pag}_{data_az}.csv",
                    mime="text/csv",
                    use_container_width=True
                )
            else:
                st.info("Nu există date în tabelul paginii curente pentru export.")
