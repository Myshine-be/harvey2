"""Strategiefabriek fase 1 (20-12-2026): Harvey zoekt zelf strategieën die werken op VEEL markten tegelijk.

Waarom zo: professionele trendvolgers en quant-fondsen zoeken geen trucje voor één markt. Ze zoeken een regel die
op tientallen markten tegelijk werkt. Zo'n regel is veel moeilijker "toevallig goed" dan een regel voor één markt.

VOORAF VASTGELEGD (20-12-2026, vóór de eerste run):
  - Markten (dagbars): 17 forex-paren (EURUSD, GBPUSD, USDJPY, AUDUSD, NZDUSD, USDCAD, USDCHF, EURJPY, GBPJPY, AUDJPY,
    EURGBP, EURCHF, USDMXN, USDNOK, USDSEK, USDZAR) + goud, zilver, olie (WTI) + S&P500, DAX, Dow.
  - Kosten per trade (in- en uitstap) = max(2 x mediaan-spread uit de data, ondergrens per markt: forex 1,5 pip,
    exotisch 10 pip, goud $0,30, zilver $0,03, olie $0,04, indexen 1 punt). Swap per nacht = de HUIDIGE swap van de
    broker (benadering; voor indexen niet meegeteld).
  - Bibliotheek: ±60 regels uit 5 families (Donchian-trend, MA-kruising, tijdreeks-momentum, korte terugkeer met
    RSI(2)/(3), Bollinger-terugkeer), telkens met een paar vaste parameters. Elke regel draait op ALLE markten tegelijk;
    het resultaat telt per trade in R (risico = stop in ATR), dus elke markt weegt even zwaar.
  - Ontdekken: 2010–2018. Kandidaat als de regel over alle markten samen gem > 0 haalt met t >= 3 (strenge lat
    omdat we ±60 regels proberen) én op minstens 60% van de markten positief is.
  - Bevestigen (ongezien): 2019–2022. De kandidaat moet daar gem > 0 met t >= 2 halen.
  - Pas daarna: kluis 2023–nu (één keer) + live schaduwtest (forward test) op de laptop.

    python research/fabriek.py <map met *_D1.csv> <symbols.json>
"""
import ctypes
import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import toernooi as T  # noqa: E402  (indicatoren + C-simulator)

MARKTEN = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURJPY", "GBPJPY", "AUDJPY",
           "EURGBP", "EURCHF", "USDMXN", "USDNOK", "USDSEK", "USDZAR", "XAUUSD", "XAGUSD", "WTI", "SP500", "DAX", "DOW"]
EXOTISCH = {"USDMXN", "USDNOK", "USDSEK", "USDZAR"}
ONTDEK = ("2010-01-01", "2019-01-01")
BEVESTIG = ("2019-01-01", "2023-01-01")


def ondergrens(m, point):
    if m == "XAUUSD":
        return 0.30
    if m == "XAGUSD":
        return 0.03
    if m == "WTI":
        return 0.04
    if m in ("SP500", "DAX", "DOW", "NASDAQ", "FTSE"):
        return 1.0
    pip = 0.01 if "JPY" in m else 0.0001
    return (10 if m in EXOTISCH else 1.5) * pip


def laad(map_, m, info):
    df = pd.read_csv(os.path.join(map_, f"{m}_D1.csv"), parse_dates=["time"]).set_index("time").sort_index()
    point = info[m]["point"]
    kost = max(2 * float(np.median(df.spread)) * point, ondergrens(m, point))
    df["spread"] = kost / point  # toernooi-simulator rekent spread x 0,01 -> we geven het in "punten van 0,01"
    df["spread"] = kost / 0.01
    return df, info[m]


def regels(df, ind):
    c, h, l = df.close, df.high, df.low
    out = []
    nul = np.zeros(len(df), np.int8)
    trend = ind.trend.fillna(0).values
    adx = ind.adx.fillna(0).values

    def add(naam, s, x=None, sl=3.0, tp=0.0, hold=60, opp=0):
        s = np.nan_to_num(np.asarray(s, float)).astype(np.int8)
        out.append((naam, s, nul if x is None else np.asarray(x, np.int8), sl, tp, hold, opp))

    for N in (20, 55, 100):
        hi, lo = h.rolling(N).max().shift(), l.rolling(N).min().shift()
        base = np.where(c > hi, 1, np.where(c < lo, -1, 0))
        for filt in ("geen", "ema200"):
            s = np.where(base == trend, base, 0) if filt == "ema200" else base
            for sl in (2.0, 3.0):
                for hold in (20, 60):
                    add(f"donchian{N}_{filt}_sl{sl:g}_h{hold}", s, sl=sl, hold=hold)
    for f, sl_ in ((20, 100), (50, 200)):
        ef, es = c.ewm(span=f, adjust=False).mean(), c.ewm(span=sl_, adjust=False).mean()
        cross = np.sign(ef - es)
        s = np.where(cross != np.roll(cross, 1), cross, 0)
        for sl in (3.0, 5.0):
            for hold in (60, 250):
                add(f"ma{f}_{sl_}_sl{sl:g}_h{hold}", s, sl=sl, hold=hold, opp=1)
    maand = np.r_[True, df.index.month[1:] != df.index.month[:-1]]
    for N in (60, 120, 250):
        mom = np.sign(c - c.shift(N)).values
        s = np.where(maand, mom, 0)
        for sl in (3.0, 5.0):
            add(f"tsmom{N}_sl{sl:g}_h21", s, sl=sl, hold=21)
    for p in (2, 3):
        d = c.diff()
        up = d.clip(lower=0).ewm(alpha=1 / p, adjust=False).mean()
        dn = (-d.clip(upper=0)).ewm(alpha=1 / p, adjust=False).mean()
        rsi = (100 - 100 / (1 + up / dn.replace(0, np.nan))).values
        base = np.where(rsi < 10, 1, np.where(rsi > 90, -1, 0))
        ma5 = c.rolling(5).mean().values
        x = ((c.values > ma5) & (base == 0)).astype(np.int8)  # simpel: uitstap als de koers terug boven/onder MA5 sluit
        for filt in ("geen", "ema200"):
            s = np.where(base == trend, base, 0) if filt == "ema200" else base
            for sl in (2.0, 3.0):
                add(f"rsi{p}_{filt}_sl{sl:g}_h5", s, sl=sl, hold=5)
                add(f"rsi{p}_{filt}_sl{sl:g}_ma5", s, x=x, sl=sl, hold=10)
    # 22-12-2026: Connors RSI(2) exact zoals gepubliceerd en getest (research/rsi2_indexen.py, GESLAAGD op 2013-2026):
    # long als RSI(2) < 5 en slot > 200-daags SMA; uit als slot > 5-daags SMA. Alleen long. Verre noodstop 4 ATR.
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 2, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 2, adjust=False).mean()
    rsi2 = (100 - 100 / (1 + up / dn.replace(0, np.nan))).values
    sma200, sma5 = c.rolling(200).mean().values, c.rolling(5).mean().values
    s = np.where((rsi2 < 5) & (c.values > sma200), 1, 0)
    add("connors_rsi2_sl4_ma5", s, x=(c.values > sma5).astype(np.int8), sl=4.0, hold=60)
    m20, sd20 = c.rolling(20).mean(), c.rolling(20).std()
    base = np.where(c < m20 - 2 * sd20, 1, np.where(c > m20 + 2 * sd20, -1, 0))
    for filt in ("geen", "adx"):
        s = np.where(adx < 20, base, 0) if filt == "adx" else base
        for sl in (2.0, 3.0):
            for hold in (5, 10):
                add(f"boll_terug_{filt}_sl{sl:g}_h{hold}", s, sl=sl, hold=hold)
    return out


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / x.std(ddof=1) * math.sqrt(len(x)) if len(x) > 2 and x.std(ddof=1) > 0 else 0.0


def main():
    map_, info = sys.argv[1], json.load(open(sys.argv[2]))
    alles = []
    for m in MARKTEN:
        df, inf = laad(map_, m, info)
        ind = T.indicatoren(df)
        lib = regels(df, ind)
        tr = T.simuleer_alles(df, ind, lib)
        # swap per nacht (huidige brokerwaarden, punten x point = prijs), alleen modus 1 (forex/metalen)
        if inf["swap_mode"] == 1:
            atr = ind.atr.reindex(tr.t_in).values  # benadering: ATR rond de instap
            risk = tr.naam.str.extract(r"_sl([\d.]+)")[0].astype(float).values * atr
            nachten = (pd.to_datetime(tr.t_uit) - pd.to_datetime(tr.t_in)).dt.days.values + 1
            swap = np.where(tr.dir.values == 1, inf["swap_long"], inf["swap_short"]) * inf["point"] * nachten
            tr["R"] = tr.R + np.nan_to_num(swap / risk)
        tr["markt"] = m
        alles.append(tr)
    tr = pd.concat(alles, ignore_index=True)
    tr["t_in"] = pd.to_datetime(tr.t_in)
    print(f"{len(MARKTEN)} markten, {tr.naam.nunique()} regels, {len(tr):,} trades (2010–2026)")
    ont = tr[(tr.t_in >= ONTDEK[0]) & (tr.t_in < ONTDEK[1])]
    bev = tr[(tr.t_in >= BEVESTIG[0]) & (tr.t_in < BEVESTIG[1])]
    rows = []
    for naam, g in ont.groupby("naam"):
        per_markt = g.groupby("markt").R.mean()
        b = bev[bev.naam == naam].R
        rows.append(dict(naam=naam, n=len(g), gem=g.R.mean(), t=tstat(g.R), markten_pos=(per_markt > 0).mean(),
                         bev_n=len(b), bev_gem=b.mean(), bev_t=tstat(b)))
    r = pd.DataFrame(rows).sort_values("t", ascending=False)
    pd.set_option("display.width", 200)
    print("\nONTDEKKEN 2010–2018 (alle markten samen) — top 12:")
    print(r.head(12)[["naam", "n", "gem", "t", "markten_pos"]].round(3).to_string(index=False))
    print(f"\nregels met gem > 0: {(r.gem > 0).sum()} van {len(r)}; t >= 3: {(r.t >= 3).sum()}")
    kand = r[(r.gem > 0) & (r.t >= 3) & (r.markten_pos >= 0.6)]
    print(f"\nKANDIDATEN (t >= 3 en >= 60% markten positief): {len(kand)}")
    if len(kand):
        print("BEVESTIGEN 2019–2022 (ongezien):")
        print(kand[["naam", "gem", "t", "bev_n", "bev_gem", "bev_t"]].round(3).to_string(index=False))
        ok = kand[(kand.bev_gem > 0) & (kand.bev_t >= 2)]
        print(f"\nBEVESTIGD: {len(ok)} -> {', '.join(ok.naam) if len(ok) else 'geen'}")
    os.makedirs("reports", exist_ok=True)
    r.to_csv("reports/fabriek_regels.csv", index=False)
    tr.to_csv("reports/fabriek_trades.csv.gz", index=False)


if __name__ == "__main__":
    main()
