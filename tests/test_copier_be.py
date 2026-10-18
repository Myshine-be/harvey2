import sys, os, json, time
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import MetaTrader5 as m
import copier as C; C.BREAKEVEN = True
C.STATE = os.path.join(os.getcwd(), "state.json"); C.LOG_JSONL = os.path.join(os.getcwd(), "log.jsonl")
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
MSGS = []
cp = C.Copier(m, notify=MSGS.append); cp.connect()
call = lambda i, txt: dict(id=i, date="2026-10-12T05:40:00+00:00", edit_date=None, text=txt)
SELL = "XAUUSD ENTRY: SELL 4206 Limit 4209\n\nSTOP LOSS: 4216\n\nTP1: 4203:00\nTP2: 4200:00\nTP3: 4197:00\nTP4: 4194:00\nTP5: 4190:00"
# 1) gewone call, prijs 4204: TP1 4203 nog niet voorbij -> 5 delen
m.move(4204.0)
r = cp.on_new(call(1, SELL)); print("   ", r)
ok("5 delen geopend met SL 4216 en elk eigen TP", len(m.POS) == 5 and all(p.sl == 4216 for p in m.POS.values())
   and sorted(p.tp for p in m.POS.values()) == [4190, 4194, 4197, 4200, 4203])
ok("elk deel 0.01 lot, SELL", all(p.volume == 0.01 and p.type == m.POSITION_TYPE_SELL for p in m.POS.values()))
# 2) dubbel gepost (forward) -> niet opnieuw
r = cp.on_new(call(2, SELL)); ok(f"dubbele post genegeerd ({r})", r.startswith("dubbel") and len(m.POS) == 5)
# 3) TP1 geraakt -> breakeven op de rest
m.move(4202.7); cp.tick()
ok("TP1 dicht, 4 delen open", len(m.POS) == 4)
ok("stop van de overige delen naar instap (breakeven)", all(abs(p.sl - p.price_open) < 1e-9 for p in m.POS.values()))
# 4) terug naar instap -> rest op breakeven gesloten, call afgesloten
m.move(4204.0); cp.tick()
ok("rest gesloten op breakeven, call afgesloten", len(m.POS) == 0 and cp.calls[1]["closed"])
# 5) call waar prijs al voorbij TP1 en TP2 is -> enkel TP3..TP5
BUY = "#XAUUSD BUY  4132 ✅\n\n\U0001F4C9TP1 4135\n\U0001F4C9TP2 4138\n\U0001F4C9TP3 4141\n\U0001F4C9TP4 4144\n\n\n\U0001F44ESL 4122\nFOLLOW MONEY MANEGMENT"
m.move(4138.5); r = cp.on_new(call(3, BUY)); print("   ", r)
ok("TP's die al voorbij zijn worden niet geopend (alleen TP3, TP4)", sorted(p.tp for p in m.POS.values()) == [4141, 4144])
# 6) stop-loss geraakt -> alles dicht
m.move(4121.0); cp.tick(); ok("SL geraakt: alles dicht", len(m.POS) == 0 and cp.calls[3]["closed"])
# 7) prijs al voorbij SL -> overslaan
m.move(4220.0); r = cp.on_new(call(4, SELL.replace("4206", "4207"))); ok(f"prijs voorbij SL -> overgeslagen ({r})", r.startswith("overgeslagen") and len(m.POS) == 0)
# 8) timeout na 24u
m.move(4204.0); cp.on_new(call(5, SELL.replace("4206", "4205"))); n = len(m.POS)
cp.calls[5]["opened"] -= 25 * 3600; cp.tick(); ok(f"na 24 uur alles gesloten ({n} delen)", len(m.POS) == 0 and cp.calls[5]["closed"])
# 9) max 3 open calls
m.move(4204.0)
for i, e in ((6, "4207"), (7, "4208"), (8, "4209")): cp.on_new(call(i, SELL.replace("4206", e)))
r = cp.on_new(call(9, SELL.replace("4206", "4210"))); ok(f"4e gelijktijdige call geweigerd ({r})", "max aantal" in r)
# 10) gewone chat-berichten worden niet als call gezien
ok("hype-bericht is geen call", cp.on_new(call(10, "ACTIVE ONLINE GUYS \U0001F525")) is None)
# 11) log: nieuw / bewerkt / gewist
cp.on_edit(dict(id=1, date="x", edit_date="y", text="aangepast")); cp.on_delete([1, 99])
ev = [json.loads(l)["event"] for l in open("log.jsonl")]
ok("logboek bevat nieuw, uitgevoerd, bewerkt, gewist", all(e in ev for e in ("nieuw", "uitgevoerd", "bewerkt", "gewist")))
# 12) herstart: staat blijft bewaard
cp2 = C.Copier(m); ok("na herstart kent hij de open calls nog", set(cp2._open_calls()) == {6, 7, 8})
# 13) echt account geweigerd
m.MODE[0] = 2
try: C.Copier(m).connect(); ok("echt account geweigerd", False)
except SystemExit as e: ok(f"echt account geweigerd", "GEWEIGERD" in str(e))

# ---- meldingen
print("\n  --- meldingen die Mo zou krijgen ---")
for x in MSGS: print("   |", x.replace("\n", "\n   | "))
txt = "\n".join(MSGS)
ok("melding bij openen (richting, instap, SL, TP, risico)", "🔴 SELL XAUUSD" in txt and "SL 4216" in txt and "risico ≈ €" in txt)
ok("melding TP1 geraakt met bedrag", "✅ TP1 geraakt" in txt)
ok("melding breakeven", "breakeven" in txt and "⚖️ Breakeven" in txt)
ok("melding stop-loss", "🛑 Stop-loss" in txt)
ok("melding call afgesloten met € en R", "🏁 Call afgesloten" in txt and "R)" in txt and "Saldo demo: €3 000,00" in txt)
ok("melding overgeslagen met reden", "⏭️ Call overgeslagen" in txt)
ok("melding als de groep een gekopieerde call wist", "GEWIST" in txt)
ok("melding bij 24u-timeout", "24 uur voorbij" in txt)
# R-controle call 1: TP1 +... en 4 delen BE -> totaal klein positief
c1 = cp.calls[1]; tot = sum(t.get("profit",0) for t in c1["tickets"])
ok(f"winst call 1 = som van de delen ({tot:+.2f} EUR), risico {c1['risk_eur']:.2f} EUR", abs(c1["risk_eur"] - (4216-4204.0)*100*0.01*5/1.12) < 0.5)
# ---- Notifier: echte HTTP-aanvraag nagebootst
import notify as N, urllib.parse, time as _t
N.CFG = "melding_test.txt"; open(N.CFG,"w").write("bot_token=123456:ABCDEFGHIJKLMNOPQRSTUVWX\nchat_id=\n")
calls = []
def fake_open(req):
    calls.append((req.full_url.split("/")[-1], dict(urllib.parse.parse_qsl(req.data.decode())) if req.data else {}))
    if req.full_url.endswith("getUpdates"):
        return b'{"ok":true,"result":[{"message":{"chat":{"id":777,"type":"private"},"text":"/start"}}]}'
    return b'{"ok":true}'
n = N.Notifier(opener=fake_open); n("test 🟢"); _t.sleep(0.5)
ok("Notifier vindt chat_id via /start en bewaart het", n.chat_id == "777" and "chat_id=777" in open(N.CFG).read())
ok("Notifier verstuurt sendMessage naar die chat", any(c[0]=="sendMessage" and c[1]["chat_id"]=="777" and c[1]["text"]=="test 🟢" for c in calls))
n2 = N.Notifier(token=""); n2("niets"); ok("zonder token: geen meldingen, geen crash", not n2.enabled)
