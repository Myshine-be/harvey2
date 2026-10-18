import sys, os
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m
import copier as C
C.STATE = os.path.join(os.getcwd(), "state2.json"); C.LOG_JSONL = os.path.join(os.getcwd(), "log2.jsonl")
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
MSGS = []; cp = C.Copier(m, notify=MSGS.append); cp.connect()
SELL = "XAUUSD ENTRY: SELL 4206 Limit 4209\n\nSTOP LOSS: 4216\n\nTP1: 4203:00\nTP2: 4200:00\nTP3: 4197:00\nTP4: 4194:00\nTP5: 4190:00"
ok("standaard staat breakeven UIT", C.BREAKEVEN is False)
m.move(4204.0); cp.on_new(dict(id=1, date="2026-10-13T05:40:00+00:00", edit_date=None, text=SELL))
n_sent = len(m.SENT)
m.move(4202.7); cp.tick()
ok("TP1 dicht, 4 delen open", len(m.POS) == 4)
ok("stop blijft op 4216 (geen breakeven)", all(p.sl == 4216 for p in m.POS.values()))
ok("geen SL-wijziging verstuurd", not any(r["action"] == m.TRADE_ACTION_SLTP for r in m.SENT[n_sent:]))
m.move(4204.0); cp.tick()
ok("terug naar instap: delen blijven open", len(m.POS) == 4)
m.move(4199.8); cp.tick(); ok("TP2 geraakt", len(m.POS) == 3)
m.move(4216.0); cp.tick()
ok("stop van de groep geraakt: rest dicht", len(m.POS) == 0)
ok("melding zegt Stop-loss (niet Breakeven)", any("Stop-loss" in x for x in MSGS) and not any("Breakeven" in x for x in MSGS))
print("ALLES OK")
