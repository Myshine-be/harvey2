"""Hypothesenregister: elk idee, geslaagd of niet, blijft bewaard. Een idee dat al beoordeeld is, wordt niet opnieuw getest zonder nieuwe informatie."""
import hashlib, json, os, re
from basis import *
NIEUW_NODIG = 90 * 86400        # pas opnieuw testen met minstens 90 dagen nieuwe koersen (of als ontbrekende data er nu wel is)

def vingerafdruk(spec): return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:12]
def mag_testen(db, spec, data_tot):
    r = db.execute("SELECT status, data_tot FROM hypothese WHERE id=?", (vingerafdruk(spec),)).fetchone()
    return r is None or r[0] == DATA_MISSING or (data_tot or 0) >= (r[1] or 0) + NIEUW_NODIG
def leg_vast(db, spec, naam, bron, status, reden, resultaat=None, data_tot=None, ouder=None, fase=""):
    assert status in (REJECTED, INCONCLUSIVE, DATA_MISSING, VALIDATED)
    i = vingerafdruk(spec); res = json.dumps(resultaat or {}); t = nu_iso()
    oud = db.execute("SELECT pogingen, t_maak FROM hypothese WHERE id=?", (i,)).fetchone()
    db.execute("INSERT OR REPLACE INTO hypothese VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (i, naam, json.dumps(spec, sort_keys=True), bron, ouder, status, fase, reden, res, data_tot,
               (oud[0] if oud else 0) + 1, oud[1] if oud else t, t))
    db.execute("INSERT INTO hypothese_log VALUES(?,?,?,?,?,?)", (t, i, status, reden, res, data_tot)); return i
def aantal_toetsen(db): return db.execute("SELECT COUNT(*) FROM hypothese_log WHERE status<>?", (DATA_MISSING,)).fetchone()[0]

def laad_geschiedenis(db):
    """Zet alle eerdere resultaten in het register: docs/IDEEEN.md en de 151 toetsen uit het handboek. Bestanden blijven onaangeroerd."""
    n = 0; p = os.path.join(ROOT, "docs", "IDEEEN.md")
    if os.path.exists(p):
        for l in open(p, encoding="utf-8"):
            m = re.match(r"\|\s*(\d+)\s*\|([^|]*)\|(.*)", l)
            if not m: continue
            d = [x.strip() for x in m[3].rstrip().rstrip("|").split("|")]; oordeel = d[-1].lower(); spec = dict(soort="idee", nr=int(m[1]))
            if not mag_testen(db, spec, 0) or db.execute("SELECT 1 FROM hypothese WHERE id=?", (vingerafdruk(spec),)).fetchone(): continue
            st = REJECTED if re.search("gezakt|afgewezen", oordeel) else INCONCLUSIVE
            leg_vast(db, spec, re.sub(r"\*", "", d[0])[:160], "docs/IDEEEN.md", st, d[-1][:200], dict(uitslag=d[-2][:600])); n += 1
    db.commit(); return n + laad_handboek(db, os.path.join(HERE, "handboek_resultaat.json"))
def laad_handboek(db, p):
    """Handboektoetsen uit een resultatenbestand. Bestaande oordelen blijven; alleen DATA_MISSING wordt ingevuld."""
    n = 0
    if os.path.exists(p):
        for r in json.load(open(p))["toetsen"]:
            spec = dict(soort="handboek", strat=r["strat"], markt=r["markt"], uit=r["uit"])
            if db.execute("SELECT 1 FROM hypothese WHERE id=? AND status<>?", (vingerafdruk(spec), DATA_MISSING)).fetchone(): continue
            e = r["eind"] or {}; leg_vast(db, spec, f"{r['strat']} {r['markt']} {r['uit']}", "handboek", r["status"], f"ontwikkeling {r['dev']['gem']:+.3f}, validatie {r['val']['gem']:+.3f} na kosten",
                     dict(dev=r["dev"], val=r["val"], eind=e, netto=r["val"]["gem"], n=r["dev"]["n"] + r["val"]["n"]), 1791590400); n += 1
    db.commit(); return n
