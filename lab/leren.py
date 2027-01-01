"""De lerende criticus: vergelijkt goede en foute beslissingen en stelt filters voor. Een filter werkt NOOIT mee; het wordt apart gemeten op beslissingen van na zijn ontdekking."""
import math
import numpy as np, pandas as pd
from basis import *
import onderzoek as O, register as Reg
SOORT = {("GEACCEPTEERD", True): "goed geaccepteerd", ("GEACCEPTEERD", False): "verlies na acceptatie", ("AFGEWEZEN", False): "terecht afgewezen", ("AFGEWEZEN", True): "gemiste winst"}
MIN_N, MIN_DAGEN = 300, 20
SCHEMA3 = """CREATE TABLE IF NOT EXISTS filterproef(id TEXT PRIMARY KEY, t REAL, regel TEXT, groep TEXT, gevonden TEXT, stand TEXT, status TEXT);"""
def beslissingen(db, na=0.):
    r = db.execute("""SELECT k.t, k.sym, k.besluit, k.redenen, p.netto_R, p.kosten_R, s.kenmerken, s.regime, s.sessie, k.dag, h.bron FROM kans k JOIN hypothese h ON h.id=k.hyp JOIN papier p ON p.kans=k.id AND p.boek='schaduw' AND p.plan=CASE WHEN h.bron='lab' THEN 'tijd' ELSE 'vast' END
        JOIN scan s ON s.t=k.t AND s.sym=k.sym WHERE p.netto_R IS NOT NULL AND k.t>?""", (na,)).fetchall(); uit = []
    for t, sym, b, rd, n, ko, f, rg, se, dag, br in r: rg = json.loads(rg); uit.append(dict(t=t, sym=sym, besluit=b, redenen=json.loads(rd), netto=n, kosten=ko, dag=dag, sessie=se, soort=SOORT[b, n > 0], richting=rg.get("richting"), volatiliteit=rg.get("volatiliteit"), liquiditeit=rg.get("liquiditeit"), bron=br, **{k: v for k, v in json.loads(f).items()}))
    return pd.DataFrame(uit)
def eigenschappen(D):
    """Alle te vergelijken eigenschappen als ja/nee-regels. Grenzen zijn vast, niet gekozen op de uitkomst."""
    R = {}
    for k in ("sym", "sessie", "richting", "volatiliteit", "liquiditeit"):
        for v in D[k].dropna().unique(): R[k, "=", str(v)] = (D[k].astype(str) == str(v)).values
    for k, g in (("vol", (.7, 1.5)), ("compressie", (.6, 1.6)), ("volume", (.6, 1.6)), ("dagpositie", (.2, .8)), ("spread", (.8, 1.3))):
        if k in D: x = pd.to_numeric(D[k]).values; R[k, "<", g[0]], R[k, ">", g[1]] = x < g[0], x > g[1]
    R["kosten", ">", .15] = D.kosten.values > .15; return R
def pas(D, regel): return eigenschappen(D).get((regel[0], regel[1], regel[2] if isinstance(regel[2], str) else float(regel[2])), np.zeros(len(D), bool))
def verschil(x, g, dag):
    """Gemiddeld verschil tussen wel en niet, met dag als onafhankelijke eenheid."""
    a, b = x[g], x[~g]
    if min(len(a), len(b)) < 50: return None
    e = np.where(g, (x - a.mean()) / len(a), -(x - b.mean()) / len(b)); s = pd.Series(e).groupby(dag).sum().values; se = math.sqrt((s ** 2).sum()); return float(a.mean() - b.mean()), float((a.mean() - b.mean()) / se) if se else 0., int(len(a)), float(a.mean())
def leer(db, log=print):
    """Zoekt eigenschappen die terugkomen bij foute beslissingen (Benjamini-Hochberg 5%) en zet ze als voorstel in de onderzoeksomgeving."""
    db.executescript(SCHEMA3); D = beslissingen(db); uit = dict(n=len(D), soorten=D.soort.value_counts().to_dict() if len(D) else {}, redenen=[], nieuw=[])
    if not len(D): return uit
    for r in sorted({x.split(" — ")[0] for l in D.redenen for x in l}):
        g = np.array([any(x.startswith(r) for x in l) for l in D.redenen]); al = np.array([len(l) > 0 and all(x.startswith(r) for x in l) for l in D.redenen]); uit["redenen"].append(dict(reden=r, n=int(g.sum()), netto=float(D.netto[g].mean()), alleen_deze=int(al.sum()), alleen_netto=float(D.netto[al].mean()) if al.any() else None))
    if len(D) < MIN_N or D.dag.nunique() < MIN_DAGEN: uit["wacht"] = f"{len(D)} beslissingen op {D.dag.nunique()} dagen; pas vanaf {MIN_N} op {MIN_DAGEN} dagen zoekt hij verbanden"; return uit
    T = []
    for groep in ("GEACCEPTEERD", "AFGEWEZEN"):
        d = D[D.besluit == groep].reset_index(drop=True)
        for k, g in eigenschappen(d).items():
            v = verschil(d.netto.values, g, d.dag.values)
            if v: T.append((groep, k, v, math.erfc(abs(v[1]) / 2 ** .5)))
    T.sort(key=lambda x: x[3]); m = len(T); ok = max((i + 1 for i, x in enumerate(T) if x[3] <= .05 * (i + 1) / m), default=0); t = time.time()
    for groep, k, v, p in T[:ok]:
        nut = (groep == "GEACCEPTEERD" and v[3] < 0 and v[1] < 0) or (groep == "AFGEWEZEN" and v[3] > 0 and v[1] > 0); i = Reg.vingerafdruk(dict(filter=list(k), groep=groep))
        if nut and not db.execute("SELECT 1 FROM filterproef WHERE id=?", (i,)).fetchone(): db.execute("INSERT INTO filterproef VALUES(?,?,?,?,?,?,?)", (i, t, json.dumps(list(k)), groep, json.dumps(dict(verschil=v[0], t=v[1], n=v[2], gem=v[3], p=p, getest=m)), "{}", "ONDERZOEK")); uit["nieuw"].append(f"{groep.lower()}: {' '.join(map(str, k))} ({v[3]:+.2f}R, {v[2]} gevallen)")
    db.commit(); return uit
def meet(db):
    """Meet elk voorgesteld filter alleen op beslissingen van NA het voorstel."""
    db.executescript(SCHEMA3); uit = []
    for i, t, r, g, in db.execute("SELECT id, t, regel, groep FROM filterproef").fetchall():
        D = beslissingen(db, t); D = D[D.besluit == g].reset_index(drop=True) if len(D) else D
        if not len(D): continue
        v = verschil(D.netto.values, pas(D, json.loads(r)), D.dag.values)
        if v: db.execute("UPDATE filterproef SET stand=? WHERE id=?", (json.dumps(dict(verschil=v[0], t=v[1], n=v[2], gem=v[3])), i)); uit.append((r, g, v))
    db.commit(); return uit
