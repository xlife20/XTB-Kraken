from datetime import datetime
import pandas as pd, streamlit as st
from utils import LUNI, gh_get, num, cur_xtb, yf_sym, fx_live, fx_ist, info_live, stil_tabel

XTB_TABS = ["Active Totale", "Acțiuni", "ETF", "ETC", "Active crypto", "Plan Investitii", "Urmareste", "Dividente"]

def _norm_id(s):
    return s.astype(str).str.replace(r"\.0$", "", regex=True).str.strip()

def open_xtb(df):
    df = cur_xtb(df)
    op = df[df["_tip_raport"] == "XTB Open"].copy() if not df.empty and "_tip_raport" in df.columns else pd.DataFrame()
    if op.empty: return op
    op["v"] = num(op["Volume"])
    op["pr"] = num(op["Open price"]) if "Open price" in op.columns else (num(op["Open Price"]) if "Open Price" in op.columns else 0.0)
    op["cp"] = num(op["Current price"]) if "Current price" in op.columns else 0.0
    op["val_xtb"] = num(op["Value"]) if "Value" in op.columns else 0.0
    op["prof_xtb"] = num(op["Net Profit"]) if "Net Profit" in op.columns else 0.0
    op["pu"] = (op["val_xtb"] - op["prof_xtb"]).clip(lower=0)
    return op[op["v"] > 0]

@st.cache_data(ttl=55)
def tbl_xtb(df):
    df = cur_xtb(df); op = open_xtb(df)
    if op.empty: return pd.DataFrame()

    cash = df[df["_tip_raport"] == "XTB Cash"].copy() if "_tip_raport" in df.columns else pd.DataFrame()
    divs, cost_by_id, name_by_tk = {}, {}, {}

    if not cash.empty:
        cash["_pid"] = _norm_id(cash["Position ID"]) if "Position ID" in cash.columns else ""
        cash["_amt"] = num(cash["Amount"])
        for _, r in cash.iterrows():
            tp = str(r.get("Type", "")).lower()
            tk_c = str(r.get("Ticker", "")).strip().upper()
            inst_c = str(r.get("Instrument", "")).strip()
            if tk_c and tk_c != "NAN" and inst_c and inst_c.lower() != "nan":
                name_by_tk[tk_c] = inst_c
            if "stock purchase" in tp and r["_pid"] and r["_pid"] != "nan":
                cost_by_id[r["_pid"]] = cost_by_id.get(r["_pid"], 0.0) + abs(float(r["_amt"]))
            if ("divid" in tp or "withholding" in tp):
                comm = str(r.get("Comment", "")).upper().split()
                k = tk_c if (tk_c and tk_c != "NAN") else (comm[0] if comm else "")
                if k:
                    divs[k] = divs.get(k, 0.0) + float(r["_amt"])

    c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1])
    c_in = next((c for c in op.columns if "instrument" in str(c).lower() and "position" not in str(c).lower()), None)
    c_id = "Instrument/Position" if "Instrument/Position" in op.columns else ("Position" if "Position" in op.columns else ("Position ID" if "Position ID" in op.columns else None))
    dts = [c for c in op.columns if "open time" in str(c).lower()]
    fx, rows = fx_live(), list()

    for sym, g in op.groupby(c_tk, sort=False):
        ss = str(sym).strip(); yfs = yf_sym(ss); act = float(g["v"].sum()); pm = float((g["v"] * g["pr"]).sum() / act)
        dl = info_live(yfs) or {"nume": yfs, "sec": "Acțiuni", "mon": "GBP" if ss.upper().endswith(".UK") else ("USD" if ss.upper().endswith(".US") else "EUR"), "p": pm, "rsi": None, "sma": "", "div": 0.0}
        if ss.upper().endswith(".UK") and dl["mon"] == "GBP" and pm > dl["p"] * 20: pm /= 100.0

        ri = name_by_tk.get(ss.upper(), "")
        if not ri and c_in and not g[c_in].dropna().empty:
            cand = str(g[c_in].dropna().iloc[0]).strip()
            if cand.lower() != "nan": ri = cand

        inv = 0.0
        for _, r in g.iterrows():
            pid = _norm_id(pd.Series([r[c_id]])).iloc[0] if c_id and pd.notna(r[c_id]) else ""
            if pid in cost_by_id and cost_by_id[pid] > 0:
                inv += cost_by_id[pid]
            elif r["pu"] > 0:
                inv += float(r["pu"])
            else:
                inv += float(r["v"] * r["pr"]) * fx_ist(dl["mon"], next((r[c] for c in dts if pd.notna(r[c])), datetime.now()))

        pia = act * dl["p"] * fx.get(dl["mon"], 1.0)
        val_xtb_sum = float(g["val_xtb"].sum())
        cp_xtb = float(g["cp"].iloc[0]) if not g["cp"].empty else 0.0

        if val_xtb_sum > 0 and cp_xtb > 0 and abs(dl["p"] - cp_xtb) / cp_xtb > 0.35:
            pia = val_xtb_sum
            p_afisat = cp_xtb
        else:
            p_afisat = dl["p"]

        dv = max(0.0, divs.get(ss.upper(), 0.0))
        da = act * dl["div"] * fx.get(dl["mon"], 1.0)
        prof = pia - inv

        rows.append({
            "Tiker": yfs,
            "Companie": ri if ri else dl["nume"],
            "Sector": dl["sec"],
            "Acțiuni": round(act, 4),
            "Preț mediu": round(pm, 4 if pm < 5 else 2),
            "RSI (14)": dl["rsi"],
            "vs SMA 200 %": dl["sma"],
            "Preț curent": round(p_afisat, 4 if p_afisat < 5 else 2),
            "Mon.": dl["mon"],
            "Valoare investită": round(inv, 2),
            "Valoare piață": round(pia, 2),
            "Divid.": round(dv, 2),
            "Divid. / an (Est.)": round(da, 2),
            "Div. %": f"{(dl['div']/p_afisat*100):.2f}%" if p_afisat and dl["div"] else "",
            "YoC %": f"{(dl['div']/pm*100):.2f}%" if pm and dl["div"] else "",
            "Profit / Pierdere": round(prof, 2),
            "Rand. %": f"{(prof/inv*100):+.2f}%" if inv else "+0.00%",
            "_r": pia
        })

    res = pd.DataFrame(rows)
    if not res.empty:
        tot = res["_r"].sum()
        res["Pond. %"] = res["_r"].apply(lambda x: f"+{(x/tot*100):.2f}%" if tot else "+0.00%")
        res = res.sort_values("_r", ascending=False).drop(columns=["_r"]).reset_index(drop=True)
    return res

@st.cache_data(ttl=55)
def tbl_div(df):
    df = cur_xtb(df)
    if df.empty or "_tip_raport" not in df.columns: return pd.DataFrame(), pd.DataFrame()
    cx = df[(df["_tip_raport"] == "XTB Cash") & (df["Type"].astype(str).str.lower().str.contains("divident|dividend|withholding"))].copy()
    if cx.empty: return pd.DataFrame(), pd.DataFrame()
    c_dt = next((c for c in cx.columns if any(w in str(c).lower() for w in ["time", "date", "data"]) and cx[c].notna().any()), None)
    nmap = {}
    cash_all = df[df["_tip_raport"] == "XTB Cash"]
    if "Ticker" in cash_all.columns and "Instrument" in cash_all.columns:
        for _, r in cash_all.iterrows():
            tk_c = str(r["Ticker"]).strip().upper()
            in_c = str(r["Instrument"]).strip()
            if tk_c and tk_c != "NAN" and in_c and in_c.lower() != "nan":
                nmap[tk_c] = in_c
    grp, det = {}, {}
    for _, r in cx.iterrows():
        comm = str(r.get("Comment", "")).strip(); raw_tk = str(r.get("Ticker", "")).strip().upper(); parts = [p for p in comm.split() if p.lower() != "corr"]
        tk = raw_tk if (raw_tk and raw_tk != "NAN") else (parts[0].upper() if parts else ""); yfs = yf_sym(tk) if tk else ""
        amt = float(pd.to_numeric(str(r["Amount"]).replace(",", "."), errors="coerce") or 0.0)
        dt_s = str(r[c_dt]).strip() if (c_dt and pd.notna(r[c_dt]) and str(r[c_dt]).lower() != "nan") else ""
        if tk not in nmap and yfs: dl = info_live(yfs); nmap[tk] = dl["nume"] if dl else yfs
        grp.setdefault(yfs, {"Tiker": yfs, "Companie": nmap.get(tk, yfs), "Net (€)": 0.0})["Net (€)"] += amt
        dt_p = pd.to_datetime(dt_s, errors="coerce"); zs = dt_p.strftime("%Y-%m-%d") if pd.notna(dt_p) else (dt_s[:10] if dt_s else comm)
        zf = f"{dt_p.day:02d} {LUNI[dt_p.month]} {dt_p.year}" if pd.notna(dt_p) else zs; dk = (zs, yfs)
        det.setdefault(dk, {"_s": zs, "_an": int(dt_p.year) if pd.notna(dt_p) else 0, "_lu": int(dt_p.month) if pd.notna(dt_p) else 0, "Data": zf, "Tiker": yfs, "Brut (€)": 0.0, "Impozit (€)": 0.0, "Net (€)": 0.0})
        det[dk]["Impozit (€)" if ("withholding" in str(r["Type"]).lower() or amt < 0) else "Brut (€)"] += amt; det[dk]["Net (€)"] += amt
    r_sum = pd.DataFrame([{k: (round(v, 2) if isinstance(v, float) else v) for k, v in x.items()} for x in grp.values()]).sort_values("Net (€)", ascending=False).reset_index(drop=True)
    r_det = pd.DataFrame([{k: (round(v, 2) if isinstance(v, float) else v) for k, v in x.items()} for x in det.values()])
    return r_sum, (r_det.sort_values("_s", ascending=False).drop(columns=["_s"]).reset_index(drop=True) if not r_det.empty else r_det)

def fil_xtb(df_raw, tab):
    if tab == "Dividente": return tbl_div(df_raw)[0]
    t = tbl_xtb(df_raw)
    if t.empty or tab == "Active Totale": return t
    op = open_xtb(df_raw); c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1]) if not op.empty else None
    cry = t["Tiker"].apply(lambda x: any(k in str(x).upper() for k in {"BTC","ETH","SOL","XRP","ADA","DOT","LINK","BTCE","ETHE","VBTC","VETH","21XB","21XE","VT0P"})) | t["Companie"].str.lower().str.contains("bitcoin|ethereum|crypto|solana")
    etc = ~cry & (t["Companie"].str.upper().str.contains("ETC|PHYSICAL GOLD|PHYSICAL SILVER|SGLD|SSLN|PHAU|PHAG|4GLD|GOLD|SILVER|COMMODIT|WISDOMTREE PHYSICAL") | t["Tiker"].str.upper().isin(["SGLD.L","SSLN.L","PHAU.L","PHAG.L","4GLD.DE","EGLN.L","ISLN.L"]))
    etf = ~cry & ~etc & ((t["Sector"] == "ETF") | t["Companie"].str.upper().str.contains("ETF|ETN|ISHARES|VANGUARD|INVESCO|WISDOMTREE|AMUNDI|XTRACKERS|SPDR"))
    if tab in ("Active crypto", "ETC", "ETF", "Acțiuni"): return t[{"Active crypto": cry, "ETC": etc, "ETF": etf, "Acțiuni": ~cry & ~etc & ~etf}[tab]].reset_index(drop=True)
    if tab == "Plan Investitii" and not op.empty and c_tk:
        c_pr = "Product" if "Product" in op.columns else next((c for c in op.columns if "comment" in str(c).lower() or "plan" in str(c).lower()), None)
        return t[t["Tiker"].isin({yf_sym(str(r[c_tk]).strip()) for _, r in op.iterrows() if "plan" in str(r.get(c_pr, "")).lower()})].reset_index(drop=True) if c_pr else t.iloc[0:0]
    if tab == "Urmareste":
        rows = [{"Tiker": yf_sym(s), "Companie": dl["nume"], "Preț curent": round(dl["p"], 4 if dl["p"] < 5 else 2), "Mon.": dl["mon"], "RSI (14)": dl["rsi"], "vs SMA 200 %": dl["sma"]} for s in st.session_state.get("watchlist", list()) if (dl := info_live(yf_sym(s)))]
        return pd.DataFrame(rows) if rows else pd.DataFrame(columns=["Tiker", "Companie", "Preț curent", "Mon.", "RSI (14)", "vs SMA 200 %"])
    return t

@st.fragment
def zona_dividente(d_sum, d_det):
    c_st, c_dr = st.columns([1.05, 1])
    sel_rows = st.session_state.get("tbl_div_sum", {}).get("selection", {}).get("rows", list())
    sel_tk = d_sum.iloc[sel_rows[0]]["Tiker"] if sel_rows else None
    with c_st:
        st.dataframe(
            d_sum.style.format({"Net (€)": "{:.2f}"}).apply(
                lambda r: ["color: #facc15; font-weight: 700;" if (c == "Tiker" and r["Tiker"] == sel_tk) else "" for c in r.index],
                axis=1
            ),
            use_container_width=True,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="tbl_div_sum"
        )
    with c_dr:
        if sel_tk:
            st.dataframe(
                d_det[d_det["Tiker"] == sel_tk].drop(columns=["Tiker", "_an", "_lu"]).reset_index(drop=True).style.format({"Brut (€)": "{:.2f}", "Impozit (€)": "{:.2f}", "Net (€)": "{:.2f}"}),
                use_container_width=True,
                hide_index=True
            )
        elif not d_det.empty:
            ani = sorted([int(a) for a in d_det["_an"].unique() if a >= 2025])
            opt = st.selectbox("Vizualizare:", ["Dividente"] + [str(a) for a in ani], key="div_graf_sel", label_visibility="collapsed")
            luni_ord = ["Ian", "Feb", "Mar", "Apr", "Mai", "Iun", "Iul", "Aug", "Sep", "Oct", "Noi", "Dec"]
            if opt == "Dividente":
                st.bar_chart(
                    pd.DataFrame({
                        "An": [str(a) for a in ani],
                        "Net (€)": d_det[d_det["_an"] >= 2025].groupby("_an")["Net (€)"].sum().reindex(ani, fill_value=0.0).values
                    }).set_index("An"),
                    color="#34d399",
                    height=280
                )
            else:
                sub_an = d_det[(d_det["_an"] == int(opt)) & (d_det["Brut (€)"] > 0)]
                cnt_luni = [int((sub_an["_lu"] == m).sum()) for m in range(1, 13)]
                df_luni = pd.DataFrame({
                    "Luna": pd.Categorical(luni_ord, categories=luni_ord, ordered=True),
                    "Nr. Dividente": cnt_luni
                }).set_index("Luna")
                st.bar_chart(df_luni, color="#facc15", height=280)

def render_xtb(hr):
    cur_t = st.session_state.get("xtb_tab")
    for col_t, tb in zip(st.columns(len(XTB_TABS)), XTB_TABS):
        with col_t:
            st.button(
                f"{'⭐' if cur_t == tb else '☆'} {tb}",
                key=f"xtb_t_{tb}",
                type="tertiary",
                on_click=lambda t=tb: st.session_state.update(xtb_tab=None if st.session_state.get("xtb_tab") == t else t)
            )
    st.markdown(hr, unsafe_allow_html=True)
    if cur_t:
        if cur_t == "Urmareste":
            c1, c2 = st.columns([4, 1])
            with c1:
                nk = st.text_input("Adaugă tiker:", key="wl_in", label_visibility="collapsed", placeholder="Adaugă tiker la Urmărește (ex: AAPL.US, NVDA.US)...")
            with c2:
                if st.button("➕ Adaugă", use_container_width=True) and nk.strip():
                    if nk.strip().upper() not in st.session_state.watchlist:
                        st.session_state.watchlist.append(nk.strip().upper())
                    st.rerun()
        dx, _ = gh_get("date_xtb.csv")
        if cur_t == "Dividente" and not dx.empty:
            zona_dividente(*tbl_div(dx))
        elif not dx.empty or cur_t == "Urmareste":
            st.dataframe(stil_tabel(fil_xtb(dx, cur_t)), use_container_width=True, hide_index=True)
