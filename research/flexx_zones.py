"""Flexx-zones: break of structure -> terugtest van de demand/supply-zone -> voortzetting naar de liquiditeit.

Bron: TikTok-video van @flexxtrades_ (14-12-2026, 15-minutengrafiek). Zijn woorden: "I simply mark my supply and
demand zones ... break of structure ... beautiful liquidity areas ... if we get a retracement I would look for
continuation longs ... internal break of structure ... already had a retest of this demand, so we have a chain ...
all I'm gonna do is wait for price to come into my zone".

VOORAF VASTGELEGD (14-12-2026, vóór de eerste run). Mechanische vertaling, goud (XAUUSD), M15 uit de M5-data:
  - Swingtop/-bodem: fractal van 2 bars links en rechts (bevestigd pas 2 bars later; nooit vooruitkijken).
  - Bullish BOS: een M15-SLOT boven de laatst bevestigde swingtop. (Bearish: spiegelbeeld.)
  - Demand-zone: de laatste dalende candle (slot < open) op of vóór de laagste bodem tussen die swingtop en de BOS
    = [laag, hoog] van die candle ("order block").
  - Instap: limietkoop op de bovenkant van de zone zodra de koers na de BOS terugkomt in de zone, binnen 48 M15-bars
    (12 u). Koopt op de vraagprijs (+ spread van die bar).
  - Doel (liquiditeit): de hoogste top tussen de BOS en het moment van instap (de top die de koers liet staan).
  - Stop: onder de zone: zone-laag - 0,5 x ATR(14, M15).
  - Alleen als het doel minstens 1R ver ligt (anders overslaan). Stop eerst als stop en doel in dezelfde bar.
  - Na 24 u nog open -> sluiten tegen de slotkoers. Eén trade tegelijk. Kosten: spread van de bar bij in- en uitstap.
  - Varianten (keuze op de ontwikkelperiode, daarna NIETS meer bijschaven):
      A  elke BOS
      B  "chain": alleen als de vorige BOS in dezelfde richting was (voortzetting, zoals in de video)
  - Ontwikkeling: 2015-01-01 t/m 2022-12-31. Kluis: 2023-01-01 t/m eind data, ÉÉN keer, met de gekozen variant.
  - GESLAAGD (kluis): >= 200 trades, gemiddeld > 0R met t >= 2, positief in beide helften, profit factor > 1,2.
    Op de ontwikkelperiode moet de gekozen variant al > 0R met t >= 2 halen, anders gaat hij niet naar de kluis.

    python research/flexx_zones.py XAUUSD_M5.csv.gz [--kluis]

UITKOMST v1 (14-12-2026): GEZAKT op de ontwikkelperiode. A: 3.870 trades, -0,068R (t -2,57); B: -0,092R (t -2,97).
De kluis bleef dicht.

ROBUUSTHEIDSRASTER (alleen ontwikkelperiode, 36 varianten: M15/H1 x stopbuffer 0/0,5/1 ATR x doel liquiditeit/1,5R/2R
x A/B): op M15 zijn alle 18 negatief. Op H1 zit er een groep positieve uitkomsten, allemaal met "chain" (B) en een VAST
doel in R: B/0,5 ATR/1,5R +0,140R (t 3,57); B/0/1,5R +0,139R (t 3,65); B/0/2R +0,156R (t 3,43); B/0,5/2R +0,118R (t 2,51).
Het doel "liquiditeit" (de top laten staan) werkt in geen enkele variant.

VOORAF VASTGELEGD v2 (14-12-2026, NA het raster, VÓÓR de kluis). Nieuwe hypothese, gevonden in de data -> strenger:
  - H1 in plaats van M15, alleen "chain" (B), stop = zone - 0,5 ATR, doel = VAST 1,5R (het midden van de positieve groep,
    niet de beste uitschieter). Verder alles zoals v1.
  - Eerst controle op de ontwikkelperiode: positief in beide helften, longs én shorts niet negatief.
  - Kluis 2023-nu ÉÉN keer: >= 200 trades, gem > 0R met t >= 2, beide helften positief, PF > 1,2.
    Omdat er 36 varianten bekeken zijn, telt ook: de kluis-t moet >= 2 zijn ZONDER bijsturen; daarna niets meer wijzigen.

CORRECTIE (14-12-2026, vóór de kluis): in de instap-bar telde het doel mee, maar de top van die bar kan vóór de instap
liggen (vooruitkijken, te gunstig). Nu telt in de instap-bar alleen de stop. Alle cijfers hieronder zijn na die correctie
opnieuw berekend; de keuze van v2 blijft dezelfde.

EINDUITKOMST (14-12-2026, na de correctie):
  - v1 (M15, zoals in de video): A -0,101R (t -3,82), B -0,128R (t -4,15) -> GEZAKT.
  - v2 (H1, chain, 1,5R): +0,037R (t 0,95), 4 van 8 jaren negatief -> haalt de ontwikkelperiode niet -> GEZAKT.
  - Raster na correctie: 4 van 36 varianten licht positief, geen enkele met t >= 2 (beste t 1,06).
  - De "voorsprong" van v2 vóór de correctie kwam volledig uit de vooruitkijkfout. De KLUIS (2023-nu) is NIET geopend.
"""
import math
import sys

import numpy as np
import pandas as pd

DEV_END = "2023-01-01"
TF = "15min"        # v2: "1h"
BUF = 0.5           # stopbuffer in ATR
DOEL = "liq"        # v2: 1.5 (vast doel in R)
WACHT = 48          # M15-bars dat de zone geldig blijft na de BOS
HOUD = 96           # 24 u in M15-bars
ATR_N = 14


def m15(path):
    g = pd.read_csv(path, parse_dates=["time"]).set_index("time").sort_index()
    r = g.resample(TF).agg({"open": "first", "high": "max", "low": "min", "close": "last", "spread": "max"}).dropna()
    return r


def atr(df, n=ATR_N):
    pc = df.close.shift()
    tr = pd.concat([df.high - df.low, (df.high - pc).abs(), (df.low - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean().values


def backtest(df, variant):
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    spr = df.spread.values * 0.01
    a = atr(df)
    t = df.index
    n = len(df)
    trades = []
    swing_h, swing_l = [], []           # (index, prijs) bevestigde swings
    vorige_bos = 0
    gebruikt_h = gebruikt_l = -1        # swing die al een BOS gaf
    i = 4
    bezet_tot = -1
    while i < n:
        # swings bevestigen (bar i-2 is fractal als 2 links en 2 rechts lager/hoger)
        k = i - 2
        if h[k] > max(h[k - 2], h[k - 1], h[k + 1], h[k + 2]):
            swing_h.append((k, h[k]))
        if l[k] < min(l[k - 2], l[k - 1], l[k + 1], l[k + 2]):
            swing_l.append((k, l[k]))
        signaal = None
        if swing_h and c[i] > swing_h[-1][1] and swing_h[-1][0] != gebruikt_h:
            gebruikt_h = swing_h[-1][0]
            signaal = 1
        elif swing_l and c[i] < swing_l[-1][1] and swing_l[-1][0] != gebruikt_l:
            gebruikt_l = swing_l[-1][0]
            signaal = -1
        if signaal is None or i <= bezet_tot or np.isnan(a[i]):
            i += 1
            continue
        d = signaal
        chain = vorige_bos == d
        vorige_bos = d
        if variant == "B" and not chain:
            i += 1
            continue
        start = (swing_h[-1][0] if d == 1 else swing_l[-1][0])
        seg = range(start, i + 1)
        ext = min(seg, key=lambda j: l[j]) if d == 1 else max(seg, key=lambda j: h[j])
        zone = None
        for j in range(ext, max(start - 20, 0), -1):
            if (d == 1 and c[j] < o[j]) or (d == -1 and c[j] > o[j]):
                zone = (l[j], h[j])
                break
        if zone is None:
            i += 1
            continue
        zl, zh = zone
        stop = zl - BUF * a[i] if d == 1 else zh + BUF * a[i]
        instap = zh if d == 1 else zl
        top = h[i] if d == 1 else l[i]
        fill = None
        for j in range(i + 1, min(i + 1 + WACHT, n)):
            geraakt = (l[j] + (spr[j] if d == 1 else 0) <= instap) if d == 1 else (h[j] + spr[j] >= instap)
            if geraakt:
                fill = j
                break
            top = max(top, h[j]) if d == 1 else min(top, l[j])
            if (d == 1 and l[j] <= stop) or (d == -1 and h[j] >= stop):
                break
        if fill is None:
            i += 1
            continue
        risk = d * (instap - stop)
        doel = top if DOEL == "liq" else instap + d * DOEL * risk
        if risk <= 0 or d * (doel - instap) < risk:
            i = fill + 1
            continue
        R = None
        for j in range(fill, min(fill + HOUD, n)):
            hi_x, lo_x = (h[j], l[j]) if d == 1 else (h[j] + spr[j], l[j] + spr[j])
            if (d == 1 and lo_x <= stop) or (d == -1 and hi_x >= stop):
                R = d * (stop - d * spr[j] - instap) / risk
                break
            # in de instap-bar zelf nooit het doel tellen: de top/bodem van die bar kan VÓÓR de instap gevallen zijn
            if j > fill and ((d == 1 and hi_x >= doel) or (d == -1 and lo_x <= doel)):
                R = d * (doel - instap) / risk
                break
        else:
            j = min(fill + HOUD, n) - 1
        if R is None:
            px = c[j] + (spr[j] if d == -1 else 0)
            R = d * (px - instap) / risk
        trades.append(dict(time=t[fill], dir=d, R=R, chain=chain, rr=d * (doel - instap) / risk))
        bezet_tot = j
        i = j + 1
    return pd.DataFrame(trades)


def stats(x):
    x = np.asarray(x, float)
    if len(x) < 3:
        return dict(n=len(x), mean=float("nan"), t=0.0, pf=float("nan"))
    t = x.mean() / x.std(ddof=1) * math.sqrt(len(x)) if x.std() > 0 else 0.0
    pf = x[x > 0].sum() / -x[x < 0].sum() if (x < 0).any() else float("inf")
    return dict(n=len(x), mean=x.mean(), t=t, pf=pf)


def regel(naam, tr):
    s = stats(tr.R)
    mid = len(tr) // 2
    h1, h2 = (tr.R.iloc[:mid].sum(), tr.R.iloc[mid:].sum()) if len(tr) else (0, 0)
    win = (tr.R > 0).mean() * 100 if len(tr) else 0
    print(f"  {naam:28s} {s['n']:5d} trades | gem {s['mean']:+.3f}R (t={s['t']:.2f}) | PF {s['pf']:.2f} | "
          f"winst {win:.0f}% | helften {h1:+.1f}/{h2:+.1f}R")
    return s, h1, h2


def main():
    global TF, DOEL
    if "--v2" in sys.argv:
        TF, DOEL = "1h", 1.5
        return main_v2()
    df = m15(sys.argv[1])
    print(f"Goud M15: {len(df)} bars, {df.index[0]:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d}")
    dev = df[df.index < DEV_END]
    print("\nONTWIKKELING 2015-2022")
    res = {}
    for v in ("A", "B"):
        tr = backtest(dev, v)
        res[v] = (regel(f"variant {v}", tr), tr)
        for d, nm in ((1, "longs"), (-1, "shorts")):
            regel(f"   {nm}", tr[tr.dir == d])
    kies = max(res, key=lambda v: res[v][0][0]["mean"] if not math.isnan(res[v][0][0]["mean"]) else -9)
    s = res[kies][0][0]
    door = s["mean"] > 0 and s["t"] >= 2
    print(f"\nGekozen variant: {kies}. Naar de kluis: {'JA' if door else 'NEE (haalt > 0R met t >= 2 niet op de ontwikkelperiode)'}")
    if "--kluis" in sys.argv and door:
        kl = df[df.index >= DEV_END]
        tr = backtest(kl, kies)
        print("\nKLUIS 2023-nu (één keer)")
        (s, h1, h2) = regel(f"variant {kies}", tr)
        ok = s["n"] >= 200 and s["mean"] > 0 and s["t"] >= 2 and h1 > 0 and h2 > 0 and s["pf"] > 1.2
        print("VERDICT:", "GESLAAGD" if ok else "GEZAKT")
    elif not door:
        print("VERDICT: GEZAKT op de ontwikkelperiode -> de kluis blijft dicht (onaangeroerd)")


def main_v2():
    df = m15(sys.argv[1])
    print(f"v2: goud H1, chain (B), stop zone-0,5 ATR, doel 1,5R — {len(df)} bars")
    dev = df[df.index < DEV_END]
    tr = backtest(dev, "B")
    print("\nONTWIKKELING 2015-2022")
    s, h1, h2 = regel("v2", tr)
    sl, _, _ = regel("   longs", tr[tr.dir == 1])
    ss, _, _ = regel("   shorts", tr[tr.dir == -1])
    for jaar, x in tr.groupby(tr.time.dt.year):
        print(f"     {jaar}: {len(x):4d} trades, {x.R.mean():+.3f}R, som {x.R.sum():+.1f}R")
    door = s["mean"] > 0 and s["t"] >= 2 and h1 > 0 and h2 > 0 and sl["mean"] >= 0 and ss["mean"] >= 0
    print(f"Naar de kluis: {'JA' if door else 'NEE'}")
    if door and "--kluis" in sys.argv:
        tr = backtest(df[df.index >= DEV_END], "B")
        print("\nKLUIS 2023-nu (één keer)")
        s, h1, h2 = regel("v2", tr)
        regel("   longs", tr[tr.dir == 1])
        regel("   shorts", tr[tr.dir == -1])
        for jaar, x in tr.groupby(tr.time.dt.year):
            print(f"     {jaar}: {len(x):4d} trades, {x.R.mean():+.3f}R, som {x.R.sum():+.1f}R")
        ok = s["n"] >= 200 and s["mean"] > 0 and s["t"] >= 2 and h1 > 0 and h2 > 0 and s["pf"] > 1.2
        eq = 3000 * np.prod(1 + 0.005 * tr.R.values)
        print(f"  €3.000 -> €{eq:,.0f} bij 0,5% risico per trade")
        print("VERDICT:", "GESLAAGD" if ok else "GEZAKT")
        tr.to_csv("reports/flexx_v2_kluis.csv", index=False)


if __name__ == "__main__":
    main()
