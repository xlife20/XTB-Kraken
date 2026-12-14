import pandas as pd, streamlit as st
import streamlit.components.v1 as components
from utils import gh_get, cur_xtb, info_live, stil_tabel
from xtb import tbl_xtb

REC_TABS = ["Recomandat", "Plan investiti"]

PASTREAZA_OK = {
    "SXR8.DE": ("ETF Nucleu", 10.0, "Păstrează & Crește — S&P 500 (TER 0,07%), pilonul principal SUA."),
    "SPYD.DE": ("ETF Dividende", 5.0, "Păstrează & Crește — ETF dividende ridicate SUA."),
    "FGEA.DE": ("ETF Dividende", 2.5, "Păstrează — Calitate și creștere a dividendelor globale."),
    "VGWE.DE": ("ETF Dividende", 2.5, "Păstrează — Dividende globale (nu dubla alimentarea cu SPYD)."),
    "SGLD.L":  ("Aur / Protecție", 5.0, "Păstrează — Unifică aici toată expunerea pe aur (elimină EGLN/4GLD)."),
    "EGLN.L":  ("Aur / Protecție", 0.0, "Consolidează în SGLD.L pentru a evita 3 ETF-uri pe același activ."),
    "4GLD.DE": ("Aur / Protecție", 0.0, "Consolidează în SGLD.L pentru a evita 3 ETF-uri pe același activ."),
    "VBTC.DE": ("Crypto ETN", 3.5, "Păstrează (max 5% total crypto) — Expunere directă Bitcoin."),
    "VETH.DE": ("Crypto ETN", 1.5, "Păstrează (max 5% total crypto) — Expunere directă Ethereum."),
    "NVO":     ("Acțiuni Calitate", 3.0, "Păstrează — Lider pharma, cash flow puternic (nu suplimenta încă)."),
    "RHM.DE":  ("Acțiuni Calitate", 3.0, "Păstrează — Backlog record 78 mld €, dar limitează la max 3%."),
    "VICI":    ("REIT Solid", 2.0, "Păstrează & Poți adăuga — AFFO +4,3%, dividend bine acoperit."),
    "O":       ("REIT Solid", 2.0, "Păstrează & Poți adăuga — Ocupare 98,8%, aristocrat al dividendelor."),
    "VZ":      ("Acțiuni Dividende", 1.5, "Păstrează & Poți adăuga — Free cash flow în creștere (+12%)."),
    "MCD":     ("Acțiuni Calitate", 2.0, "Păstrează — Defensiv, creștere constantă a dividendului."),
    "CMCSA":   ("Acțiuni Dividende", 2.0, "Păstrează — Cash flow solid, dar nu depăși 2–3% pondere."),
    "BATS.L":  ("Acțiuni Dividende", 2.0, "Păstrează — Randament ridicat al dividendului și FCF puternic."),
    "ZTS":     ("Acțiuni Calitate", 2.0, "Păstrează — Lider sănătate animală, marje ridicate."),
    "PEP":     ("Acțiuni Dividende", 1.5, "Păstrează — Aristocrat al dividendelor, profil defensiv."),
    "PFE":     ("Acțiuni Dividende", 1.5, "Păstrează — Dividend ridicat acoperit de fluxul operațional."),
    "BMY":     ("Acțiuni Dividende", 1.0, "Păstrează — Evaluare atractivă, atent la expirarea brevetelor în 2027."),
    "TGT":     ("Acțiuni Dividende", 1.0, "Păstrează — Redresare a vânzărilor comparabile."),
    "ABF.L":   ("Acțiuni Calitate", 1.0, "Păstrează — Dividend sustenabil, bilanț conservator."),
    "SAB.MC":  ("Acțiuni Dividende", 0.5, "Păstrează — Poziție mică, randament bun al dividendului."),
    "ARE":     ("REIT (Redus)", 1.5, "Redu la 1,5% (vinde 4 acțiuni) — FFO în scădere și sensibilitate la dobânzi."),
    "LYB":     ("Ciclic (Redus)", 2.0, "Redu la 2% (vinde 3 acțiuni) — Companie ciclică la vârf de marje."),
    "GLAD":    ("BDC (Redus)", 2.0, "Redu la 2% (vinde 6 acțiuni) — Acoperire subțire a dividendului, NAV în scădere."),
    "INTC":    ("Tech (Redus)", 2.0, "Marchează profit parțial (vinde 1 acțiune) — FCF negativ estimat în 2027."),
    "KHC":     ("Defensiv (Redus)", 1.5, "Redu la 1,5% (vinde 2 acțiuni) — Datorie mare și creștere organică slabă.")
}

PROPUNERI_NOI = {
    "VWCE.DE": ("ETF Global (NOU)", 35.0, "ADAUGĂ (Nucleu 35%) — Vanguard FTSE All-World (TER 0,14%), >3.500 companii globale."),
    "XEON.DE": ("Lichiditate / Dobândă (NOU)", 5.0, "ADAUGĂ (Rezervă 5%) — ETF monetar EUR Overnight, volatilitate aproape zero.")
}

PLANURI_ORIGINALE = [
    ("Plan 1 · Cont 51802487 (SUA & Tech)", [("SXR8.DE", "50%"), ("SXRV.DE", "50%")]),
    ("Plan 2 · Cont 55455539 (Metale Prețioase)", [("SGLD.L", "60%"), ("ISLN.L", "40%")]),
    ("Plan 3 · Cont 55455547 (Materii Prime)", [("COPX.L", "50%"), ("URNU.DE", "50%")]),
    ("Plan 4 · Cont 57358078 (Dividende Calitate)", [("FGEA.DE", "100%")]),
    ("Plan 5 · Cont 57358084 (Dividende Globale)", [("VGWE.DE", "100%")]),
    ("Plan 6 · Cont 57358085 (Aur Xetra)", [("4GLD.DE", "100%")])
]

def _tabel_drag_html(df):
    cols = list(df.columns)
    ths = "".join(f"<th class='{'fix' if i == 0 else ('comp' if c == 'Companie' else '')}'>{c}</th>" for i, c in enumerate(cols))
    trs = ""
    for _, r in df.iterrows():
        tds = ""
        detinut = float(r.get("Valoare piață", 0) or 0) > 0
        for i, c in enumerate(cols):
            val = r[c]
            cls = "fix" if i == 0 else ("comp" if c == "Companie" else "")
            stl = "color:#34d399;" if (i == 0 and detinut) else ""
            if c == "RSI (14)" and pd.notna(val):
                v = float(val)
                if v <= 30: stl = "color:#34d399;font-weight:700;"
                elif v >= 70: stl = "color:#f87171;font-weight:700;"
                val = f"{v:.1f}"
            elif c == "vs SMA 200 %" and str(val).startswith("-"):
                stl = "color:#f87171;font-weight:700;"
            elif c == "Preț curent" and isinstance(val, (int, float)):
                val = f"{val:.4f}" if val < 5 else f"{val:.2f}"
            elif c == "Valoare piață" and isinstance(val, (int, float)):
                val = f"{val:.2f}"
            txt = "—" if (pd.isna(val) or str(val).strip() == "") else str(val)
            tds += f"<td class='{cls}' style='{stl}'>{txt}</td>"
        trs += f"<tr>{tds}</tr>"

    return f"""
    <style>
      * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: 'Segoe UI', sans-serif; }}
      body {{ background: transparent; color: #f1f5f9; }}
      .box {{
        width: 100%; height: 455px; overflow: auto;
        border: 1px solid #26436c; border-radius: 8px;
        background: #0e1624; cursor: grab; user-select: none;
      }}
      .box.active {{ cursor: grabbing; }}
      table {{ border-collapse: separate; border-spacing: 0; width: max-content; min-width: 100%; font-size: 12px; }}
      th {{
        position: sticky; top: 0; z-index: 2;
        background: #132238; color: #93c5fd; font-weight: 700;
        padding: 9px 12px; text-align: left; border-bottom: 1px solid #26436c; white-space: nowrap;
      }}
      td {{
        padding: 7px 12px; border-bottom: 1px solid #1e293b; white-space: nowrap; color: #e2e8f0;
      }}
      tr:hover td {{ background: #172740; }}
      .fix {{
        position: sticky; left: 0; z-index: 1;
        background: #132238; font-weight: 700; color: #facc15;
        border-right: 2px solid #26436c; min-width: 82px;
      }}
      .comp {{ min-width: 245px; }}
      th.fix {{ z-index: 3; color: #facc15; }}
      tr:hover td.fix {{ background: #1c3152; }}
      .box::-webkit-scrollbar {{ width: 7px; height: 7px; }}
      .box::-webkit-scrollbar-track {{ background: #0b111e; }}
      .box::-webkit-scrollbar-thumb {{ background: #26436c; border-radius: 4px; }}
    </style>
    <div class="box" id="dragBox">
      <table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>
    </div>
    <script>
      const el = document.getElementById('dragBox');
      let isDown = false, startX, startY, scrollLeft, scrollTop;
      el.addEventListener('mousedown', (e) => {{
        isDown = true; el.classList.add('active');
        startX = e.pageX - el.offsetLeft; startY = e.pageY - el.offsetTop;
        scrollLeft = el.scrollLeft; scrollTop = el.scrollTop;
      }});
      window.addEventListener('mouseup', () => {{ isDown = false; el.classList.remove('active'); }});
      el.addEventListener('mousemove', (e) => {{
        if (!isDown) return;
        e.preventDefault();
        el.scrollLeft = scrollLeft - (e.pageX - el.offsetLeft - startX) * 1.4;
        el.scrollTop = scrollTop - (e.pageY - el.offsetTop - startY) * 1.4;
      }});
    </script>
    """

def _zona_planuri_originale(tx):
    detineri = {}
    if not tx.empty:
        for _, r in tx.iterrows():
            detineri[str(r["Tiker"]).upper()] = r

    rows = list()
    for nume_plan, componente in PLANURI_ORIGINALE:
        for tk, aloc in componente:
            r = detineri.get(tk)
            if r is not None:
                rows.append({
                    "Plan Investiții XTB": nume_plan,
                    "Tiker": tk,
                    "Companie": r["Companie"],
                    "Alocare Plan": aloc,
                    "Acțiuni": r["Acțiuni"],
                    "Preț mediu": r["Preț mediu"],
                    "Preț curent": r["Preț curent"],
                    "RSI (14)": r["RSI (14)"],
                    "vs SMA 200 %": r["vs SMA 200 %"],
                    "Valoare investită": r["Valoare investită"],
                    "Valoare piață": r["Valoare piață"],
                    "Profit / Pierdere": r["Profit / Pierdere"],
                    "Rand. %": r["Rand. %"]
                })
            else:
                dl = info_live(tk) or {"nume": tk, "p": 0.0, "rsi": None, "sma": ""}
                rows.append({
                    "Plan Investiții XTB": nume_plan,
                    "Tiker": tk,
                    "Companie": dl["nume"],
                    "Alocare Plan": aloc,
                    "Acțiuni": 0.0,
                    "Preț mediu": 0.0,
                    "Preț curent": round(dl["p"], 2),
                    "RSI (14)": dl["rsi"],
                    "vs SMA 200 %": dl["sma"],
                    "Valoare investită": 0.0,
                    "Valoare piață": 0.0,
                    "Profit / Pierdere": 0.0,
                    "Rand. %": "+0.00%"
                })

    df_pl = pd.DataFrame(rows)
    tot_inv = float(df_pl["Valoare investită"].sum()) if not df_pl.empty else 0.0
    tot_pia = float(df_pl["Valoare piață"].sum()) if not df_pl.empty else 0.0
    tot_prof = tot_pia - tot_inv

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Planuri Active", "6 planuri (9 ETF/ETC)")
    c2.metric("Investit în Planuri", f"{tot_inv:,.2f} €")
    c3.metric("Valoare Piață Live", f"{tot_pia:,.2f} €")
    c4.metric("Profit / Pierdere Planuri", f"{tot_prof:+.2f} €")

    st.dataframe(
        stil_tabel(df_pl),
        use_container_width=True,
        hide_index=True,
        column_config={"Plan Investiții XTB": st.column_config.TextColumn("Plan Investiții XTB", pinned=True)}
    )

def render_recomandat(hr):
    cur_r = st.session_state.get("rec_tab") or "Recomandat"
    cols = st.columns((1, 1, 5))
    for col_r, rb in zip(cols[:2], REC_TABS):
        with col_r:
            st.button(
                f"{'⭐' if cur_r == rb else '☆'} {rb}",
                key=f"rec_t_{rb}",
                type="tertiary",
                on_click=lambda t=rb: st.session_state.update(rec_tab=t)
            )
    st.markdown(hr, unsafe_allow_html=True)

    raw_x, _ = gh_get("date_xtb.csv")
    dx = cur_xtb(raw_x)
    tx = tbl_xtb(dx)

    if cur_r == "Plan investiti":
        _zona_planuri_originale(tx)
        return

    tot_actual = float(tx["Valoare piață"].sum()) if not tx.empty else 0.0
    detineri = {}
    if not tx.empty:
        for _, r in tx.iterrows():
            detineri[str(r["Tiker"]).upper()] = r

    rows = list()
    excluse = list()

    for tk, r in detineri.items():
        if tk in PASTREAZA_OK:
            cat, tinta, nota = PASTREAZA_OK[tk]
            val_p = float(r["Valoare piață"])
            pond_act = (val_p / tot_actual * 100) if tot_actual > 0 else 0.0
            rows.append({
                "Tiker": tk,
                "Companie": r["Companie"],
                "Categorie": cat,
                "Preț curent": r["Preț curent"],
                "Mon.": r["Mon."],
                "RSI (14)": r["RSI (14)"],
                "vs SMA 200 %": r["vs SMA 200 %"],
                "Valoare piață": round(val_p, 2),
                "Actual %": f"{pond_act:.2f}%",
                "Țintă %": f"{tinta:.1f}%",
                "Acțiune / Notă": nota,
                "_ord": tinta
            })
        else:
            excluse.append(f"{tk} ({float(r['Valoare piață']):.2f} €)")

    for tk, (cat, tinta, nota) in PROPUNERI_NOI.items():
        if tk not in detineri:
            dl = info_live(tk) or {"nume": tk, "p": 0.0, "mon": "EUR", "rsi": None, "sma": ""}
            rows.append({
                "Tiker": tk,
                "Companie": dl["nume"],
                "Categorie": cat,
                "Preț curent": round(dl["p"], 2),
                "Mon.": dl["mon"],
                "RSI (14)": dl["rsi"],
                "vs SMA 200 %": dl["sma"],
                "Valoare piață": 0.0,
                "Actual %": "0.00%",
                "Țintă %": f"{tinta:.1f}%",
                "Acțiune / Notă": nota,
                "_ord": tinta + 100
            })

    df_rec = pd.DataFrame(rows)
    if not df_rec.empty:
        df_rec = df_rec.sort_values(["_ord", "Valoare piață"], ascending=[False, False]).drop(columns=["_ord"]).reset_index(drop=True)

    c1, c2 = st.columns((2.2, 1))
    with c1:
        st.markdown("<div style='font-size:13px;font-weight:700;color:#facc15;margin-bottom:6px;'>🛡️ Portofoliu XTB Consolidat (🟢 Deținut în portofoliu | 🟡 Nou recomandat)</div>", unsafe_allow_html=True)
        components.html(_tabel_drag_html(df_rec), height=465)
        if excluse:
            st.caption(f"🚫 **Excluse automat din acest tabel (risc ridicat / fragmentare / suprapuneri):** {', '.join(excluse)}")

    with c2:
        st.markdown("<div style='font-size:13px;font-weight:700;color:#facc15;margin-bottom:6px;'>💶 Plan Lunar de Consolidare</div>", unsafe_allow_html=True)
        buget = st.number_input("Buget lunar (€):", min_value=50, max_value=5000, value=300, step=25, key="rec_buget")
        r1 = {"Instrument": "VWCE.DE (Global)", "Pondere": "55%", "Sumă (€)": round(buget * 0.55, 2)}
        r2 = {"Instrument": "SXR8.DE (S&P 500)", "Pondere": "13.3%", "Sumă (€)": round(buget * 0.1333, 2)}
        r3 = {"Instrument": "SPYD / FGEA (Divid.)", "Pondere": "11.7%", "Sumă (€)": round(buget * 0.1167, 2)}
        r4 = {"Instrument": "XEON.DE (Lichiditate)", "Pondere": "8.3%", "Sumă (€)": round(buget * 0.0833, 2)}
        r5 = {"Instrument": "SGLD.L (Aur)", "Pondere": "6.7%", "Sumă (€)": round(buget * 0.0667, 2)}
        r6 = {"Instrument": "VBTC / VETH (Crypto)", "Pondere": "5.0%", "Sumă (€)": round(buget * 0.05, 2)}
        plan = pd.DataFrame((r1, r2, r3, r4, r5, r6))
        st.dataframe(plan, use_container_width=True, hide_index=True)
        st.info(
            "**De ce am adăugat VWCE.DE și XEON.DE:**\n"
            "- **VWCE.DE** îți oferă diversificare globală instantă (peste 3.500 de companii) și reduce dependența de acțiuni individuale.\n"
            "- **XEON.DE** îți creează rezerva de 5% lichiditate remunerată în EUR, protejată de fluctuațiile dobânzilor."
        )
