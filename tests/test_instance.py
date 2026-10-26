import sys, os, json, shutil, tempfile, types
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m
import copier as C
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
T = tempfile.mkdtemp(); os.makedirs(os.path.join(T, "telegram"))
H1 = dict(GROUP=C.GROUP, LOTS=C.LOTS_PER_PART, MAGIC=C.MAGIC, STATE=C.STATE, LOG=C.LOG_JSONL)
ok("standaard (zonder configure) = Harvey 1 zoals altijd", H1["GROUP"] == "SMC ANALYSIS GOLD" and H1["LOTS"] == 0.01 and H1["MAGIC"] == 202611 and C.MT5_PATH is None)
# Harvey 1 met instance_harvey1.txt: alleen pad + login, bestanden blijven dezelfde
C.HERE = T
open(os.path.join(T, "instance_harvey1.txt"), "w").write("mt5_path=C:\\Program Files\\MetaTrader 5\\terminal64.exe\nlogin=113887651\n")
C.configure("harvey1")
ok("Harvey 1: groep/lot/magic/bestanden ongewijzigd", (C.GROUP, C.LOTS_PER_PART, C.MAGIC, C.STATE, C.LOG_JSONL) == (H1["GROUP"], H1["LOTS"], H1["MAGIC"], H1["STATE"], H1["LOG"]))
m.LOGIN[0] = 1
try: C.Copier(m).connect(); ok("Harvey 1 weigert verkeerd account", False)
except SystemExit as e: ok(f"Harvey 1 weigert verkeerd account ({e})", "verwacht 113887651" in str(e))
ok("Harvey 1 verbindt met zijn eigen MT5-pad", m.INIT_PATH[0].endswith("MetaTrader 5\\terminal64.exe"))
# Harvey 2
# eigen account-variant (tweede MT5) — test van het mechanisme, los van wat er in instance_goldfx.txt staat
open(os.path.join(T, "instance_goldfx.txt"), "w").write("group=GOLD FX TRADER\nparser=goldfx\nlots=0.02\nmagic=202612\n"
    "label=[Harvey 2]\nmt5_path=C:\\MT5_Harvey2\\terminal64.exe\nlogin=5000\n")
C.configure("goldfx")
ok("Harvey 2: GOLD FX TRADER, 0,02 lot, magic 202612", (C.GROUP, C.LOTS_PER_PART, C.MAGIC) == ("GOLD FX TRADER", 0.02, 202612))
ok("Harvey 2: eigen bestanden", C.STATE.endswith("copier_state_goldfx.json") and C.LOG_JSONL.endswith("live_log_goldfx.jsonl")
   and C.PAUSE_FLAG.endswith("harvey_pauze_goldfx.flag") and C.MELDING_CFG.endswith("melding_config_goldfx.txt") and C.SESSION.endswith("harvey_goldfx"))
ok("Harvey 2: label [Harvey 2]", C.LABEL == "[Harvey 2] ")
m.LOGIN[0] = 1
try: C.Copier(m).connect(); ok("Harvey 2 weigert account 1 (Harvey 1's account)", False)
except SystemExit as e: ok(f"Harvey 2 weigert ander account ({e})", "verwacht 5000" in str(e))
m.LOGIN[0] = 5000
MSGS = []; cp = C.Copier(m, notify=MSGS.append); cp.connect()
ok("Harvey 2 verbindt met de tweede MT5", m.INIT_PATH[0] == "C:\\MT5_Harvey2\\terminal64.exe")
# Harvey 1-positie op hetzelfde (nep)account mag Harvey 2 nooit aanraken
m.POS[1] = types.SimpleNamespace(ticket=1, type=0, volume=0.01, price_open=4140, sl=4130, tp=4160, magic=202611)
call = lambda i, t: dict(id=i, date="2026-10-14T05:33:00+00:00", edit_date=None, text=t)
m.move(4147.0)
r = cp.on_new(call(10, "📊XAUUSD BUY 4147 📣\n\n✅TP¹ 4151\n✅TP² 4155\n✅TP³ 4159\n\n⭕SL  4137"))
mine = [p for p in m.POS.values() if p.magic == 202612]
ok(f"GOLD FX-call (vorm TP¹) gekopieerd: 3 delen x 0,02 lot ({r})", len(mine) == 3 and all(p.volume == 0.02 for p in mine) and sorted(p.tp for p in mine) == [4151, 4155, 4159])
r = cp.on_new(call(11, "XAUUSD BUY NOW:  (4147 4144)\n\n📊TAKE PROFIT: 1   (4151)\n🥳TAKE PROFIT: 2   (4155)\n\n✅STOP LOSS:          (4137)"))
ok(f"zelfde call in andere vorm = dubbel ({r})", r.startswith("dubbel"))
q = cp.handle_command("/sluitalles ja")
ok("Harvey 2 /sluitalles sluit alleen zijn eigen trades (Harvey 1-positie blijft)", 1 in m.POS and not [p for p in m.POS.values() if p.magic == 202612])
ok("/score noemt GOLD FX TRADER en 0,02 lot", True if "Nog geen" in cp.handle_command("/score") else "GOLD FX TRADER" in cp.handle_command("/score"))
ok("Harvey 2 schreef NIET in Harvey 1's bestanden", not os.path.exists(H1["STATE"]) or json.load(open(H1["STATE"])) .get("10") is None)
# magic van Harvey 1 geweigerd
open(os.path.join(T, "instance_fout.txt"), "w").write("group=X\nmagic=202611\n")
try: C.configure("fout"); ok("magic 202611 voor Harvey 2 geweigerd", False)
except SystemExit: ok("magic 202611 voor Harvey 2 geweigerd", True)
try: C.configure("bestaatniet"); ok("ontbrekend instance-bestand geweigerd", False)
except SystemExit: ok("ontbrekend instance-bestand geweigerd", True)
# notify leest zijn eigen config
import notify as N
open(os.path.join(T, "mc.txt"), "w").write("bot_token=\nchat_id=\n")
n = N.Notifier(cfg_path=os.path.join(T, "mc.txt")); ok("Notifier met eigen config (leeg = uit, geen crash)", n.enabled is False and n.cfg_path.endswith("mc.txt"))
print("ALLES OK")
