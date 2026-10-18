"""Harvey — test van de VIP-calls (doorgestuurd uit het betaalde kanaal). VOORAF VASTGELEGD 13-10-2026:
  - Harvey kopieert ze NIET; hij logt ze (event vip_call in telegram/live_log.jsonl) met de leeftijd van de doorgestuurde post.
  - Na >= 30 VIP-calls: ververs goud-M5 (DATA_INTRADAY.bat) en draai:  python vip_test.py
  - Simulatie zoals de kopieerbot: instap op de eerste M5-open na het doorsturen, 5 delen per TP, stop van de groep
    blijft staan (geen breakeven), 24u max, stop eerst bij twijfel, spread meegerekend.
  - Apart voor VERS (origineel <= 5 min oud) en OUD.
  - Kopiëren wordt pas aangezet voor VERS als: >= 30 verse calls, gemiddeld > 0R met t >= 2.
"""
import json, os, sys
import numpy as np, pandas as pd
from audit_signals import to_server, tstat, MAX_HOURS
from be_varianten import sim

HERE = os.path.dirname(os.path.abspath(__file__))
log = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "telegram", "live_log.jsonl")
gold = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "data_m5", "XAUUSD_M5.csv.gz")
ev = [json.loads(l) for l in open(log, encoding="utf-8")]
vips = [e for e in ev if e["event"] == "vip_call"]
print(f"VIP-calls gelogd: {len(vips)} (vers: {sum(e['vers'] for e in vips)})")
if not vips:
    raise SystemExit
g = pd.read_csv(gold, parse_dates=["time"]).set_index("time").sort_index()
sm = float(np.median(g["spread"])) * 0.01
rows = []
for e in vips:
    t = to_server(pd.Timestamp(e["date"]).tz_convert("UTC"))
    s = g.index.searchsorted(t.ceil("5min")); bars = g.iloc[s:s + MAX_HOURS * 12]
    if len(bars) < 2:
        continue
    call = dict(dir=e["dir"], entry=e["entry"], sl=e["sl"], tps=e["tps"])
    r = sim(call, bars, sm, "D")
    if r is not None:
        rows.append(dict(id=e["id"], vers=e["vers"], leeftijd_min=(e["age_s"] or 0) / 60, R=r))
df = pd.DataFrame(rows)
print(f"nagerekend met koersdata: {len(df)}")
for naam, part in (("VERS (<=5 min)", df[df.vers]), ("OUD", df[~df.vers])):
    if len(part):
        print(f"{naam}: {len(part)} calls, gemiddeld {part.R.mean():+.3f}R (t={tstat(part.R):.2f}), winst-calls {(part.R > 0).mean() * 100:.0f}%")
v = df[df.vers].R
ok = len(v) >= 30 and v.mean() > 0 and tstat(v) >= 2
print("VERDICT:", "verse VIP-calls kopiëren mag" if ok else f"NOG NIET kopiëren ({len(v)}/30 verse calls of geen bewezen winst)")
