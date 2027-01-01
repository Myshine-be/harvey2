"""HARVEY LAB — zelfstandig marktonderzoek en intern papertraden.     python lab/harvey_lab.py

Elke 2 s koersen, elk kwartier een volledige scan, elke kans langs criticus en risicobeheer, alles virtueel gevolgd. Na 21:00 UTC rapport, daarna onderzoek.
Draait los van Harvey zelf (copier.py/dag.py) en verandert daar niets aan. Stoppen: Ctrl+C. Noodstop: maak een bestand lab/NOODSTOP.
"""
import hashlib, subprocess, sys, time
import numpy as np
from basis import *
import handboek as H, onderzoek as O, papier as P, criticus as C, scanner as S, register as Reg, rapport as Rap, validatie as V, modellen as Md, uitvoering as U, leren as Ln
RANGE, TREND = ("A11", "B13", "S05 S02"), ("S01", "S04", "A07", "A08", "A09", "A10", "S05 A07")

class Lab:
    def __init__(s, mt5, db, klok=time.time, log=print, haal=None, meld=lambda t: None):
        s.m = AlleenLezen(mt5); s.db, s.klok, s.log, s.meld = db, klok, log, meld; s.sc = S.Scanner(s.m, db, log, **(dict(haal=haal) if haal else {})); s.ri = P.Risico(db); s.open = [P.Positie(d) for d in lees(db, "open", [])]; s.T = lees(db, "laatste_kwartier", 0); s.bewaard = 0; s.events = {}; s.hyp = {}
    def start(s):
        a = s.m.account_info()
        if a is None or a.trade_mode != s.m.ACCOUNT_TRADE_MODE_DEMO: raise SystemExit("GEWEIGERD: geen demo-account verbonden.")
        s.sc.start(); Reg.laad_geschiedenis(s.db); s.laad_hyp()
    def laad_hyp(s):
        """Welke ideeën doen live mee? Gevalideerde en onbesliste met >= 100 gevallen en winst in ontwikkeling én validatie, plus de 40 verworpen ideeën met het sterkste spoor vóór kosten (alleen schaduw)."""
        s.hyp = {}; rej = []; vs = V.versies(s.db); vast = {i: v["drempels"] for v in vs.values() for i in v["ideeen"]}; s.dr = lees(s.db, "drempels", {}); eerste = next(iter(vs.values()))["drempels"] if vs else s.dr
        s.voorsp = [Md.Voorspeller(n, v["modellen"]) for n, v in vs.items() if v.get("modellen")]
        for i, naam, sp, bron, st, reden, res in s.db.execute("SELECT id, naam, spec, bron, status, reden, resultaat FROM hypothese WHERE bron IN ('lab','handboek')"):
            h = dict(id=i, naam=naam, spec=json.loads(sp), bron=bron, status=st, reden=reden, resultaat=json.loads(res)); n = h["spec"].get("strat", ""); h["type"] = "range" if n.startswith(RANGE) else "trend" if n.startswith(TREND) else ""
            h["dr"] = vast.get(i, eerste)                                  # bevroren drempels, ook voor de schaduwideeën
            if i in vast: s.hyp[i] = h
            elif bron == "lab" and st == REJECTED: rej.append(h)
            elif bron == "lab" and vs: continue                            # niet bevroren = doet niet mee tot er een nieuwe versie is
            elif bron == "lab":
                q = h["resultaat"]
                if st == VALIDATED or ((q.get("n") or 0) >= 100 and min(q["dev"]["n"], q["val"]["n"]) >= 30 and q["dev"]["gem"] > 0 and q["val"]["gem"] > 0): s.hyp[i] = h
            elif h["spec"]["uit"] == "DAG": s.hyp[i] = h
        for h in sorted(rej, key=lambda h: -h["resultaat"].get("bruto_t", 0))[:40]: s.hyp[h["id"]] = h
        s.hb = {(h["spec"]["strat"], h["spec"]["markt"]): h for h in s.hyp.values() if h["bron"] == "handboek"}; s.lab = [h for h in s.hyp.values() if h["bron"] == "lab"]
    def kansen(s, T, M, ctx):
        """Alle signalen op dit gesloten kwartier."""
        uit = []; u = (T % 86400) / 3600; e = M.get("EURUSD"); usd = {int(t) + 900: -(c / p - 1) for t, c, p in zip(e.t[-200:], e.c[-200:], e.pc[-200:])} if e else None
        for m, k in M.items():
            if m not in ctx: continue
            A = ctx[m]["atr"]; i0 = int(np.searchsorted(k.t, T - T % 86400)) if T % 86400 else len(k.t); px = k.c[-1]
            for st, l in H.signalen(k, usd if m in ("XAUUSD", "XAGUSD") else None, vanaf=max(i0 - 1, 1500)).items():
                h = s.hb.get((st, m)) or s.hb_los(st, m)
                uit += [dict(sym=m, h=h, richting=int(x[1]), stop=x[2], doel=x[3], duur=3600, eind=T - T % 86400 + 72000) for x in l if x[0] == T]
            f = ctx[m]["kenmerken"]; dr = None
            for h in s.lab:
                sp = h["spec"]
                if sp["markt"] != m or u not in ((7, 11, 15) if sp["duur"] == 240 else range(6, 19)) or not all(s.waar(f, h["dr"].get(m) or {}, k_, o) for k_, o in sp["als"]): continue
                r = int(O.richting(sp["doe"], np.array([f["r60"] if f["r60"] is not None else 0.]))[0]); uit.append(dict(sym=m, h=h, richting=r, stop=px - r * 3 * A, doel=None, duur=sp["duur"] * 60, eind=T + sp["duur"] * 60))
        for x in uit: x.update(t=T, prijs=float(M[x["sym"]].c[-1]), hyp=x["h"]["id"], id=hashlib.sha256(f"{T}|{x['sym']}|{x['h']['id']}|{x['richting']}".encode()).hexdigest()[:16], event=f"{x['sym']}|{x['richting']}|{T // 3600}")
        return [x for x in uit if x["richting"] * (x["prijs"] - x["stop"]) > 0]
    def hb_los(s, st, m):
        """Handboekregel op een markt zonder historische toets: DATA_MISSING, dus geblokkeerd maar wel gevolgd."""
        sp = dict(soort="handboek", strat=st, markt=m, uit="DAG"); i = Reg.vingerafdruk(sp)
        if not s.db.execute("SELECT 1 FROM hypothese WHERE id=?", (i,)).fetchone(): Reg.leg_vast(s.db, sp, f"{st} {m} DAG", "handboek", DATA_MISSING, "nog geen historische toets op deze markt")
        s.hyp[i] = s.hb[st, m] = dict(id=i, naam=f"{st} {m}", spec=sp, bron="handboek", status=DATA_MISSING, reden="nog geen historische toets op deze markt", resultaat={}, type=""); return s.hyp[i]
    @staticmethod
    def waar(f, dr, k, o):
        v = f.get(k)
        if v is None: return False
        if k == "trend": return v == (1 if o == ">" else -1)
        g = dr.get(f"{k}|{.9 if o == '>' else .1}"); return g is not None and (v > g if o == ">" else v < g)
    def eur(s, sym):
        """(euro per eenheid koersverschil, dollarwaarde per eenheid)"""
        k = lambda x: (s.sc.koers[x][1] + s.sc.koers[x][2]) / 2 if x in s.sc.koers else None; e = k("EURUSD")
        if not e or not k(sym): return None, None
        return (1 / k(sym) / e, 1.) if sym == "USDJPY" else (1 / e, k(sym))
    def beslis(s, kans, ctx, T):
        import collections
        sam = collections.Counter(k["event"] for k in kans)
        for k in kans:
            h = k["h"]; rec = [x[0] for x in s.db.execute("SELECT netto_R FROM papier WHERE hyp=? AND boek='schaduw' AND plan=? AND netto_R IS NOT NULL ORDER BY t_in DESC LIMIT 20", (h["id"], "tijd" if h["bron"] == "lab" else "vast"))]; c = dict(ctx[k["sym"]], samen=sam[k["event"]]); k["zelfde"] = s.events.get(k["event"])
            oord = C.beoordeel(k, h, c, rec); nee = C.blokkades(oord); ev, usd = s.eur(k["sym"]); pf = [p for p in s.open if p.boek == "portefeuille"]
            k["risico"] = s.ri.inzet(); k["eenheden"] = k["risico"] / (abs(k["prijs"] - k["stop"]) * ev) if ev else 0.; k["usd"] = k["richting"] * O.USDKANT[k["sym"]] * (usd or 0) * k["eenheden"]
            nee += ["risico: " + x for x in (s.ri.mag(k, pf, s.sc.koers, s.nu, s.sc.spread_normaal(k["sym"], T), (k["usd"] / k["eenheden"]) if k["eenheden"] else 0.) if ev else ["wisselkoers ontbreekt"])]; besluit = "AFGEWEZEN" if nee else "GEACCEPTEERD"
            if s.db.execute("INSERT OR IGNORE INTO kans VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (k["id"], T, k["sym"], h["id"], k["richting"], k["stop"], k["doel"], k["duur"], k["event"], besluit, json.dumps(nee, ensure_ascii=False), json.dumps(oord, ensure_ascii=False), dagvan(T))).rowcount == 0: continue
            for pl in P.PLANNEN: s.open.append(P.Positie.nieuw(k, "schaduw", pl, min(k["eind"], T + k["duur"]) if pl == "tijd" else k["eind"]))
            if not nee:
                pl = "tijd" if h["bron"] == "lab" else "vast"; p = P.Positie.nieuw(k, "portefeuille", pl, k["eind"]); p.usd = k["usd"]; p.eenheden = k["eenheden"]; s.open.append(p); s.ri.n += 1; s.events[k["event"]] = h["naam"]; s.log(f"PAPIER {'koop' if k['richting'] == 1 else 'verkoop'} {k['sym']} — {h['naam']}")
        s.db.commit()
    def nieuwstijden(s):
        """Geplande zware nieuwsmomenten per land uit de eigen kalender; None als de kalender ontbreekt of te oud is."""
        if s.sc.kal is None: return None
        uit = {}
        for l, t in s.db.execute("SELECT land, t FROM kalender WHERE impact='High' ORDER BY t"): uit.setdefault(l, []).append(t)
        return {l: np.array(t, float) for l, t in uit.items()}
    def verwerk(s, sym):
        t, b, a = s.sc.koers[sym]; blijft = []
        for p in s.open:
            if p.sym != sym or not p.tik(t, b, a): blijft.append(p); continue
            mis = p.dicht.startswith("GEMIST"); e = s.ri.boek(p, t) if p.boek == "portefeuille" and not mis else None; n = None if mis else p.netto
            s.db.execute("INSERT OR REPLACE INTO papier VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (p.kans, p.boek, p.plan, p.sym, p.hyp, p.r, p.t_in, t, p.p_in, None if mis else p.p_uit, p.eenheden, p.risico, None if mis else p.bruto, None if mis else p.bruto - p.netto, n, e, p.dicht, p.mfe, p.mae, dagvan(p.t_sig)))
        s.open = blijft
    def stap(s):
        """Eén ronde. Fouten stoppen het lab niet, maar te veel op rij geeft een noodstop."""
        s.nu = s.klok(); nieuw = s.sc.koersen(s.nu)
        for n in nieuw: s.verwerk(n)
        pf = [p for p in s.open if p.boek == "portefeuille"]; s.ri.nieuwe_dag(dagvan(s.nu)); s.ri.bewaak(pf, s.sc.koers)
        if s.ri.nood and pf:
            for p in pf: p.eind = 0
        vers = [x for x in S.HANDEL if x in s.sc.koers and s.nu - s.sc.koers[x][0] < 120]; T = int(max((s.sc.koers[x][0] for x in vers), default=0) // 900 * 900)
        if T > s.T and vers:
            M = {}
            for x in vers:
                k = s.sc.candles(x, T)
                if k is not None and k.t[-1] == T - 900: M[x] = k
            if len(M) < len(vers) and s.nu - T < 20: return False            # laatste candle nog onderweg
            s.T = T; zet(s.db, "laatste_kwartier", T)
            if T % 86400 < 900: s.events = {}
            ctx = s.sc.scan(T, M); s.beslis(s.kansen(T, M, ctx), ctx, T); [v.doe(s.db, T, M, lambda m: None if m not in ctx else 1e4 * (1.2 * ctx[m]["spread"] / M[m].c[-1]) + U.COMMISSIE_BP, s.nieuwstijden()) for v in s.voorsp]
        if s.nu - s.bewaard > 60: s.bewaard = s.nu; zet(s.db, "open", [p.__dict__ for p in s.open]); s.ri.bewaar(); zet(s.db, "hartslag", s.nu)
        s.ri.fouten = 0; return True

def onderzoek_los(log):
    """Nachtelijk werk in een apart proces, zodat de scanner blijft lopen."""
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), "onderzoek"], cwd=ROOT, stdout=open(os.path.join(HERE, "onderzoek.log"), "a", encoding="utf-8"), stderr=subprocess.STDOUT)
def doe_onderzoek():
    import MetaTrader5 as mt5, kluis
    db = verbind(); m = AlleenLezen(mt5); print(nu_iso(), "onderzoek gestart")
    if m.initialize():
        sc = S.Scanner(m, db); sc.start(); print("spreadhistorie:", sc.historische_spreads(), "| kostenmodel:", bool(U.maak_kostenmodel(db)))
        if os.path.exists(kluis.DB): k = kluis.verbind(); print("nieuwe candles:", kluis.koersen(k, m, symbolen=S.HANDEL, tfs={"M5": "TIMEFRAME_M5"}, max_s=900)); k.close()
    bron = kluis.DB if os.path.exists(kluis.DB) else os.path.join(ROOT, "data_m5"); Reg.laad_geschiedenis(db); M = O.laad_markten(bron); vs = V.versies(db); print("oordeel op de toekomsttest:", Rap.herbeoordeel(db)); print("filters gemeten:", Ln.meet(db)); zet(db, "geleerd", Ln.leer(db))
    if vs: zet(db, "onderzoek_klaar", time.time()); print(nu_iso(), "onderzoek klaar. Geen nieuwe ideeën: eerst de bevroren test."); return                    # 01-01-2027: kwaliteit boven aantallen
    b = O.Bank(M); n = 1500; R = O.ronde(db, b, n, int(time.time() // 86400))
    mist = [x for x in M if not db.execute("SELECT 1 FROM hypothese WHERE bron='handboek' AND status<>? AND spec LIKE ?", (DATA_MISSING, f'%"markt": "{x}"%')).fetchone()]
    if mist: print("handboek testen op", mist); H.main(bron, os.path.join(HERE, "handboek_uit")); print("handboektoetsen toegevoegd:", Reg.laad_handboek(db, os.path.join(HERE, "handboek_uit", "handboek_resultaat.json")))
    zet(db, "drempels", {x: {f"{k}|{w}": (None if not np.isfinite(v) else float(v)) for (k, w), v in y["nu"].items()} for x, y in b.X.items()}); zet(db, "onderzoek_tot", b.tot); print("status:", {s: sum(r["status"] == s for *_, r in R) for s in (REJECTED, INCONCLUSIVE)})
    if datetime.now().weekday() == 5 or not db.execute("SELECT 1 FROM ontdekking WHERE soort='voorlopers'").fetchone():
        try: v = O.voorlopers(b); db.execute("INSERT INTO ontdekking VALUES(?,?,?,?)", (nu_iso(), "voorlopers", "Wat ging vooraf aan grote bewegingen", json.dumps(v))); db.commit()
        except Exception as e: print(f"voorlopers mislukt: {type(e).__name__}: {e}")
    zet(db, "onderzoek_klaar", time.time()); print(nu_iso(), "onderzoek klaar")
def hoofd():
    import logging, MetaTrader5 as mt5
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=[logging.StreamHandler(), logging.FileHandler(os.path.join(HERE, "lab.log"), encoding="utf-8")]); log = logging.getLogger("lab").info; db = verbind()
    if not mt5.initialize(): raise SystemExit(f"MT5 niet bereikbaar: {mt5.last_error()} — open MetaTrader 5 en probeer opnieuw.")
    try: from notify import Notifier; meld = Notifier(listen=False)
    except Exception as e: meld = lambda t: None; log(f"geen Telegram: {e}")
    oud = time.time() - (lees(db, "hartslag") or 0)
    if oud < 90: raise SystemExit(f"Harvey Lab draait al in een ander venster (laatste teken {oud:.0f} s geleden). Net gesloten? Wacht anderhalve minuut en start opnieuw.")
    p = os.path.join(HERE, "modellen_v1.json")
    if not V.versies(db) and lees(db, "drempels"):
        ids = [i for i, rs in db.execute("SELECT id, resultaat FROM hypothese WHERE bron='lab' AND status='INCONCLUSIVE'") for q in [json.loads(rs)] if q.get("eind") and q["n"] >= 100]; v = V.bevries(db, "v1", ids, dict(modellen=json.load(open(p)) if os.path.exists(p) else None)); log(f"Versie v1 bevroren: {len(v['ideeen'])} ideeën, modellen: {bool(v.get('modellen'))}")
    lab = Lab(mt5, db, log=log, meld=meld); lab.start(); lab.sc.kosten = lees(db, "kostenmodel") or U.maak_kostenmodel(db); log(f"Harvey Lab gestart. Alleen lezen, geen orders. {len(lab.hyp)} ideeën live, virtueel saldo €{lab.ri.saldo:.2f}"); job = None if lees(db, "drempels") else onderzoek_los(log); laatst = None
    if job: log("Eerste onderzoek loopt op de achtergrond; handboekregels worden al gevolgd.")
    while True:
        try: lab.stap()
        except KeyboardInterrupt: break
        except Exception as e: lab.ri.fouten += 1; log(f"fout {lab.ri.fouten}: {type(e).__name__}: {e}"); db.rollback()
        try:
            if job and job.poll() is not None: log(f"onderzoek klaar (code {job.returncode})"); job = None; lab.laad_hyp(); lab.sc.kosten = lees(db, "kostenmodel")
            nu = time.time(); d = dagvan(nu); lab.sc.extern(nu)
            if nu % 86400 > 75600 and lees(db, "rapport_dag") != d and job is None:
                if db.execute("SELECT 1 FROM kans WHERE dag=?", (d,)).fetchone(): db.execute("INSERT OR REPLACE INTO dag VALUES(?,?,?,?)", (d, lab.ri.dagstart, lab.ri.saldo, lab.ri.blok)); p, t = Rap.maak(db, d); meld(Rap.kort(t)); log("rapport: " + p)
                zet(db, "rapport_dag", d); job = onderzoek_los(log)
        except KeyboardInterrupt: break
        except Exception as e: log(f"nevenwerk: {type(e).__name__}: {e}")
        time.sleep(2 if any(time.time() - q[0] < 600 for q in lab.sc.koers.values()) else 30)
    zet(db, "open", [p.__dict__ for p in lab.open]); lab.ri.bewaar(); log("Harvey Lab gestopt.")
if __name__ == "__main__": doe_onderzoek() if sys.argv[1:] == ["onderzoek"] else hoofd()
