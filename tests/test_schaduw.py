"""20-12-2026: Harvey SCHADUW (forward test) — draait zonder orders, telt alleen trades na de start, bewaart stand."""
import sys, os, json, time
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import pandas as pd
import MetaTrader5 as m
import schaduw as S
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

def wandel(n, stap, seed):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    r = np.zeros(n, dtype=[("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"), ("spread", "<i8")])
    r["time"] = 1_600_000_000 + np.arange(n) * stap
    r["open"] = np.r_[c[0], c[:-1]]; r["close"] = c
    r["high"] = np.maximum(r["open"], c) * 1.003; r["low"] = np.minimum(r["open"], c) * 0.997; r["spread"] = 2
    return r
D, H = wandel(1500, 86400, 1), wandel(3000, 3600, 2)
m.RATES_TF[m.TIMEFRAME_D1] = D; m.RATES_TF[m.TIMEFRAME_H1] = H
orders = []
m.order_send = lambda req: orders.append(req)
meld = []
start = pd.to_datetime(D["time"][1200], unit="s")
s = S.Schaduw(m, meld.append, os.getcwd(), log=lambda *_: None, start=start)
t0 = time.time(); s.tick(nu=time.mktime((2026, 12, 16, 12, 0, 0, 0, 0, 0))); dt = time.time() - t0
ok(f"eerste ronde simuleert dag- en uurregels ({len(s.trades['D1']):,} + {len(s.trades['H1']):,} trades, {dt:.0f} s)",
   len(s.trades["D1"]) > 0 and len(s.trades["H1"]) > 0)
ok("plaatst GEEN orders", orders == [])
ok("forward telt alleen trades na de start", 0 < s.forward_n("D1") < len(s.trades["D1"]))
st = json.load(open("schaduw_stand.json"))
ok("stand bewaard (start + laatste bar)", st["start"].startswith(str(start.date())) and "D1" in st["laatst"])
n = len(meld); s.tick(nu=time.mktime((2026, 12, 16, 13, 0, 0, 0, 0, 0)))
ok("zelfde bar = niet opnieuw rekenen, geen extra meldingen", len(meld) == n)
s2 = S.Schaduw(m, meld.append, os.getcwd(), log=lambda *_: None)
ok("herstart behoudt de startdatum", s2.start == s.start)
rap = s.rapport()
ok("rapport toont beide groepen", "Dagregels" in rap and "Uurregels" in rap)
