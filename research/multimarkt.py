"""Harvey Multi (20-12-2026): veel markten (forex, metalen, olie, indexen), dagkoersen, zoals een professioneel trendfonds.

Mo: "niet enkel goud, ook forex, metalen ... Harvey moet zelf strategieën opzoeken en leren".

VOORAF VASTGELEGD (20-12-2026, vóór de eerste run):
  Universum: 23 markten met dagdata vanaf 2010/2012 op Mo's MT5 (16 forexparen, goud, zilver, olie, S&P500, Dow, DAX).
  Kosten: spread (uit de data) op elke verandering van positie + 2% per jaar financiering (swap) op de positie.
  Positiegrootte: elke markt even veel risico (positie = signaal x 10% / (jaarvolatiliteit x wortel aantal markten)),
  hefboom totaal max 5x. Beslissing bij het slot van dag t, resultaat vanaf dag t+1 (nooit vooruitkijken).
  Strategieën:
    S1 Trend (tijdreeks-momentum): gemiddelde van het teken van het rendement over 3, 6 en 12 maanden.
       (Eerder, in oktober, al in een andere vorm getest: Sharpe 0,19 — dus GEEN nieuwe test, ter vergelijking.)
    S2 Relatief momentum: elke maand long de 5 sterkste, short de 5 zwakste markten (3 maanden rendement / volatiliteit).
    S3 Harvey leert zelf (machine learning): één model voor alle markten (gradient boosting, diepte 3, 200 bomen) op
       12 kenmerken (rendementen 1d-1j in volatiliteitseenheden, afstand tot 50/200-daags gemiddelde, RSI, volatiliteitsratio,
       weekdag) voorspelt of de komende 5 dagen stijgen. Elke maand opnieuw getraind op ALLE data tot 5 dagen vóór die
       maand (embargo), voorspelt alleen de volgende maand. Signaal = (kans - 0,5) x 4, begrensd op [-1, 1].
    S4 Combinatie: gemiddelde van S1, S2 en S3.
  Testperiode: 2013-01 t/m eind data (S3 heeft 3 jaar leertijd nodig). Helften: 2013–2019 en 2020–nu.
  GESLAAGD: Sharpe >= 0,5 na kosten, t = Sharpe x wortel(jaren) >= 2, en positief in beide helften.
  Vergelijking: "alles kopen" (long in elke markt, zelfde risicoverdeling).

    python research/multimarkt.py DATA_EXTRA_MAP

UITKOMST (20-12-2026), na kosten (spread + 2%/jaar swap), 2013 -> okt 2026:
  alles kopen 0,08 | S1 trend -0,39 | S2 relatief momentum -0,57 | S3 ML -0,68 | S4 combinatie -0,78 -> ALLES GEZAKT.
  Ontleding S1 (trend): VÓÓR kosten Sharpe 0,26 (+4,4%/jaar), spread kost 3,0%/jaar, swap (aanname 2%) 6,9%/jaar.
  Kostenverkenning (NIET vooraf vastgelegd, alleen om te begrijpen): wekelijks herbalanceren -> spread 1,5%/jaar,
  Sharpe 0,15 na spread, -0,07 met 1% swap. Les: op een retail-CFD-account eten spread en swap de klassieke
  voordelen (trend ±0,25 Sharpe) volledig op. Lagere kosten of swap ONTVANGEN (carry) is de hefboom.
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

MARKTEN = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURJPY", "GBPJPY", "AUDJPY",
           "EURGBP", "EURCHF", "USDMXN", "USDNOK", "USDSEK", "USDZAR", "XAUUSD", "XAGUSD", "WTI", "SP500", "DOW", "DAX"]
START = "2013-01-01"
DOELVOL = 0.10
SWAP = 0.02


def laad(map_):
    meta = json.load(open(os.path.join(map_, "symbols.json")))
    px, spr = {}, {}
    for m in MARKTEN:
        p = os.path.join(map_, f"{m}_D1.csv")
        if not os.path.exists(p):
            continue
        d = pd.read_csv(p, parse_dates=["time"]).set_index("time")
        point = meta.get(m, {}).get("point") or (0.001 if "JPY" in m else 0.00001)
        px[m] = d.close
        spr[m] = d.spread * point / d.close           # spread als fractie van de prijs
    P = pd.DataFrame(px).sort_index()
    S = pd.DataFrame(spr).reindex(P.index)
    P = P[P.index.dayofweek < 5].ffill(limit=3)
    S = S.reindex(P.index).ffill().fillna(S.median())
    return P, S.clip(lower=0.0002)   # minstens 2 punt per 10.000 (WTI had geen spread in de data)


def portefeuille(sig, R, vol, S, naam):
    """sig: signalen [-1,1] per dag/markt (bij het slot). Geeft netto dagrendementen van de portefeuille."""
    n_act = sig.notna().sum(axis=1).clip(lower=1)
    w = (sig.fillna(0) / vol.mul(np.sqrt(n_act), axis=0) * DOELVOL).replace([np.inf, -np.inf], 0).fillna(0)
    bruto = w.abs().sum(axis=1)
    w = w.div((bruto / 5).clip(lower=1), axis=0)                  # max 5x hefboom
    bruto_ret = (w.shift() * R).sum(axis=1)
    kosten = (w.diff().abs() * S).sum(axis=1) + w.shift().abs().sum(axis=1) * SWAP / 252
    return (bruto_ret - kosten).rename(naam)


def kenmerken(P, R, vol_d):
    rows = []
    for m in P.columns:
        p, r, v = P[m], R[m], vol_d[m]
        f = pd.DataFrame(index=P.index)
        for n in (1, 5, 20, 60, 120, 250):
            f[f"r{n}"] = (p / p.shift(n) - 1) / (v * math.sqrt(n))
        f["ma50"] = (p / p.rolling(50).mean() - 1) / (v * math.sqrt(50))
        f["ma200"] = (p / p.rolling(200).mean() - 1) / (v * math.sqrt(200))
        d = p.diff()
        up, dn = d.clip(lower=0).ewm(alpha=1 / 14).mean(), (-d.clip(upper=0)).ewm(alpha=1 / 14).mean()
        f["rsi"] = 100 - 100 / (1 + up / dn)
        f["volratio"] = r.rolling(20).std() / r.rolling(120).std()
        f["wd"] = P.index.dayofweek
        f["doel"] = (p.shift(-5) / p - 1 > 0).astype(float).where(p.shift(-5).notna())
        f["markt"] = m
        rows.append(f)
    return pd.concat(rows)


def ml_signalen(P, R, vol_d, idx):
    from sklearn.ensemble import HistGradientBoostingClassifier
    F = kenmerken(P, R, vol_d)
    X_cols = [c for c in F.columns if c not in ("doel", "markt")]
    F = F.dropna(subset=X_cols)
    sig = pd.DataFrame(np.nan, index=P.index, columns=P.columns)
    for m0 in pd.date_range(START, idx[-1], freq="MS"):
        m1 = m0 + pd.offsets.MonthBegin(1)
        train = F[(F.index < m0 - pd.Timedelta(days=7)) & F.doel.notna()]
        test = F[(F.index >= m0) & (F.index < m1)]
        if len(train) < 5000 or not len(test):
            continue
        mdl = HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05, l2_regularization=1.0,
                                             random_state=19)
        mdl.fit(train[X_cols].values, train.doel.values)
        p = mdl.predict_proba(test[X_cols].values)[:, 1]
        s = np.clip((p - 0.5) * 4, -1, 1)
        for mk, g in pd.DataFrame(dict(s=s, markt=test.markt.values), index=test.index).groupby("markt"):
            sig.loc[g.index, mk] = g.s.values
    return sig


def stats(r, naam):
    r = r[r.index >= START].dropna()
    jaren = len(r) / 252
    sh = r.mean() / r.std() * math.sqrt(252) if r.std() > 0 else 0
    eq = (1 + r).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    cagr = eq.iloc[-1] ** (1 / jaren) - 1
    mid = r.index[len(r) // 2]
    h = [x.mean() / x.std() * math.sqrt(252) for x in (r[r.index < mid], r[r.index >= mid])]
    ok = sh >= 0.5 and sh * math.sqrt(jaren) >= 2 and all(x > 0 for x in h)
    print(f"  {naam:34s} Sharpe {sh:5.2f} (t={sh * math.sqrt(jaren):4.1f}) | per jaar {cagr * 100:5.1f}% | "
          f"max daling {dd * 100:5.1f}% | helften {h[0]:5.2f} / {h[1]:5.2f} | {'GESLAAGD' if ok else 'gezakt'}")
    return dict(sh=sh, cagr=cagr, dd=dd, h=h, ok=ok)


def main():
    P, S = laad(sys.argv[1])
    R = P.pct_change()
    vol_d = R.ewm(span=60, min_periods=40).std()
    vol = vol_d * math.sqrt(252)
    print(f"{P.shape[1]} markten, {P.index[0]:%Y-%m-%d} -> {P.index[-1]:%Y-%m-%d}; test vanaf {START}")
    res = {}
    lang = np.sign(P.notna().astype(float))
    res["alles kopen"] = portefeuille(lang.where(P.notna()), R, vol, S, "lang")
    tsm = sum(np.sign(P / P.shift(n) - 1) for n in (63, 126, 252)) / 3
    res["S1 trend 3-6-12 mnd"] = portefeuille(tsm, R, vol, S, "S1")
    score = (P / P.shift(63) - 1) / vol
    maand = P.index.to_series().dt.to_period("M")
    eerste = maand != maand.shift()
    rang = score.rank(axis=1)
    n = score.notna().sum(axis=1)
    xs = pd.DataFrame(0.0, index=P.index, columns=P.columns)
    xs[rang.le(5, axis=0)] = -1
    xs[rang.gt(n - 5, axis=0)] = 1
    xs = xs.where(eerste, np.nan).ffill().where(P.notna())
    res["S2 relatief momentum"] = portefeuille(xs, R, vol, S, "S2")
    print("  (S3: model wordt elke maand opnieuw getraind — even geduld)")
    ml = ml_signalen(P, R, vol_d, P.index)
    res["S3 Harvey leert (ML)"] = portefeuille(ml, R, vol, S, "S3")
    comb = pd.concat([res[k] for k in ("S1 trend 3-6-12 mnd", "S2 relatief momentum", "S3 Harvey leert (ML)")], axis=1)
    comb = comb[comb.index >= START]
    comb = (comb / comb.std()).mean(axis=1)        # elk even veel risico (schaal: alleen voor de % per jaar)
    res["S4 combinatie S1+S2+S3"] = comb / comb.std() * DOELVOL / math.sqrt(252)
    print("\nNA KOSTEN, 2013 -> nu:")
    uit = {k: stats(v, k) for k, v in res.items()}
    print("\nPer jaar (Sharpe):")
    tab = pd.DataFrame({k: v[v.index >= START].groupby(v[v.index >= START].index.year).apply(
        lambda x: x.mean() / x.std() * math.sqrt(252) if x.std() > 0 else 0) for k, v in res.items()}).round(2)
    print(tab.to_string())
    os.makedirs("reports", exist_ok=True)
    pd.DataFrame(res).to_csv("reports/multimarkt_rendementen.csv")
    return uit


if __name__ == "__main__":
    main()
