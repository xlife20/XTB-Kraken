import pandas as pd, plotly.graph_objects as go, streamlit as st
from utils import gh_get, cur_xtb, info_live, num
from xtb import tbl_xtb

CATEGORII_TINTA = {
    "Global (VWCE)": 35.0,
    "Acțiuni Calitate": 27.5,
    "Dividende (ETF & Acț.)": 17.5,
    "SUA (SXR8)": 10.0,
    "Aur (4GLD)": 5.0,
    "Crypto (VBTC / VETH)": 5.0
}

MAP_CAT = {
    "VWCE.DE": "Global (VWCE)",
    "SXR8.DE": "SUA (SXR8)",
    "VGWE.DE": "Dividende (ETF & Acț.)",
    "SPYD.DE": "Dividende (ETF & Acț.)",
    "FGEA.DE": "Dividende (ETF & Acț.)",
    "4GLD.DE": "Aur (4GLD)",
    "VBTC.DE": "Crypto (VBTC / VETH)",
    "VETH.DE": "Crypto (VBTC / VETH)"
}

def render_sumar_recomandat(pastreaza_dict, etf_dict, vinde_dict):
    raw_x, _ = gh_get("date_xtb.csv")
    dx = cur_xtb(raw_x)
    tx = tbl_xtb(dx)

    cash_xtb = 0.0
    if not dx.empty and "_tip_raport" in dx.columns:
        cx = dx[dx["_tip_raport"] == "XTB Cash"].copy()
        if not cx.empty:
            cx = cx[cx["Type"].notna() & ~cx["Type"].astype(str).str.lower().str.contains("total", na=False)]
            cash_xtb = max(0.0, float(num(cx["Amount"]).sum()) - 1.15)

    det_tot = {str(r["Tiker"]).upper(): r for _, r in tx.iterrows()} if not tx.empty else {}
    val_validat, val_lichidat = 0.0, 0.0
    val_cat = {k: 0.0 for k in CATEGORII_TINTA}

    for tk, r in det_tot.items():
        vp = float(r["Valoare piață"])
        if tk in etf_dict or tk in pastreaza_dict:
            val_validat += vp
            if tk in MAP_CAT:
                val_cat[MAP_CAT[tk]] += vp
            elif tk in pastreaza_dict:
                cat_act = pastreaza_dict[tk][0]
                if "Dividend" in cat_act or "REIT" in cat_act or "BDC" in cat_act:
                    val_cat["Dividende (ETF & Acț.)"] += vp
                else:
                    val_cat["Acțiuni Calitate"] += vp
        else:
            val_lichidat += vp

    oportunitati = list()
    toate_ok = set(etf_dict.keys()) | set(pastreaza_dict.keys())
    for tk in toate_ok:
        if tk == "XEON.DE":
            continue
        r = det_tot.get(tk)
        if r is not None:
            comp, pret, mon, rsi, sma = r["Companie"], r["Preț curent"], r["Mon."], r["RSI (14)"], r["vs SMA 200 %"]
        else:
            dl = info_live(tk) or {"nume": tk, "p": 0.0, "mon": "EUR", "rsi": None, "sma": ""}
            comp, pret, mon, rsi, sma = dl["nume"], round(dl["p"], 2), dl["mon"], dl["rsi"], dl["sma"]

        rsi_v = float(rsi) if (rsi is not None and pd.notna(rsi)) else None
        try:
            sma_v = float(str(sma).replace("%", "").replace("+", "").replace(",", ".").strip()) if str(sma).strip() != "" else None
        except Exception:
            sma_v = None

        scor = 0.0
        if rsi_v is not None and rsi_v <= 40:
            scor += (45.0 - rsi_v) * 2.0
        if sma_v is not None and sma_v < 0:
            scor += min(35.0, abs(sma_v) * 1.5)

        if scor >= 15.0:
            semnal = "🟢 RSI ≤ 30" if (rsi_v is not None and rsi_v <= 30) else ("🟢 Sub SMA 200" if (sma_v is not None and sma_v < 0) else "🟡 Retroceso")
            oportunitati.append({
                "_scor": scor,
                "Tiker": tk,
                "Companie": str(comp)[:26],
                "Preț": f"{pret:.2f} {mon}",
                "RSI": round(rsi_v, 1) if rsi_v is not None else None,
                "vs SMA 200": sma if sma else "—",
                "Semnal": semnal
            })

    oportunitati.sort(key=lambda x: x["_scor"], reverse=True)
    tot_xtb = val_validat + val_lichidat
    pct_ok = (val_validat / tot_xtb * 100) if tot_xtb > 0 else 0.0

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("🟢 Portofoliu Validat", f"{val_validat:,.2f} €", f"{pct_ok:.1f}% din active")
    m2.metric("🔴 De Lichidat (Cash eliberat)", f"{val_lichidat:,.2f} €", "Recomandat la vânzare")
    m3.metric("🎯 Active în Retroceso", f"{len(oportunitati)} oportunități", "RSI ≤ 40 / Sub SMA 200")
    m4.metric("💶 Fonduri Libere XTB", f"{cash_xtb:,.2f} €", "Disponibil pentru ordine")

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

    c1, c2 = st.columns((1.25, 1))
    with c1:
        st.markdown("<div style='font-size:13px;font-weight:700;color:#facc15;margin-bottom:4px;'>📊 Structura Actuală vs. Țintă pe Termen Lung (%)</div>", unsafe_allow_html=True)
        cats = list(CATEGORII_TINTA.keys())
        act_pct = [round((val_cat[c] / val_validat * 100), 1) if val_validat > 0 else 0.0 for c in cats]
        tinta_pct = [CATEGORII_TINTA[c] for c in cats]

        fig = go.Figure()
        fig.add_trace(go.Bar(
            name="Actual %", x=cats, y=act_pct,
            marker_color="#38bdf8", text=[f"{v:.1f}%" for v in act_pct], textposition="outside"
        ))
        fig.add_trace(go.Bar(
            name="Țintă %", x=cats, y=tinta_pct,
            marker_color="#34d399", text=[f"{v:.0f}%" for v in tinta_pct], textposition="outside"
        ))
        fig.update_layout(
            barmode="group",
            height=340,
            margin=dict(l=10, r=10, t=25, b=10),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(14,22,36,0.8)",
            font=dict(color="#e2e8f0", size=11),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            yaxis=dict(range=[0, max(max(act_pct or [0]), max(tinta_pct)) + 8], gridcolor="#1e293b", title=""),
            xaxis=dict(tickangle=-15)
        )
        st.plotly_chart(fig, use_container_width=True)

    with c2:
        st.markdown("<div style='font-size:13px;font-weight:700;color:#facc15;margin-bottom:4px;'>🔥 Top Oportunități pe Retroceso Acum</div>", unsafe_allow_html=True)
        if oportunitati:
            df_op = pd.DataFrame(oportunitati).drop(columns=["_scor"]).head(7)
            st.dataframe(df_op, use_container_width=True, hide_index=True, height=315)
        else:
            st.info("Momentan piața este sus — niciun activ validat nu este în retroceso.")
