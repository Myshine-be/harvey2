"""Voorspelt de Tijdmachine iets? Test op de geschiedenis van beide groepen.

VOORAF VASTGELEGD (14-12-2026, vóór de eerste run van deze test):
  - Calls: SMC ANALYSIS GOLD (telegram/berichten.json, lezer audit_signals.parse) en GOLD FX TRADER
    (telegram/berichten_goldfx.json, lezer audit_goldfx.parse). Dubbel gepost binnen 3 u = 1 call (zoals de audits).
  - Echte uitkomst = zoals Harvey kopieert: instap op de open van de eerste M5-bar na het bericht, één deel per TP,
    stop blijft staan, na 24 u sluiten (audit_signals.simulate, variant "V3"), kosten = mediaan-spread.
  - Voorspelling = Tijdmachine met ALLEEN koersen van vóór die instapbar, op de echte instapprijs, seed 19,
    2.000 replays per call (minder dan live, om rekentijd te sparen).
  - GESLAAGD (de Tijdmachine mag dan als FILTER getest worden, eerst live in schaduw):
      calls met verwachte R > 0 doen het gemiddeld beter dan calls met verwachte R <= 0,
      verschil > 0 met Welch-t >= 2, én het verschil is positief in beide helften (vroeg / laat).
    Anders: de Tijdmachine blijft alleen informatie in de meldingen en filtert nooit.
  - Extra (niet beslissend): rangcorrelatie verwachte R vs echte R, en per vijfde (kwintiel) de gemiddelde
    voorspelling naast de echte uitkomst.
  - Voorbehoud: de groepen wissen verliezers, dus de geschiedenis is te mooi. De test vergelijkt calls ONDERLING;
    dat voorbehoud raakt beide kanten.

    python tools/tijdmachine_test.py berichten.json berichten_goldfx.json XAUUSD_M5.csv.gz
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audit_signals as AS          # noqa: E402
import audit_goldfx as AG           # noqa: E402
import tijdmachine as TM            # noqa: E402

N = 2000


def calls_uit(pad, parse):
    msgs = json.load(open(pad, encoding="utf-8"))["messages"]
    out = []
    for c in (parse(m) for m in msgs):
        if c and not any(o["dir"] == c["dir"] and o["entry"] == c["entry"] and o["sl"] == c["sl"]
                         and abs((c["time_utc"] - o["time_utc"]).total_seconds()) < 3 * 3600 for o in out[-10:]):
            out.append(c)
    return out


def welch(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3 or len(b) < 3:
        return 0.0
    return (a.mean() - b.mean()) / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))


def main():
    smc_pad, gfx_pad, gold_pad = sys.argv[1:4]
    g = pd.read_csv(gold_pad, parse_dates=["time"]).set_index("time").sort_index()
    sm = float(np.median(g["spread"])) * 0.01
    t = g.index.values
    o, h, l, c = (g[k].values for k in ("open", "high", "low", "close"))
    rows = []
    for groep, pad, parse in (("SMC", smc_pad, AS.parse), ("GOLDFX", gfx_pad, AG.parse)):
        for cl in calls_uit(pad, parse):
            s = g.index.searchsorted(AS.to_server(cl["time_utc"]).ceil("5min"))
            bars = g.iloc[s:s + AS.MAX_HOURS * 12]
            if len(bars) < 2:
                continue
            r = AS.simulate(cl, bars, sm, "V3")
            if r is None:
                continue
            echt, fill = r
            pool = TM.maak_pool(t, o, h, l, c, bars.index[0])
            sim = TM.simuleer(cl["dir"], fill, cl["sl"], cl["tps"], pool, bars.index[0], spread=sm, n=N)
            if sim is None:
                continue
            rows.append(dict(groep=groep, id=cl["id"], time=bars.index[0], echt=echt, ev=sim["ev"],
                             tp1=sim["tp1_eerst"], stop=sim["stop_eerst"]))
    df = pd.DataFrame(rows).sort_values("time").reset_index(drop=True)
    os.makedirs("reports", exist_ok=True)
    df.to_csv("reports/tijdmachine_test.csv", index=False)
    print(f"Calls met voorspelling en uitkomst: {len(df)} (SMC {sum(df.groep == 'SMC')}, GOLD FX {sum(df.groep == 'GOLDFX')}),"
          f" {df.time.min():%Y-%m-%d} -> {df.time.max():%Y-%m-%d}")
    for naam, d in (("SAMEN", df), ("SMC", df[df.groep == "SMC"]), ("GOLD FX", df[df.groep == "GOLDFX"])):
        pos, neg = d[d.ev > 0].echt, d[d.ev <= 0].echt
        rho = d[["ev", "echt"]].rank().corr().iloc[0, 1]
        print(f"\n{naam}: verwachte R > 0: {len(pos)} calls, echt gem {pos.mean():+.3f}R | "
              f"<= 0: {len(neg)} calls, echt gem {neg.mean():+.3f}R | verschil {pos.mean() - neg.mean():+.3f}R "
              f"(Welch t={welch(pos, neg):.2f}) | rangcorrelatie {rho:+.3f}")
        print(f"  gem voorspeld {d.ev.mean():+.3f}R vs echt {d.echt.mean():+.3f}R")
    df["kw"] = pd.qcut(df.ev, 5, labels=False, duplicates="drop")
    print("\nPer vijfde (laag -> hoog voorspeld): " + " | ".join(
        f"voorspeld {x.ev.mean():+.2f} echt {x.echt.mean():+.2f} (n={len(x)})" for _, x in df.groupby("kw")))
    mid = len(df) // 2
    helften = []
    for d in (df.iloc[:mid], df.iloc[mid:]):
        helften.append(d[d.ev > 0].echt.mean() - d[d.ev <= 0].echt.mean())
    pos, neg = df[df.ev > 0].echt, df[df.ev <= 0].echt
    verschil, tw = pos.mean() - neg.mean(), welch(pos, neg)
    print(f"\nHelften: verschil vroeg {helften[0]:+.3f}R, laat {helften[1]:+.3f}R")
    ok = verschil > 0 and tw >= 2 and all(x > 0 for x in helften)
    print("VERDICT:", "GESLAAGD -> mag als filter getest worden (eerst live in schaduw)" if ok else
          "NIET GESLAAGD -> Tijdmachine blijft alleen informatie, filtert nooit")


if __name__ == "__main__":
    main()
