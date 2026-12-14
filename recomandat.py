from datetime import datetime
import pandas as pd, streamlit as st
import streamlit.components.v1 as components
from utils import gh_get, cur_xtb, info_live, num, yf_sym
from xtb import tbl_xtb, open_xtb

REC_TABS = ["Recomandat", "Plan investiti", "Plan Lunar"]

RATA_ACUMULARE_AN = {
    "VWCE.DE": 0.0190,
    "SXR8.DE": 0.0130,
    "SXRV.DE": 0.0065,
    "XEON.DE": 0.0290,
    "URNU.DE": 0.0080
}

ACTIUNI_PASTREAZA = {
    "NVO":     ("Acțiuni Calitate", 3.0, "🟢 Păstrează — Lider pharma, cash flow puternic (nu suplimenta încă)."),
    "RHM.DE":  ("Acțiuni Calitate", 3.0, "🟢 Păstrează — Backlog record 78 mld €, limitează la max 3%."),
    "VICI":    ("REIT Solid", 2.0, "🟢 Păstrează & Poți adăuga — AFFO +4,3%, dividend bine acoperit."),
    "O":       ("REIT Solid", 2.0, "🟢 Păstrează & Poți adăuga — Ocupare 98,8%, aristocrat al dividendelor."),
    "VZ":      ("Acțiuni Dividende", 1.5, "🟢 Păstrează & Poți adăuga — Free cash flow în creștere (+12%)."),
    "MCD":     ("Acțiuni Calitate", 2.0, "🟢 Păstrează — Defensiv, creștere constantă a dividendului."),
    "CMCSA":   ("Acțiuni Dividende", 2.0, "🟢 Păstrează — Cash flow solid, dar nu depăși 2–3% pondere."),
    "BATS.L":  ("Acțiuni Dividende", 2.0, "🟢 Păstrează — Randament ridicat al dividendului și FCF puternic."),
    "ZTS":     ("Acțiuni Calitate", 2.0, "🟢 Păstrează — Lider sănătate animală, marje ridicate."),
    "PEP":     ("Acțiuni Dividende", 1.5, "🟢 Păstrează — Aristocrat al dividendelor, profil defensiv."),
    "PFE":     ("Acțiuni Dividende", 1.5, "🟢 Păstrează — Dividend ridicat acoperit de fluxul operațional."),
    "BMY":     ("Acțiuni Dividende", 1.0, "🟢 Păstrează — Evaluare atractivă, atent la expirarea brevetelor în 2027."),
    "TGT":     ("Acțiuni Dividende", 1.0, "🟢 Păstrează — Redresare a vânzărilor comparabile."),
    "ABF.L":   ("Acțiuni Calitate", 1.0, "🟢 Păstrează — Dividend sustenabil, bilanț conservator."),
    "SAB.MC":  ("Acțiuni Dividende", 0.5, "🟢 Păstrează — Poziție mică, randament bun al dividendului."),
    "ARE":     ("REIT (Redus)", 1.5, "🟢 Păstrează redus la 1,5% (vinde 4 acțiuni) — FFO în scădere."),
    "LYB":     ("Ciclic (Redus)", 2.0, "🟢 Păstrează redus la 2% (vinde 3 acțiuni) — Companie ciclică la vârf."),
    "GLAD":    ("BDC (Redus)", 2.0, "🟢 Păstrează redus la 2% (vinde 6 acțiuni) — Acoperire subțire dividend."),
    "INTC":    ("Tech (Redus)", 2.0, "🟢 Păstrează redus la 2% (vinde 1 acțiune) — Marchează profit parțial."),
    "KHC":     ("Defensiv (Redus)", 1.5, "🟢 Păstrează redus la 1,5% (vinde 2 acțiuni) — Datorie mare.")
}

ACTIUNI_VINDE = {
    "VT0P.DE": "🔴 VINDE — Crypto Leaders se suprapune inutil peste VBTC.DE și VETH.DE.",
    "EGLN.L":  "🔴 VINDE — Aur în USD în contul principal, unifică în 4GLD.DE (EUR).",
    "CCCC":    "🔴 VINDE — Biotech speculativ fără venituri, risc ridicat.",
    "SOFI":    "🔴 VINDE — Poziție mică (1 acțiune), fără dividend.",
    "MPW":     "🔴 VINDE — Grad mare de îndatorare (8,7x EBITDA) și chiriași cu restanțe.",
    "TISG.MI": "🔴 VINDE — Lichiditate critică și datorii financiare ridicate.",
    "ICU":     "🔴 VINDE — Risc de delistare Nasdaq (notificare neconformitate).",
    "YYAI":    "🔴 VINDE / ÎNCHIDE — 3 reverse split-uri consecutive, valoare reziduală ~0.",
    "NKE":     "🔴 VINDE — Presiune pe marje și scădere estimată a veniturilor în 2027.",
    "UGI":     "🔴 VINDE — Incertitudine privind politica de dividend după separare.",
    "F":       "🔴 VINDE — Pierderi mari pe segmentul electric, ciclicitate ridicată.",
    "OXY":     "🔴 VINDE — Expunere ridicată la fluctuațiile prețului petrolului."
}

PLANURI_INDIVIDUALE = [
    ("Plan Nou A (100%)", "VWCE.DE", "Acumulare (Acc)", "🟡 Nou (165 €/lună) — Nucleu global >3.500 companii (ISIN IE00BK5BQT80)"),
    ("Plan Nou B (100%)", "XEON.DE", "Acumulare (1C)", "🟡 Nou (25 €/lună) — Rezervă lichiditate EUR Overnight (ISIN LU0290358497)"),
    ("sp500 nasdaq100", "SXR8.DE", "Acumulare (Acc)", "🟢 Păstrează (40 €/lună) — S&P 500 EUR, câștigul intră în preț"),
    ("Plan 6 (VGWE)", "VGWE.DE", "Distribuire (Dist)", "🟢 Păstrează (45 €/lună) — Plătește dividende cash trimestrial"),
    ("Plan 7 (4GLD)", "4GLD.DE", "Fără dividende", "🟢 Păstrează (25 €/lună) — Aur fizic EUR (0% schimb valutar)"),
    ("Plan 5 (FGEA)", "FGEA.DE", "Distribuire (Dist)", "🟢 Păstrează unitățile (oprește alimentările noi)"),
    ("sp500 nasdaq100", "SXRV.DE", "Acumulare (Acc)", "🟢 Păstrează unitățile (oprește alimentările noi — suprapunere SXR8)"),
    ("aur argint", "SGLD.L", "Fără dividende", "🔴 Oprește / Vinde — Comision 0,5% FX (înlocuit de 4GLD.DE în EUR)"),
    ("aur argint", "ISLN.L", "Fără dividende", "🔴 Oprește / Vinde — Argint prea volatil"),
    ("cupru uraniu", "COPX.L", "Distribuire (Dist)", "🔴 Oprește / Vinde — Tematică ciclică cupru"),
    ("cupru uraniu", "URNU.DE", "Acumulare (Acc)", "🔴 Oprește / Vinde — Tematică volatilă uraniu")
]

TINTE_ETF_PLAN = {
    "VWCE.DE": ("Plan Investiții (Nou)", 35.0),
    "SXR8.DE": ("Plan Investiții", 10.0),
    "VGWE.DE": ("Plan Investiții", 5.0),
    "XEON.DE": ("Plan Investiții (Nou)", 5.0),
    "4GLD.DE": ("Plan Investiții", 5.0),
    "VBTC.DE": ("Cont Principal (Crypto)", 3.5),
    "VETH.DE": ("Cont Principal (Crypto)", 1.5),
    "SPYD.DE": ("Cont Principal (ETF)", 2.5),
    "FGEA.DE": ("Plan Investiții", 2.5)
}

def _cash_disponibil_xtb(dx):
    if dx.empty or "_tip_raport" not in dx.columns:
        return 0.0
    cx = dx[dx["_tip_raport"] == "XTB Cash"].copy()
    if cx.empty:
        return 0.0
    cx = cx[cx["Type"].notna() & ~cx["Type"].astype(str).str.lower().str.contains("total", na=False)]
    return max(0.0, float(num(cx["Amount"]).sum()) - 1.15)

def _calc_acumulat_zilnic(dx_plan):
    op = open_xtb(dx_plan)
    if op.empty:
        return {}
    c_tk = next((c for c in op.columns if "ticker" in str(c).lower() or "symbol" in str(c).lower()), op.columns[1])
    dts = [c for c in op.columns if "open time" in str(c).lower()]
    acum_map = {}
    now = datetime.now()
    for _, r in op.iterrows():
        tk = yf_sym(str(r[c_tk]).strip())
        rata = RATA_ACUMULARE_AN.get(tk, 0.0)
        if rata <= 0:
            continue
        dt_raw = next((r[c] for c in dts if pd.notna(r[c])), None)
        dt_p = pd.to_datetime(dt_raw, errors="coerce")
        zile = max(0, (now - dt_p.to_pydatetime().replace(tzinfo=None)).days) if pd.notna(dt_p) else 0
        val_inv = float(r["pu"]) if float(r["pu"]) > 0 else float(r["v"] * r["pr"])
        acum_map[tk] = acum_map.get(tk, 0.0) + (val_inv * rata * (zile / 365.0))
    return acum_map

def _tabel_drag_html(df, inaltime=465):
    cols = [c for c in df.columns if not str(c).startswith("_")]
    ths = "".join(f"<th class='{'fix' if i == 0 else ('comp' if c == 'Companie' else '')}'>{c}</th>" for i, c in enumerate(cols))
    trs = ""
    for _, r in df.iterrows():
        tds = ""
        stare = str(r.get("_stare", "nou"))
        clr_tk = "#34d399" if stare == "ok" else ("#f87171" if stare == "vinde" else "#facc15")
        for i, c in enumerate(cols):
            val = r[c]
            cls = "fix" if i == 0 else ("comp" if c == "Companie" else "")
            stl = f"color:{clr_tk};" if i == 0 else ""

            if c == "RSI (14)" and pd.notna(val):
                v = float(val)
                if v <= 30: stl = "color:#34d399;font-weight:700;"
                elif v >= 70: stl = "color:#f87171;font-weight:700;"
                val = f"{v:.1f}"
            elif c == "vs SMA 200 %" and str(val).startswith("-"):
                stl = "color:#f87171;font-weight:700;"
            elif c == "Acumulat Zilnic (€)":
                if isinstance(val, (int, float)) and val > 0:
                    stl = "color:#38bdf8;font-weight:700;"
                    val = f"+{val:.2f} €"
                else:
                    val = "—"
            elif c == "Alocare Buget (€)":
                if isinstance(val, (int, float)) and val > 0:
                    stl = "color:#34d399;font-weight:700;"
                    val = f"+{val:.2f} €"
                else:
                    val = "0.00 €"
            elif c == "Deficit (€)":
                if isinstance(val, (int, float)) and val > 0:
                    stl = "color:#facc15;font-weight:700;"
                    val = f"{val:.2f} €"
                else:
                    val = "0.00 €"
            elif c in ("Profit / Pierdere", "Rand. %"):
                try:
                    vn = float(str(val).replace("%", "").replace("+", "").replace(",", ".").strip())
                    if vn < 0: stl = "color:#f87171;font-weight:700;"
                    elif vn > 0: stl = "color:#34d399;font-weight:700;"
                except Exception:
                    pass
                if c == "Profit / Pierdere" and isinstance(val, (int, float)):
                    val = f"{val:+.2f}"
            elif c in ("Preț mediu", "Preț curent") and isinstance(val, (int, float)):
                val = f"{val:.4f}" if (0 < val < 5) else f"{val:.2f}"
            elif c in ("Valoare investită", "Valoare piață", "Deținut (€)") and isinstance(val, (int, float)):
                val = f"{val:.2f}"
            elif c == "Acțiuni" and isinstance(val, (int, float)):
                val = f"{val:.4f}".rstrip("0").rstrip(".") if val > 0 else "0"

            txt = "—" if (pd.isna(val) or str(val).strip() == "") else str(val)
            tds += f"<td class='{cls}' style='{stl}'>{txt}</td>"
        trs += f"<tr>{tds}</tr>"

    html_out = (
        "<style>"
        "* { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Segoe UI', sans-serif; }"
        "body { background: transparent; color: #f1f5f9; }"
        f".box {{ width: 100%; height: {inaltime}px; overflow: auto; border: 1px solid #26436c; border-radius: 8px; background: #0e1624; cursor: grab; user-select: none; }}"
        ".box.active { cursor: grabbing; }"
        "table { border-collapse: separate; border-spacing: 0; width: max-content; min-width: 100%; font-size: 12px; }"
        "th { position: sticky; top: 0; z-index: 2; background: #132238; color: #93c5fd; font-weight: 700; padding: 9px 12px; text-align: left; border-bottom: 1px solid #26436c; white-space: nowrap; }"
        "td { padding: 7px 12px; border-bottom: 1px solid #1e293b; white-space: nowrap; color: #e2e8f0; }"
        "tr:hover td { background: #172740; }"
        ".fix { position: sticky; left: 0; z-index: 1; background: #132238; font-weight: 700; border-right: 2px solid #26436c; min-width: 85px; }"
        ".comp { min-width: 245px; }"
        "th.fix { z-index: 3; color: #facc15; }"
        "tr:hover td.fix { background: #1c3152; }"
        ".box::-webkit-scrollbar { width: 7px; height: 7px; }"
        ".box::-webkit-scrollbar-track { background: #0b111e; }"
        ".box::-webkit-scrollbar-thumb { background: #26436c; border-radius: 4px; }"
        "</style>"
        f"<div class='box' id='dragBox'><table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table></div>"
        "<script>"
        "const el = document.getElementById('dragBox');"
        "let isDown = false, startX, startY, scrollLeft, scrollTop;"
        "el.addEventListener('mousedown', (e) => { isDown = true; el.classList.add('active'); startX = e.pageX - el.offsetLeft; startY = e.pageY - el.offsetTop; scrollLeft = el.scrollLeft; scrollTop = el.scrollTop; });"
        "window.addEventListener('mouseup', () => { isDown = false; el.classList.remove('active'); });"
        "el.addEventListener('mousemove', (e) => { if (!isDown) return; e.preventDefault(); el.scrollLeft = scrollLeft - (e.pageX - el.offsetLeft - startX) * 1.4; el.scrollTop = scrollTop - (e.pageY - el.offsetTop - startY) * 1.4; });"
        "</script>"
    )
    return html_out

def _panou_consolidare(dx):
    tx_tot = tbl_xtb(dx)
    det_tot = {str(r["Tiker"]).upper(): r for _, r in tx_tot.iterrows()} if not tx_tot.empty else {}
    cash_cont = round(_cash_disponibil_xtb(dx), 2)

    st.markdown("<div style='font-size:13px;font-weight:700;color:#facc15;margin-bottom:6px;'>💶 Buget de Alocare (DCA pe Retroceso · Orizont 5–15 ani)</div>", unsafe_allow_html=True)

    if "buget_ales" not in st.session_state:
        st.session_state.buget_ales = "300"

    b1, b2, b3, _ = st.columns((1, 1, 1.3, 4.7))
    with b1:
        if st.button("300 €", type="primary" if st.session_state.buget_ales == "300" else "secondary", use_container_width=True):
            st.session_state.buget_ales = "300"
            st.rerun()
    with b2:
        if st.button("500 €", type="primary" if st.session_state.buget_ales == "500" else "secondary", use_container_width=True):
            st.session_state.buget_ales = "500"
            st.rerun()
    with b3:
        if st.button(f"{cash_cont:,.2f} €", type="primary" if st.session_state.buget_ales == "XTB" else "secondary", use_container_width=True):
            st.session_state.buget_ales = "XTB"
            st.rerun()

    buget_ef = 300.0 if st.session_state.buget_ales == "300" else (500.0 if st.session_state.buget_ales == "500" else float(cash_cont))

    toate_tinte = {}
    for tk, (sursa, tinta) in TINTE_ETF_PLAN.items():
        toate_tinte[tk] = (sursa, tinta)
    for tk, (cat, tinta, _) in ACTIUNI_PASTREAZA.items():
        toate_tinte[tk] = (f"Recomandat ({cat})", tinta)

    tot_consolidat = sum(float(det_tot[tk]["Valoare piață"]) for tk in toate_tinte if tk in det_tot)

    items = list()
    for tk, (sursa, tinta_pct) in toate_tinte.items():
        r = det_tot.get(tk)
        if r is not None:
            comp = r["Companie"]
            pret = r["Preț curent"]
            mon = r["Mon."]
            rsi = r["RSI (14)"]
            sma = r["vs SMA 200 %"]
            val_act = float(r["Valoare piață"])
            stare = "ok"
        else:
            dl = info_live(tk) or {"nume": tk, "p": 0.0, "mon": "EUR", "rsi": None, "sma": ""}
            comp = dl["nume"]
            pret = round(dl["p"], 2)
            mon = dl["mon"]
            rsi = dl["rsi"]
            sma = dl["sma"]
            val_act = 0.0
            stare = "nou"

        pond_act = (val_act / tot_consolidat * 100) if tot_consolidat > 0 else 0.0
        plafon_max = tinta_pct * 2.0
        deficit = max(0.0, (tot_consolidat + buget_ef) * (tinta_pct / 100.0) - val_act)

        rsi_v = float(rsi) if (rsi is not None and pd.notna(rsi)) else None
        try:
            sma_v = float(str(sma).replace("%", "").replace("+", "").replace(",", ".").strip()) if str(sma).strip() != "" else None
        except Exception:
            sma_v = None

        scor = 0.0
        if tk != "XEON.DE" and pond_act < plafon_max:
            if rsi_v is not None:
                if rsi_v <= 30:
                    scor += 50.0 + (30.0 - rsi_v) * 2.0
                elif rsi_v <= 40:
                    scor += 25.0 + (40.0 - rsi_v) * 1.5
                elif rsi_v <= 45 and sma_v is not None and sma_v < 0:
                    scor += 12.0
            if sma_v is not None and sma_v < 0:
                scor += min(35.0, abs(sma_v) * 1.5)
            if val_act == 0.0 and (rsi_v is None or rsi_v < 55):
                scor += 15.0

        items.append({
            "tk": tk, "comp": comp, "sursa": sursa, "pret": pret, "mon": mon,
            "rsi": rsi, "rsi_v": rsi_v, "sma": sma, "sma_v": sma_v,
            "val_act": val_act, "pond_act": pond_act, "tinta_pct": tinta_pct,
            "plafon": plafon_max, "deficit": deficit, "scor": scor, "stare": stare
        })

    items.sort(key=lambda x: (x["scor"], -x["rsi_v"] if x["rsi_v"] is not None else 0), reverse=True)

    eligibile = [x for x in items if x["scor"] >= 15.0][:10]
    tot_scor = sum(x["scor"] for x in eligibile)

    grad_utilizare = min(1.0, len(eligibile) / 4.0) if eligibile else 0.0
    buget_de_investit = round(buget_ef * grad_utilizare, 2)
    rezerva_ramasa = round(buget_ef - buget_de_investit, 2)

    m1, m2, m3 = st.columns(3)
    m1.metric("🎯 Active în Retroceso", f"{len(eligibile)} active")
    m2.metric("💶 De Investit Acum", f"{buget_de_investit:,.2f} €")
    m3.metric("🛡️ Rămâne Rezervă (Cash XTB)", f"{rezerva_ramasa:,.2f} €")

    rows = list()
    for x in items:
        aloc = round(buget_de_investit * (x["scor"] / tot_scor), 2) if (x in eligibile and tot_scor > 0) else 0.0
        if x["tk"] == "XEON.DE":
            decizie = f"🛡️ Rezervă lichiditate ({rezerva_ramasa:.2f} € disponibili în Cash XTB)" if rezerva_ramasa > 0 else "🛡️ Rezervă lichiditate EUR"
        elif x["pond_act"] >= x["plafon"]:
            decizie = f"⛔ Plafon maxim atins ({x['plafon']:.0f}%) — Nu alimenta"
        elif aloc > 0 and x["rsi_v"] is not None and x["rsi_v"] <= 30:
            decizie = "🟢 RETROCESO PUTERNIC (RSI ≤ 30) — Cumpără"
        elif aloc > 0 and x["sma_v"] is not None and x["sma_v"] < 0:
            decizie = "🟢 RETROCESO (Sub SMA 200) — Cumpără"
        elif aloc > 0:
            decizie = "🟡 Start / Corecție ușoară — Cumpără"
        elif x["rsi_v"] is not None and x["rsi_v"] >= 65:
            decizie = "🔴 Prea scump (RSI ≥ 65) — Așteaptă corecție"
        else:
            decizie = "⏸️ Fără retroceso — Așteaptă preț mai bun"

        rows.append({
            "Tiker": x["tk"],
            "Companie": x["comp"],
            "Sursă": x["sursa"],
            "Preț curent": x["pret"],
            "Mon.": x["mon"],
            "RSI (14)": x["rsi"],
            "vs SMA 200 %": x["sma"],
            "Deținut (€)": round(x["val_act"], 2),
            "Actual %": f"{x['pond_act']:.2f}%",
            "Țintă %": f"{x['tinta_pct']:.1f}%",
            "Deficit (€)": round(x["deficit"], 2),
            "Alocare Buget (€)": aloc,
            "Semnal Retroceso & Acțiune": decizie,
            "_stare": x["stare"]
        })

    components.html(_tabel_drag_html(pd.DataFrame(rows), inaltime=465), height=475)

def _zona_planuri_individuale(dx):
    detineri, acum_zilnic = {}, {}
    if not dx.empty:
        c_pr = next((c for c in dx.columns if "product" in str(c).lower() or "comment" in str(c).lower()), None)
        if c_pr:
            dx_plan = dx[(dx["_tip_raport"] != "XTB Open") | dx[c_pr].astype(str).str.lower().str.contains("plan", na=False)].copy()
            acum_zilnic = _calc_acumulat_zilnic(dx_plan)
            tx_plan = tbl_xtb(dx_plan)
            if not tx_plan.empty:
                for _, r in tx_plan.iterrows():
                    detineri[str(r["Tiker"]).upper()] = r

    rows = list()
    for nume_plan, tk, tip_div, status in PLANURI_INDIVIDUALE:
        r = detineri.get(tk)
        stare = "vinde" if status.startswith("🔴") else ("ok" if r is not None else "nou")
        ac_val = round(acum_zilnic.get(tk, 0.0), 2)
        if r is not None:
            rows.append({
                "Tiker": tk,
                "Companie": r["Companie"],
                "Plan XTB": nume_plan,
                "Tip Câștig": tip_div,
                "Acțiuni": r["Acțiuni"],
                "Preț mediu": r["Preț mediu"],
                "Preț curent": r["Preț curent"],
                "RSI (14)": r["RSI (14)"],
                "vs SMA 200 %": r["vs SMA 200 %"],
                "Valoare investită": r["Valoare investită"],
                "Valoare piață": r["Valoare piață"],
                "Acumulat Zilnic (€)": ac_val,
                "Profit / Pierdere": r["Profit / Pierdere"],
                "Rand. %": r["Rand. %"],
                "Decizie / Alocare": status,
                "_stare": stare
            })
        else:
            dl = info_live(tk) or {"nume": tk, "p": 0.0, "rsi": None, "sma": ""}
            rows.append({
                "Tiker": tk,
                "Companie": dl["nume"],
                "Plan XTB": nume_plan,
                "Tip Câștig": tip_div,
                "Acțiuni": 0.0,
                "Preț mediu": 0.0,
                "Preț curent": round(dl["p"], 2),
                "RSI (14)": dl["rsi"],
                "vs SMA 200 %": dl["sma"],
                "Valoare investită": 0.0,
                "Valoare piață": 0.0,
                "Acumulat Zilnic (€)": 0.0,
                "Profit / Pierdere": 0.0,
                "Rand. %": "+0.00%",
                "Decizie / Alocare": status,
                "_stare": stare
            })

    df_pl = pd.DataFrame(rows)
    tot_inv = float(df_pl["Valoare investită"].sum()) if not df_pl.empty else 0.0
    tot_pia = float(df_pl["Valoare piață"].sum()) if not df_pl.empty else 0.0
    tot_prof = tot_pia - tot_inv
    tot_rand = (tot_prof / tot_inv * 100) if tot_inv > 0 else 0.0

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Investit în Planuri", f"{tot_inv:,.2f} €")
    m2.metric("Valoare Piață Live", f"{tot_pia:,.2f} €")
    m3.metric("Profit / Pierdere (€)", f"{tot_prof:+.2f} €")
    m4.metric("Randament Total (%)", f"{tot_rand:+.2f}%")

    st.markdown("<div style='font-size:13px;font-weight:700;color:#facc15;margin:6px 0;'>📋 Planuri de Investiții XTB (🟢 Păstrează | 🟡 Nou propus | 🔴 Oprește / Vinde)</div>", unsafe_allow_html=True)
    components.html(_tabel_drag_html(df_pl, inaltime=445), height=455)

def render_recomandat(hr):
    cur_r = st.session_state.get("rec_tab")
    cols = st.columns((1.1, 1.3, 1.2, 4.4))
    for col_r, rb in zip(cols[:3], REC_TABS):
        with col_r:
            st.button(
                f"{'⭐' if cur_r == rb else '☆'} {rb}",
                key=f"rec_t_{rb}",
                type="tertiary",
                on_click=lambda t=rb: st.session_state.update(rec_tab=None if st.session_state.get("rec_tab") == t else t)
            )
    st.markdown(hr, unsafe_allow_html=True)

    if not cur_r:
        from sumar_recomandat import render_sumar_recomandat
        render_sumar_recomandat(ACTIUNI_PASTREAZA, TINTE_ETF_PLAN, ACTIUNI_VINDE)
        return

    raw_x, _ = gh_get("date_xtb.csv")
    dx = cur_xtb(raw_x)

    if cur_r == "Plan investiti":
        _zona_planuri_individuale(dx)
        return

    if cur_r == "Plan Lunar":
        _panou_consolidare(dx)
        return

    tx = tbl_xtb(dx)
    plan_tikere = {x[1] for x in PLANURI_INDIVIDUALE}
    tot_actual = float(tx["Valoare piață"].sum()) if not tx.empty else 0.0

    rows = list()
    if not tx.empty:
        for _, r in tx.iterrows():
            tk = str(r["Tiker"]).upper()
            if tk in plan_tikere:
                continue
            val_p = float(r["Valoare piață"])
            pond_act = (val_p / tot_actual * 100) if tot_actual > 0 else 0.0
            if tk in ACTIUNI_PASTREAZA:
                cat, tinta, nota = ACTIUNI_PASTREAZA[tk]
                rows.append({
                    "Tiker": tk,
                    "Companie": r["Companie"],
                    "Categorie": cat,
                    "Preț curent": r["Preț curent"],
                    "Mon.": r["Mon."],
                    "RSI (14)": r["RSI (14)"],
                    "vs SMA 200 %": r["vs SMA 200 %"],
                    "Valoare piață": round(val_p, 2),
                    "Profit / Pierdere": r["Profit / Pierdere"],
                    "Rand. %": r["Rand. %"],
                    "Actual %": f"{pond_act:.2f}%",
                    "Țintă %": f"{tinta:.1f}%",
                    "Acțiune / Notă": nota,
                    "_ord": 100 + tinta,
                    "_stare": "ok"
                })
            else:
                nota_v = ACTIUNI_VINDE.get(tk, "🔴 VINDE — Poziție reziduală sau risc ridicat (lichidează la restructurare).")
                rows.append({
                    "Tiker": tk,
                    "Companie": r["Companie"],
                    "Categorie": "De Vândut",
                    "Preț curent": r["Preț curent"],
                    "Mon.": r["Mon."],
                    "RSI (14)": r["RSI (14)"],
                    "vs SMA 200 %": r["vs SMA 200 %"],
                    "Valoare piață": round(val_p, 2),
                    "Profit / Pierdere": r["Profit / Pierdere"],
                    "Rand. %": r["Rand. %"],
                    "Actual %": f"{pond_act:.2f}%",
                    "Țintă %": "0.0%",
                    "Acțiune / Notă": nota_v,
                    "_ord": 0,
                    "_stare": "vinde"
                })

    df_rec = pd.DataFrame(rows)
    if not df_rec.empty:
        df_rec = df_rec.sort_values(["_ord", "Valoare piață"], ascending=[False, False]).drop(columns=["_ord"]).reset_index(drop=True)

    st.markdown("<div style='font-size:13px;font-weight:700;color:#facc15;margin-bottom:6px;'>🛡️ Cont Principal XTB (🟢 Păstrează | 🔴 De vândut)</div>", unsafe_allow_html=True)
    components.html(_tabel_drag_html(df_rec, inaltime=465), height=475)
