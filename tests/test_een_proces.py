"""28-10-2026: beide groepen in één proces (één Telegram-login) + GOLD FX-calls met emoji i.p.v. BUY/SELL."""
import sys, os, json, queue, tempfile, shutil
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m
import copier as C
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
T = tempfile.mkdtemp(); os.makedirs(os.path.join(T, "telegram")); C.HERE = T
shutil.copy(os.path.join(REPO, "instance_goldfx.txt"), T)
# Harvey 1-bestanden in de tijdelijke map laten landen
for k in ("STATE", "LOG_JSONL", "PAUSE_FLAG"):
    C._DEFAULTS[k] = os.path.join(T, "telegram" if k == "LOG_JSONL" else "", os.path.basename(C._DEFAULTS[k]))
C._DEFAULTS["MELDING_CFG"] = os.path.join(T, "melding_config.txt")
m.LOGIN[0] = 117155680

class FakeNotifier:
    made = []
    def __init__(self, cfg_path=None, listen=True):
        self.cfg_path, self.listen, self.sent, self.commands = cfg_path, listen, [], queue.Queue()
        FakeNotifier.made.append(self)
    def __call__(self, text): self.sent.append(text)

items = C.maak_copiers(m, ["harvey1", "goldfx"], FakeNotifier)
h1, gf = items
ok("twee profielen, één gedeelde bot", len(items) == 2 and len(FakeNotifier.made) == 1 and FakeNotifier.made[0].listen is True)
ok("alleen Harvey 1 krijgt /commando's", h1["notify"].commands is FakeNotifier.made[0].commands and gf["notify"].commands is not h1["notify"].commands)
ok("na opzetten staat het Harvey 1-profiel actief", C.MAGIC == 202611 and C.INSTANCE == "harvey1")
ok("profielen: magic, lot, groep", (h1["s"]["MAGIC"], gf["s"]["MAGIC"], gf["s"]["LOTS_PER_PART"], gf["s"]["GROUP"]) == (202611, 202612, 0.01, "GOLD FX TRADER"))

SMC = "XAUUSD ENTRY: SELL 4206 Limit 4209\n\nSTOP LOSS: 4216\n\nTP1: 4203:00\nTP2: 4200:00\nTP3: 4197:00"
GFX = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "goldfx_emoji.json"), encoding="utf-8"))
msg = lambda i, t: dict(id=i, date="2026-10-27T04:25:00+00:00", edit_date=None, text=t)

# losse lezer
c = C.parse_goldfx_live(msg(1, GFX["sell_zone"]))
ok(f"emoji-SELL herkend: richting uit SL ({c and (c['dir'], c['entry'], c['sl'], c['tps'])})",
   c is not None and c["dir"] == -1 and c["entry"] == 4024 and c["sl"] == 4035 and c["tps"] == [4020, 4016, 4012, 4008])
c = C.parse_goldfx_live(msg(2, GFX["buy_now"]))
ok(f"emoji-BUY herkend ({c and (c['dir'], c['entry'], c['sl'])})", c is not None and c["dir"] == 1 and c["entry"] == 3992 and c["sl"] == 3980)
ok("pijlen die de stop tegenspreken -> niet gokken", C.parse_goldfx_live(msg(3, GFX["sell_zone"].replace("4035", "4015"))) is None)
ok("'TP 1 Hit'-bericht is geen call", C.parse_goldfx_live(msg(4, GFX["tp_hit"])) is None)
ok("oude vorm (met BUY) werkt nog", C.parse_goldfx_live(msg(5, "📊XAUUSD BUY 4147 📣\n\n✅TP¹ 4151\n✅TP² 4155\n\n⭕SL  4137"))["dir"] == 1)

# kopiëren per profiel
m.move(4204.0)
with C.profiel(h1["s"]):
    r1 = h1["cp"].on_new(msg(100, SMC))
m.move(4023.0)
with C.profiel(gf["s"]):
    r2 = gf["cp"].on_new(msg(6702, GFX["sell_zone"]))
ok(f"SMC-call gekopieerd ({r1})", r1.startswith("uitgevoerd"))
ok(f"GOLD FX emoji-call gekopieerd ({r2})", r2.startswith("uitgevoerd"))
mag = sorted(p.magic for p in m.POS.values())  # (SMC-delen zijn intussen op TP gesloten door de koersbeweging)
ok(f"GOLD FX-posities met magic 202612, 0,01 lot ({mag})", mag == [202612] * 4 and all(p.volume == 0.01 for p in m.POS.values()))
s1 = json.load(open(h1["s"]["STATE"])); s2 = json.load(open(gf["s"]["STATE"]))
ok("elke groep schrijft in zijn eigen state-bestand", list(s1) == ["100"] and list(s2) == ["6702"])
ok("melding GOLD FX heeft label [GOLD FX]", any(t.startswith("[GOLD FX] ") and "SELL" in t for t in FakeNotifier.made[0].sent))
ok("melding SMC zonder label", any(t.startswith("🔴 SELL") for t in FakeNotifier.made[0].sent))
# beheer per profiel raakt alleen eigen posities
for it in items:
    with C.profiel(it["s"]):
        C.beheer_ronde(it["cp"], m, it["notify"], it["st"])
ok("beheerronde over beide profielen zonder fouten", all(not it["st"]["down"] for it in items))
h1["notify"].commands.put("/status")
with C.profiel(h1["s"]):
    C.beheer_ronde(h1["cp"], m, h1["notify"], h1["st"])
st = FakeNotifier.made[0].sent[-1]
ok("/status toont beide groepen", "Harvey status" in st and "GOLD FX TRADER" in st and "open 1" in st)
ok("profiel() zet het vorige profiel terug", C.MAGIC == 202611)
print("ALLES OK")
