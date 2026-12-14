"""07-12-2026: tips van succesvolle bots — bewijs (build/manifest/hartslag/stilte-alarm), ZIT UIT, nieuwspauze, engine-status."""
import sys, os, json, queue, tempfile, shutil, time, logging
from datetime import datetime, timedelta, timezone
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m
import copier as C
import bewijs
from nieuws import Nieuws
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
T = tempfile.mkdtemp(); os.makedirs(os.path.join(T, "telegram"))
C.STATE = os.path.join(T, "s.json"); C.LOG_JSONL = os.path.join(T, "telegram", "live_log.jsonl"); C.PAUSE_FLAG = os.path.join(T, "p.flag")

# ---- bewijs: build-id en manifest
B = tempfile.mkdtemp()
for fn in bewijs.CODE + bewijs.EXTRA:
    if os.path.exists(os.path.join(REPO, fn)):
        shutil.copy(os.path.join(REPO, fn), B)
b1 = bewijs.build_id(B)
ok(f"build-id is 10 tekens en stabiel ({b1})", len(b1) == 10 and b1 == bewijs.build_id(B))
bewijs.maak(B)
ok("controle na maak: alles klopt", bewijs.controleer(B) == (True, []))
with open(os.path.join(B, "notify.py"), "a") as f:
    f.write("\n# oude versie\n")
okk, fout = bewijs.controleer(B)
ok(f"gewijzigd bestand wordt gevonden ({fout})", not okk and any("notify.py wijkt af" in x for x in fout))
os.remove(os.path.join(B, "nieuws.py"))
ok("ontbrekend bestand wordt gevonden", any("nieuws.py ontbreekt" in x for x in bewijs.controleer(B)[1]))

# ---- nieuws
NU = datetime(2026, 12, 4, 13, 20, tzinfo=timezone.utc)  # vrijdag; NFP om 13:30 UTC
RAW = [dict(title="Non-Farm Employment Change", country="USD", date="2026-12-04T08:30:00-05:00", impact="High"),
       dict(title="German Factory Orders", country="EUR", date="2026-12-04T07:00:00+00:00", impact="High"),
       dict(title="Fed Chair Speaks", country="USD", date="2026-12-04T18:00:00-05:00", impact="Medium"),
       dict(title="kapot", country="USD", impact="High")]
calls = []
def fetch():
    calls.append(1)
    return RAW
N = Nieuws(os.path.join(T, "nieuws_cache.json"), fetch=fetch)
ok("ververs haalt op en filtert (alleen USD + High)", N.ververs(forceer=True) is None and [e["titel"] for e in N.events] == ["Non-Farm Employment Change"])
ok("10 min vóór NFP: pauze", N.pauze(NU)["titel"].startswith("Non-Farm"))
ok("31 min vóór en 31 min na: geen pauze", N.pauze(NU - timedelta(minutes=21)) is None and N.pauze(NU + timedelta(minutes=41)) is None)
ok(f"kort in Belgische tijd ({N.kort(N.events[0])})", N.kort(N.events[0]) == "Non-Farm Employment Change vr 14:30")
ok("niet opnieuw ophalen binnen 6 uur", N.ververs() is None and len(calls) == 1)
N2 = Nieuws(os.path.join(T, "nieuws_cache.json"), fetch=lambda: (_ for _ in ()).throw(OSError("geen internet")))
ok("cache overleeft herstart", len(N2.events) == 1)
f = N2.ververs(forceer=True)
ok(f"kalender kapot -> fout gemeld, oude kalender blijft ({f})", f and "geen internet" in f and len(N2.events) == 1)
N3 = Nieuws(os.path.join(T, "leeg.json"), fetch=lambda: (_ for _ in ()).throw(OSError("x")))
N3.ververs(forceer=True)
ok("zonder kalender: nooit pauze (Harvey kopieert gewoon)", N3.pauze(NU) is None)

# ---- nieuwspauze in de copier
m.LOGIN[0] = 117155680
cp = C.Copier(m, notify=lambda t: None); cp.connect()
CALL = "XAUUSD ENTRY: SELL 4206 Limit 4209\n\nSTOP LOSS: 4216\n\nTP1: 4203:00\nTP2: 4200:00\nTP3: 4197:00"
msg = lambda i, t=CALL: dict(id=i, date="2026-12-04T13:20:00+00:00", edit_date=None, text=t)
class NuNieuws(Nieuws):
    def pauze(self, nu_dt=None): return super().pauze(NU)
    def volgende(self, nu_dt=None): return super().volgende(NU)
C.NIEUWS = NuNieuws(os.path.join(T, "nieuws_cache.json"), fetch=fetch)
m.move(4205.0)
r = cp.on_new(msg(1))
ok(f"call tijdens NFP-venster overgeslagen ({r})", r.startswith("overgeslagen: nieuwspauze: Non-Farm") and not m.POS)
ev = [json.loads(l) for l in open(C.LOG_JSONL, encoding="utf-8")]
ok("overgeslagen call staat in het log (om later te meten)", any(e["event"] == "overgeslagen" and "nieuwspauze" in e["reden"] for e in ev))
C.NEWS_PAUSE = False
r = cp.on_new(msg(2))
ok(f"NEWS_PAUSE uit -> wel gekopieerd ({r})", r.startswith("uitgevoerd"))
C.NEWS_PAUSE = True
C.NIEUWS = None

# ---- ZIT UIT
for t in list(m.POS):
    cp._close(m.POS[t])
cp.calls = {}
m.EQUITY[0] = 1000.0     # 3 delen x $11 stop = €29,5 = 2,9% van €1000 > 2,5%
r = cp.on_new(msg(3))
ok(f"ZIT UIT: één call > 2,5% van de equity ({r})", "ZIT UIT: risico" in r and "2.9% " in r and not m.POS)
m.EQUITY[0] = 3000.0
r = cp.on_new(msg(4))
ok(f"bij €3000 (0,9%) wel gekopieerd ({r})", r.startswith("uitgevoerd"))
import types
for i in range(6):  # open trades van een andere groep: 6 x 0,01 lot met $30 stop = €96 = 3,2%
    m.POS[9000 + i] = types.SimpleNamespace(ticket=9000 + i, type=0, volume=0.01, price_open=4000, sl=3970, tp=4100, magic=202612, profit=0.0)
m.POS[9100] = types.SimpleNamespace(ticket=9100, type=0, volume=1.0, price_open=4000, sl=3900, tp=4100, magic=12345, profit=0.0)  # geen Harvey
r = cp.on_new(msg(5, CALL.replace("4216", "4217")))
ok(f"ZIT UIT: samen met open trades > 6% ({r})", "ZIT UIT: samen met de open trades" in r)
ok("trades van niet-Harvey (andere magic) tellen niet mee", cp._open_risk_eur() < 0.06 * 3000 + 1000)
for i in range(6):
    m.POS.pop(9000 + i)
m.POS.pop(9100)

# ---- engine-status, 30 dagen, build, /versie
C.BUILD = "abc1234567"
C.NIEUWS = NuNieuws(os.path.join(T, "nieuws_cache.json"), fetch=fetch)
st = cp.handle_command("/status"); print(st)
ok("/status: engine-woord IN TRADE", "— SMC ANALYSIS GOLD — 📈 IN TRADE (1 call" in st)
ok("/status: laatste bericht, 30 dagen, build, nieuws", "Laatste bericht van de groep:" in st and "30 dagen:" in st
   and "Build abc1234567" in st and "Volgend zwaar nieuws: Non-Farm" in st)
for t in list(m.POS):
    cp._close(m.POS[t])
cp.calls = {k: dict(v, closed=True) for k, v in cp.calls.items()}
st = cp.handle_command("/status")
ok("/status: tijdens nieuws en zonder trades -> NIEUWSPAUZE", "📰 NIEUWSPAUZE (Non-Farm" in st)
C.NIEUWS = None
ok("/status: zonder trades en nieuws -> KIJKT", "👀 KIJKT" in cp.handle_command("/status"))
cp.paused = True
ok("/status: pauze", "— SMC ANALYSIS GOLD — ⏸ PAUZE" in cp.handle_command("/status"))
cp.paused = False
v = cp.handle_command("/versie"); print(v)
ok("/versie toont build en bestandscontrole", "build abc1234567" in v and "Bestanden:" in v)
ok("/help noemt /versie", "/versie" in cp.handle_command("/help"))

# ---- hartslag en stilte-alarm
logs = []
class H(logging.Handler):
    def emit(self, r): logs.append(r.getMessage())
C.log.addHandler(H()); C.log.setLevel(logging.INFO)
notes = []
nf = notes.append
st8 = {}
MA = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc).timestamp()   # maandag 15:00 UTC
cp.last_msg = MA - 600
C.controles(cp, m, nf, st8, nu=MA)
ok("hartslag-regel met build in het log", any(l.startswith("hartslag: build abc1234567") for l in logs))
n_hart = sum(l.startswith("hartslag") for l in logs)
C.controles(cp, m, nf, st8, nu=MA + 60)
ok("hartslag maar elk half uur", sum(l.startswith("hartslag") for l in logs) == n_hart)
MA9 = MA - 6 * 3600            # maandag 09:00: 12 u terug = zondag 21:00, markt toen nog dicht
cp.last_msg = MA9 - 60 * 3600  # stil sinds vrijdag (weekend)
C.controles(cp, m, nf, st8, nu=MA9)
ok("geen stilte-alarm als de 12 u een gesloten markt bevatten", not notes)
DI = MA + 24 * 3600            # dinsdag 15:00, stil sinds 13 u (markt open)
cp.last_msg = DI - 13 * 3600
C.controles(cp, m, nf, st8, nu=DI)
ok("stilte-alarm op een werkdag na 12 u zonder berichten", len(notes) == 1 and "geen enkel bericht" in notes[0])
C.controles(cp, m, nf, st8, nu=DI + 600)
ok("stilte-alarm niet elke ronde opnieuw", len(notes) == 1)
ZA = datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc).timestamp()
cp.last_msg = ZA - 20 * 3600
st9 = {}
C.controles(cp, m, nf, st9, nu=ZA)
ok("zaterdag (markt dicht): geen alarm", len(notes) == 1)
# kalender kapot -> één melding
C.NIEUWS = Nieuws(os.path.join(T, "x.json"), fetch=lambda: (_ for _ in ()).throw(OSError("weg")))
C.COMMANDS = True
st10 = {}
C.controles(cp, m, nf, st10, nu=MA)
C.NIEUWS.opgehaald = 0
C.controles(cp, m, nf, st10, nu=MA + 7200)
ok("kalender onbereikbaar: precies één melding", sum("Nieuwskalender niet bereikbaar" in n for n in notes) == 1)
print("ALLES OK")
