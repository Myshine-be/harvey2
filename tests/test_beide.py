"""26-10-2026: beide groepen op één account + crashfix (MT5 weg mag Harvey niet stilletjes stoppen)."""
import sys, os, types, queue, tempfile
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m
import copier as C
import notify as N
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
T = tempfile.mkdtemp(); os.makedirs(os.path.join(T, "telegram"))
import shutil; shutil.copy(os.path.join(REPO, "instance_goldfx.txt"), T); C.HERE = T
C.configure("goldfx")
ok("GOLD FX: zelfde account als Harvey 1, eigen magic, 0,01 lot",
   (C.EXPECT_LOGIN, C.MAGIC, C.LOTS_PER_PART, C.GROUP) == (113887651, 202612, 0.01, "GOLD FX TRADER"))
ok("GOLD FX: zelfde MT5 als Harvey 1", C.MT5_PATH == "C:\\Program Files\\MetaTrader 5\\terminal64.exe")
ok("GOLD FX: meldingen via de bot van Harvey 1, maar luistert NIET naar commando's",
   C.MELDING_CFG.endswith(os.sep + "melding_config.txt") and C.COMMANDS is False)
ok("GOLD FX: eigen state/log/pauze (gescheiden scorebord)", C.STATE.endswith("copier_state_goldfx.json")
   and C.LOG_JSONL.endswith("live_log_goldfx.jsonl") and C.PAUSE_FLAG.endswith("harvey_pauze_goldfx.flag"))
# Notifier zonder luisteren start geen getUpdates
calls = []
def opener(req):
    calls.append(req.full_url.rsplit("/", 1)[-1]); return b'{"ok":true,"result":[]}'
import time
n = N.Notifier(token="x" * 30, chat_id="42", opener=opener, listen=False); n("hallo"); time.sleep(0.5)
ok("listen=False: verstuurt wel, haalt geen commando's op", "sendMessage" in calls and "getUpdates" not in calls)
# goldfx: een niet-herkende 'GOLD BUY NOW'-tekst geeft GEEN VIP-melding (VIP-meekijken is enkel voor Harvey 1)
m.LOGIN[0] = 113887651
MSGS = []; cp = C.Copier(m, notify=MSGS.append); cp.connect()
r = cp.on_new(dict(id=1, date="2026-10-26T10:00:00+00:00", edit_date=None, text="#GOLD_BUY NOW 4000/4003\nTP¹ : 4005\nSTOP LOSS : zie VIP"))
ok(f"GOLD FX: geen VIP-meldingen ({r})", r is None and not MSGS)
# crashfix: connect() gooit SystemExit (MT5 weg) -> beheer_ronde overleeft, meldt één keer, en meldt herstel
class Dood:
    def __getattr__(self, k): return getattr(m, k)
    def account_info(self): return None
    def initialize(self, *a, **k): return False
    def last_error(self): return (-10003, "IPC initialize failed")
    def shutdown(self): pass
cp.mt5 = dood = Dood()
notes = []
def nf(t): notes.append(t)
nf.commands = queue.Queue(); st = {"last_err": 0, "down": False}
for _ in range(5):
    C.beheer_ronde(cp, dood, nf, st)
ok("MT5 weg: geen crash, blijft proberen", st["down"] is True)
ok("MT5 weg: precies één melding (geen spam)", len(notes) == 1 and "niet bereikbaar" in notes[0])
cp.mt5 = m
C.beheer_ronde(cp, m, nf, st)
ok("MT5 terug: verbonden + herstelmelding", st["down"] is False and "weer verbonden" in notes[-1])
nf.commands.put("/help"); C.beheer_ronde(cp, m, nf, st)
ok("na herstel werken commando's weer", "commando" in notes[-1])
print("ALLES OK")
