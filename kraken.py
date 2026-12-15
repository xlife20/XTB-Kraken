import pandas as pd, streamlit as st, yfinance as yf
from utils import gh_get, prep_kr, fmt_dt, info_live, preload_info_live, stil_tabel
from ui_components import get_active_theme

KR_TABS = ["Portofoliu", "BTC-EUR", "ETH-EUR", "SOL-EUR", "XRP-EUR", "Depunere"]

@st.cache_data(ttl=300)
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

    tks_necesare = [f"{m}-EUR" for m, inf in stoc.items() if inf["c"] > 1e-5]
    live_map = preload_info_live(tks_necesare)

    nm, rows = {"BTC":"Bitcoin EUR","ETH":"Ethereum EUR","SOL":"Solana EUR","XRP":"XRP EUR"}, list()
    for m, inf in stoc.items():
        if inf["c"] <= 1e-5: continue
        tk = f"{m}-EUR"; dl = live_map.get(tk) or info_live(tk) or {"p": 0.0, "rsi": None, "sma": ""}
        pc, ci, cc = dl["p"], inf["v"], max(0.0, inf["c"] - earn.get(m, 0.0)); pm = (ci / cc) if cc > 0 else 0.0; vp = inf["c"] * pc; pr = vp - ci
        rows.append({"Tiker": tk, "Monedă / Activ": nm.get(m, f"{m} EUR"), "Cantit.": round(inf["c"], 6), "RSI (14)": dl["rsi"], "vs SMA 200 %": dl["sma"], "Preț mediu": round(pm, 4 if pm < 5 else 2), "Preț curent": round(pc, 4 if pc < 5 else 2), "Valoare investită": round(ci, 2), "Valoare piață": round(vp, 2), "Recomp. Earn": round(earn.get(m, 0.0), 4), "Profit / Pierdere": round(pr, 2), "Rand. %": f"{(pr/ci*100):+.2f}%" if ci > 0 else "+0.00%", "_r": vp})
    res = pd.DataFrame(rows)
    if not res.empty:
        tot = res["_r"].sum(); res["Pond. %"] = res["_r"].apply(lambda x: f"+{(x/tot*100):.2f}%" if tot > 0 else "+0.00%")
        res = res.sort_values("_r", ascending=False).drop(columns=["_r"]).reset_index(drop=True)
    return res

@st.cache_data(ttl=300)
def tbl_kraken_ist(df, pair):
    if df.empty or "type" not in df.columns: return pd.DataFrame()
    df, mt, rows = prep_kr(df), pair.split("-")[0].upper(), list()
    tr = df[df["type"].astype(str).str.lower() == "trade"]
    if not tr.empty and "refid" in tr.columns:
        for _, g in tr.groupby("refid", sort=False):
            cr, er = g[g["mon"] == mt], g[g["mon"] == "EUR"]
            if not cr.empty:
                cant = float(cr["amt"].sum()); ev = abs(float(er["amt"].sum())) if not er.empty else 0.0; fv = float(er["fee_n"].sum()) if not er.empty else float(cr["fee_n"].sum())
                zs, zf = fmt_dt(cr["time"].iloc[0] if "time" in cr.columns else ""); pr = (ev / abs(cant)) if abs(cant) > 0 else 0.0
                rows.append({"_s": zs, "Data": zf, "Tip": "Cumpărare" if cant > 0 else "Vânzare", "Cantitate": round(abs(cant), 6), "Preț (€)": round(pr, 4 if pr < 5 else 2), "Taxă (€)": round(fv, 2), "Total (€)": round(ev + fv if cant > 0 else ev - fv, 2)})
    pc = (info_live(pair) or {}).get("p", 0.0)
    for _, r in df[(df["type"].astype(str).str.lower().isin(["staking", "earn", "reward"])) & (df["mon"] == mt) & (df["amt"] > 0)].iterrows():
        zs, zf = fmt_dt(r.get("time", "")); cr = float(r["amt"])
        rows.append({"_s": zs, "Data": zf, "Tip": "Recompensă Earn", "Cantitate": round(cr, 6), "Preț (€)": round(pc, 4 if pc < 5 else 2), "Taxă (€)": 0.0, "Total (€)": round(cr * pc, 2)})
    res = pd.DataFrame(rows)
    return res.sort_values("_s", ascending=False).drop(columns=["_s"]).reset_index(drop=True) if not res.empty else res

@st.cache_data(ttl=300)
def tbl_kraken_dep(df):
    if df.empty or "type" not in df.columns: return pd.DataFrame()
    df = prep_kr(df); rows = list()
    dep_rows = df[(df["type"].astype(str).str.lower() == "deposit") & (df["amt"] > 0)]
    non_eur = [f"{m}-EUR" for m in dep_rows["mon"].unique() if m != "EUR"]
    live_map = preload_info_live(non_eur) if non_eur else {}
    for _, r in dep_rows.iterrows():
        m, cant, fee = r["mon"], float(r["amt"]), float(r["fee_n"]); zs, zf = fmt_dt(r.get("time", ""))
        ve = (cant - fee) if m == "EUR" else cant * ((live_map.get(f"{m}-EUR") or info_live(f"{m}-EUR") or {}).get("p", 0.0))
        rows.append({"_s": zs, "Data": zf, "Tip": "Depunere EUR" if m == "EUR" else f"Transfer {m}", "Activ": m, "Cantitate": round(cant, 2 if m == "EUR" else 6), "Taxă (€)": round(fee, 2), "Valoare (€)": round(ve, 2)})
    res = pd.DataFrame(rows)
    return res.sort_values("_s", ascending=False).drop(columns=["_s"]).reset_index(drop=True) if not res.empty else res

@st.cache_data(ttl=300)
def spark_7d(pairs):
    out = {}
    try:
        raw = yf.download(list(pairs), period="7d", interval="1h", group_by="ticker", progress=False, threads=True)
        for p in pairs:
            try:
                cl = raw[p]["Close"].dropna()
                if len(cl) >= 2:
                    v = cl.values.tolist(); mn, mx = min(v), max(v); rng = (mx - mn) or 1.0
                    out[p] = {"pts": " ".join(f"{i*(100/(len(v)-1)):.1f},{26-((x-mn)/rng)*22:.1f}" for i, x in enumerate(v)), "chg": (v[-1] - v[0]) / v[0] * 100}
            except Exception: pass
    except Exception: pass
    return out

def kraken_cards_html(dk):
    th = get_active_theme()
    tk_df, pairs = tbl_kraken(dk), ("BTC-EUR", "ETH-EUR", "SOL-EUR", "XRP-EUR")
    live_map = preload_info_live(list(pairs))
    names = {"BTC-EUR": "Bitcoin", "ETH-EUR": "Ethereum", "SOL-EUR": "Solana", "XRP-EUR": "XRP"}
    sp_m = spark_7d(pairs); tot = float(tk_df["Valoare piață"].sum()) if not tk_df.empty else 0.0; cards = ""
    for p in pairs:
        row = tk_df[tk_df["Tiker"] == p].iloc[0] if (not tk_df.empty and p in tk_df["Tiker"].values) else None
        dl = live_map.get(p) or info_live(p) or {"p": 0.0, "rsi": None, "sma": ""}
        pc, pm = (float(row["Preț curent"]), float(row["Preț mediu"])) if row is not None else (dl["p"], 0.0)
        cant, val, prof = (float(row["Cantit."]), float(row["Valoare piață"]), float(row["Profit / Pierdere"])) if row is not None else (0.0, 0.0, 0.0)
        rsi, sma = (row["RSI (14)"], row["vs SMA 200 %"]) if row is not None else (dl["rsi"], dl["sma"])
        pond = (val / tot * 100) if tot > 0 else 0.0; sp = sp_m.get(p, {"pts": "0,14 100,14", "chg": 0.0})
        cc = th["c3"] if sp["chg"] >= 0 else th["c2"]
        cp = th["c3"] if prof >= 0 else th["c2"]
        cr = th["c3"] if (rsi is not None and rsi <= 30) else (th["c2"] if (rsi is not None and rsi >= 70) else th["c1"])
        p_fmt = f"{pc:,.4f}" if pc < 5 else f"{pc:,.2f}"
        pm_fmt = f"{pm:,.4f}" if (0 < pm < 5) else f"{pm:,.2f}"
        rsi_txt = f"{rsi:.1f}" if rsi is not None else "—"
        cards += f"<div class='kc' style='display:flex;flex-direction:column;gap:6px;'><div style='display:flex;justify-content:space-between;align-items:center;'><div><span class='kc-sym'>{p.split('-')[0]}</span> <span style='font-size:11px;color:#94a3b8;margin-left:3px;'>{names[p]}</span></div><div style='color:{cc};font-weight:700;font-size:11px;'>{'▲' if sp['chg']>=0 else '▼'} {sp['chg']:+.2f}%</div></div><div style='display:flex;justify-content:space-between;align-items:center;'><div><div class='hud-val' style='font-size:16px;'>{p_fmt} €</div><div style='font-size:10.5px;color:#93c5fd;margin-top:2px;'>Mediu: {pm_fmt} €</div></div><svg viewBox='0 0 100 28' style='width:95px;height:28px;overflow:visible;'><polyline fill='none' stroke='{cc}' stroke-width='2' points='{sp['pts']}'/></svg></div><div style='display:flex;justify-content:space-between;font-size:10.5px;color:#cbd5e1;background:rgba(8,12,24,0.7);padding:4px 8px;border-radius:4px;'><span>RSI: <b style='color:{cr}'>{rsi_txt}</b></span><span>SMA200: <b>{sma or '—'}</b></span></div><div style='display:flex;justify-content:space-between;font-size:10.5px;border-top:1px solid {th['c1']}33;padding-top:6px;'><div style='display:flex;flex-direction:column;'><span style='color:#94a3b8;font-size:9.5px;'>Deținut</span><b>{cant:.5f}</b></div><div style='display:flex;flex-direction:column;'><span style='color:#94a3b8;font-size:9.5px;'>Valoare</span><b>{val:,.2f} €</b></div><div style='display:flex;flex-direction:column;'><span style='color:#94a3b8;font-size:9.5px;'>Profit</span><b style='color:{cp}'>{prof:+.2f} €</b></div></div><div><div style='display:flex;justify-content:space-between;font-size:9.5px;color:#93c5fd;margin-bottom:2px;'><span>Pondere Kraken</span><span>{pond:.1f}%</span></div><div style='width:100%;height:4px;background:#0b111e;border-radius:3px;overflow:hidden;'><div class='kc-bar-fill' style='width:{min(100.0, pond):.1f}%;height:100%;'></div></div></div></div>"
    return f"<div style='display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:4px;'>{cards}</div>"

def render_kraken(hr):
    cur_k = st.session_state.get("kr_tab")
    for col_k, kb in zip(st.columns(len(KR_TABS)), KR_TABS):
        with col_k:
            st.button(
                f"{'⭐' if cur_k == kb else '☆'} {kb}",
                key=f"kr_t_{kb}",
                type="tertiary",
                on_click=lambda t=kb: st.session_state.update(kr_tab=None if st.session_state.get("kr_tab") == t else t)
            )
    st.markdown(hr, unsafe_allow_html=True)
    dk, _ = gh_get("date_kraken.csv")
    if cur_k:
        if not dk.empty:
            if cur_k == "Portofoliu":
                st.dataframe(stil_tabel(tbl_kraken(dk)), use_container_width=True, hide_index=True)
            elif cur_k == "Depunere":
                st.dataframe(stil_tabel(tbl_kraken_dep(dk)), use_container_width=True, hide_index=True)
            else:
                st.dataframe(stil_tabel(tbl_kraken_ist(dk, cur_k)), use_container_width=True, hide_index=True)
    else:
        st.markdown(kraken_cards_html(dk), unsafe_allow_html=True)
