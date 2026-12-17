import re
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import requests
import streamlit as st
import yfinance as yf

from utils import yf_sym, clasifica_activ, parse_pct, USD_UK_SET, ETF_SET_UNIV, REIT_BDC_UNIV


def _nota_pct(val, bun_min=None, exc_min=None, slab_max=None, per_max=None, invers=False) -> int:
    """Atribuie o nota intre -2 si +2 pentru fiecare indicator individual."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return 0
    if not invers:
        if exc_min is not None and val >= exc_min:
            return 2
        if bun_min is not None and val >= bun_min:
            return 1
        if per_max is not None and val <= per_max:
            return -2
        if slab_max is not None and val <= slab_max:
            return -1
        return 0
    else:
        if exc_min is not None and val <= exc_min:
            return 2
        if bun_min is not None and val <= bun_min:
            return 1
        if per_max is not None and val >= per_max:
            return -2
        if slab_max is not None and val >= slab_max:
            return -1
        return 0


@st.cache_data(ttl=3600)
def _macro_context_live() -> dict:
    """Extrage contextul macro: S&P 500 (trend & 3M), VIX, US 10Y Treasury, DXY si Petrol."""
    tks = ["^GSPC", "^VIX", "^TNX", "DX-Y.NYB", "CL=F"]
    res = {"sp500_3m": 0.0, "sp500_bull": True, "vix": 18.0, "us10y": 4.2, "dxy_chg": 0.0, "oil_chg": 0.0}
    try:
        data = yf.download(tks, period="1y", interval="1d", progress=False, group_by="ticker", threads=True)
        if data is None or data.empty:
            return res
        lvl0 = set(data.columns.get_level_values(0))
        if "^GSPC" in lvl0:
            c = data["^GSPC"]["Close"].dropna()
            if len(c) >= 200:
                res["sp500_bull"] = float(c.iloc[-1]) > float(c.rolling(200).mean().iloc[-1])
            if len(c) >= 63:
                res["sp500_3m"] = round(float((c.iloc[-1] - c.iloc[-63]) / c.iloc[-63] * 100), 1)
        if "^VIX" in lvl0:
            v = data["^VIX"]["Close"].dropna()
            if not v.empty:
                res["vix"] = round(float(v.iloc[-1]), 1)
        if "^TNX" in lvl0:
            t = data["^TNX"]["Close"].dropna()
            if not t.empty:
                res["us10y"] = round(float(t.iloc[-1]), 2)
        if "DX-Y.NYB" in lvl0:
            d = data["DX-Y.NYB"]["Close"].dropna()
            if len(d) >= 21:
                res["dxy_chg"] = round(float((d.iloc[-1] - d.iloc[-21]) / d.iloc[-21] * 100), 2)
        if "CL=F" in lvl0:
            o = data["CL=F"]["Close"].dropna()
            if len(o) >= 21:
                res["oil_chg"] = round(float((o.iloc[-1] - o.iloc[-21]) / o.iloc[-21] * 100), 2)
    except Exception:
        pass
    return res


def calc_tehnic_100(close: pd.Series, high: pd.Series = None, low: pd.Series = None, volume: pd.Series = None) -> dict:
    """Etapa 2: Calculeaza toti indicatorii tehnici, de volum, risc si executie."""
    p = float(close.iloc[-1])
    h_ser = high if (high is not None and not high.empty) else close
    l_ser = low if (low is not None and not low.empty) else close
    v_ser = volume if (volume is not None and not volume.empty) else pd.Series(0.0, index=close.index)

    # 5. Medii mobile Daily & 6. Weekly
    sma50 = float(close.rolling(50).mean().iloc[-1]) if len(close) >= 50 else p
    sma200 = float(close.rolling(200).mean().iloc[-1]) if len(close) >= 200 else sma50
    ema200 = float(close.ewm(span=200, adjust=False).mean().iloc[-1])
    w_close = close.resample("W").last().dropna() if isinstance(close.index, pd.DatetimeIndex) else close.iloc[::5]
    w_sma50 = float(w_close.rolling(50).mean().iloc[-1]) if len(w_close) >= 50 else p
    weekly_bull = p > w_sma50

    # 7. RSI (14) & 25. Divergenta RSI
    d = close.diff()
    rs = d.clip(lower=0).ewm(alpha=1 / 14, min_periods=14).mean() / (-d.clip(upper=0)).ewm(alpha=1 / 14, min_periods=14).mean()
    rsi_ser = (100 - 100 / (1 + rs)).fillna(50.0)
    rsi = round(float(rsi_ser.iloc[-1]), 1) if len(close) >= 15 else 50.0
    rsi_div = "Neutru"
    if len(close) >= 25:
        if float(close.iloc[-1]) < float(close.iloc[-15:-3].min()) and rsi > float(rsi_ser.iloc[-15:-3].min()) + 2:
            rsi_div = "Bullish Divergence"
        elif float(close.iloc[-1]) > float(close.iloc[-15:-3].max()) and rsi < float(rsi_ser.iloc[-15:-3].max()) - 2:
            rsi_div = "Bearish Divergence"

    # 8. MACD
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    macd_sig = macd.ewm(span=9, adjust=False).mean()
    m_val, m_s = float(macd.iloc[-1]), float(macd_sig.iloc[-1])

    # 9. ADX (Puterea trendului) & 10. Volatilitate ATR
    prev_c = close.shift(1)
    tr = pd.concat([(h_ser - l_ser), (h_ser - prev_c).abs(), (l_ser - prev_c).abs()], axis=1).max(axis=1)
    atr_ser = tr.rolling(14).mean()
    atr_val = float(atr_ser.iloc[-1]) if len(close) >= 15 and pd.notna(atr_ser.iloc[-1]) else float(tr.mean())
    atr_pct_num = (atr_val / p * 100) if p > 0 else 0.0

    up_move = h_ser.diff()
    down_move = -l_ser.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    tr_14 = tr.rolling(14).sum().replace(0, np.nan)
    plus_di = 100 * pd.Series(plus_dm, index=close.index).rolling(14).sum() / tr_14
    minus_di = 100 * pd.Series(minus_dm, index=close.index).rolling(14).sum() / tr_14
    dx = (100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)).fillna(0.0)
    adx = round(float(dx.rolling(14).mean().iloc[-1]), 1) if len(close) >= 28 else 20.0

    # 11. Squeeze Volatilitate (Bollinger in Keltner)
    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    kc_mid = close.ewm(span=20, adjust=False).mean()
    squeeze_on = False
    if len(close) >= 20 and pd.notna(bb_std.iloc[-1]):
        squeeze_on = (float(bb_mid.iloc[-1] + 2 * bb_std.iloc[-1]) < float(kc_mid.iloc[-1] + 1.5 * atr_val)) and (
            float(bb_mid.iloc[-1] - 2 * bb_std.iloc[-1]) > float(kc_mid.iloc[-1] - 1.5 * atr_val)
        )

    # 12. Interval 52S, 13. Max Drawdown, 14. Sharpe, 15. Sortino, 16. Skewness & Kurtosis
    lo_52 = float(l_ser.tail(252).min())
    hi_52 = float(h_ser.tail(252).max())
    pos_52_num = ((p - lo_52) / (hi_52 - lo_52) * 100) if hi_52 > lo_52 else 50.0
    mdd_pct = round(float(((close - close.cummax()) / close.cummax()).min() * 100), 1)
    rets = close.tail(252).pct_change().dropna()
    sharpe = round(float(((rets.mean() * 252 - 0.03) / (rets.std() * np.sqrt(252)))), 2) if (len(rets) > 30 and rets.std() > 0) else 0.0
    neg_rets = rets[rets < 0]
    sortino = round(float(((rets.mean() * 252 - 0.03) / (neg_rets.std() * np.sqrt(252)))), 2) if (len(neg_rets) > 10 and neg_rets.std() > 0) else sharpe
    skew_val = round(float(rets.skew()), 2) if len(rets) > 30 else 0.0
    kurt_val = round(float(rets.kurt()), 2) if len(rets) > 30 else 0.0

    # 17. Suport & Rezistenta, 18. Volume Profile (POC), 19. Gap-uri
    suport = float(l_ser.tail(60).min())
    rezistenta = float(h_ser.tail(60).max())
    poc_price = p
    if len(close) >= 60 and v_ser.tail(252).sum() > 0:
        c_1y, v_1y = close.tail(252), v_ser.tail(252)
        bins = np.linspace(float(c_1y.min()), float(c_1y.max()), 25)
        if len(bins) > 2 and bins[-1] > bins[0]:
            idx_b = np.digitize(c_1y.values, bins)
            vol_by_bin = [v_1y.values[idx_b == b].sum() for b in range(1, len(bins))]
            best_b = int(np.argmax(vol_by_bin))
            poc_price = round(float((bins[best_b] + bins[best_b + 1]) / 2.0), 2)

    pct_changes = close.pct_change().tail(20)
    has_gap = bool((pct_changes.abs() > 0.045).any())

    # 20. Forta relativa 3M, 21. RVOL, 22. Chaikin Money Flow (CMF), 23. OBV, 24. Rulaj Zilnic
    ret_3m = round(float((p - float(close.iloc[-63])) / float(close.iloc[-63]) * 100), 1) if len(close) >= 63 else 0.0
    vol_avg20 = float(v_ser.tail(20).mean()) if len(v_ser) >= 20 else 0.0
    rvol = round(float(v_ser.iloc[-1]) / vol_avg20, 2) if vol_avg20 > 0 else 1.0
    rulaj_zilnic = round(p * vol_avg20, 0)

    hl_diff = (h_ser - l_ser).replace(0, np.nan)
    mf_mult = ((close - l_ser) - (h_ser - close)) / hl_diff
    mf_vol = mf_mult.fillna(0.0) * v_ser
    cmf_20 = round(float(mf_vol.tail(20).sum() / v_ser.tail(20).sum()), 2) if v_ser.tail(20).sum() > 0 else 0.0

    obv_ser = (np.sign(close.diff()).fillna(0.0) * v_ser).cumsum()
    obv_bull = bool(len(obv_ser) >= 20 and float(obv_ser.iloc[-1]) > float(obv_ser.iloc[-20]))

    # 26. Sezonalitate Lunara
    sez_luna = 0.0
    if isinstance(close.index, pd.DatetimeIndex) and len(close) > 250:
        cur_m = close.index[-1].month
        m_rets = close.resample("ME").last().pct_change().dropna()
        same_m = m_rets[m_rets.index.month == cur_m]
        if not same_m.empty:
            sez_luna = round(float(same_m.mean() * 100), 1)

    # 94. Limit Order & 95. Trailing Stop ATR
    limit_buy = round(max(0.01, p - 0.35 * atr_val), 4 if p < 5 else 2)
    trailing_stop = round(max(0.01, float(h_ser.tail(20).max()) - 2.5 * atr_val), 4 if p < 5 else 2)

    sma50_pct = f"{((p - sma50) / sma50 * 100):+.2f}%" if len(close) >= 50 and sma50 > 0 else "—"
    sma_pct = f"{((p - sma200) / sma200 * 100):+.2f}%" if len(close) >= 200 and sma200 > 0 else ""

    return {
        "p": p, "sma50": sma50, "sma200": sma200, "ema200": ema200, "weekly_bull": weekly_bull,
        "rsi": rsi, "rsi_div": rsi_div, "sma50_pct": sma50_pct, "sma_pct": sma_pct,
        "macd": m_val, "macd_sig": m_s, "macd_txt": "🟢 Pozitiv" if m_val > m_s else "🔴 Negativ",
        "adx": adx, "atr_val": atr_val, "atr_pct": f"{atr_pct_num:.2f}%", "atr_pct_num": atr_pct_num,
        "squeeze_on": squeeze_on, "pos_52": f"{pos_52_num:.0f}%", "pos_52_num": pos_52_num,
        "mdd_pct": mdd_pct, "sharpe": sharpe, "sortino": sortino, "skew": skew_val, "kurt": kurt_val,
        "suport": suport, "rezistenta": rezistenta, "poc_price": poc_price, "has_gap": has_gap,
        "ret_3m": ret_3m, "rvol": rvol, "cmf_20": cmf_20, "obv_bull": obv_bull,
        "rulaj_zilnic": rulaj_zilnic, "sez_luna": sez_luna,
        "limit_buy": limit_buy, "trailing_stop": trailing_stop
    }


@st.cache_data(ttl=600)
def istoric_batch_100(tikere_tuple: tuple) -> dict:
    """Etapa 1 & 2: Descarca 2 ani OHLCV si calculeaza toti indicatorii tehnici avansati."""
    if not tikere_tuple:
        return {}
    out = {}
    syms = list(tikere_tuple)
    try:
        data = yf.download(syms, period="2y", interval="1d", progress=False, group_by="ticker", threads=True)
        if data is None or data.empty:
            return out

        def _proc_df(df_s, s):
            if df_s is None or df_s.empty or "Close" not in df_s.columns:
                return None
            cols_req = [c for c in ("Close", "High", "Low", "Volume") if c in df_s.columns]
            df_c = df_s[cols_req].dropna(subset=["Close"])
            if len(df_c) < 15:
                return None
            close = df_c["Close"]
            high = df_c["High"] if "High" in df_c.columns else close
            low = df_c["Low"] if "Low" in df_c.columns else close
            vol = df_c["Volume"] if "Volume" in df_c.columns else pd.Series(0.0, index=close.index)
            if s.endswith(".L") and s.upper() not in USD_UK_SET and float(close.iloc[-1]) > 100:
                close, high, low = close / 100.0, high / 100.0, low / 100.0
            return calc_tehnic_100(close, high, low, vol)

        if len(syms) == 1:
            res = _proc_df(data, syms[0])
            if res:
                out[syms[0]] = res
        else:
            lvl0 = set(data.columns.get_level_values(0))
            for s in syms:
                if s in lvl0:
                    res = _proc_df(data[s], s)
                    if res:
                        out[s] = res
    except Exception:
        pass
    return out


@st.cache_data(ttl=604800)
def get_bilant_100_7zile(sym: str) -> dict:
    """Etapa 5: Bilant contabil profund, scoruri antifrauda (Piotroski, Altman Z, Beneish M), ROIC, Magic Formula, DCF."""
    if sym.upper() in ETF_SET_UNIV:
        return {}
    tk = yf.Ticker(sym)
    mcap = float(getattr(tk.fast_info, "market_cap", 0.0) or 0.0)
    shares = float(getattr(tk.fast_info, "shares", 0.0) or 0.0)

    def _get_df(attr):
        try:
            val = getattr(tk, attr)
            return val if val is not None else pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    with ThreadPoolExecutor(max_workers=3) as ex:
        f_inc = ex.submit(_get_df, "financials")
        f_bs = ex.submit(_get_df, "balance_sheet")
        f_cf = ex.submit(_get_df, "cashflow")
        inc, bs, cf = f_inc.result(), f_bs.result(), f_cf.result()

    def _v(tbl, keys, col_idx=0):
        if tbl.empty or tbl.shape[1] <= col_idx:
            return 0.0
        for k in keys:
            if k in tbl.index:
                val = tbl.iloc[tbl.index.get_loc(k), col_idx]
                if pd.notna(val):
                    return float(val)
        return 0.0

    # Income Statement
    rev_0, rev_1 = _v(inc, ["Total Revenue", "Operating Revenue"], 0), _v(inc, ["Total Revenue", "Operating Revenue"], 1)
    gp_0, gp_1 = _v(inc, ["Gross Profit"], 0), _v(inc, ["Gross Profit"], 1)
    op_0, op_1 = _v(inc, ["Operating Income", "EBIT"], 0), _v(inc, ["Operating Income", "EBIT"], 1)
    ebitda_0 = _v(inc, ["EBITDA", "Normalized EBITDA"], 0)
    net_0, net_1 = _v(inc, ["Net Income", "Net Income Common Stockholders"], 0), _v(inc, ["Net Income", "Net Income Common Stockholders"], 1)
    tax_0, pre_tax_0 = _v(inc, ["Tax Provision"], 0), _v(inc, ["Pretax Income"], 0)
    int_exp = abs(_v(inc, ["Interest Expense", "Interest Expense Non Operating"], 0))
    rd_exp = abs(_v(inc, ["Research And Development"], 0))
    sga_0, sga_1 = abs(_v(inc, ["Selling General And Administration"], 0)), abs(_v(inc, ["Selling General And Administration"], 1))
    dep_0, dep_1 = abs(_v(cf, ["Depreciation And Amortization", "Depreciation"], 0)), abs(_v(cf, ["Depreciation And Amortization", "Depreciation"], 1))

    # Balance Sheet
    ass_0, ass_1 = _v(bs, ["Total Assets"], 0), _v(bs, ["Total Assets"], 1)
    ca_0, ca_1 = _v(bs, ["Current Assets", "Total Current Assets"], 0), _v(bs, ["Current Assets", "Total Current Assets"], 1)
    cl_0, cl_1 = _v(bs, ["Current Liabilities", "Total Current Liabilities"], 0), _v(bs, ["Current Liabilities", "Total Current Liabilities"], 1)
    rec_0, rec_1 = _v(bs, ["Accounts Receivable", "Receivables"], 0), _v(bs, ["Accounts Receivable", "Receivables"], 1)
    inv_0 = _v(bs, ["Inventory"], 0)
    ppe_0, ppe_1 = _v(bs, ["Net PPE"], 0), _v(bs, ["Net PPE"], 1)
    goodwill = _v(bs, ["Goodwill", "Goodwill And Other Intangible Assets"], 0)
    ltd_0, ltd_1 = _v(bs, ["Long Term Debt"], 0), _v(bs, ["Long Term Debt"], 1)
    std_0 = _v(bs, ["Current Debt", "Current Debt And Capital Lease Obligation"], 0)
    tot_debt = _v(bs, ["Total Debt", "Long Term Debt"], 0)
    tot_cash = _v(bs, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"], 0)
    tot_eq = _v(bs, ["Stockholders Equity", "Total Equity Gross Minority Interest"], 0)
    ret_earn = _v(bs, ["Retained Earnings"], 0)
    sh_0, sh_1 = _v(bs, ["Ordinary Shares Number", "Share Issued"], 0), _v(bs, ["Ordinary Shares Number", "Share Issued"], 1)

    # Cash Flow
    ocf_0 = _v(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], 0)
    capex_0 = abs(_v(cf, ["Capital Expenditure", "Purchase Of PPE"], 0))
    fcf_0 = (ocf_0 - capex_0) if ocf_0 != 0 else 0.0
    buyback_0 = abs(_v(cf, ["Repurchase Of Capital Stock", "Common Stock Repurchased"], 0))
    ma_spend = abs(_v(cf, ["Purchase Of Business", "Net Business Purchase And Sale"], 0))

    # 47. Piotroski F-Score (0-9)
    f_score = 0
    if ass_0 > 0:
        roa_0, roa_1 = net_0 / ass_0, (net_1 / ass_1) if ass_1 > 0 else 0.0
        if roa_0 > 0: f_score += 1
        if ocf_0 > 0: f_score += 1
        if roa_0 > roa_1: f_score += 1
        if ocf_0 > net_0: f_score += 1
        if (ltd_0 / ass_0) <= ((ltd_1 / ass_1) if ass_1 > 0 else (ltd_0 / ass_0)): f_score += 1
        cr_0, cr_1 = (ca_0 / cl_0) if cl_0 > 0 else 0.0, (ca_1 / cl_1) if cl_1 > 0 else 0.0
        if cr_0 >= cr_1 and cr_0 > 0: f_score += 1
        if sh_0 <= sh_1 or sh_1 == 0: f_score += 1
        gm_0, gm_1 = (gp_0 / rev_0) if rev_0 > 0 else 0.0, (gp_1 / rev_1) if rev_1 > 0 else 0.0
        if gm_0 >= gm_1 and gm_0 > 0: f_score += 1
        at_0, at_1 = rev_0 / ass_0, (rev_1 / ass_1) if ass_1 > 0 else 0.0
        if at_0 >= at_1 and at_0 > 0: f_score += 1

    # 48. Altman Z-Score
    z_score = None
    tot_liab = _v(bs, ["Total Liabilities Net Minority Interest", "Total Liabilities"], 0)
    if ass_0 > 0 and tot_liab > 0 and mcap > 0:
        wc = ca_0 - cl_0
        z_score = round(1.2 * (wc / ass_0) + 1.4 * (ret_earn / ass_0) + 3.3 * (op_0 / ass_0) + 0.6 * (mcap / tot_liab) + 1.0 * (rev_0 / ass_0), 2)

    # 49. Beneish M-Score
    beneish_m = None
    if rev_0 > 0 and rev_1 > 0 and ass_0 > 0 and ass_1 > 0:
        dsri = ((rec_0 / rev_0) / (rec_1 / rev_1)) if (rec_1 > 0 and rev_1 > 0) else 1.0
        gmi = ((gp_1 / rev_1) / (gp_0 / rev_0)) if (gp_0 > 0 and rev_0 > 0) else 1.0
        aqi = ((1 - (ca_0 + ppe_0) / ass_0) / max(0.01, (1 - (ca_1 + ppe_1) / ass_1)))
        sgi = rev_0 / rev_1
        depi = ((dep_1 / max(1.0, dep_1 + ppe_1)) / max(0.001, (dep_0 / max(1.0, dep_0 + ppe_0)))) if dep_0 > 0 else 1.0
        sgai = ((sga_0 / rev_0) / max(0.001, (sga_1 / rev_1))) if sga_1 > 0 else 1.0
        lvgi = ((tot_debt / ass_0) / max(0.001, (ltd_1 / ass_1))) if ltd_1 > 0 else 1.0
        tata = (net_0 - ocf_0) / ass_0
        beneish_m = round(-4.84 + 0.92 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi, 2)

    # 50-68. Metrici avansate bilant & Magic Formula
    accruals_ok = (ocf_0 >= net_0 * 0.85) if net_0 > 0 else (ocf_0 > 0)
    fcf_ebitda = round((fcf_0 / ebitda_0 * 100), 1) if ebitda_0 > 0 else 0.0
    goodwill_pct = round((goodwill / ass_0 * 100), 1) if ass_0 > 0 else 0.0
    dilutie_pct = round(((sh_0 - sh_1) / sh_1 * 100), 2) if (sh_1 > 0 and sh_0 > 0) else 0.0
    buyback_yield = round((buyback_0 / mcap * 100), 2) if (mcap > 0 and buyback_0 > 0) else 0.0
    int_cov = round((op_0 / int_exp), 1) if int_exp > 0 else 99.0
    cost_debt_pct = round((int_exp / tot_debt * 100), 2) if tot_debt > 0 else 0.0
    rd_pct = round((rd_exp / rev_0 * 100), 1) if rev_0 > 0 else 0.0
    capex_dep_ratio = round((capex_0 / dep_0), 2) if dep_0 > 0 else 1.0
    nwc_pct = round(((ca_0 - cl_0) / rev_0 * 100), 1) if rev_0 > 0 else 0.0

    eff_tax = max(0.0, min(0.35, (tax_0 / pre_tax_0))) if pre_tax_0 > 0 else 0.21
    nopat = op_0 * (1.0 - eff_tax)
    inv_cap = tot_eq + tot_debt - tot_cash
    roic = round((nopat / inv_cap * 100), 1) if inv_cap > 0 else 0.0

    # 69. Magic Formula (Earnings Yield + ROC)
    ev = mcap + tot_debt - tot_cash
    magic_ey = round((op_0 / ev * 100), 1) if ev > 0 else 0.0
    tang_cap = max(1.0, (ca_0 - cl_0) + ppe_0)
    magic_roc = round((op_0 / tang_cap * 100), 1) if op_0 > 0 else 0.0

    # 70. DCF 5 ani
    dcf_per_share = 0.0
    sh_use = shares if shares > 0 else sh_0
    if fcf_0 > 0 and sh_use > 0:
        rev_g = ((rev_0 - rev_1) / abs(rev_1)) if rev_1 != 0 else 0.06
        g_rate = max(0.03, min(0.14, rev_g if rev_g > 0 else 0.06))
        wacc, g_term = 0.095, 0.025
        pv_fcf = sum((fcf_0 * ((1 + g_rate) ** t)) / ((1 + wacc) ** t) for t in range(1, 6))
        tv_5 = (fcf_0 * ((1 + g_rate) ** 5) * (1 + g_term)) / (wacc - g_term)
        eq_val = pv_fcf + (tv_5 / ((1 + wacc) ** 5)) + tot_cash - tot_debt
        if eq_val > 0:
            dcf_per_share = round(eq_val / sh_use, 2)

    return {
        "mcap": mcap, "rev_0": rev_0, "rev_1": rev_1, "net_0": net_0, "net_1": net_1, "op_0": op_0,
        "ebitda_0": ebitda_0, "tot_debt": tot_debt, "std_0": std_0, "tot_cash": tot_cash, "tot_eq": tot_eq,
        "fcf": fcf_0, "curr_ratio": round((ca_0 / cl_0), 2) if cl_0 > 0 else 0.0,
        "f_score": f_score if ass_0 > 0 else None, "z_score": z_score, "beneish_m": beneish_m,
        "accruals_ok": accruals_ok, "fcf_ebitda": fcf_ebitda, "goodwill_pct": goodwill_pct,
        "dilutie_pct": dilutie_pct, "buyback_yield": buyback_yield, "int_cov": int_cov,
        "cost_debt_pct": cost_debt_pct, "rd_pct": rd_pct, "capex_dep_ratio": capex_dep_ratio,
        "nwc_pct": nwc_pct, "roic": roic, "magic_ey": magic_ey, "magic_roc": magic_roc,
        "dcf_ps": dcf_per_share, "ma_spend": ma_spend, "inv_0": inv_0
    }


@st.cache_data(ttl=604800)
def _fundamente_100_7zile(sym: str) -> dict:
    """Etapa 3: Extrage date externe (Finviz + Insider + Short, TradingView, Yahoo + Guvernanta + Ex-Dividend)."""
    fv, tv, yf_ex = {}, {}, {}
    if "." not in sym:
        try:
            u = "https://" + ".".join(["finviz", "com"]) + "/quote.ashx?t=" + sym.upper()
            r = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            if r.status_code == 200:
                tds = [re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", r.text, re.S)]
                keys_fv = ("P/E", "Forward P/E", "PEG", "P/S", "P/B", "Target Price", "Inst Own", "Dividend %", "Payout", "ROE", "Insider Trans", "Short Float", "Beta", "EPS next Y")
                kv = {tds[i]: tds[i + 1] for i in range(len(tds) - 1) if tds[i] in keys_fv}

                def _f(k):
                    try:
                        return float(kv.get(k, "-").replace("%", "").replace(",", "").strip())
                    except Exception:
                        return 0.0

                fv = {
                    "pe": _f("P/E"), "f_pe": _f("Forward P/E"), "peg": _f("PEG"), "ps": _f("P/S"), "pb": _f("P/B"),
                    "target_mean": _f("Target Price"), "inst_pct": _f("Inst Own"), "div_yield_pct": _f("Dividend %"),
                    "payout": _f("Payout"), "roe": _f("ROE"), "insider_trans": _f("Insider Trans"),
                    "short_float": _f("Short Float"), "beta": _f("Beta") or 1.0
                }
        except Exception:
            pass

    try:
        s_up = sym.upper()
        sc_map = {".DE": ("XETR", "germany"), ".L": ("LSE", "uk"), ".PA": ("EURONEXT", "france"), ".MC": ("BME", "spain"), ".MI": ("MIL", "italy")}
        ext = next((k for k in sc_map if s_up.endswith(k)), None)
        if ext:
            tickers, scanner = [f"{sc_map[ext][0]}:{s_up[:-len(ext)]}"], sc_map[ext][1]
        elif "." not in s_up:
            tickers, scanner = [f"NYSE:{s_up}", f"NASDAQ:{s_up}", f"AMEX:{s_up}"], "america"
        else:
            tickers, scanner = [], ""
        if tickers:
            cols = ["name", "description", "sector", "industry", "price_earnings_ttm", "price_earnings_forward_fy", "price_sales_ratio", "price_book_fq", "price_target_average", "dividends_yield_current", "dividend_payout_ratio_ttm", "return_on_equity", "total_revenue_yoy_growth_ttm", "enterprise_value_ebitda_ttm"]
            u = "https://" + ".".join(["scanner", "tradingview", "com"]) + f"/{scanner}/scan"
            r = requests.post(u, json={"symbols": {"tickers": tickers}, "columns": cols}, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            if r.status_code == 200 and r.json().get("data"):
                d = r.json()["data"][0].get("d", [])
                if len(d) >= len(cols):
                    tv = {
                        "nume": d[1] or "", "sector": d[2] or "", "industrie": d[3] or "", "pe": float(d[4] or 0.0),
                        "f_pe": float(d[5] or 0.0), "ps": float(d[6] or 0.0), "pb": float(d[7] or 0.0),
                        "target_mean": float(d[8] or 0.0), "div_yield_pct": float(d[9] or 0.0),
                        "payout": float(d[10] or 0.0), "roe": float(d[11] or 0.0), "rev_g": float(d[12] or 0.0),
                        "ev_ebitda": float(d[13] or 0.0)
                    }
    except Exception:
        pass

    try:
        inf = yf.Ticker(sym).info or {}
        now_ts = datetime.now(timezone.utc)
        e_ts = inf.get("earningsTimestamp") or inf.get("earningsTimestampStart")
        zile_earn = (datetime.fromtimestamp(int(e_ts), tz=timezone.utc) - now_ts).days if e_ts else None
        if zile_earn is not None and not (0 <= zile_earn <= 30):
            zile_earn = None

        ex_ts = inf.get("exDividendDate")
        zile_exdiv = (datetime.fromtimestamp(int(ex_ts), tz=timezone.utc) - now_ts).days if ex_ts else None
        if zile_exdiv is not None and not (0 <= zile_exdiv <= 14):
            zile_exdiv = None

        yf_ex = {
            "cur": str(inf.get("currency") or ""),
            "pe": float(inf.get("trailingPE") or 0.0),
            "f_pe": float(inf.get("forwardPE") or 0.0),
            "peg": float(inf.get("trailingPegRatio") or inf.get("pegRatio") or 0.0),
            "roe": float(inf.get("returnOnEquity") or 0.0) * 100.0,
            "rev_g": float(inf.get("revenueGrowth") or 0.0) * 100.0,
            "earn_g": float(inf.get("earningsGrowth") or 0.0) * 100.0,
            "target_mean": float(inf.get("targetMeanPrice") or 0.0),
            "rec_key": str(inf.get("recommendationKey") or "").upper().replace("_", " "),
            "beta": float(inf.get("beta") or 1.0),
            "inst_pct": float(inf.get("heldPercentInstitutions") or 0.0) * 100.0,
            "short_flt": float(inf.get("shortPercentOfFloat") or 0.0) * 100.0,
            "ev_ebitda": float(inf.get("enterpriseToEbitda") or 0.0),
            "audit_risk": inf.get("auditRisk"),
            "zile_earn": zile_earn,
            "zile_exdiv": zile_exdiv
        }
    except Exception:
        pass

    return {"fv": fv, "tv": tv, "yf": yf_ex}

def analiza_unificata_100(raw_sym: str, isin_cod: str, teh: dict, pondere_pct: float = 0.0) -> dict:
    """Motorul central pe 100 puncte: noteaza fiecare indicator (-2..+2) si emite decizia finala."""
    sym = yf_sym(raw_sym)
    if not teh:
        return None
    macro = _macro_context_live()
    fund = _fundamente_100_7zile(sym)
    fv, tv, yf_ex = fund["fv"], fund["tv"], fund["yf"]
    p = teh["p"]

    is_gbp_pence = False
    if sym.upper() in USD_UK_SET:
        mon = "USD"
    else:
        mon = str(yf_ex.get("cur") or ("GBP" if sym.endswith(".L") else ("EUR" if "." in sym else "USD")))
        if mon == "GBp" or sym.endswith(".L"):
            mon = "GBP"
            is_gbp_pence = True

    nume = tv.get("nume") or sym
    sector = tv.get("sector") or "N/A"
    industrie = tv.get("industrie") or "N/A"
    cls = clasifica_activ(sym, nume, sector, "XTB")
    is_etf = (sym.upper() in ETF_SET_UNIV) or (cls in ("ETF-uri", "Mărfuri / ETC", "Crypto"))
    is_reit_bdc = (sym.split(".")[0].upper() in REIT_BDC_UNIV) or ("reit" in industrie.lower()) or ("real estate" in sector.lower())

    bil = {} if is_etf else get_bilant_100_7zile(sym)

    pe = float(fv.get("pe") or tv.get("pe") or yf_ex.get("pe") or 0.0)
    f_pe = float(fv.get("f_pe") or tv.get("f_pe") or yf_ex.get("f_pe") or 0.0)
    ps = float(fv.get("ps") or tv.get("ps") or 0.0)
    pb = float(fv.get("pb") or tv.get("pb") or 0.0)
    peg = float(fv.get("peg") or yf_ex.get("peg") or 0.0)
    if peg <= 0 and pe > 0 and yf_ex.get("earn_g", 0.0) > 1.0:
        peg = round(pe / yf_ex["earn_g"], 2)

    roe = float(tv.get("roe") or fv.get("roe") or yf_ex.get("roe") or 0.0)
    rev_g = float(tv.get("rev_g") or yf_ex.get("rev_g") or 0.0)
    roic = bil.get("roic", 0.0)
    f_score = bil.get("f_score")
    z_score = bil.get("z_score")
    beneish_m = bil.get("beneish_m")
    dcf_ps = bil.get("dcf_ps", 0.0)
    if is_gbp_pence and dcf_ps > p * 20:
        dcf_ps /= 100.0
    marja_dcf = ((dcf_ps - p) / p * 100) if (dcf_ps > 0 and p > 0) else None

    target_mean = float(fv.get("target_mean") or tv.get("target_mean") or yf_ex.get("target_mean") or 0.0)
    if is_gbp_pence and target_mean > p * 20:
        target_mean /= 100.0
    upside = ((target_mean - p) / p * 100) if (target_mean > 0 and p > 0) else 0.0

    div_yield_pct = float(fv.get("div_yield_pct") or tv.get("div_yield_pct") or 0.0)
    div_rate = (p * (div_yield_pct / 100.0)) if (div_yield_pct > 0 and p > 0) else 0.0
    payout = float(fv.get("payout") or tv.get("payout") or 0.0)
    inst_pct = round(float(fv.get("inst_pct") or yf_ex.get("inst_pct") or 0.0), 1)
    insider_tx = round(float(fv.get("insider_trans") or 0.0), 1)
    short_flt = round(float(fv.get("short_float") or yf_ex.get("short_flt") or 0.0), 1)
    beta_val = round(float(fv.get("beta") or yf_ex.get("beta") or 1.0), 2)
    ev_ebitda = round(float(tv.get("ev_ebitda") or yf_ex.get("ev_ebitda") or 0.0), 2)

    rec_yf = yf_ex.get("rec_key", "")
    if rec_yf in ("STRONG BUY", "BUY", "HOLD", "SELL", "UNDERPERFORM"):
        rec_key = "STRONG_BUY" if rec_yf == "STRONG BUY" else ("SELL" if rec_yf == "UNDERPERFORM" else rec_yf)
    elif upside >= 20:
        rec_key = "STRONG_BUY"
    elif upside >= 8:
        rec_key = "BUY"
    else:
        rec_key = "HOLD"

    sma50, sma200 = teh["sma50"], teh["sma200"]
    rsi, macd_val, macd_s = teh["rsi"], teh["macd"], teh["macd_sig"]
    macd_poz = macd_val > macd_s
    sma50_p = parse_pct(teh.get("sma50_pct"))
    sma200_p = parse_pct(teh.get("sma_pct"))
    pos52_p = parse_pct(teh.get("pos_52"))
    rel_sp500 = round(teh.get("ret_3m", 0.0) - macro["sp500_3m"], 1)

    note = []
    note.append(1 if p > sma50 else -1)
    note.append(2 if p > sma200 else -1)
    note.append(1 if teh.get("weekly_bull") else -1)
    note.append(2 if rsi <= 30 else (1 if rsi <= 42 else (-2 if rsi >= 75 else (-1 if rsi >= 68 else 0))))
    note.append(1 if macd_poz else -1)
    note.append(1 if teh.get("adx", 20) >= 25 else 0)
    note.append(2 if teh.get("rsi_div") == "Bullish Divergence" else (-2 if teh.get("rsi_div") == "Bearish Divergence" else 0))
    note.append(_nota_pct(teh.get("sharpe"), bun_min=0.8, exc_min=1.5, slab_max=0.0, per_max=-0.5))
    note.append(_nota_pct(teh.get("sortino"), bun_min=1.0, exc_min=2.0, slab_max=0.0, per_max=-0.5))
    note.append(_nota_pct(teh.get("cmf_20"), bun_min=0.05, exc_min=0.15, slab_max=-0.05, per_max=-0.15))
    note.append(1 if teh.get("obv_bull") else -1)
    note.append(_nota_pct(rel_sp500, bun_min=2.0, exc_min=10.0, slab_max=-5.0, per_max=-15.0))
    note.append(1 if macro["sp500_bull"] else -1)

    div_trap = (not is_etf and div_yield_pct >= 6.0 and (payout > (140 if is_reit_bdc else 90) or bil.get("fcf", 0.0) < 0 or rev_g < -3.0))

    if not is_etf:
        if f_score is not None:
            note.append(2 if f_score >= 7 else (1 if f_score >= 5 else -2))
        if z_score is not None and not is_reit_bdc:
            note.append(2 if z_score >= 3.0 else (0 if z_score >= 1.81 else -2))
        if beneish_m is not None:
            note.append(-2 if beneish_m > -1.78 else 1)
        note.append(1 if bil.get("accruals_ok") else -1)
        note.append(_nota_pct(bil.get("fcf_ebitda"), bun_min=50, exc_min=75, slab_max=20, per_max=0))
        note.append(-1 if bil.get("goodwill_pct", 0) > 40 else 1)
        note.append(_nota_pct(bil.get("dilutie_pct"), bun_min=0.0, exc_min=-1.5, slab_max=2.0, per_max=5.0, invers=True))
        note.append(_nota_pct(bil.get("buyback_yield"), bun_min=1.0, exc_min=3.0))
        note.append(_nota_pct(bil.get("int_cov"), bun_min=4.0, exc_min=10.0, slab_max=2.0, per_max=1.2))
        cal_ret = roic if roic != 0 else roe
        note.append(_nota_pct(cal_ret, bun_min=10.0, exc_min=18.0, slab_max=3.0, per_max=-2.0))
        note.append(_nota_pct(rev_g, bun_min=5.0, exc_min=15.0, slab_max=-2.0, per_max=-8.0))
        pe_eval = f_pe if f_pe > 0 else pe
        if pe_eval > 0:
            note.append(_nota_pct(pe_eval, bun_min=22.0, exc_min=15.0, slab_max=35.0, per_max=50.0, invers=True))
        if peg > 0:
            note.append(_nota_pct(peg, bun_min=1.8, exc_min=1.1, slab_max=2.5, per_max=3.5, invers=True))
        if marja_dcf is not None:
            note.append(_nota_pct(marja_dcf, bun_min=5.0, exc_min=20.0, slab_max=-15.0, per_max=-35.0))
        note.append(_nota_pct(upside, bun_min=8.0, exc_min=20.0, slab_max=-5.0, per_max=-15.0))
        note.append(_nota_pct(insider_tx, bun_min=1.0, exc_min=5.0, slab_max=-5.0, per_max=-15.0))
        note.append(_nota_pct(short_flt, bun_min=5.0, exc_min=2.0, slab_max=12.0, per_max=20.0, invers=True))
        if div_trap:
            note.extend([-2, -2])
    max_pos = len(note) * 2
    raw_sum = sum(note)
    scor_total = max(0, min(100, int(round(((raw_sum + max_pos) / (2 * max_pos)) * 100))))

    if is_etf:
        concluzie = "📦 ETF / ETC / Crypto"
    else:
        concluzie = "🟢 Companie de elită" if scor_total >= 72 else ("🟡 Companie solidă" if scor_total >= 58 else ("🟠 Necesită atenție" if scor_total >= 45 else "🔴 Risc ridicat"))

    prag_rsi_buy = 26.0 if not macro["sp500_bull"] else 30.0
    prag_sma200 = -20.0 if cls == "Crypto" else (-10.0 if cls in ("ETF-uri", "Mărfuri / ETC") else -14.0)
    zile_e = yf_ex.get("zile_earn")
    zile_xd = yf_ex.get("zile_exdiv")
    warn_txt = ""
    if pondere_pct >= 20.0:
        warn_txt += f" · ⚠️ Supraexpus ({pondere_pct:.1f}% din portofoliu)"
    if zile_e is not None and zile_e <= 7:
        warn_txt += f" · ⚠️ Raportare în {zile_e}z"
    if zile_xd is not None and zile_xd <= 5:
        warn_txt += f" · ⚠️ Ex-Div în {zile_xd}z"

    pio_txt = f" · F-Score: {f_score}/9" if f_score is not None else ""
    fund_txt = f" | Scor: {scor_total}/100{pio_txt} | Limit Buy: {teh['limit_buy']} {mon}"

    fund_slab = (not is_etf and (scor_total < 45 or div_trap or (z_score is not None and not is_reit_bdc and z_score < 1.81) or (beneish_m is not None and beneish_m > -1.78)))
    fund_atentie = (not is_etf and scor_total < 58)
    fund_excelent = (scor_total >= 72) or (upside >= 15.0 and (f_score is None or f_score >= 6))

    if fund_slab and p < sma200 and not macd_poz:
        actiune, expl, ordine = "🔴 Vinde / Evită", f"Bilanț deteriorat / risc ridicat pe trend descendent{fund_txt}{warn_txt}", "3. Supraîncălzite"
    elif div_trap:
        actiune, expl, ordine = "🔴 Vinde (Capcană Dividend)", f"Randament {div_yield_pct:.1f}% nesustenabil{fund_txt}{warn_txt}", "3. Supraîncălzite"
    elif rsi is not None and rsi <= prag_rsi_buy:
        if fund_slab:
            actiune, expl, ordine = "🟡 Atenție (Bilanț Slab)", f"RSI {rsi:.1f} (ieftin tehnic), dar scor/bilanț slab{fund_txt}{warn_txt}", "2. Watch DCA"
        elif fund_atentie:
            actiune, expl, ordine = "🟡 Intrare Speculativă (Tranșă Mică)", f"RSI {rsi:.1f}, dar scor sub 58/100 — risc moderat{fund_txt}{warn_txt}", "2. Watch DCA"
        elif macd_poz or teh.get("cmf_20", 0) > 0 or teh.get("rsi_div") == "Bullish Divergence":
            actiune = "🟢 Cumpără Acum (Top Pick)" if fund_excelent else "🟢 Cumpără Acum (Confirmat)"
            expl, ordine = f"RSI {rsi:.1f} + acumulare Smart Money{fund_txt}{warn_txt}", "1. Oportunități"
        else:
            actiune, expl, ordine = "🟢 Acumulează Treptat (DCA)", f"Zonă supravânzare (RSI {rsi:.1f}), intrare în tranșe{fund_txt}{warn_txt}", "1. Oportunități"
    elif (sma200_p is not None and sma200_p <= prag_sma200) or (pos52_p is not None and pos52_p <= 15.0):
        s200_t = f"{sma200_p:+.1f}% vs SMA200" if sma200_p is not None else "minim 52S"
        if fund_slab:
            actiune, expl, ordine = "🟡 Reducere cu Risc", f"Preț redus ({s200_t}), dar bilanț slab{fund_txt}{warn_txt}", "2. Watch DCA"
        elif fund_atentie:
            actiune, expl, ordine = "🟡 Intrare Speculativă (Tranșă Mică)", f"Corecție ({s200_t}), dar scor sub 58/100{fund_txt}{warn_txt}", "2. Watch DCA"
        elif macd_poz and rsi <= 52:
            actiune = "🟢 Cumpără Acum (Revenire)" if fund_excelent else "🟢 Acumulează Treptat (DCA)"
            expl, ordine = f"Corecție ({s200_t}) + MACD pozitiv{fund_txt}{warn_txt}", "1. Oportunități"
        else:
            actiune, expl, ordine = "🟡 Zonă Reducere (Așteaptă Confirmare)", f"Corecție ({s200_t}, RSI {rsi:.1f}), așteaptă impuls{fund_txt}{warn_txt}", "2. Watch DCA"
    elif (rsi is not None and rsi >= 75) or (pos52_p is not None and pos52_p >= 96 and rsi >= 70):
        actiune = "🟠 Marchează Parțial / Nu Cumpăra"
        expl, ordine = f"Supraîncălzit (RSI {rsi:.1f}) — evită intrarea la vârf, Stop ATR: {teh['trailing_stop']} {mon}{fund_txt}{warn_txt}", "3. Supraîncălzite"
    elif sma200_p is not None and sma200_p > 0 and sma50_p is not None and sma50_p > 0 and macd_poz:
        actiune, expl, ordine = "🔵 Păstrează (Trend Puternic)", f"Trend ascendent confirmat (Stop ATR: {teh['trailing_stop']} {mon}){fund_txt}{warn_txt}", "4. Trend Pozitiv"
    elif sma200_p is not None and sma200_p > 0:
        actiune, expl, ordine = "🔵 Păstrează (Hold)", f"Peste SMA200 ({sma200_p:+.1f}%), Stop ATR: {teh['trailing_stop']} {mon}{fund_txt}{warn_txt}", "4. Trend Pozitiv"
    else:
        actiune, expl, ordine = "⚪ Păstrează / Monitorizează", f"Trend neutru (SMA50: {teh.get('sma50_pct', '—')} vs SMA200: {teh.get('sma_pct', '—')}){fund_txt}{warn_txt}", "5. Neutru"

    return {
        "Clasă": cls, "Tiker": sym, "ISIN": isin_cod or "—", "Companie": nume,
        "Sector": f"{sector} ({industrie})" if sector != "N/A" else cls,
        "Preț curent": round(p, 4 if p < 5 else 2), "Mon.": mon.upper(),
        "Scor (0-100)": scor_total, "Concluzie": concluzie,
        "Piotroski": f"{f_score}/9" if f_score is not None else "—",
        "P/E": round(pe, 2) if pe > 0 else None, "Fwd P/E": round(f_pe, 2) if f_pe > 0 else None,
        "Val. DCF": dcf_ps if dcf_ps > 0 else None,
        "Marjă DCF %": f"{marja_dcf:+.1f}%" if marja_dcf is not None else "—",
        "Divid. %": f"{div_yield_pct:.2f}%" if div_yield_pct > 0 else "0.00%",
        "Țintă 12L": round(target_mean, 2) if target_mean > 0 else None,
        "Potențial %": f"{upside:+.1f}%" if target_mean > 0 else "—",
        "RSI (14)": round(rsi, 1),
        "vs SMA 50 %": teh.get("sma50_pct", "—"), "vs SMA 200 %": teh.get("sma_pct", "—"),
        "MACD": teh.get("macd_txt", "—"), "Poziție 52S %": teh.get("pos_52", "—"),
        "Acțiune Recomandată": actiune, "Explicație Tehnică": expl, "_ord": ordine,
        "_raw": {
            "teh": teh, "bil": bil, "macro": macro, "pe": pe, "f_pe": f_pe, "ps": ps, "pb": pb, "peg": peg,
            "roe": roe, "roic": roic, "rev_g": rev_g, "f_score": f_score, "z_score": z_score, "beneish_m": beneish_m,
            "dcf_ps": dcf_ps, "marja_dcf": marja_dcf, "rel_sp500": rel_sp500, "div_trap": div_trap,
            "target_mean": target_mean, "div_rate": div_rate, "div_yield_pct": div_yield_pct,
            "payout": payout, "inst_pct": inst_pct, "insider_tx": insider_tx, "short_flt": short_flt,
            "beta": beta_val, "ev_ebitda": ev_ebitda, "rec_key": rec_key, "is_etf": is_etf, "is_reit_bdc": is_reit_bdc
        }
    }
