"""14-12-2026: run() met nep-Telegram: een ontbrekende groep stopt Harvey niet meer; de andere groep wordt gekopieerd."""
import sys, os, asyncio, tempfile, shutil, queue, datetime
HERE_T = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, os.path.join(HERE_T, "fake_telethon")); sys.path.insert(2, os.path.join(HERE_T, ".."))
import MetaTrader5 as m
import telethon
import tg_export   # de nep-versie (fake_telethon staat vooraan in sys.path) -> geen echte Telegram-config nodig
import copier as C
import nieuws
nieuws.Nieuws.__init__.__defaults__ = (lambda: [], True)   # geen netwerk in tests
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
T = tempfile.mkdtemp(); os.makedirs(os.path.join(T, "telegram"))
REPO = os.path.join(HERE_T, "..")
for fn in ("instance_goldfx.txt", "instance_harvey1.txt"):
    shutil.copy(os.path.join(REPO, fn), T)
C.HERE = T
for k in ("STATE", "LOG_JSONL", "PAUSE_FLAG", "LOGFILE", "MELDING_CFG", "SESSION"):
    sub = "telegram" if k == "LOG_JSONL" else ""
    C._DEFAULTS[k] = os.path.join(T, sub, os.path.basename(C._DEFAULTS[k]))
SENT = []
class FakeNotifier:
    def __init__(self, cfg_path=None, listen=True): self.commands = queue.Queue()
    def __call__(self, t): SENT.append(t)
import notify as N
N.Notifier = FakeNotifier
m.LOGIN[0] = 117155680
telethon.DIALOGS = [("𝐆𝐎𝐋𝐃 𝐅𝐗 𝐓𝐑𝐀𝐃𝐄𝐑", "gfx"), ("GOLD VIP signals", "vip"), ("Familie", "fam")]   # SMC ontbreekt
sys.argv = ["copier.py", "harvey1", "goldfx"]
asyncio.run(C.run())
ok("Harvey stopt NIET als SMC ANALYSIS GOLD ontbreekt", True)
ok("melding: SMC niet gevonden + gelijkaardige namen", any("niet gevonden" in t and "GOLD VIP signals" in t for t in SENT))
ok("GOLD FX wel gestart", any(t.startswith("[GOLD FX] 🤖 Harvey kopieerbot gestart") for t in SENT))
ok("alleen voor GOLD FX luistert Harvey naar berichten", {c for _, c, _ in telethon.HANDLERS} == {"gfx"})
telethon.DIALOGS = [("Familie", "fam")]
telethon.HANDLERS.clear()
try:
    asyncio.run(C.run()); fout = None
except SystemExit as e:
    fout = str(e)
ok(f"geen enkele groep -> duidelijke stop ({fout})", fout and "Geen enkele groep" in fout)
print("ALLES OK")
