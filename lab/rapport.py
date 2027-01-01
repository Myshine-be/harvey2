"""Dagelijks onderzoeksrapport uit de database, en het eerlijke eindoordeel over hypothesen op basis van latere papertrades."""
import json, math
from basis import *
import register as Reg
STD = "CASE WHEN k.hyp IN (SELECT id FROM hypothese WHERE bron='lab') THEN 'tijd' ELSE 'vast' END"
def _ci(x):
    n = len(x); g = sum(x) / n if n else 0.; sd = (sum((v - g) ** 2 for v in x) / (n - 1)) ** .5 if n > 1 else 0.; return g, g - 1.96 * sd / n ** .5 if n else 0., g + 1.96 * sd / n ** .5 if n else 0.
def herbeoordeel(db, log=print):
    """Alleen de bevroren toekomsttest kan iets VALIDATED maken: zie validatie.py."""
    import validatie; return validatie.evalueer(db, log)
def _oud(db):
    """Fase 1 (niet meer gebruikt): 30 trades en een 95%-interval, zonder correctie voor het aantal ideeën."""
    uit = []
    for i, naam, spec, res, t0, tot in db.execute("SELECT id, naam, spec, resultaat, t_oordeel, data_tot FROM hypothese WHERE fase='toekomsttest'").fetchall():
        x = [r[0] for r in db.execute("SELECT p.netto_R FROM papier p WHERE p.hyp=? AND p.boek='schaduw' AND p.plan='tijd' AND p.netto_R IS NOT NULL AND p.t_in>? ORDER BY p.t_in", (i, max(tot or 0, datetime.fromisoformat(t0).replace(tzinfo=timezone.utc).timestamp())))]
        if len(x) < 30: continue
        g, lo, hi = _ci(x); st = VALIDATED if lo > 0 else REJECTED if hi < 0 or g <= 0 else None
        if st: Reg.leg_vast(db, json.loads(spec), naam, "lab", st, f"{len(x)} toekomstige papertrades: {g:+.2f}R [{lo:+.2f}, {hi:+.2f}]", json.loads(res), tot, fase=""); uit.append((naam, st))
    db.commit(); return uit
def _fase2(db, dag):
    """Voorspellingen, soorten beslissingen, bevroren test, lerende criticus en echte kosten."""
    import validatie as V, leren as Ln, modellen as Md, uitvoering as U
    r = ["", "## Voorspellingen van grote bewegingen", ""]; vs = V.versies(db); pc = lambda x: "—" if x is None else f"{100 * x:.1f}%"; vn = next((n for n in reversed(vs) if vs[n].get("modellen")), None); a = Md.stand(db, vn, dag, dag) if vn else None
    if not a: r += ["- Nog geen afgeronde voorspellingen vandaag"]
    else:
        ok = a["raak"] + (a["n"] - a["alarmen"] - (a["grote"] - a["raak"])); r += [f"- Horizon 30 minuten: {a['n']} voorspellingen, {a['grote']} grote bewegingen", f"- Correct: {ok} ({pc(ok / a['n'])}). Dat cijfer zegt weinig: altijd 'nee' zeggen was {pc(1 - a['basiskans'])} goed geweest", f"- Alarmen: {a['alarmen']}, waarvan {a['raak']} terecht ({pc(a['precisie'])}) en {a['alarmen'] - a['raak']} vals", f"- Strenge alarmen (met nieuwskalender): {a['sterk']}, waarvan {a['sterk_raak']} terecht ({pc(a['sterk_raak'] / a['sterk'] if a['sterk'] else None)})", f"- Gemiste grote bewegingen: {a['grote'] - a['raak']}", "", "| Markt | Voorspellingen | Groot | Terechte alarmen | Valse alarmen |", "|---|---|---|---|---|"]
        for s in ("XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY"):
            m = Md.stand(db, vn, dag, dag, 30, s)
            if m: r.append(f"| {s} | {m['n']} | {m['grote']} | {m['raak']} | {m['alarmen'] - m['raak']} |")
        t = Md.stand(db, vn); r += ["", f"Sinds de start ({t['n']} voorspellingen): ROC-AUC {t['auc']:.2f}, PR-AUC {t['pr_auc']:.2f} (gokken {t['basiskans']:.3f}), precisie {pc(t['precisie'])}, recall {pc(t['recall'])}, gemiddelde kans {pc(t['verwacht'])} tegenover werkelijk {pc(t['basiskans'])}" + f". Ter vergelijking, ROC-AUC specialisten {t['auc_spec']:.2f}, simpelste model {t['auc_vol']:.2f}, met nieuwskalender {t['auc_nws'] or float('nan'):.2f}" if t["auc"] is not None else "Sinds de start: nog geen grote beweging om op te scoren"]
        r += ["", "### Worden de modellen beter of slechter?", ""]; d = [x[0] for x in db.execute("SELECT DISTINCT dag FROM voorspelling WHERE versie=? AND groot IS NOT NULL ORDER BY dag", (vn,))]
        if len(d) < 10: r += [f"- Nog niet te zeggen: {len(d)} van de 10 nodige dagen"]
        else:
            n, o = Md.stand(db, vn, d[-5]), Md.stand(db, vn, d[-10], d[-6]); f = lambda q: 1 - q["brier"] / q["brier_vol"]; r += [f"- Voorsprong op het simpelste model (alleen volatiliteit): laatste 5 dagen {100 * f(n):+.1f}%, 5 dagen ervoor {100 * f(o):+.1f}%"]
    D = Ln.beslissingen(db); r += ["", "## Vier soorten beslissingen", ""]
    if len(D): v, al = D[D.dag == dag].soort.value_counts(), D.soort.value_counts(); r += ["| Soort | Vandaag | Totaal |", "|---|---|---|"] + [f"| {k} | {v.get(k, 0)} | {al.get(k, 0)} |" for k in ("goed geaccepteerd", "verlies na acceptatie", "terecht afgewezen", "gemiste winst")] + ["", "Eén verlies betekent niet dat de beslissing fout was; pas de optelsom over veel trades zegt iets."]
    else: r += ["- Nog geen afgeronde beslissingen"]
    L = lees(db, "geleerd") or {}; r += ["", "## Wat de criticus leert", ""] + ([f"- {L['wacht']}"] if L.get("wacht") else []) + [f"- Nieuw voorstel: {x}" for x in L.get("nieuw", [])]
    try: fp = db.execute("SELECT regel, groep, gevonden, stand FROM filterproef").fetchall()
    except Exception: fp = []
    for a_, b_, c_, d_ in fp[:6]: c_, d_ = json.loads(c_), json.loads(d_); r.append(f"- Filter in onderzoek ({b_.lower()}): {' '.join(map(str, json.loads(a_)))}. Gevonden met {c_['gem']:+.2f}R, daarna {d_['gem']:+.2f}R ({d_['n']} gevallen)" if d_ else f"- Filter in onderzoek ({b_.lower()}): {' '.join(map(str, json.loads(a_)))}. Nog geen nieuwe metingen")
    if r[-1] == "": r.append("- Nog niets")
    r += ["", "## Bevroren toekomsttest", ""]
    for n, v in vs.items(): r.append(f"- Versie {n}, bevroren op {datetime.fromtimestamp(v['t'], timezone.utc):%d-%m-%Y %H:%M} UTC: {len(v['ideeen'])} ideeën" + ("" if v["code"] == V.codehash() else ". Let op: de programmacode is sindsdien gewijzigd"))
    r += ["", "Dichtst bij validatie:", ""] + [f"- {n}: {k} trades, volgend moment bij {m or 'geen'}" + (f", {sum(q['eisen'].values())} van {len(q['eisen'])} eisen gehaald, {q['gem']:+.2f}R [{q['lo']:+.2f}, {q['hi']:+.2f}]" if q else ", nog geen evaluatie") for _, _, n, _, k, m, q in V.dichtstbij(db)]
    K = lees(db, "kostenmodel"); r += ["", "## Echte kosten", ""]
    if K: r += ["| Markt | Azië | Londen | Londen + New York | New York | Rollover |", "|---|---|---|---|---|---|"] + [f"| {m} | " + " | ".join(f"{x['sessie'][s]['mediaan'] * {'EURUSD': 1e4, 'GBPUSD': 1e4, 'USDJPY': 100}.get(m, 1):.2f}" if s in x["sessie"] else "—" for s in ("Azie", "Londen", "Londen + New York", "New York", "rollover")) + " |" for m, x in K["markten"].items()] + ["", "Gemiddelde spread in pips (valuta) of dollar (metalen), laatste zes weken. Commissie komt er nog bij."]
    z = U.vertraging(db, datetime.fromisoformat(dag).replace(tzinfo=timezone.utc).timestamp()); r += [f"- Koers gemiddeld {sum(x['mediaan'] for x in z.values()) / len(z):.1f} s oud bij ontvangst"] if z else []
    return r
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
    r += _fase2(db, dag)
    r += ["", "## Ontdekkingen", ""] + ([f"- {a} ({c})" for a, b, c in O if b != REJECTED and "te weinig" not in c][:8] or ["- Geen nieuwe"]); r += ["", "## Mislukte ideeën", "", f"- {len(nr)} ideeën getest en verworpen" + (", bijvoorbeeld:" if nr else "")] + [f"- {a}: {c}" for a, b, c in nr[:5]]
    r += ["", "## Ontbrekende gegevens", ""] + ([f"- {a}: {b}" for a, b in q("SELECT naam, uitleg FROM bronstatus WHERE status=?", DATA_MISSING)] or ["- Niets"]); st = dict(q("SELECT status, COUNT(*) FROM hypothese GROUP BY status")); kd = q("SELECT naam FROM hypothese WHERE fase='toekomsttest'")
    r += ["", "## Nog te testen", ""] + ([f"- Wacht op 30 toekomstige trades: {a}" for a, in kd[:5]] or ["- Geen kandidaat die wacht op de toekomsttest"]) + [f"- {st.get(DATA_MISSING, 0)} ideeën wachten op data", "", "## Register", "", f"- {st.get(VALIDATED, 0)} gevalideerd, {st.get(INCONCLUSIVE, 0)} onbeslist, {st.get(REJECTED, 0)} verworpen, {st.get(DATA_MISSING, 0)} zonder data"]
    t = "\n".join(r) + "\n"; map_ = map_ or os.path.join(HERE, "rapporten"); os.makedirs(map_, exist_ok=True); p = os.path.join(map_, f"{dag}.md"); open(p, "w", encoding="utf-8").write(t); return p, t
def kort(t): a = t.split("## Kort")[1].split("##")[0].strip(); return "🧪 " + t.split("\n")[0][2:] + "\n" + a
