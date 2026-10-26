"""26-10-2026: /status en /score van Harvey 1 tonen ook GOLD FX (zelfde account, commandos=uit)."""
import sys, os, json, types, tempfile, shutil
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m
import copier as C
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
T = tempfile.mkdtemp(); os.makedirs(os.path.join(T, "telegram")); C.HERE = T
C.STATE = os.path.join(T, "s.json"); C.LOG_JSONL = os.path.join(T, "telegram", "live_log.jsonl"); C.PAUSE_FLAG = os.path.join(T, "p.flag")
cp = C.Copier(m, notify=lambda t: None); cp.connect()
ok("zonder GOLD FX-bestand: /status zoals vroeger", "GOLD FX" not in cp.handle_command("/status"))
shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "instance_goldfx.txt"), T)
st = cp.handle_command("/status"); print(st)
ok("/status toont GOLD FX-blok, ook zonder calls", "GOLD FX TRADER" in st and "open 0" in st)
# GOLD FX heeft 1 open call en 2 afgesloten calls
json.dump({"5": {"closed": False, "tickets": []}, "6": {"closed": True}}, open(os.path.join(T, "copier_state_goldfx.json"), "w"))
with open(os.path.join(T, "telegram", "live_log_goldfx.jsonl"), "w", encoding="utf-8") as f:
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    for r, eur in ((0.5, 20.0), (-1.0, -40.0)):
        f.write(json.dumps(dict(event="afgesloten", logged_utc=now, id=1, eur=eur, R=r)) + "\n")
    f.write(json.dumps(dict(event="uitgevoerd", logged_utc=now, id=5)) + "\n")
m.POS[77] = types.SimpleNamespace(ticket=77, type=0, volume=0.01, price_open=4000, sl=3990, tp=4010, magic=202612, profit=3.5)
st = cp.handle_command("/status"); print(st)
ok("/status GOLD FX: open 1, uitgevoerd 1, sinds start 2 calls -€20", "open 1" in st and "calls uitgevoerd 1, open 1" in st and "2 calls, -€20,00" in st)
ok("/status GOLD FX: zwevende winst van magic 202612 telt mee in vandaag", "Vandaag: +€3,50" in st)
sc = cp.handle_command("/score"); print(sc)
ok("/score toont GOLD FX-scorebord", "GOLD FX TRADER: 2/100 calls" in sc and "-0.250R" in sc)
open(os.path.join(T, "harvey_pauze_goldfx.flag"), "w").close()
ok("/status toont pauze van GOLD FX", "GOLD FX TRADER ⏸ PAUZE" in cp.handle_command("/status"))
C.INSTANCE = "goldfx"
ok("GOLD FX-instantie zelf toont geen extra blok", cp._andere_groepen() == [])
print("ALLES OK")
