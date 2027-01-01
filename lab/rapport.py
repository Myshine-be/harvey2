"""Dagelijks onderzoeksrapport uit de database, en het eerlijke eindoordeel over hypothesen op basis van latere papertrades."""
import json, math
from basis import *
import register as Reg
STD = "CASE WHEN k.hyp IN (SELECT id FROM hypothese WHERE bron='lab') THEN 'tijd' ELSE 'vast' END"
def _ci(x):
    n = len(x); g = sum(x) / n if n else 0.; sd = (sum((v - g) ** 2 for v in x) / (n - 1)) ** .5 if n > 1 else 0.; return g, g - 1.96 * sd / n ** .5 if n else 0., g + 1.96 * sd / n ** .5 if n else 0.
def herbeoordeel(db):
    """Alleen hier kan iets VALIDATED worden: een kandidaat met >= 30 papertrades van NA zijn oordeel en een interval volledig boven nul."""
    uit = []
    for i, naam, spec, res, t0, tot in db.execute("SELECT id, naam, spec, resultaat, t_oordeel, data_tot FROM hypothese WHERE fase='toekomsttest'").fetchall():
        x = [r[0] for r in db.execute("SELECT p.netto_R FROM papier p WHERE p.hyp=? AND p.boek='schaduw' AND p.plan='tijd' AND p.netto_R IS NOT NULL AND p.t_in>? ORDER BY p.t_in", (i, max(tot or 0, datetime.fromisoformat(t0).replace(tzinfo=timezone.utc).timestamp())))]
        if len(x) < 30: continue
        g, lo, hi = _ci(x); st = VALIDATED if lo > 0 else REJECTED if hi < 0 or g <= 0 else None
        if st: Reg.leg_vast(db, json.loads(spec), naam, "lab", st, f"{len(x)} toekomstige papertrades: {g:+.2f}R [{lo:+.2f}, {hi:+.2f}]", json.loads(res), tot, fase=""); uit.append((naam, st))
    db.commit(); return uit
def maak(db, dag, map_=None):
    q = lambda s, *a: db.execute(s, a).fetchall(); K = q("SELECT besluit, COUNT(*) FROM kans WHERE dag=? GROUP BY besluit", dag); K = dict(K); tot = sum(K.values()); r = [f"# Harvey Lab: {dag}", "", "Alles is virtueel. Er zijn geen orders naar de broker gegaan.", ""]
    S = q(f"SELECT k.besluit, p.netto_R, p.sym, s.sessie, s.regime, k.hyp, p.bruto_R, p.kosten_R FROM papier p JOIN kans k ON k.id=p.kans LEFT JOIN scan s ON s.t=k.t AND s.sym=k.sym WHERE p.dag=? AND p.boek='schaduw' AND p.netto_R IS NOT NULL AND p.plan={STD}", dag)
    P = q("SELECT eur, netto_R, sym, uitgang, hyp FROM papier WHERE dag=? AND boek='portefeuille' AND netto_R IS NOT NULL", dag); af = [x for x in S if x[0] != "GEACCEPTEERD"]; mis = [x[1] for x in af if x[1] > 0]; ver = [x[1] for x in af if x[1] <= 0]
    scans = q("SELECT COUNT(*) FROM scan WHERE t>=? AND t<?", *(lambda t: (t, t + 86400))(datetime.fromisoformat(dag).replace(tzinfo=timezone.utc).timestamp()))[0][0]
    d = (q("SELECT start, eind, geblokkeerd FROM dag WHERE dag=?", dag) or [(None,) * 3])[0]; gem = lambda x: sum(x) / len(x) if x else 0.
    r += ["## Kort", "", f"- Marktscans: {scans}", f"- Kansen gevonden: {tot}", f"- Geaccepteerd: {K.get('GEACCEPTEERD', 0)}, afgewezen: {tot - K.get('GEACCEPTEERD', 0)}", f"- Virtuele portefeuille: {len(P)} trades, {'+' if sum(x[0] for x in P) >= 0 else '−'}€{abs(sum(x[0] for x in P)):.2f}" + (f" (begin €{d[0]:.2f}, eind €{d[1]:.2f})" if d[0] else "") + (f". Geblokkeerd: {d[2]}" if d[2] else ""),
          f"- Gemiste winst: {len(mis)} afgewezen kansen hadden gewonnen, samen {sum(mis):+.1f}R", f"- Vermeden verlies: {len(ver)} afgewezen kansen hadden verloren, samen {sum(ver):+.1f}R", f"- Alle kansen samen: {gem([x[6] for x in S]):+.3f}R vóór kosten, {gem([x[1] for x in S]):+.3f}R na kosten per trade", ""]
    r += ["## Waarom afgewezen", ""]; T = {}
    for (x,) in q("SELECT redenen FROM kans WHERE dag=? AND besluit<>'GEACCEPTEERD'", dag):
        for z in json.loads(x): z = z.split(" — ")[0]; T[z] = T.get(z, 0) + 1
    r += [f"- {n}× {z}" for z, n in sorted(T.items(), key=lambda x: -x[1])[:10]] or ["- Geen"]; G = {}
    for x in S:
        rg = json.loads(x[4]) if x[4] else {}
        for g in (f"markt {x[2]}", f"sessie {x[3]}", f"richting {rg.get('richting')}", f"volatiliteit {rg.get('volatiliteit')}"): G.setdefault(g, []).append(x[1])
    G = sorted(((gem(v), len(v), g) for g, v in G.items() if len(v) >= 5), reverse=True); r += ["", "## Beste en slechtste omstandigheden", ""] + ([f"- {g}: {m:+.2f}R per trade ({n})" for m, n, g in (G if len(G) <= 6 else G[:3] + G[-3:])] or ["- Nog te weinig trades"])
    if G: r += ["", "Eén dag bewijst niets; dit zijn waarnemingen."]
    B = {p: [x[0] for x in q("SELECT netto_R FROM papier WHERE dag=? AND boek='schaduw' AND plan=? AND netto_R IS NOT NULL", dag, p)] for p in ("vast", "helft", "trailing", "tijd")}; r += ["", "## Welke manier van winst nemen werkte vandaag?", ""] + [f"- {n}: {gem(B[p]):+.3f}R per trade ({len(B[p])})" for p, n in (("vast", "vast doel op 2R"), ("helft", "helft op 1R, rest op 2R"), ("trailing", "meelopende stop"), ("tijd", "sluiten op tijd")) if B[p]]
    V = q("SELECT h.naam, h.resultaat, AVG(p.netto_R), COUNT(*) FROM papier p JOIN hypothese h ON h.id=p.hyp WHERE p.boek='schaduw' AND p.plan='tijd' AND h.bron='lab' AND p.netto_R IS NOT NULL GROUP BY p.hyp HAVING COUNT(*)>=5 ORDER BY 3 DESC LIMIT 5")
    r += ["", "## Voorspelling tegenover werkelijkheid", ""] + ([f"- {a}: verwacht {json.loads(b).get('netto') or 0:+.2f} bp, papier {c:+.2f}R ({n} trades)" for a, b, c, n in V] or ["- Nog te weinig papertrades"]); O = q("SELECT naam, status, reden FROM hypothese WHERE substr(t_oordeel,1,10)=? AND bron='lab'", dag); nr = [x for x in O if x[1] == REJECTED]
    r += ["", "## Ontdekkingen", ""] + ([f"- {a} ({c})" for a, b, c in O if b != REJECTED and "te weinig" not in c][:8] or ["- Geen nieuwe"]); r += ["", "## Mislukte ideeën", "", f"- {len(nr)} ideeën getest en verworpen" + (", bijvoorbeeld:" if nr else "")] + [f"- {a}: {c}" for a, b, c in nr[:5]]
    r += ["", "## Ontbrekende gegevens", ""] + ([f"- {a}: {b}" for a, b in q("SELECT naam, uitleg FROM bronstatus WHERE status=?", DATA_MISSING)] or ["- Niets"]); st = dict(q("SELECT status, COUNT(*) FROM hypothese GROUP BY status")); kd = q("SELECT naam FROM hypothese WHERE fase='toekomsttest'")
    r += ["", "## Nog te testen", ""] + ([f"- Wacht op 30 toekomstige trades: {a}" for a, in kd[:5]] or ["- Geen kandidaat die wacht op de toekomsttest"]) + [f"- {st.get(DATA_MISSING, 0)} ideeën wachten op data", "", "## Register", "", f"- {st.get(VALIDATED, 0)} gevalideerd, {st.get(INCONCLUSIVE, 0)} onbeslist, {st.get(REJECTED, 0)} verworpen, {st.get(DATA_MISSING, 0)} zonder data"]
    t = "\n".join(r) + "\n"; map_ = map_ or os.path.join(HERE, "rapporten"); os.makedirs(map_, exist_ok=True); p = os.path.join(map_, f"{dag}.md"); open(p, "w", encoding="utf-8").write(t); return p, t
def kort(t): a = t.split("## Kort")[1].split("##")[0].strip(); return "🧪 " + t.split("\n")[0][2:] + "\n" + a
