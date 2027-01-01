"""01-01-2027: Harvey Lab — kan geen orders sturen, 5%-grens, criticus, papertrading, register, en live = backtest."""
import os, sys, json, types, tempfile
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); sys.path[:0] = [W, os.path.join(W, "research"), os.path.join(W, "lab")]
import numpy as np, pandas as pd
import basis as B, papier as P, criticus as C, register as Reg, scanner as S, onderzoek as O, handboek as H, harvey_lab as L, naspelen as N, rapport as R
ok = lambda naam, c: print(f"  [{'OK' if c else 'FOUT'}] {naam}") or (c or sys.exit(1))
tmp = tempfile.mkdtemp(); B.HERE = P.HERE = R.HERE = tmp
nieuw = lambda n: B.verbind(os.path.join(tmp, n))
# 1. alleen lezen
m = types.SimpleNamespace(order_send=lambda *a: 1, symbol_info=lambda s: s, TIMEFRAME_M5=5); a = B.AlleenLezen(m)
def mag(f):
    try: f(); return True
    except B.OrderGeblokkeerd: return False
ok("order_send, order_check, positions_get en wijzigen zijn geblokkeerd, lezen mag", not any(map(mag, (lambda: a.order_send({}), lambda: a.order_check({}), lambda: a.positions_get(), lambda: setattr(a, "x", 1)))) and a.symbol_info("X") == "X")
src = "".join(open(os.path.join(W, "lab", f), encoding="utf-8").read() for f in ("scanner.py", "papier.py", "criticus.py", "harvey_lab.py", "onderzoek.py", "rapport.py", "register.py")); ok("geen enkele order-aanroep in de code van het lab", "order_send" not in src and "order_check" not in src)
# 2. register
db = nieuw("r.db"); sp = dict(soort="lab", markt="EURUSD", als=[["r5", ">"]], doe="long", duur=60); i = Reg.leg_vast(db, sp, "x", "lab", B.REJECTED, "slecht", {}, 1000)
ok("verworpen idee wordt niet opnieuw getest zonder nieuwe data, wel na 90 dagen nieuwe koersen", not Reg.mag_testen(db, sp, 1000 + 86400) and Reg.mag_testen(db, sp, 1000 + 90 * 86400) and Reg.mag_testen(db, dict(sp, duur=240), 1000))
Reg.leg_vast(db, sp, "x", "lab", B.DATA_MISSING, "geen data"); ok("DATA_MISSING mag wel opnieuw, en elk oordeel blijft in het logboek", Reg.mag_testen(db, sp, 1000) and db.execute("SELECT COUNT(*) FROM hypothese_log").fetchone()[0] == 2)
n1 = Reg.laad_geschiedenis(db); ok(f"eerdere resultaten ingeladen ({n1}), tweede keer niets dubbel", n1 >= 180 and Reg.laad_geschiedenis(db) == 0)
# 3. papertrading
K = dict(id="k", sym="EURUSD", hyp="h", richting=1, t=1000, stop=1.0990, doel=None, prijs=1.1, risico=7.5); nw = lambda plan, **k: P.Positie.nieuw(dict(K, **k), "schaduw", plan, 1e9)
p = nw("vast"); p.tik(1000.5, 1.1, 1.1001); q0 = p.p_in; p.tik(1002, 1.1, 1.1001); ok("vertraging, koop op de laatprijs plus slippage", q0 is None and abs(p.p_in - 1.10011) < 1e-9)
ok("een verliezende instap-uitstap kost spread, slippage en commissie", p.nu_R(1.1, 1.1001) < -.1)
R0 = p.R; klaar = p.tik(1010, p.p_in + 2.1 * R0, p.p_in + 2.1 * R0 + .0001); ok("doel: gevuld op het doel, nooit beter", klaar and p.dicht == "doel" and abs(p.netto - 2) < .15 and p.netto < 2 and p.bruto > p.netto)
p = nw("vast"); p.tik(1002, 1.1, 1.1001); p.tik(1010, 1.0950, 1.0951); ok("koerssprong door de stop: groter verlies dan 1R", p.dicht == "stop" and p.netto < -4)
p = nw("helft"); p.tik(1002, 1.1, 1.1001); x = p.p_in + 1.05 * p.R; p.tik(1010, x, x + .0001); h = p.rest; p.tik(1020, p.p_in - .0001, p.p_in); ok("helft op 1R, rest op instap: winst rond 0,5R", h == .5 and .3 < p.netto < .5)
p = nw("trailing"); p.tik(1002, 1.1, 1.1001); x = p.p_in + 3 * p.R; p.tik(1010, x, x + .0001); y = p.p_in + 1.9 * p.R; p.tik(1020, y, y + .0001); ok("meelopende stop sluit op ~2R en zakt nooit", p.dicht == "stop" and 1.6 < p.netto < 2)
p = nw("vast"); g1 = p.tik(1100, 1.1, 1.1001); p2 = nw("vast"); g2 = p2.tik(1002, 1.1009, 1.1010); ok("gemiste orders: te laat of koers weggelopen", g1 and g2 and p.dicht.startswith("GEMIST") and p2.dicht.startswith("GEMIST") and p.p_in is None)
s = P.Positie.nieuw(dict(K, richting=-1, stop=1.101), "schaduw", "vast", 1e9); s.tik(1002, 1.1, 1.1001); ok("verkoop op de biedprijs min slippage", abs(s.p_in - 1.09999) < 1e-9)
# 4. risico
db = nieuw("x.db"); ri = P.Risico(db); ri.nieuwe_dag("2027-01-04"); kr = {"EURUSD": (1002, 1.1, 1.1001)}; kans = dict(K, eenheden=100.); magr = lambda pos=(), t=1003, sn=.0001, usd=1.1: ri.mag(kans, list(pos), kr, t, sn, usd)
ok("normaal geval mag", magr() == [])
v = P.Positie.nieuw(K, "portefeuille", "vast", 1e9); v.risico, v.usd = 100., 0.; v.tik(1002, 1.1, 1.1001); ri.bewaak([v], {"EURUSD": (1010, 1.09905, 1.09915)}); nog = ri.blok; v.stop = 1.; ri.bewaak([v], {"EURUSD": (1011, 1.0983, 1.0984)}); st = ri.blok
ok(f"5% dagverlies telt OPEN verlies en kosten mee ({st})", nog is None and st and "dagverlies" in st and any("dagblokkade" in x for x in magr()))
ri.bewaak([v], {"EURUSD": (1012, 1.11, 1.1101)}); ok("blokkade blijft de hele dag staan, ook als de koers herstelt", any("dagblokkade" in x for x in magr())); ri2 = P.Risico(db); ok("blokkade overleeft een herstart", ri2.blok == st); ri.nieuwe_dag("2027-01-05"); ok("nieuwe dag, nieuw beginsaldo: weer vrij", magr() == [])
ri.saldo = ri.dagstart * .952; ok("een trade die de 5% kán overschrijden mag ook niet", any("over de grens" in x for x in magr())); ri.saldo = ri.dagstart
i0 = ri.inzet(); d = types.SimpleNamespace(risico=7.5, netto=-1., sym="GBPUSD"); ri.boek(d, 1000); ok("inzet wordt na verlies nooit hoger (geen martingale)", ri.inzet() < i0); w = types.SimpleNamespace(risico=900., netto=1., sym="GBPUSD"); ri.boek(w, 1000); ok("inzet wordt ook na winst niet hoger", ri.inzet() <= i0)
ri.laatste_verlies["EURUSD"] = 900; ok("afkoelperiode na verlies (geen revenge trading)", any("afkoel" in x for x in magr())); ri.laatste_verlies = {}; ri.rij = 3; ok("drie verliezen op rij: stop voor vandaag", any("op rij" in x for x in magr())); ri.rij = 0
ok("oude koers, extreme spread en te veel dollars geblokkeerd", any("te oud" in x for x in magr(t=1100)) and any("extreme" in x for x in magr(sn=.00001)) and any("dollar" in x for x in magr(usd=200.))); z = P.Positie.nieuw(K, "portefeuille", "vast", 1e9); z.usd, z.risico = 0., 7.5; ok("geen bijkopen in dezelfde markt", any("bijkopen" in x for x in magr([z]))); z.sym = "GBPUSD"; z.risico = 60.; ok("gezamenlijk risico begrensd", any("gezamenlijk" in x for x in magr([z])))
open(os.path.join(tmp, "NOODSTOP"), "w").close(); ri.bewaak([], {}); os.remove(os.path.join(tmp, "NOODSTOP")); ok("noodstop via bestand, blijft staan", any("noodstop" in x for x in magr()))
# 5. criticus
hyp = dict(status=B.INCONCLUSIVE, reden="", type="", resultaat=dict(n=500, netto=1.)); ctx = dict(kenmerken=dict(trend=1, vol=1, volume=1, dagpositie=.5), regime=dict(liquiditeit="normaal", richting="op"), sessie="Londen", spread=.0001, kalender=[], samen=1); k = dict(K, zelfde=None); nee = lambda h={}, c={}, kk={}, rec=(): C.blokkades(C.beoordeel(dict(k, **kk), dict(hyp, **h), dict(ctx, **c), list(rec)))
ok("criticus: 9 vragen, goede kans mag", len(C.beoordeel(k, hyp, ctx, [])) == 9 and nee() == [])
gev = dict(verworpen=nee(h=dict(status=B.REJECTED)), zonder_data=nee(h=dict(status=B.DATA_MISSING)), duur=nee(c=dict(spread=.0005)), sessie=nee(c=dict(sessie="buiten de hoofduren")), liquiditeit=nee(c=dict(regime=dict(liquiditeit="laag"))), regime=nee(h=dict(type="range")), dubbel=nee(kk=dict(zelfde="A07")), nieuws=nee(c=dict(kalender=[dict(t=2000, land="USD", titel="NFP")])), kalender_weg=nee(c=dict(kalender=None)), weinig=nee(h=dict(resultaat=dict(n=50, netto=1.))), verlies=nee(h=dict(resultaat=dict(n=500, netto=-1.))), geen_schatting=nee(h=dict(resultaat=dict(n=500))), slechter=nee(rec=[-1, -.9, -1.1] * 4))
ok(f"criticus blokkeert alle {len(gev)} slechte gevallen: " + ", ".join(gev), all(gev.values())); ok("Brits nieuws blokkeert pond, niet de euro", not nee(c=dict(kalender=[dict(t=2000, land="GBP", titel="BoE")])) and nee(c=dict(kalender=[dict(t=2000, land="GBP", titel="BoE")]), kk=dict(sym="GBPUSD")))
# 6. tijd en dollarindex
ok("servertijd -> UTC, winter +2 en zomer +3", S.naar_utc(pd.Timestamp("2026-01-15 15:30").timestamp()) == pd.Timestamp("2026-01-15 13:30").timestamp() and S.naar_utc(pd.Timestamp("2026-07-15 15:30").timestamp()) == pd.Timestamp("2026-07-15 12:30").timestamp())
e = {n: (0, v, v) for n, v in dict(EURUSD=1., USDJPY=1., GBPUSD=1., USDCAD=1., USDSEK=1., USDCHF=1.).items()}; ok("DXY volgens ICE-formule; zonder zes koersen geen waarde", abs(S.dxy(e) - 50.14348112) < 1e-9 and S.dxy({"EURUSD": (0, 1, 1)}) is None and S.dxy(dict(e, EURUSD=(0, 1.1, 1.1))) < S.dxy(e))
# 7. live = backtest op een nagespeelde markt
rng = np.random.default_rng(5); ix = pd.date_range("2026-03-02", periods=70 * 288, freq="5min"); ix = ix[ix.weekday < 5]; D = os.path.join(tmp, "m5"); os.makedirs(D); u = rng.normal(0, .0002, len(ix))
for n, p0 in (("EURUSD", 1.1), ("GBPUSD", 1.3), ("XAUUSD", 4000.)):
    c = p0 * np.exp(np.cumsum(u + rng.normal(0, .0003, len(ix)))); o = np.r_[c[0], c[:-1]]; w = p0 * 1e-4; pd.DataFrame(dict(time=ix, open=o, high=np.maximum(o, c) + w, low=np.minimum(o, c) - w, close=c, tick_volume=rng.integers(50, 500, len(ix)), spread=8)).to_csv(os.path.join(D, f"{n}_M5.csv.gz"), index=False)
M = {n: H.Markt(n, H.laad(D, n).loc["2026"]) if len(H.laad(D, n)) else None for n in ("EURUSD", "GBPUSD", "XAUUSD")}
db = nieuw("live.db"); F = O.kenmerken(M["EURUSD"], list(M.values())); dr = {n: {f"{k_}|{w_}": float(v) for w_ in (.1, .9) for k_, v in O.kenmerken(M[n], list(M.values())).quantile(w_).items() if np.isfinite(v)} for n in M}; B.zet(db, "drempels", dr)
idee = [dict(soort="lab", markt=n, als=[["r15", o]], doe=x, duur=60) for n in M for o in "<>" for x in ("long", "tegen")]
for z in idee: st = dict(n=99, gem=1., t=1.); Reg.leg_vast(db, z, O.naam(z), "lab", B.INCONCLUSIVE, "test", dict(n=500, netto=1., dev=st, val=st, bruto_t=1.), 0)
oud = S.Scanner.start; S.Scanner.start = lambda self: (oud(self), setattr(self, "kal", []))[0]; lab, mt = N.speel(D, "2026-04-20", "2026-05-02", db, haal=lambda *a, **k: b"[]"); q = lambda s: db.execute(s).fetchall()
ok(f"naspelen: {q('SELECT COUNT(*) FROM kans')[0][0]} kansen, 0 orders naar de broker, 0 fouten", mt.orders == 0 and lab.ri.fouten == 0 and q("SELECT COUNT(*) FROM kans")[0][0] > 200)
T = [r[0] for r in q("SELECT t FROM scan WHERE sym='EURUSD' ORDER BY t")]; fout = 0
for t_, f in q("SELECT t, kenmerken FROM scan WHERE sym='EURUSD'"):
    for k_, v in json.loads(f).items(): b = F.at[t_, k_]; fout += (v is None) != (not np.isfinite(b)) or (v is not None and abs(v - b) > 2e-4 * max(1, abs(b)))
ok(f"alle 13 kenmerken live gelijk aan de backtest op {len(T)} momenten (afwijkingen: {fout})", fout == 0 and len(T) > 800)
e = M["EURUSD"]; usd = {int(t) + 900: -(c / p - 1) for t, c, p in zip(e.t, e.c, e.pc) if p > 0}; BT, LV = set(), set()
for n, k_ in M.items(): BT |= {(x[0], n, st, int(x[1])) for st, l in H.signalen(k_, usd if n == "XAUUSD" else None).items() for x in l if T[0] < x[0] <= T[-1]}
LV = {(t_, s_, json.loads(z)["strat"], r_) for t_, s_, r_, z in q("SELECT k.t, k.sym, k.richting, h.spec FROM kans k JOIN hypothese h ON h.id=k.hyp WHERE h.bron='handboek'")}; LV = {x for x in LV if x[0] > T[0]}
ok(f"handboeksignalen live = backtest ({len(LV)} live, {len(BT)} backtest, {len(LV ^ BT)} verschil)", len(BT) > 50 and len(LV ^ BT) <= .01 * len(BT))
ok("afgewezen kansen worden ook uitgerekend, in 4 varianten", {x[0]: x[1] for x in q("SELECT plan, COUNT(*) FROM papier WHERE boek='schaduw' GROUP BY 1")}.keys() == set(P.PLANNEN) and q("SELECT COUNT(*) FROM papier p JOIN kans k ON k.id=p.kans WHERE k.besluit='AFGEWEZEN' AND p.netto_R IS NOT NULL")[0][0] > 100)
a_, b_, c_ = q("SELECT SUM(eur), COUNT(*), MIN(kosten_R) FROM papier WHERE boek='portefeuille' AND netto_R IS NOT NULL")[0]; ok(f"saldo klopt met de geboekte trades ({b_}), kosten altijd positief", b_ > 5 and abs(lab.ri.saldo - 3000 - a_) < 1e-6 and c_ > 0); ok("nooit meer dan 8 trades per dag", max(x[0] for x in q("SELECT COUNT(*) FROM kans WHERE besluit='GEACCEPTEERD' GROUP BY dag")) <= 8)
lab2 = L.Lab(mt, db, klok=lambda: lab.nu); ok("open posities en saldo overleven een herstart", len(lab2.open) == len(lab.open) and lab2.ri.saldo == lab.ri.saldo)
p_, t_ = R.maak(db, q("SELECT dag FROM kans GROUP BY 1 ORDER BY COUNT(*) DESC")[0][0], tmp); ok("dagrapport bevat alle gevraagde onderdelen", all(x in t_ for x in ("Kansen gevonden", "Geaccepteerd", "Virtuele portefeuille", "Gemiste winst", "Vermeden verlies", "Beste en slechtste", "Ontdekkingen", "Mislukte ideeën", "Ontbrekende gegevens", "Nog te testen")))
# 8. validatie alleen met toekomstige trades
z = idee[0]; i = Reg.leg_vast(db, z, "kandidaat", "lab", B.INCONCLUSIVE, "KANDIDAAT", {}, 10, fase="toekomsttest"); db.execute("DELETE FROM papier"); voeg = lambda t, n, r: [db.execute("INSERT INTO papier(kans,boek,plan,hyp,t_in,netto_R) VALUES(?,?,?,?,?,?)", (f"{t}{j}", "schaduw", "tijd", i, t, r + .1 * (j % 5))) for j in range(n)]
voeg(1000., 50, .5); ok("oude trades tellen niet mee voor validatie", R.herbeoordeel(db) == []); voeg(4e9, 29, .5); ok("29 nieuwe trades is te weinig", R.herbeoordeel(db) == []); voeg(4.1e9, 1, .5); ok("30 goede toekomstige trades: VALIDATED", R.herbeoordeel(db) == [("kandidaat", B.VALIDATED)])
mc = O.monte_carlo(np.tile([1., -1.], 200), np.repeat(np.arange(200), 2)); ok("Monte Carlo: nulspel geeft geen winst", abs(mc[1]["eind_mediaan"]) < .01)
