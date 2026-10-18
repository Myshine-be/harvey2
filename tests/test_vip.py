import sys, os, json, types
from datetime import datetime, timezone, timedelta
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m
import copier as C
C.STATE = os.path.join(os.getcwd(), "state3.json"); C.LOG_JSONL = os.path.join(os.getcwd(), "log3.jsonl")
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
TXT = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "vip_text.json")))
v = C.parse_vip(dict(text=TXT))
ok(f"echte VIP-tekst van vandaag gelezen: {v}", v == dict(dir=-1, entry=4188.0, zone=4191.0, sl=4198.0, tps=[4185.0, 4182.0, 4179.0, 4176.0, 4173.0]))
ok("gewone lezer negeert hem nog steeds", C.parse(dict(id=1, date="2026-10-13T14:05:41+00:00", text=TXT)) is None)
ok("TP-hit-berichten worden geen VIP-call", C.parse_vip(dict(text="#XAUUSD_GOLD_SELLLLL\n\nTP ( 1 ) SUCCESSFULL 30+ PIPS")) is None)
ok("BUY-variant", C.parse_vip(dict(text="#GOLD_BUY NOW 4150/4147\nTP¹ : 4153\nTP² : 4156\nSTOP LOSS : 4140"))["dir"] == 1)
ok("stop aan verkeerde kant -> genegeerd", C.parse_vip(dict(text="#GOLD_SELL NOW 4188\nTP1 : 4185\nSTOP LOSS : 4180")) is None)
# msg_dict met doorsturen
now = datetime(2026, 10, 13, 14, 5, 41, tzinfo=timezone.utc)
fake = types.SimpleNamespace(id=7905, date=now, edit_date=None, message=TXT, fwd_from=types.SimpleNamespace(date=now - timedelta(hours=3)))
md = C.msg_dict(fake)
ok("doorstuur-tijdstip wordt meegegeven", md["fwd_date"] == "2026-10-13T11:05:41+00:00")
ok("gewoon bericht: fwd_date leeg", C.msg_dict(types.SimpleNamespace(id=1, date=now, edit_date=None, message="x", fwd_from=None))["fwd_date"] is None)
MSGS = []; cp = C.Copier(m, notify=MSGS.append); cp.connect(); m.move(4190.0)
n0 = len(m.SENT)
r = cp.on_new(md)
ok(f"oude VIP-call: gelogd, NIET gekopieerd ({r})", "niet gekopieerd" in r and len(m.SENT) == n0 and len(m.POS) == 0)
fresh = C.msg_dict(types.SimpleNamespace(id=7906, date=now, edit_date=None, message=TXT, fwd_from=types.SimpleNamespace(date=now - timedelta(minutes=2))))
r = cp.on_new(fresh)
ok(f"verse VIP-call: ook NIET gekopieerd tijdens de test ({r})", len(m.SENT) == n0 and len(m.POS) == 0)
ev = [json.loads(l) for l in open(C.LOG_JSONL, encoding="utf-8") if '"vip_call"' in l]
ok("logboek: leeftijd en vers/oud correct", ev[0]["age_s"] == 10800 and ev[0]["vers"] is False and ev[1]["age_s"] == 120 and ev[1]["vers"] is True)
ok("logboek: prijs op dat moment bewaard", ev[0]["prijs_nu"] == 4190.0)
ok("melding naar Telegram", any("VIP-call gezien" in x and "3.0 uur" in x for x in MSGS))
print("ALLES OK")
