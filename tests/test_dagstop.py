import sys, os, types
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m, copier as C
C.STATE = os.path.join(os.getcwd(), "s2.json"); C.LOG_JSONL = os.path.join(os.getcwd(), "l2.jsonl")
ok = lambda n, c: print(f"  [{'OK' if c else 'FOUT'}] {n}") or (c or sys.exit(1))
cp = C.Copier(m, notify=lambda t: None); cp.connect()
SELL = "XAUUSD ENTRY: SELL 4206 Limit 4209\n\nSTOP LOSS: 4216\n\nTP1: 4203:00\nTP2: 4200:00\nTP3: 4197:00\nTP4: 4194:00\nTP5: 4190:00"
call = lambda i, e: dict(id=i, date="2026-10-12T05:40:00+00:00", edit_date=None, text=SELL.replace("4206", e))
# andere trades op het account verliezen €400 (handmatig): equity zakt, Harvey zelf 0
m.EQUITY[0] = 2600.0; m.DEALS.append(types.SimpleNamespace(position=1, magic=0, profit=-400.0, swap=0, commission=0, entry=1, reason=0))
m.move(4204.0); r = cp.on_new(call(1, "4206"))
ok(f"verlies van ANDERE trades blokkeert Harvey niet meer ({r})", r.startswith("uitgevoerd"))
# Harvey's eigen call raakt SL -> -€53; nog 2 keer -> > €150 (5%) verlies
m.move(4217.0); cp.tick()
for i, e in ((2, "4207"), (3, "4208")):
    m.move(4204.0); cp.on_new(call(i, e)); m.move(4217.0); cp.tick()
print("    Harvey vandaag:", round(cp._harvey_pnl_today(), 2))
m.move(4204.0); r = cp.on_new(call(4, "4209"))
ok(f"Harvey's EIGEN verlies > 5% stopt hem wel ({r})", "dagstop" in r and "Harvey vandaag -€" in r)
