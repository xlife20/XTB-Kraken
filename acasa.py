import pandas as pd, streamlit as st
from utils import gh_get, cur_xtb, prep_kr, info_live, yf_sym
from xtb import tbl_xtb, tbl_div
from kraken import tbl_kraken

def _clasifica(row):
    tk = str(row["Tiker"]).upper()
    nm = str(row["Companie"]).lower()
    sec = str(row.get("Sector", "")).upper()
    if row["Platformă"] == "Kraken" or any(k in tk for k in ("BTC", "ETH", "SOL", "XRP", "ADA", "DOT", "LINK", "BTCE", "ETHE", "VBTC", "VETH", "21XB", "21XE")) or any(w in nm for w in ("bitcoin", "ethereum", "crypto", "solana")):
        return "Crypto"
    if any(w in nm.upper() for w in ("ETC", "PHYSICAL GOLD", "PHYSICAL SILVER", "GOLD", "SILVER", "COMMODIT")) or tk in ("SGLD.L", "SSLN.L", "PHAU.L", "PHAG.L", "4GLD.DE"):
        return "Mărfuri / ETC"
    if sec == "ETF" or any(w in nm.upper() for w in ("ETF", "ETN", "ISHARES", "VANGUARD", "INVESCO", "WISDOMTREE", "AMUNDI", "XTRACKERS", "SPDR")):
        return "ETF-uri"
    return "Acțiuni"

def _bar_html(titlu, items, culori):
    tot = sum(v for _, v in items) or 1.0
    segs, leg = "", ""
    for (lbl, val), col in zip(items, culori):
        pct = (val / tot) * 100
        if pct > 0:
            segs += f"<div style='width:{pct:.2f}%;background:{col};height:100%;' title='{lbl}: {val:,.2f} € ({pct:.1f}%)'></div>"
        leg += f"<div class='ac-leg-item'><span class='ac-dot' style='background:{col};'></span><span>{lbl}</span><b>{pct:.1f}%</b> <span class='ac-sub'>({val:,.0f} €)</span></div>"
    return f"<div class='ac-card'><div class='ac-ttl'>{titlu}</div><div class='ac-bar'>{segs}</div><div class='ac-leg'>{leg}</div></div>"

def render_acasa(hr):
    st.markdown(hr, unsafe_allow_html=True)
    raw_x, _ = gh_get("date_xtb.csv")
    raw_k, _ = gh_get("date_kraken.csv")
    dx, dk = cur_xtb(raw_x), prep_kr(raw_k)
    tx, tk = tbl_xtb(dx), tbl_kraken(dk)

    frames = list()
    if not tx.empty:
        x_sub = tx[["Tiker", "Companie", "Sector", "Preț curent", "Mon.", "Valoare investită", "Valoare piață", "Profit / Pierdere", "Rand. %", "RSI (14)", "vs SMA 200 %"]].copy()
        x_sub["Platformă"] = "XTB"
        frames.append(x_sub)
    if not tk.empty:
        k_sub = tk[["Tiker", "Monedă / Activ", "Preț curent", "Valoare investită", "Valoare piață", "Profit / Pierdere", "Rand. %", "RSI (14)", "vs SMA 200 %"]].copy()
        k_sub = k_sub.rename(columns={"Monedă / Activ": "Companie"})
        k_sub["Mon."] = "EUR"
        k_sub["Sector"] = "Crypto"
        k_sub["Platformă"] = "Kraken"
        frames.append(k_sub)

    if not frames:
        st.info("Nu există încă date în portofoliu. Folosește butonul **📥 Importă Fișiere** pentru a încărca rapoartele XTB sau Kraken.")
        return

    all_df = pd.concat(frames, ignore_index=True)
    all_df["Clasă"] = all_df.apply(_clasifica, axis=1)
    tot_pia = float(all_df["Valoare piață"].sum()) or 1.0
    all_df["Pondere %"] = all_df["Valoare piață"].apply(lambda x: f"{(x / tot_pia * 100):.2f}%")

    val_xtb = float(all_df[all_df["Platformă"] == "XTB"]["Valoare piață"].sum())
    val_kr = float(all_df[all_df["Platformă"] == "Kraken"]["Valoare piață"].sum())

    clase_ord = ["Acțiuni", "ETF-uri", "Crypto", "Mărfuri / ETC"]
    clase_vals = [(c, float(all_df[all_df["Clasă"] == c]["Valoare piață"].sum())) for c in clase_ord]

    # Venituri pasive
    d_sum, _ = tbl_div(dx)
    div_incasat = float(d_sum["Net (€)"].sum()) if not d_sum.empty else 0.0
    div_est_an = float(tx["Divid. / an (Est.)"].sum()) if (not tx.empty and "Divid. / an (Est.)" in tx.columns) else 0.0
    earn_kr = float((tk["Recomp. Earn"] * tk["Preț curent"]).sum()) if not tk.empty else 0.0

    # Alerte RSI (dețineri + watchlist)
    alerte = list()
    for _, r in all_df.iterrows():
        rsi = r["RSI (14)"]
        if pd.notna(rsi) and (rsi <= 30 or rsi >= 70):
            semnal = "🟢 Supravândut (RSI ≤ 30)" if rsi <= 30 else "🔴 Supracumpărat (RSI ≥ 70)"
            alerte.append({
                "Tiker": r["Tiker"],
                "Sursă": r["Platformă"],
                "Preț curent": f"{r['Preț curent']} {r['Mon.']}",
                "RSI (14)": round(float(rsi), 1),
                "vs SMA 200": r["vs SMA 200 %"] or "—",
                "Semnal": semnal
            })
    for w in st.session_state.get("watchlist", list()):
        yfs = yf_sym(w)
        if yfs not in set(all_df["Tiker"]):
            dl = info_live(yfs)
            if dl and dl["rsi"] is not None and (dl["rsi"] <= 30 or dl["rsi"] >= 70):
                semnal = "🟢 Supravândut (RSI ≤ 30)" if dl["rsi"] <= 30 else "🔴 Supracumpărat (RSI ≥ 70)"
                p_fmt = round(dl["p"], 4 if dl["p"] < 5 else 2)
                alerte.append({
                    "Tiker": yfs,
                    "Sursă": "Urmărește",
                    "Preț curent": f"{p_fmt} {dl['mon']}",
                    "RSI (14)": dl["rsi"],
                    "vs SMA 200": dl["sma"] or "—",
                    "Semnal": semnal
                })

    css = """
    <style>
    .ac-grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 10px; font-family: 'Segoe UI', sans-serif; }
    .ac-grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 10px; font-family: 'Segoe UI', sans-serif; }
    .ac-card { background: #132238; border: 1px solid #26436c; border-radius: 8px; padding: 10px 12px; }
    .ac-ttl { font-size: 11px; font-weight: 700; color: #93c5fd; margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.4px; }
    .ac-bar { display: flex; width: 100%; height: 10px; background: #0b111e; border-radius: 5px; overflow: hidden; margin-bottom: 8px; }
    .ac-leg { display: flex; flex-wrap: wrap; gap: 10px; font-size: 11px; color: #e2e8f0; }
    .ac-leg-item { display: flex; align-items: center; gap: 4px; }
    .ac-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
    .ac-sub { color: #94a3b8; font-size: 10px; }
    .ac-pas-val { font-size: 16px; font-weight: 800; color: #34d399; }
    .ac-pas-sub { font-size: 10.5px; color: #94a3b8; margin-top: 2px; }
    </style>
    """
    b1 = _bar_html("Distribuție pe Platforme", [("XTB", val_xtb), ("Kraken", val_kr)], ["#3b82f6", "#facc15"])
    b2 = _bar_html("Distribuție pe Clase de Active", clase_vals, ["#34d399", "#60a5fa", "#facc15", "#f472b6"])
    pasiv_html = f"""
    <div class='ac-grid3'>
        <div class='ac-card'><div class='ac-ttl'>💰 Dividende Nete Încasate (XTB)</div><div class='ac-pas-val'>{div_incasat:,.2f} €</div><div class='ac-pas-sub'>Total istoric net după impozit</div></div>
        <div class='ac-card'><div class='ac-ttl'>📅 Estimare Dividende / An (XTB)</div><div class='ac-pas-val' style='color:#60a5fa;'>{div_est_an:,.2f} €</div><div class='ac-pas-sub'>Proiecție anuală pe deținerile actuale</div></div>
        <div class='ac-card'><div class='ac-ttl'>🪙 Recompense Staking / Earn (Kraken)</div><div class='ac-pas-val' style='color:#facc15;'>{earn_kr:,.2f} €</div><div class='ac-pas-sub'>Valoare live a monedelor primite gratuit</div></div>
    </div>
    """
    st.markdown(f"{css}<div class='ac-grid2'>{b1}{b2}</div>{pasiv_html}", unsafe_allow_html=True)

    c_top, c_al = st.columns([1.35, 1])
    with c_top:
        st.markdown("<div style='font-size:12px;font-weight:700;color:#facc15;margin:2px 0 6px 0;'>🏆 Top 5 Poziții din Portofoliu (XTB + Kraken)</div>", unsafe_allow_html=True)
        top5 = all_df.sort_values("Valoare piață", ascending=False).head(5)[["Tiker", "Companie", "Platformă", "Valoare piață", "Profit / Pierdere", "Rand. %", "Pondere %"]].reset_index(drop=True)
        st.dataframe(top5, use_container_width=True, hide_index=True)

    with c_al:
        st.markdown("<div style='font-size:12px;font-weight:700;color:#facc15;margin:2px 0 6px 0;'>🔔 Alerte Tehnice Automate (RSI)</div>", unsafe_allow_html=True)
        if alerte:
            st.dataframe(pd.DataFrame(alerte), use_container_width=True, hide_index=True)
        else:
            st.success("✅ Nicio poziție în zonă extremă (toate activele au RSI între 30 și 70).")
