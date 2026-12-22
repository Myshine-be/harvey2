"""Werkt de selectie van de daghandelaar op ALLE markten? (22-12-2026) — draai op de laptop met DAG_TEST.bat.

Zelfde regels als dag.py: per uur de (regel, markt) die nu vuurt én op de laatste 3000 uurbars >= MIN_N dagtrades had
met gem >= MIN_GEM en t >= MIN_T. Gemeten: hoe deden die geselecteerde trades het daarna (= ongezien).
Data: de kluis (kluis/harvey.db), laatste ~4 jaar uurdata per markt, spread per bar (met ondergrens).
Op goud 2015-2026 (11 jaar): alle dagtrades -0,084R; geselecteerd 749 trades -0,093R (t -2,7) -> selectie helpt NIET.
Uitvoer: dag_test_resultaat.txt naast Harvey.
"""
import os
import sqlite3
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "research"))
sys.path.insert(0, HERE)
import dag as G  # noqa: E402
import fabriek as F  # noqa: E402
import toernooi as T  # noqa: E402

NAAM = {"SP500": "US500", "DOW": "US30", "NASDAQ": "USTEC", "DAX": "DE40", "FTSE": "UK100"}
UREN = 25000          # ~4 jaar uurbars per markt


def selectie(a):
    """a = array (i_in, i_uit, dir, R) van één regel. Geeft R van de trades die de daghandelaar zou kiezen."""
    out = []
    for j in range(len(a)):
        k = a[j, 0]
        prev = a[:j][(a[:j, 1] < k - 1) & (a[:j, 0] >= k - 3000)]
        if len(prev) < G.MIN_N:
            continue
        R = prev[:, 3]
        sd = R.std(ddof=1)
        if sd > 0 and R.mean() >= G.MIN_GEM and R.mean() / sd * np.sqrt(len(R)) >= G.MIN_T:
            out.append(a[j, 3])
    return out


def main():
    db = sqlite3.connect(os.path.join(HERE, "kluis", "harvey.db"))
    regels, totaal_sel, totaal_alle = [], [], []
    t0 = time.time()
    for mk in G.MARKTEN:
        sym = NAAM.get(mk, mk)
        d = pd.read_sql("SELECT t, o, h, l, c, spread FROM koersen WHERE sym=? AND tf='H1' ORDER BY t DESC LIMIT ?",
                        db, params=(sym, UREN)).iloc[::-1]
        if len(d) < 5000:
            regels.append(f"{mk:7s} te weinig uurdata in de kluis ({len(d)})")
            continue
        pt = db.execute("SELECT punt FROM kosten WHERE sym=? ORDER BY datum DESC LIMIT 1", (sym,)).fetchone()
        pt = pt[0] if pt and pt[0] else 0.01
        h = pd.DataFrame({"open": d.o.values, "high": d.h.values, "low": d.l.values, "close": d.c.values},
                         index=pd.to_datetime(d.t.values, unit="s"))
        h["spread"] = np.maximum(2 * d.spread.values * pt, F.ondergrens(mk, pt)) / 0.01
        ind = T.indicatoren(h)
        lib = T.bibliotheek(h, ind)
        arr = [h[x].values.astype(float) for x in ("open", "high", "low", "close")]
        spr, atr = h.spread.values * 0.01, ind.atr.fillna(0).values
        uur, dag = h.index.hour.values, h.index.date
        sel, alle = [], []
        for naam, s, x, sl, tp, hold, opp in lib:
            tr = G.sim_dag(*arr, spr, atr, s, sl, tp, uur, dag)
            if not tr:
                continue
            a = np.array(tr)
            alle.append(a[:, 3])
            sel += selectie(a)
        A = np.concatenate(alle) if alle else np.array([0.0])
        S = np.array(sel)
        t = S.mean() / S.std(ddof=1) * np.sqrt(len(S)) if len(S) > 2 else 0.0
        regels.append(f"{mk:7s} alle dagtrades {len(A):7,d} gem {A.mean():+.3f}R | geselecteerd {len(S):5d} "
                      f"gem {S.mean() if len(S) else 0:+.3f}R t={t:+.2f}")
        totaal_sel += list(S)
        totaal_alle.append(A)
        print(regels[-1], f"({time.time() - t0:.0f} s)", flush=True)
    S = np.array(totaal_sel)
    A = np.concatenate(totaal_alle) if totaal_alle else np.array([0.0])
    t = S.mean() / S.std(ddof=1) * np.sqrt(len(S)) if len(S) > 2 else 0.0
    regels.append(f"SAMEN   alle dagtrades {len(A):,} gem {A.mean():+.3f}R | geselecteerd {len(S):,} gem "
                  f"{S.mean() if len(S) else 0:+.3f}R t={t:+.2f}  -> {'WERKT' if t >= 2 else 'werkt NIET'}")
    with open(os.path.join(HERE, "dag_test_resultaat.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(regels) + "\n")
    print(regels[-1])
    print("Klaar. Resultaat staat in dag_test_resultaat.txt")


if __name__ == "__main__":
    main()
