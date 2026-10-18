"""Harvey kopieerbot — welke break-even regel is het best? (vraag Mo 13-10-2026)
VOORAF VASTGELEGD, vóór het rekenen:
  A  huidig: na TP1 stop naar eigen instap
  B  na TP1 stop naar de GEPOSTE prijs van de groep (als die verder van de koers ligt dan onze instap; anders eigen instap)
  C  pas na TP2 stop naar eigen instap
  D  geen break-even: stop van de groep blijft staan
  Zelfde simulatie als audit_signals.py (M5, spread, stop eerst bij twijfel, 24u max, 5 delen per TP).
  Een regel vervangt A alleen als: gemiddelde R hoger, verschil t >= 2 (gepaard per call), en beter in BEIDE helften.
"""
import json, math, os, sys
import numpy as np, pandas as pd
from audit_signals import parse, to_server, tstat, MAX_HOURS

def sim(call, bars, spread_med, rule):
    d = call["dir"]
    o, h, l, c = (bars[k].values for k in ("open", "high", "low", "close"))
    spr = np.maximum(bars["spread"].values * 0.01, spread_med)
    entry = o[0] + (spr[0] if d == 1 else 0.0)
    risk = d * (entry - call["sl"])
    if risk <= 0: return None
    tps = call["tps"]; open_parts = list(range(len(tps))); res = []; cur = call["sl"]
    be_level = entry
    if rule == "B" and d * (call["entry"] - entry) < 0:  # geposte prijs ligt ongunstiger -> meer ruimte
        be_level = call["entry"]
    trigger = {"A": 0, "B": 0, "C": 1, "D": None}[rule]
    for k in range(len(o)):
        hi_x, lo_x = (h[k], l[k]) if d == 1 else (h[k] + spr[k], l[k] + spr[k])
        if (d == 1 and lo_x <= cur) or (d == -1 and hi_x >= cur):
            px = cur - d * spr[k]
            res += [d * (px - entry) / risk for _ in open_parts]; open_parts = []; break
        for i in list(open_parts):
            if (d == 1 and hi_x >= tps[i]) or (d == -1 and lo_x <= tps[i]):
                res.append(d * (tps[i] - entry) / risk); open_parts.remove(i)
                if trigger is not None and i == trigger: cur = be_level
        if not open_parts: break
    if open_parts:
        px = c[-1] + (spr[-1] if d == -1 else 0.0)
        res += [d * (px - entry) / risk for _ in open_parts]
    return float(np.mean(res))

def main():
    data = json.load(open(sys.argv[1], encoding="utf-8")); msgs = data["messages"]
    parsed = [x for x in (parse(m) for m in msgs) if x]; calls = []
    for x in parsed:
        if not any(o["dir"] == x["dir"] and o["entry"] == x["entry"] and o["sl"] == x["sl"]
                   and abs((x["time_utc"] - o["time_utc"]).total_seconds()) < 3 * 3600 for o in calls[-10:]):
            calls.append(x)
    g = pd.read_csv(sys.argv[2], parse_dates=["time"]).set_index("time").sort_index()
    sm = float(np.median(g["spread"])) * 0.01
    rows = []
    for x in calls:
        s = g.index.searchsorted(to_server(x["time_utc"]).ceil("5min")); bars = g.iloc[s:s + MAX_HOURS * 12]
        if len(bars) < 2: continue
        r = {k: sim(x, bars, sm, k) for k in "ABCD"}
        if None in r.values(): continue
        rows.append(dict(id=x["id"], **r))
    df = pd.DataFrame(rows); mid = len(df) // 2
    names = {"A": "huidig: BE na TP1 op eigen instap", "B": "BE na TP1 op geposte prijs", "C": "BE pas na TP2", "D": "geen BE (stop groep)"}
    print(f"{len(df)} calls")
    for k in "ABCD":
        x = df[k]; diff = df[k] - df["A"]
        eq = 3000 * np.prod(1 + 0.005 * x.values)
        print(f"{k} {names[k]:36s} gem {x.mean():+.3f}R t={tstat(x):.2f} | winst-calls {(x>0).mean()*100:.0f}% | verliezers {(x<0).mean()*100:.0f}% | slechtste {x.min():+.2f}R"
              f" | helften {x.iloc[:mid].sum():+.1f}/{x.iloc[mid:].sum():+.1f}R | vs A: {diff.mean():+.3f}R t={tstat(diff):.2f}"
              f" helften {diff.iloc[:mid].sum():+.1f}/{diff.iloc[mid:].sum():+.1f} | €3000->€{eq:.0f}")
    df.to_csv("reports/be_varianten.csv", index=False)


if __name__ == "__main__":
    main()
