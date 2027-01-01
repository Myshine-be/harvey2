"""Bevroren toekomsttest met vaste evaluatiemomenten.

VOORAF VASTGELEGD (01-01-2027):
  versie      een bevroren set: ideeën, drempels, modellen en de vingerafdruk van de code. Wordt nooit gewijzigd. Nieuwe ideeën krijgen een nieuwe versie.
  momenten    30, 60, 120, 250 en 500 afgeronde papertrades per idee. Elk moment wordt ÉÉN keer bekeken en daarna vastgelegd.
  30 trades   alleen een eerste evaluatie: kan verwerpen, nooit valideren
  kansfout    5% voor de hele versie samen, verdeeld over de momenten (5%, 15%, 30%, 50%) en met Holm over alle bevroren ideeën
  VALIDATED   alleen als alles klopt: Holm < 0,05; ondergrens van de blokbootstrap (handelsdagen, blokken van 5) > 0; winst bij 1,5x kosten;
              winst zonder de beste 5%; positief in minstens 2/3 van de marktregimes; Monte Carlo-verlieskans < 10%; niet minder dan 20 handelsdagen
  VALIDATED zet niets aan. Het lab kan geen orders sturen; over een demofase beslist Mo.
"""
import hashlib, math, sys
import numpy as np, pandas as pd
from basis import *
import handboek as H, onderzoek as O, register as Reg
MOMENTEN = (30, 60, 120, 250, 500); DEEL = {60: .05, 120: .15, 250: .30, 500: .50}; MIN_DAGEN = 20
SCHEMA2 = """
CREATE TABLE IF NOT EXISTS versie(naam TEXT PRIMARY KEY, t REAL, hash TEXT, inhoud TEXT);
CREATE TABLE IF NOT EXISTS evaluatie(versie TEXT, hyp TEXT, moment INTEGER, t REAL, resultaat TEXT, besluit TEXT, PRIMARY KEY(versie, hyp, moment));
"""
CODE = ("basis.py", "onderzoek.py", "papier.py", "criticus.py", "harvey_lab.py", "modellen.py", "validatie.py", "../research/handboek.py")
def codehash(): h = hashlib.sha256(); [h.update(open(os.path.join(HERE_CODE, f), "rb").read().replace(b"\r\n", b"\n")) for f in CODE]; return h.hexdigest()[:16]
HERE_CODE = os.path.dirname(os.path.abspath(__file__))
def klaar(db): db.executescript(SCHEMA2)
def bevries(db, naam, ids, extra=None, t=None):
    """Legt een versie voor altijd vast. Bestaat de naam al, dan gebeurt er niets."""
    klaar(db); r = db.execute("SELECT inhoud FROM versie WHERE naam=?", (naam,)).fetchone()
    if r: return json.loads(r[0])
    al = {i for (x,) in db.execute("SELECT inhoud FROM versie") for i in json.loads(x)["ideeen"]}; dr = lees(db, "drempels", {}); inh = dict(ideeen={}, drempels=dr, code=codehash(), instellingen=dict(momenten=MOMENTEN, deel=DEEL), **(extra or {}))
    for i in ids:
        if i in al: continue
        n, sp, rd, rs = db.execute("SELECT naam, spec, reden, resultaat FROM hypothese WHERE id=?", (i,)).fetchone(); inh["ideeen"][i] = dict(naam=n, spec=json.loads(sp), reden=rd, resultaat=json.loads(rs))
    tekst = json.dumps(inh, sort_keys=True); db.execute("INSERT INTO versie VALUES(?,?,?,?)", (naam, t or time.time(), hashlib.sha256(tekst.encode()).hexdigest(), tekst)); db.commit(); return json.loads(tekst)
def versies(db):
    """Alle versies; weigert een versie waarvan de inhoud niet meer bij de vingerafdruk past."""
    klaar(db); uit = {}
    for n, t, h, x in db.execute("SELECT naam, t, hash, inhoud FROM versie ORDER BY t"):
        if hashlib.sha256(x.encode()).hexdigest() != h: raise RuntimeError(f"versie {n} is gewijzigd na het bevriezen")
        uit[n] = dict(t=t, **json.loads(x))
    return uit

def t_staart(t, df):
    """P(T > t) van de t-verdeling, door numeriek te integreren (geen scipy nodig)."""
    if t <= 0: return 1. - t_staart(-t, df) if t < 0 else .5
    u = (np.arange(1000) + .5) / 1000; x = t + u / (1 - u); c = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi); return float(min(.5, (c * (1 + x * x / df) ** (-(df + 1) / 2) / (1 - u) ** 2).mean()))
def p_daggroepen(net, dag):
    """Eenzijdige p-waarde op dagtotalen. Samenhang tussen opeenvolgende dagen (Newey-West, 5 dagen) kan de onzekerheid alleen vergroten, nooit
    verkleinen, en het aantal vrijheidsgraden is voorzichtig gekozen (een derde van de dagen). Getoetst in tests/test_fase2.py op waardeloze ideeën."""
    x = pd.Series(net).groupby(dag).sum().values; n = len(x)
    if n < 9: return 1., 1.
    e = x - x.mean(); g0 = (e @ e) / n; v = g0
    for l in range(1, 6): v += 2 * (1 - l / 6) * (e[l:] @ e[:-l]) / n
    v = max(v, g0)
    if v <= 0: return 1., 1.
    return t_staart(x.mean() / math.sqrt(v / (n - 1)), max(n // 3, 3)), v / g0
def oordeel(tr, alfa=.05):
    """tr: kolommen netto, kosten, dag, regime. Alle controles behalve Holm."""
    from modellen import blok_bootstrap
    x = tr.netto.values; d = tr.dag.values; lo, hi = blok_bootstrap(lambda i: x[i].mean(), d, 1000); p, vif = p_daggroepen(x, d); top = np.sort(x)[:-max(1, math.ceil(.05 * len(x)))]; rg = tr.groupby("regime").netto.agg(["mean", "size"]); rg = rg[rg["size"] >= 10]; mc = O.monte_carlo(x, d, blokken=(5,))[5]
    # gelijktijdige trades tellen niet als onafhankelijk: effectief aantal uit de spreiding van dagtotalen
    s = pd.Series(x).groupby(d).sum(); eff = float(min(len(x), len(x) * x.var(ddof=1) * 1. / max(s.var(ddof=1) * len(s) / len(x), 1e-12))) if len(s) > 2 and len(x) > 2 else 0.
    return dict(n=len(x), dagen=int(len(s)), gem=float(x.mean()), lo=lo, hi=hi, p=float(p), samenhang=float(vif), effectief_n=round(eff, 1), stress=float((x - .5 * tr.kosten.values).mean()), zonder_top=float(top.mean()) if len(top) else 0., regimes={k: [round(float(a), 3), int(b)] for k, a, b in zip(rg.index, rg["mean"], rg["size"])}, regime_deel=float((rg["mean"] > 0).mean()) if len(rg) else 0., mc_verlies=mc["kans_verlies"], mc_terugval95=mc["terugval_95"])
def trades(db, hyp, na, plan="tijd"):
    r = db.execute("SELECT p.netto_R, p.kosten_R, p.dag, s.regime, p.t_in FROM papier p JOIN kans k ON k.id=p.kans LEFT JOIN scan s ON s.t=k.t AND s.sym=k.sym WHERE p.hyp=? AND p.boek='schaduw' AND p.plan=? AND p.netto_R IS NOT NULL AND p.t_in>? ORDER BY p.t_in, p.kans", (hyp, plan, na)).fetchall()
    def rg(x): x = json.loads(x) if x else {}; return f"{x.get('richting', 'onbekend')}/{x.get('volatiliteit') or 'onbekend'}"
    return pd.DataFrame([(a, b, c, rg(d)) for a, b, c, d, _ in r], columns=["netto", "kosten", "dag", "regime"])
def evalueer(db, log=print):
    """Bekijkt uitsluitend nog niet bekeken momenten. Gebruikt precies de eerste N trades, nooit 'tot nu toe'."""
    uit = []
    for vn, v in versies(db).items():
        K = len(v["ideeen"]); nieuw = []
        for i, h in v["ideeen"].items():
            st = db.execute("SELECT status FROM hypothese WHERE id=?", (i,)).fetchone()
            if st and st[0] in (REJECTED, VALIDATED): continue
            tr = trades(db, i, v["t"])
            for m in MOMENTEN:
                if len(tr) < m or db.execute("SELECT 1 FROM evaluatie WHERE versie=? AND hyp=? AND moment=?", (vn, i, m)).fetchone(): continue
                r = oordeel(tr.iloc[:m]); r["p_moment"] = 1. if m not in DEEL else min(1., r["p"] / DEEL[m]); nieuw.append((i, h, m, r))
        if not nieuw: continue
        best = {i: 1. for i in v["ideeen"]}
        for i, rs in db.execute("SELECT hyp, resultaat FROM evaluatie WHERE versie=?", (vn,)): best[i] = min(best.get(i, 1.), json.loads(rs)["p_moment"])
        for i, h, m, r in nieuw: best[i] = min(best[i], r["p_moment"])
        ks = list(best); ph = dict(zip(ks, H.holm(np.array([best[k] for k in ks]))))
        for i, h, m, r in nieuw:
            r["holm"], r["ideeen_in_versie"] = float(ph[i]) if r["p_moment"] <= best[i] else 1., K; eis = dict(holm=r["holm"] < .05, ondergrens=r["lo"] > 0, kosten=r["stress"] > 0, geluk=r["zonder_top"] > 0, regimes=r["regime_deel"] >= 2 / 3, monte_carlo=r["mc_verlies"] < .10, dagen=r["dagen"] >= MIN_DAGEN)
            r["eisen"] = eis; b = REJECTED if r["hi"] < 0 else VALIDATED if m > 30 and all(eis.values()) else "NIET BEWEZEN" if m == MOMENTEN[-1] else "VERDER"
            db.execute("INSERT INTO evaluatie VALUES(?,?,?,?,?,?)", (vn, i, m, time.time(), json.dumps(r), b)); tekst = f"toekomsttest {vn}, {m} trades: {r['gem']:+.2f}R [{r['lo']:+.2f}, {r['hi']:+.2f}], Holm {r['holm']:.2f}, {sum(eis.values())}/{len(eis)} eisen"
            if b in (REJECTED, VALIDATED): Reg.leg_vast(db, h["spec"], h["naam"], "lab", b, tekst, h["resultaat"], lees(db, "onderzoek_tot"))
            uit.append((h["naam"], m, b)); log(f"{h['naam']}: {b} ({tekst})")
        db.commit()
    return uit
def dichtstbij(db, n=3):
    """Welke ideeën staan het dichtst bij validatie? Op basis van vastgelegde evaluaties; anders het aantal trades tot het eerste moment."""
    uit = []
    for vn, v in versies(db).items():
        for i, h in v["ideeen"].items():
            e = db.execute("SELECT moment, resultaat, besluit FROM evaluatie WHERE versie=? AND hyp=? ORDER BY moment DESC LIMIT 1", (vn, i)).fetchone(); k = db.execute("SELECT COUNT(*) FROM papier WHERE hyp=? AND boek='schaduw' AND plan='tijd' AND netto_R IS NOT NULL AND t_in>?", (i, v["t"])).fetchone()[0]
            if e and e[2] == REJECTED: continue
            r = json.loads(e[1]) if e else {}; volg = next((m for m in MOMENTEN if m > (e[0] if e else 0)), None); uit.append((sum(r.get("eisen", {}).values()), k, h["naam"], vn, k, volg, r))
    return sorted(uit, key=lambda x: (-x[0], -x[1]))[:n]
