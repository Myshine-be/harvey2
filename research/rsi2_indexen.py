"""RSI(2) van Larry Connors op indexen (20-12-2026) — het idee dat online het vaakst "werkt al jaren" heet.

VOORAF VASTGELEGD (exact de gepubliceerde regels, niets geoptimaliseerd):
  Long als RSI(2) < 5 én slot > 200-daags gemiddelde; uit als slot > 5-daags gemiddelde. Alleen long.
  Instap/uitstap op het slot (zoals in het boek), kosten: spread uit de data bij in én uit + swap 6%/jaar per nacht.
  Markten: S&P500, Dow, DAX (data vanaf 2012). Variant zoals in "RSI 25/75": RSI(4) < 25, uit bij RSI(4) > 55.
  GESLAAGD: samen >= 100 trades, gem > 0 met t >= 2 na kosten, positief in beide helften.

UITKOMST (20-12-2026, 2013–okt 2026 = volledig NA de publicatie in 2008, dus echt "toekomst" voor deze regels):
  RSI(2): 181 trades, +0,33% per trade na kosten (t 2,64), 70% winst, helften +5% / +54% -> GESLAAGD.
          S&P +0,53%, Dow +0,14%, DAX +0,37% per trade; slechtste trade -6,1%; jaren -13,6% (2018) tot +18,8% (2024).
  RSI(4)<25 / >55: 265 trades, +0,33% (t 1,94) -> net gezakt.
  Kanttekening: de regel heeft GEEN stop-loss. Met een noodstop van 2-4 ATR zakt de t naar 1,2-1,6 (terugkeer-
  strategieën hebben ruimte nodig). Harvey's regel 5 (nooit zonder stop) -> live met een verre rampstop en klein lot.
"""
import json, math, os, sys
import numpy as np, pandas as pd

def rsi(c, n):
    d = c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)

def test(df, point, variant):
    c = df.close
    sma200, sma5 = c.rolling(200).mean(), c.rolling(5).mean()
    r = rsi(c, 2) if variant == "rsi2" else rsi(c, 4)
    inn = (r < 5) if variant == "rsi2" else (r < 25)
    uit = (c > sma5) if variant == "rsi2" else (r > 55)
    spr = df.spread * point
    trades, pos = [], None
    for i in range(200, len(df)):
        if pos is None and inn.iloc[i] and c.iloc[i] > sma200.iloc[i]:
            pos = (i, c.iloc[i] + spr.iloc[i])
        elif pos is not None and uit.iloc[i]:
            j, e = pos
            dagen = (df.index[i] - df.index[j]).days
            netto = (c.iloc[i] - e) / e - 0.06 * dagen / 365
            trades.append((df.index[j], netto, dagen))
            pos = None
    return pd.DataFrame(trades, columns=["t", "r", "dagen"])

map_ = sys.argv[1]
meta = json.load(open(os.path.join(map_, "symbols.json")))
for variant in ("rsi2", "rsi4"):
    alle = []
    print(f"\n{variant.upper()}:")
    for m in ("SP500", "DOW", "DAX"):
        df = pd.read_csv(os.path.join(map_, f"{m}_D1.csv"), parse_dates=["time"]).set_index("time")
        t = test(df, meta[m]["point"], variant)
        t["markt"] = m
        alle.append(t)
        print(f"  {m:6s} {len(t):4d} trades | gem {t.r.mean() * 100:+.3f}% per trade | winst {(t.r > 0).mean() * 100:.0f}% | "
              f"som {t.r.sum() * 100:+.1f}% | gem {t.dagen.mean():.1f} dagen")
    a = pd.concat(alle).sort_values("t")
    tt = a.r.mean() / a.r.std() * math.sqrt(len(a))
    mid = len(a) // 2
    h1, h2 = a.r.iloc[:mid].sum(), a.r.iloc[mid:].sum()
    ok = len(a) >= 100 and a.r.mean() > 0 and tt >= 2 and h1 > 0 and h2 > 0
    print(f"  SAMEN  {len(a):4d} trades | gem {a.r.mean() * 100:+.3f}% (t={tt:.2f}) | helften {h1 * 100:+.1f}% / {h2 * 100:+.1f}% | "
          f"{'GESLAAGD' if ok else 'gezakt'}")
