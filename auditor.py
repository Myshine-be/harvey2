"""Harvey AUDITOR (30-12-2026) — probeert elke NIEUWE strategie onderuit te halen vóór de daghandelaar ermee mag handelen.

    python auditor.py <regelnaam>      toetst die regel op alle markten met de uurdata uit de kluis (jaren)

Per markt moet een regel ALLES doorstaan:
  1 vooruitkijken   signalen opnieuw berekend met alleen data t/m die bar moeten identiek zijn
  2 genoeg trades   >= 100
  3 eerste 70%      gemiddelde > 0 met t >= 2
  4 laatste 30%     gemiddelde > 0 (nooit gebruikt om te kiezen)
  5 duurdere kosten nog winst met 1,5x de spread
  6 geen geluk      nog winst zonder de 5% beste trades
  7 toeval          beter dan 95% van even vaak willekeurig instappen
Geslaagd -> audit_ok.json. dag.py negeert elke regel die niet in basisregels.json (de 238 regels van vóór
de auditor) en niet in audit_ok.json staat. Getest op 5 maanden data helpt zo'n controle NIET (goud 2015-2026:
goedgekeurd -0,101R, alles -0,093R); daarom altijd over de volledige kluis-geschiedenis.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
BASIS = os.path.join(HERE, "basisregels.json")
OK_PAD = os.path.join(HERE, "audit_ok.json")
MIN_TRADES, N_TOEVAL, N_KNIP = 100, 200, 6


def _lees(pad):
    try:
        with open(pad, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def toegelaten():
    """Geeft functie (naam, markt) -> mag handelen. Ontbreekt basisregels.json, dan telt alleen audit_ok.json."""
    basis, ok = set(_lees(BASIS) or []), _lees(OK_PAD) or {}
    return lambda naam, markt: naam in basis or markt in ok.get(naam, [])


def _t(x):
    sd = x.std(ddof=1) if len(x) > 2 else 0
    return float(x.mean() / sd * math.sqrt(len(x))) if sd > 0 else 0.0


def toets(df, maak, seed=30):
    """df: open/high/low/close/spread (index = tijd). maak(df) -> (signalen, sl, tp). Geeft (geslaagd, [(naam, ok, uitleg)])."""
    import dag as G
    import toernooi as T
    s, sl, tp = maak(df)
    s = np.asarray(s)
    n = len(df)
    uit = []
    fout = 0
    for k in np.linspace(int(n * .5), n - 2, N_KNIP).astype(int):   # 1. knip de toekomst weg
        kort = np.asarray(maak(df.iloc[:k + 1])[0])
        fout += int(np.any(kort[-50:] != s[k - 49:k + 1]))
    uit.append(("vooruitkijken", fout == 0, f"{fout}/{N_KNIP} controles wijken af"))

    arr = [df[x].values.astype(float) for x in ("open", "high", "low", "close")]
    atr = T.indicatoren(df).atr.fillna(0).values
    uur, dag = df.index.hour.values, df.index.date

    def sim(sig, kost=1.0):
        return np.array([x[3] for x in G.sim_dag(*arr, df.spread.values * 0.01 * kost, atr, sig, sl, tp, uur, dag)])
    R = sim(s)
    uit.append(("genoeg trades", len(R) >= MIN_TRADES, f"{len(R)} trades"))
    if len(R) < MIN_TRADES:
        return False, uit
    knip = int(len(R) * .7)
    a, b = R[:knip], R[knip:]
    uit.append(("eerste 70%", a.mean() > 0 and _t(a) >= 2, f"{a.mean():+.3f}R, t={_t(a):.1f}"))
    uit.append(("laatste 30%", b.mean() > 0, f"{b.mean():+.3f}R"))
    duur = sim(s, 1.5)
    uit.append(("duurdere kosten", len(duur) > 0 and duur.mean() > 0, f"{duur.mean():+.3f}R" if len(duur) else "geen trades"))
    zonder = np.sort(R)[:-math.ceil(len(R) * .05)]
    uit.append(("geen geluk", zonder.mean() > 0, f"{zonder.mean():+.3f}R zonder de beste 5%"))
    if all(x[1] for x in uit):                                      # 7. duur, dus alleen als de rest slaagt
        rng = np.random.default_rng(seed)
        toeval = [sim(rng.permutation(s)) for _ in range(N_TOEVAL)]
        beter = float(np.mean([R.mean() > (x.mean() if len(x) else 0) for x in toeval]))
        uit.append(("toeval", beter >= .95, f"beter dan {beter * 100:.0f}% van willekeurig"))
    return all(x[1] for x in uit), uit


def kluis_df(db, markt, uren=60000):
    import pandas as pd
    import fabriek as F
    import schaduw as S
    sym = S.BROKER.get(markt, markt)
    d = pd.read_sql("SELECT t,o,h,l,c,spread FROM koersen WHERE sym=? AND tf='H1' ORDER BY t DESC LIMIT ?",
                    db, params=(sym, uren)).iloc[::-1]
    if len(d) < 5000:
        return None
    pt = db.execute("SELECT punt FROM kosten WHERE sym=? ORDER BY datum DESC LIMIT 1", (sym,)).fetchone()
    pt = pt[0] if pt and pt[0] else 0.01
    df = pd.DataFrame(dict(open=d.o.values, high=d.h.values, low=d.l.values, close=d.c.values),
                      index=pd.to_datetime(d.t.values, unit="s"))
    df["spread"] = np.maximum(2 * d.spread.values * pt, F.ondergrens(markt, pt)) / 0.01
    return df


def keur_regel(naam, db, markten=None, log=print):
    """Toetst een regel uit de bibliotheek op elke markt en bewaart waar hij mag handelen."""
    import dag as G
    import toernooi as T

    def maak(df):
        r = next((x for x in T.bibliotheek(df, T.indicatoren(df)) if x[0] == naam), None)
        if r is None:
            raise SystemExit(f"Regel '{naam}' bestaat niet in de bibliotheek.")
        return r[1], r[3], r[4]
    goed = []
    for mk in markten or G.MARKTEN:
        df = kluis_df(db, mk)
        if df is None:
            log(f"{mk}: te weinig data in de kluis")
            continue
        ok, uit = toets(df, maak)
        reden = "; ".join(f"{n}: {u}" for n, o, u in uit if not o)
        log(f"{mk}: {'GESLAAGD' if ok else 'GEZAKT — ' + reden}")
        if ok:
            goed.append(mk)
    alles = _lees(OK_PAD) or {}
    alles[naam] = goed
    with open(OK_PAD + ".tmp", "w", encoding="utf-8") as f:
        json.dump(alles, f, indent=1)
    os.replace(OK_PAD + ".tmp", OK_PAD)
    return goed


sys.path.insert(0, os.path.join(HERE, "research"))
if __name__ == "__main__":
    import sqlite3
    if len(sys.argv) != 2:
        raise SystemExit("Gebruik: python auditor.py <regelnaam>")
    keur_regel(sys.argv[1], sqlite3.connect(os.path.join(HERE, "kluis", "harvey.db")))
