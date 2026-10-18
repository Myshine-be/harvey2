import sys, os, json, time
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m
import copier as C
C.STATE = os.path.join(os.getcwd(), "s4.json"); C.LOG_JSONL = os.path.join(os.getcwd(), "l4.jsonl"); C.PAUSE_FLAG = os.path.join(os.getcwd(), "p4.flag")
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
MSGS = []; cp = C.Copier(m, notify=MSGS.append); cp.connect()
SELL = "XAUUSD ENTRY: SELL 4206 Limit 4209\n\nSTOP LOSS: 4216\n\nTP1: 4203:00\nTP2: 4200:00\nTP3: 4197:00\nTP4: 4194:00\nTP5: 4190:00"
call = lambda i, txt: dict(id=i, date="2026-10-14T05:40:00+00:00", edit_date=None, text=txt)
h = cp.handle_command("/help"); ok("/help toont alle commando's", all(c in h for c in ["/status", "/open", "/vandaag", "/score", "/pauze", "/hervat", "/sluitalles"]))
ok("onbekend commando -> help", "/status" in cp.handle_command("/blabla"))
ok("/score zonder calls", "Nog geen" in cp.handle_command("/score"))
m.move(4204.0); cp.on_new(call(1, SELL))
st = cp.handle_command("/status"); print(st)
ok("/status: actief, 1 open call met 5 delen", "ACTIEF" in st and "Open calls: 1" in st and "5 delen open" in st and "calls uitgevoerd 1" in st)
op = cp.handle_command("/open"); print(op); ok("/open toont SL en TP's", "SL 4216" in op and "TP1 4203" in op and "TP5 4190" in op)
m.move(4199.8); cp.tick()   # TP1 + TP2
m.move(4216.1); cp.tick()   # rest stop
va = cp.handle_command("/vandaag"); print(va); ok("/vandaag toont afgesloten call", "call 1" in va and "Totaal" in va)
sc = cp.handle_command("/score"); print(sc); ok("/score: 1/100 en oordeel nog te vroeg", "1/100" in sc and "nog te vroeg" in sc)
ok("/pauze", "Pauze" in cp.handle_command("/pauze") and os.path.exists(C.PAUSE_FLAG))
r = cp.on_new(call(2, SELL.replace("4206", "4207"))); ok(f"tijdens pauze: nieuwe call overgeslagen ({r})", r.startswith("overgeslagen: gepauzeerd") and len(m.POS) == 0)
ok("pauze blijft na herstart", C.Copier(m, notify=MSGS.append).paused is True)
ok("/status toont PAUZE", "PAUZE" in cp.handle_command("/status"))
ok("/hervat", "weer" in cp.handle_command("/hervat") and not os.path.exists(C.PAUSE_FLAG) and not cp.paused)
m.move(4204.0); cp.on_new(call(3, SELL.replace("4206", "4205.5"))); n = len(m.POS)
ok("na hervat wordt weer gekopieerd", n == 5)
q = cp.handle_command("/sluitalles"); ok("/sluitalles vraagt eerst bevestiging", "Zeker?" in q and len(m.POS) == 5)
q = cp.handle_command("/sluitalles ja"); ok(f"/sluitalles ja sluit alles ({q[:40]})", len(m.POS) == 0)
time.sleep(0); cp.tick()
ok("na sluiten: call wordt netjes afgesloten", cp.calls[3].get("closed") is True)
ok("/sluitalles zonder trades", "Geen open" in cp.handle_command("/sluitalles"))
ok("/STATUS@botnaam werkt ook", "Harvey status" in cp.handle_command("/STATUS@HarveyBot"))
print("ALLES OK")
