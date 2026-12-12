from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="XTB-Kraken Status", page_icon="🏦")


# Cache 60s pentru indici ca să nu încetinim aplicația la fiecare reîmprospătare
@st.cache_data(ttl=60)
def get_variatie_indice(ticker):
    try:
        data = yf.Ticker(ticker).history(period="2d")
        if len(data) >= 2:
            inchidere_ieri = data["Close"].iloc[-2]
            pret_curent = data["Close"].iloc[-1]
            pct = ((pret_curent - inchidere_ieri) / inchidere_ieri) * 100
            icon = "📈" if pct > 0 else "📉"
            return f"{pct:.2f}%{icon}"
    except Exception:
        pass
    return "N/A"


def status_bolsa_madrid(acum_es):
    minute_zi = acum_es.hour * 60 + acum_es.minute
    deschidere = 9 * 60  # 09:00
    inchidere = 17 * 60 + 30  # 17:30

    if minute_zi < deschidere:
        ramase = deschidere - minute_zi
        return (
            f"se deschide în {ramase // 60}h{ramase % 60:02d}m 🏦"
        )
    elif minute_zi <= inchidere:
        ramase = inchidere - minute_zi
        return (
            f"🟢 DESCHISĂ · se închide în {ramase // 60}h{ramase % 60:02d}m"
        )
    else:
        return "🔴 ÎNCHISĂ 💤"


def status_piete():
    acum_es = datetime.now(ZoneInfo("Europe/Madrid"))
    acum_us = datetime.now(ZoneInfo("America/New_York"))
    linie_ora = (
        f"🕒 {acum_es.strftime('%H:%M')} 🇪🇸 / {acum_us.strftime('%H:%M')} 🇺🇸"
    )

    # 1. Weekend
    if acum_es.weekday() >= 5:
        return f"🟥 Weekend 💤 Wall Street închis\n\n{linie_ora}"

    minute_es = acum_es.hour * 60 + acum_es.minute
    deschidere_ws = 15 * 60 + 30  # 15:30
    inchidere_ws = 22 * 60  # 22:00

    # 2. Înainte de deschiderea Wall Street
    if minute_es < deschidere_ws:
        ramase = deschidere_ws - minute_es
        madrid_txt = status_bolsa_madrid(acum_es)
        return (
            f"🕓 Wall Street se deschide în {ramase // 60}h{ramase % 60:02d}m ⏳\n\n"
            f"{linie_ora}\n\n"
            f"⚖️ Bolsa Madrid {madrid_txt}"
        )

    # 3. Wall Street LIVE
    elif minute_es <= inchidere_ws:
        ramase = inchidere_ws - minute_es
        ora_zecimal = acum_es.hour + acum_es.minute / 60
        ore_scurse = max(0, ora_zecimal - 15.5)
        prog = round(ore_scurse)
        bloc = "🟩" * prog + "⬜" * (7 - prog)

        madrid_txt = status_bolsa_madrid(acum_es)
        sp = get_variatie_indice("^GSPC")
        nas = get_variatie_indice("^IXIC")
        vix = get_variatie_indice("^VIX")

        return (
            f"🏦 Wall Street LIVE 🏦  •  ⏱️ Se închide în {ramase // 60}h{ramase % 60:02d}m\n\n"
            f"{bloc}  ({prog}/7h)\n\n"
            f"⚖️ Bolsa Madrid {madrid_txt}\n\n"
            f"S&P {sp} • NAS {nas} • VIX {vix}\n\n"
            f"{linie_ora}"
        )

    # 4. După închiderea Wall Street
    else:
        return f"🏦 Wall Street s-a închis 💤\n\n{linie_ora}"


# Se actualizează automat la fiecare 60 de secunde
@st.fragment(run_every=60)
def afiseaza_panou_live():
    st.info(status_piete())


afiseaza_panou_live()
