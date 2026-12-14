"""14-12-2026: Tijdmachine — reproduceerbaar, eerlijk op toevalsdata, en veilig ingebouwd in Harvey (alleen info)."""
import sys, os, json, tempfile, types
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import pandas as pd
import MetaTrader5 as m
import copier as C
import tijdmachine as TM
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "xauusd_m5_2026-07-20_2026-10-01.csv.gz")
g = pd.read_csv(FIX, parse_dates=["time"])
t = g.time.values
o, h, l, c = (g[k].values for k in ("open", "high", "low", "close"))
T0 = np.datetime64("2026-10-01T10:00")

# ---- pool
ok("te weinig dagen -> geen pool", TM.maak_pool(t, o, h, l, c, np.datetime64("2026-07-30")) is None)
pool = TM.maak_pool(t, o, h, l, c, T0)
ok("pool: alleen bars vóór de call", pool is not None and len(pool[0]) > 5000)
# ---- reproduceerbaar
e = float(c[np.searchsorted(t, T0) - 1])
r1 = TM.simuleer(-1, e, e + 11, [e - 3, e - 6, e - 9, e - 12, e - 15], pool, T0, spread=0.2)
r2 = TM.simuleer(-1, e, e + 11, [e - 3, e - 6, e - 9, e - 12, e - 15], pool, T0, spread=0.2)
ok(f"zelfde seed = zelfde uitkomst ({r1['ev']:+.4f})", r1 == r2 and r1["n"] == 10000 and r1["seed"] == 19)
ok("kansen tellen op tot 100%", abs(r1["tp1_eerst"] + r1["stop_eerst"] + r1["niets"] - 1) < 1e-9)
r3 = TM.simuleer(-1, e, e + 11, [e - 3, e - 6, e - 9, e - 12, e - 15], pool, T0, spread=0.2, seed=7)
ok("andere seed = andere replays, zelfde orde", r3 != r1 and abs(r3["ev"] - r1["ev"]) < 0.05)
r0 = TM.simuleer(-1, e, e + 11, [e - 3, e - 6, e - 9, e - 12, e - 15], pool, T0, spread=0.0)
ok("spread kost geld bij een short", r1["ev"] < r0["ev"])
ok("stop aan de verkeerde kant -> geen simulatie", TM.simuleer(1, e, e + 5, [e + 10], pool, T0) is None)
# ---- eerlijk op toevalsdata: geen drift, symmetrisch -> 1R doel vs 1R stop ≈ 50/50, verwachte R ≈ 0
rng = np.random.default_rng(1)
n = 70 * 288
tt = np.datetime64("2026-01-01T00:00") + np.arange(n) * np.timedelta64(5, "m")
x = rng.normal(0, 1.0, n // 2)
stap = np.r_[x, -x][rng.permutation(n)]   # spiegelbeeld: precies nul drift, symmetrische stappen
cc = 2000 + np.cumsum(stap)
oo = np.r_[2000, cc[:-1]]
hh = np.maximum(oo, cc) + np.abs(rng.normal(0, 0.5, n))
ll = np.minimum(oo, cc) - np.abs(rng.normal(0, 0.5, n))
tz = tt[-1] + np.timedelta64(5, "m")
pz = TM.maak_pool(np.r_[tt, tz], np.r_[oo, cc[-1]], np.r_[hh, cc[-1]], np.r_[ll, cc[-1]], np.r_[cc, cc[-1]], tz)
L = TM.simuleer(1, cc[-1], cc[-1] - 10, [cc[-1] + 10], pz, tz)
S = TM.simuleer(-1, cc[-1], cc[-1] + 10, [cc[-1] - 10], pz, tz)
ok(f"toeval zonder drift: long en short even vaak doel eerst ({L['tp1_eerst']:.3f} vs {S['tp1_eerst']:.3f})",
   abs(L["tp1_eerst"] - S["tp1_eerst"]) < 0.06)  # ruis: elk tijdslot heeft maar ±350 bars in de pool
ok(f"toeval: doel eerst + stop eerst + niets = 100%, en doel ≈ stop ({L['tp1_eerst']:.3f}/{L['stop_eerst']:.3f})",
   abs(L["tp1_eerst"] - L["stop_eerst"]) < 0.06)
ok(f"toeval: verwachte R ≈ 0 ({L['ev']:+.3f} / {S['ev']:+.3f})", abs(L["ev"]) < 0.07 and abs(S["ev"]) < 0.07)
ok("oordeel volgt de vooraf vastgelegde grenzen", (TM.oordeel(0.12), TM.oordeel(0.05), TM.oordeel(0.0), TM.oordeel(-0.05),
   TM.oordeel(-0.2)) == ("duidelijk positief", "licht positief", "dicht bij break-even", "licht negatief", "duidelijk negatief"))
tx = TM.tekst(r1)
ok(f"tekst in het Nederlands ({tx})", tx.startswith("🕰 Tijdmachine (10.000 replays, seed 19): TP1 eerst") and "geen voorspelling" in tx)
ok("tekst zonder resultaat", TM.tekst(None) == "🕰 Tijdmachine: niet genoeg koersdata")

# ---- in Harvey: info in de melding + log, nooit een trade blokkeren
T = tempfile.mkdtemp(); os.makedirs(os.path.join(T, "telegram"))
C.STATE = os.path.join(T, "s.json"); C.LOG_JSONL = os.path.join(T, "telegram", "live_log.jsonl"); C.PAUSE_FLAG = os.path.join(T, "p.flag")
rates = np.zeros(len(g), dtype=[("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"), ("spread", "<i8")])
rates["time"] = (t.astype("datetime64[s]").astype(np.int64))
for k in ("open", "high", "low", "close", "spread"):
    rates[k] = g[k].values
m.RATES[0] = rates
m.LOGIN[0] = 113887651
notes = []
cp = C.Copier(m, notify=notes.append); cp.connect()
CALL = "XAUUSD ENTRY: SELL 4206 Limit 4209\n\nSTOP LOSS: 4216\n\nTP1: 4203:00\nTP2: 4200:00\nTP3: 4197:00"
msg = lambda i, txt=CALL: dict(id=i, date="2026-10-01T08:00:00+00:00", edit_date=None, text=txt)
m.move(4205.0)
r = cp.on_new(msg(1))
ok(f"call gekopieerd ({r})", r.startswith("uitgevoerd"))
ok("melding bevat de controle-checklist", "✅ Controle:" in notes[-1] and "risico deze call" in notes[-1] and "R:R eerste deel" in notes[-1])
ok("melding bevat de Tijdmachine", "🕰 Tijdmachine (10.000 replays, seed 19)" in notes[-1])
ev = [json.loads(x) for x in open(C.LOG_JSONL, encoding="utf-8")]
tm = [x for x in ev if x["event"] == "tijdmachine"]
ok("tijdmachine-uitkomst staat in het log (schaduwtest)", len(tm) == 1 and tm[0]["id"] == 1 and tm[0]["seed"] == 19)
ok("verwachte R bewaard bij de call", "tm_ev" in cp.calls[1])
for k in list(m.POS):
    cp._close(m.POS[k])
cp.calls[1]["closed"] = True
m.RATES[0] = None
r = cp.on_new(msg(2, CALL.replace("4216", "4217")))
ok(f"zonder koersdata: toch gekopieerd ({r})", r.startswith("uitgevoerd") and "niet genoeg koersdata" in notes[-1])
for k in list(m.POS):
    cp._close(m.POS[k])
cp.calls[2]["closed"] = True
m.RATES[0] = rates
import tijdmachine as TMmod
orig = TMmod.simuleer
TMmod.simuleer = lambda *a, **k: 1 / 0
r = cp.on_new(msg(3, CALL.replace("4216", "4218")))
TMmod.simuleer = orig
ok(f"tijdmachine crasht: toch gekopieerd ({r})", r.startswith("uitgevoerd"))
C.TIJDMACHINE = False
for k in list(m.POS):
    cp._close(m.POS[k])
cp.calls[3]["closed"] = True
r = cp.on_new(msg(4, CALL.replace("4216", "4219")))
ok("TIJDMACHINE uit: geen regel in de melding", r.startswith("uitgevoerd") and "Tijdmachine" not in notes[-1])
C.TIJDMACHINE = True
ok("TIJDMACHINE_FILTER staat uit (eerst live bewijs)", C.TIJDMACHINE_FILTER is False)
# ---- /score: schaduwtest
evs = [dict(event="tijdmachine", id=1, ev=0.08), dict(event="tijdmachine", id=2, ev=-0.05),
       dict(event="afgesloten", id=1, R=0.5, eur=10.0), dict(event="afgesloten", id=2, R=-1.0, eur=-20.0)]
sch = C.Copier._tm_schaduw(evs)
ok(f"schaduwregel ({sch})", "2/30 calls" in sch and "+0.50R (n=1)" in sch and "-1.00R (n=1)" in sch)
ok("/score noemt de Tijdmachine", "🕰 Tijdmachine (schaduw" in cp.handle_command("/score"))
print("ALLES OK")
