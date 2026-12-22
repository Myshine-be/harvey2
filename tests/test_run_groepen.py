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
# 15-12-2026: zelf-modus: geen Telegram-groep en geen Telegram-login nodig, Harvey blijft draaien
shutil.copy(os.path.join(REPO, "instance_zelf.txt"), T)
SENT.clear(); telethon.HANDLERS.clear()
gestart = []
orig_client = telethon.TelegramClient
class GeenClient(orig_client):
    def __init__(self, *a, **k):
        gestart.append(1); super().__init__(*a, **k)
telethon.TelegramClient = GeenClient
sys.argv = ["copier.py", "zelf"]
async def kort():
    try:
        await asyncio.wait_for(C.run(), timeout=2)
        return "gestopt"
    except asyncio.TimeoutError:
        return "draait"
r = asyncio.run(kort())
telethon.TelegramClient = orig_client
ok(f"zelf-modus draait door ({r})", r == "draait")
ok("zelf-modus: geen Telegram-login gestart", not gestart)
ok("zelf-modus: startmelding met strategie en build", any(t.startswith("[ZELF] 🤖 Harvey ZELF gestart") and "Flexx-zones H1" in t for t in SENT))
# 22-12-2026: START_HARVEY.bat (modus schaduw) = de DAGHANDELAAR: start zonder Telegram-login en meldt zich
shutil.copy(os.path.join(REPO, "instance_schaduw.txt"), T)
SENT.clear(); gestart.clear()
telethon.TelegramClient = GeenClient
sys.argv = ["copier.py", "schaduw"]
r = asyncio.run(kort())
telethon.TelegramClient = orig_client
ok(f"daghandelaar draait door ({r})", r == "draait")
ok("daghandelaar: geen Telegram-login gestart", not gestart)
ok("daghandelaar: startmelding (DAGHANDELAAR, 21:00 dicht, /dag)",
   any("Harvey DAGHANDELAAR gestart" in t and "21:00" in t and "/dag" in t for t in SENT))
print("ALLES OK")
