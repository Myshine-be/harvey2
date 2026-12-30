"""30-12-2026: de vijf punten — beslislogboek, wachter/noodrem, spreadcontrole, live naast backtest, auditor."""
import sys, os, json, types, time, subprocess
sys.path.insert(0, sys.argv[1]); REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); sys.path.insert(1, REPO)
import numpy as np
import pandas as pd
import MetaTrader5 as m
import schaduw as S, dag as G, auditor as A, wachter as W
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
S.AUTO_TRADE = False
A.OK_PAD = os.path.join(os.getcwd(), "audit_ok.json")

rng = np.random.default_rng(3); n = 2600; c = 100 * np.exp(np.cumsum(rng.normal(0, .003, n)))
H = np.zeros(n, dtype=[("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"), ("spread", "<i8")])
H["time"] = 1_766_000_000 // 86400 * 86400 + (np.arange(n) - n + 11) * 3600      # laatste bar = 10:00
H["open"] = np.r_[c[0], c[:-1]]; H["close"] = c; H["spread"] = 2
H["high"] = np.maximum(H["open"], c) * 1.0015; H["low"] = np.minimum(H["open"], c) * .9985
m.RATES_TF[m.TIMEFRAME_H1] = H
sent, meld, POS = [], [], {}
def order_send(req):
    sent.append(req); POS[len(sent)] = types.SimpleNamespace(ticket=len(sent), volume=.01)
    return types.SimpleNamespace(retcode=m.TRADE_RETCODE_DONE, order=len(sent), price=req["price"])
m.order_send = order_send
m.positions_get = lambda symbol=None: list(POS.values())
m.history_deals_get = lambda *a, position=None: []
sch = S.Schaduw(m, meld.append, os.getcwd(), log=lambda *_: None)
o = float(H["open"][-1]); df, info = sch._bars("EURUSD", "H1", 2600, start=0); kost = float(df.spread.iloc[-1]) * .01
def tik(f): m.symbol_info_tick = lambda s: types.SimpleNamespace(bid=o, ask=o + kost * f)
sig = np.zeros(n, int); sig[-2] = 1; sig[50:-200:15] = 1
def maak_dag(naam="ema_test", **kw):
    for f in ("dag_stand.json", "beslissingen.jsonl"): os.path.exists(f) and os.remove(f)
    sent.clear(); POS.clear(); meld.clear()
    sch.T.bibliotheek = lambda d, i: [(naam, sig[-len(d):], None, 2.0, 0, 24, 0)]
    return G.Dag(sch, log=lambda *_: None, **kw)
G.MARKTEN = ["EURUSD"]; G.MIN_N, G.MIN_T, G.MIN_GEM = 1, -99, -99
basis = json.load(open(os.path.join(REPO, "basisregels.json")))
boek = lambda: [json.loads(x) for x in open("beslissingen.jsonl", encoding="utf-8")]

print("3. spreadcontrole")
tik(1.0); d = maak_dag(basis[0]); d.tick()
ok("spread zoals de backtest rekende: trade geopend", len(sent) == 1 and d.keuzes[0]["besluit"] == "GEOPEND")
ok("order-commentaar blijft kort genoeg voor MT5", len(sent[0]["comment"]) <= 25)
tik(1.5); d = maak_dag(basis[0]); d.tick()
ok("spread 1,5x zo groot: geen trade, met reden", not sent and d.keuzes[0]["besluit"] == "spread te groot")
m.symbol_info_tick = lambda s: None; d = maak_dag(basis[0]); d.tick()
ok("geen prijs: geen trade, geen crash", not sent and d.keuzes[0]["besluit"] == "geen actuele prijs")

print("1. beslislogboek")
b = boek()[-1]
ok("logboek: scan met trechter per markt en besluit", b["soort"] == "scan" and b["trechter"]["EURUSD"]["signaal"] == 1
   and b["keuzes"][0]["besluit"] == "geen actuele prijs")
ok("/waarom in gewone taal", "Laatste scan" in d.waarom() and "geen actuele prijs" in d.waarom())
G.MIN_T = 99.0; tik(1.0); d = maak_dag(basis[0]); d.tick()
ok("niets goed genoeg: /waarom noemt aantal en wie er dichtst bij zat", "1× afgewezen" in d.waarom() and "Dichtst erbij: EURUSD" in d.waarom())
ok("uitleg overleeft een herstart", G.Dag(sch, log=lambda *_: None).waarom() == d.waarom()); G.MIN_T = -99
m.order_send = lambda r: None; tik(1.0); d = maak_dag(basis[0]); d.tick(); m.order_send = order_send
ok("MT5 weigert zonder antwoord (24-12): reden staat erbij", "order geweigerd door MT5" in d.keuzes[0]["besluit"] and "ok" in d.keuzes[0]["besluit"])
oud = sch._bars
sch._bars = lambda mk, tf, cnt, start=1: (lambda x: (x[0].iloc[:-3], x[1]))(oud("EURUSD", tf, cnt, start)) if mk == "GBPUSD" else oud(mk, tf, cnt, start)
G.MARKTEN = ["GBPUSD"]; d = maak_dag(basis[0]); d.tick(); G.MARKTEN = ["EURUSD"]; sch._bars = oud
ok("markt met oude koersen wordt overgeslagen", not sent and "markt dicht" in d.waarom())

print("2. noodrem")
d = maak_dag(basis[0], gepauzeerd=lambda: True); d.tick()
ok("/pauze houdt nu ook de daghandelaar tegen", not sent and "Pauze" in d.waarom())
d = maak_dag(basis[0]); d.tick(); m.positions_get = lambda symbol=None: None; d._opgeruimd(); d._alles_plat("test")
ok("MT5 antwoordt niet: open trade blijft geboekt als open", len(d.posities) == 1)
m.positions_get = lambda symbol=None: list(POS.values())
m.order_send = lambda r: types.SimpleNamespace(retcode=10018); d._alles_plat("test"); d._alles_plat("test"); m.order_send = order_send
ok("sluiten mislukt: blijft open geboekt, één melding", len(d.posities) == 1 and sum("kon niet gesloten" in x for x in meld) == 1)

pad = os.path.join(os.getcwd(), "h.json"); al = []; leeft = [True]; t0 = 1e9
w = W.Wachter(77, al.append, pad=pad, leeft=lambda p: leeft[0], start=t0)
def zet(t, tot=0, status="ok", pid=77): json.dump(dict(t=t, tot=tot, status=status, pid=pid), open(pad, "w"))
def loop(van, tot):
    for t in np.arange(van, tot, 30): w.ronde(nu=float(t))
zet(t0); loop(t0, t0 + 170); ok("wachter: alles goed = stil", al == [])
zet(t0, status="MT5-verbinding weg, opnieuw verbinden"); loop(t0 + 170, t0 + 3600)
ok("wachter: Harvey hangt zoals op 24-12 -> precies één alarm, met de oorzaak", len(al) == 1 and "hangt" in al[0] and "MT5-verbinding weg" in al[0])
zet(t0 + 3600); w.ronde(nu=t0 + 3610); ok("wachter: herstel gemeld", "weer een teken" in al[-1])
al.clear(); zet(t0 + 3610, tot=t0 + 7200, status="kluis bijwerken"); loop(t0 + 3620, t0 + 7000); ok("wachter: lange kluis-update = geen vals alarm", al == [])
zet(t0 + 7000); w.ronde(nu=t0 + 7001 + 36000); zet(t0 + 43030); w.ronde(nu=t0 + 43031)
ok("wachter: laptop sliep 10 uur -> één bericht, geen vals 'hangt'", len(al) == 1 and "sliep 10.0 uur" in al[0])
al.clear(); leeft[0] = False; ok("wachter: Harvey gecrasht -> alarm en wachter stopt", w.ronde(nu=t0 + 43060) is False and "weggevallen" in al[0])
al.clear(); leeft[0] = True; zet(t0, status="gestopt"); ok("wachter: zelf gestopt -> korte bevestiging", w.ronde(nu=t0 + 43090) is False and "gestopt" in al[0])
al.clear(); zet(t0, pid=78); ok("wachter: nieuwe Harvey gestart -> oude wachter stopt stil", w.ronde(nu=t0 + 43120) is False and al == [])
p = subprocess.Popen([sys.executable, "-c", "pass"]); p.wait(); ok("proces-controle klopt", W.leeft(os.getpid()) and not W.leeft(p.pid))

import copier as C
klop = []; W.klop = lambda s="ok", bezig_s=0, **k: klop.append(s)
import queue
nb = lambda t: None; nb.commands = queue.Queue()
class CP:
    last_msg = time.time()
    def connect(self): raise SystemExit("weg")
    def tick(self): pass
ai = m.account_info; m.account_info = lambda: None
C.beheer_ronde(CP(), m, nb, {"last_err": 0, "down": False}); m.account_info = ai
ok("vóór het herverbinden schrijft Harvey zijn hartslag weg", klop[0].startswith("MT5-verbinding weg"))

print("4. live naast de backtest")
d = maak_dag(basis[0]); W_ = lambda live: dict(naam="r", markt="DAX", live=live, bar=1)
for _ in range(9): d._oordeel(W_(-1.05), -1.0); d._oordeel(W_(1.4), 1.5)
ok("kleine verschillen (kosten, afronding): geen pauze", not d.pauze)
for _ in range(9): d._oordeel(W_(2.0), 1.0)
ok("live BETER dan de backtest: geen pauze", not d.pauze)
d = maak_dag(basis[0])
for i in range(4): d._oordeel(W_(.5), 1.0)
ok("4 trades: nog geen oordeel", not d.pauze); d._oordeel(W_(.5), 1.0)
ok("5e trade, half zo goed: pauze + melding", "r|DAX" in d.pauze and any("gepauzeerd" in x for x in meld))
d = maak_dag(basis[0]); d._oordeel(W_(-1.0), 1.5); ok("één trade ver naast de backtest: meteen pauze", "r|DAX" in d.pauze)
d = maak_dag(basis[0]); d.pauze[f"{basis[0]}|EURUSD"] = "test"; d.tick()
ok("gepauzeerde regel handelt niet; blijft gepauzeerd na herstart", not sent and G.Dag(sch, log=lambda *_: None).pauze == d.pauze)

print("5. auditor")
d = maak_dag("splinternieuwe_regel"); d.tick()
ok("nieuwe regel zonder audit: geen trade, met reden", not sent and "auditor" in d.waarom())
json.dump({"splinternieuwe_regel": ["DAX"]}, open(A.OK_PAD, "w")); d = maak_dag("splinternieuwe_regel"); d.tick()
ok("alleen goedgekeurd op DAX: handelt niet op EURUSD", not sent)
json.dump({"splinternieuwe_regel": ["EURUSD"]}, open(A.OK_PAD, "w")); d = maak_dag("splinternieuwe_regel"); d.tick()
ok("goedgekeurd op EURUSD: mag handelen", len(sent) == 1)
ok(f"de {len(basis)} bestaande regels mogen blijven handelen", len(set(basis)) == 238 and all(A.toegelaten()(x, "DAX") for x in basis))

N = 12000; r = np.random.default_rng(5); tijd = pd.date_range("2022-01-03", periods=N, freq="h"); stap = r.normal(0, .002, N)
goed = (tijd.hour == 10) & (r.random(N) < .6); stap2 = stap.copy()
for k in np.where(goed)[0]: stap2[k + 1:k + 6] += .0009                              # ingebouwd echt voordeel
def mk(st):
    c = 100 * np.exp(np.cumsum(st)); o = np.r_[100, c[:-1]]
    return pd.DataFrame(dict(open=o, high=np.maximum(o, c) * 1.0005, low=np.minimum(o, c) * .9995, close=c, spread=2.0), index=tijd)
gs = pd.Series(goed.astype(int), tijd); maak = lambda d: (gs.reindex(d.index).values, 2.0, 0)
g, uit = A.toets(mk(stap2), maak); ok("regel met ingebouwd voordeel: GESLAAGD op 7 controles", g and len(uit) == 7)
z = [A.toets(mk(np.random.default_rng(i).normal(0, .002, N)), maak)[0] for i in range(12)]; ok(f"toevalsregel op 12 willekeurige markten: {sum(z)}x geslaagd", sum(z) == 0)
kijk = lambda d: ((d.close.shift(-3) > d.close).astype(int).values, 2.0, 0)
g, uit = A.toets(mk(stap), kijk); ok("regel die in de toekomst kijkt: betrapt", not g and uit[0][0] == "vooruitkijken" and not uit[0][1])
