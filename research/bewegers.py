"""FELSTE BEWEGER VAN DE DAG (01-01-2027) — Mo: "zoek wat vandaag de felste pumps/dumps heeft en trade dat".

VOORAF VASTGELEGD, niets geoptimaliseerd (naar Zarattini/Aziz/Barbon 'Beat the Market', noise area, standaardwaarden):
  beweging   = |prijs - dagopening| / gemiddelde |beweging| op datzelfde tijdstip, vorige 14 dagen   (1 = normale dag)
  moment     = elk half uur binnen de sessie, eerste keer na 30 min; instap op de open van de volgende M5-bar
  A volgen   : beweging > 1 -> meegaan; eruit als hij terugvalt binnen de normale zone; anders plat aan het einde
  B felste   : als A, maar op elk moment alleen in de markt met de grootste beweging van alle markten (Mo's idee)
  C omdraaien: als B, maar tegen de beweging in ("te ver gestegen")
  D heel fel : als B, alleen bij beweging > 2
  Eenheid: R = resultaat / gemiddelde dagrange (14 d). Kosten: halve mediane-spread x2 per rondje, minimum per markt.
  Ontwikkel 2015-2022, kluis 2023+. GESLAAGD: netto gem > 0 met t >= 2 in BEIDE periodes (t op dagtotalen).
"""
import sys, os, json, numpy as np, pandas as pd
MAP = sys.argv[1]
SES = dict(DAX=(10, 18.5), DOW=(16.5, 23), NAS100=(16.5, 23), EURUSD=(10, 22), GBPUSD=(10, 22), XAUUSD=(10, 22))  # servertijd = New York + 7
MINK = dict(DAX=1.5, DOW=2.5, NAS100=1.5, EURUSD=0.00008, GBPUSD=0.00012, XAUUSD=0.30)   # kosten per rondje, prijspunten
meta = json.load(open(os.path.join(MAP, "symbols.json")))

def laad(m):
    d = pd.read_csv(os.path.join(MAP, f"{m}_M5.csv.gz"), parse_dates=["time"]).set_index("time").loc["2014-10":]
    u = d.index.hour + d.index.minute / 60
    d = d[(u >= SES[m][0]) & (u < SES[m][1])]
    pt = meta[m]["point"] if isinstance(meta.get(m), dict) else 0.01
    dag = d.index.normalize(); rng = d.groupby(dag).agg(h=("high", "max"), l=("low", "min"), n=("close", "size"))
    vol = int((SES[m][1] - SES[m][0]) * 12)
    goed = rng.index[rng.n > vol * .9]; rng = rng.loc[goed]
    atr = (rng.h - rng.l).rolling(14).mean().shift(1)
    slot = (d.index.hour * 60 + d.index.minute - int(SES[m][0] * 60)) // 5
    O = d.assign(dag=dag, s=slot).pivot_table(index="dag", columns="s", values="open").reindex(goed).ffill(axis=1)
    C = d.assign(dag=dag, s=slot).pivot_table(index="dag", columns="s", values="close").reindex(goed).ffill(axis=1)
    spr = (d.spread * pt).groupby(dag).median().reindex(goed)
    kost = np.maximum(spr, MINK[m])
    mv = C.sub(O[0], axis=0); norm = mv.abs().rolling(14).mean().shift(1)
    return dict(O=O, C=C, mv=mv, sc=mv / norm, atr=atr, kost=kost)

D = {m: laad(m) for m in SES}
def loop(variant):
    """Loopt per dag over halve uren in servertijd. Geeft trades (dag, markt, richting, bruto R, kosten R)."""
    dagen = sorted(set().union(*[d["O"].index for d in D.values()])); out = []
    K = {m: {k: (v.values if k not in ("atr", "kost") else v) for k, v in d.items()} for m, d in D.items()}
    rij = {m: {t: i for i, t in enumerate(d["O"].index)} for m, d in D.items()}
    for dag in dagen:
        pos = {}                                     # markt -> (richting, instapprijs)
        beschik = [m for m in D if dag in rij[m] and D[m]["atr"].get(dag, np.nan) > 0]
        def dicht(m, px):
            r, e = pos.pop(m); a = D[m]["atr"][dag]; out.append((dag, m, r, r * (px - e) / a, D[m]["kost"][dag] / a))
        for hh in range(20, 47):                     # 10:00 .. 23:00 server
            t = hh / 2; kand = []
            for m in beschik:
                van, tot = SES[m]; i = rij[m][dag]; k = int(round((t - van) * 12)) - 1     # laatste gesloten bar
                if t >= tot:
                    if m in pos: dicht(m, K[m]["C"][i, -1])
                    continue
                if k < 5: continue
                s = K[m]["sc"][i, k]; px = K[m]["O"][i, k + 1]
                if not np.isfinite(s) or not np.isfinite(px): continue
                kand.append((abs(s), m, np.sign(s), px))
            kand.sort(reverse=True)
            if variant == "A": wil = {m: r for a, m, r, px in kand if a > 1}
            else:
                dr = 2 if variant == "D" else 1
                wil = {kand[0][1]: kand[0][2] * (-1 if variant == "C" else 1)} if kand and kand[0][0] > dr else {}
                if variant == "D" and pos:           # eenmaal in: houden tot terug in de normale zone
                    m0 = next(iter(pos)); x = next((c for c in kand if c[1] == m0), None)
                    if x and x[0] > 1 and x[2] == pos[m0][0]: wil = {m0: pos[m0][0]}
            for a, m, r, px in kand:
                if m in pos and wil.get(m) != pos[m][0]: dicht(m, px)
                if m in wil and m not in pos: pos[m] = (wil[m], px)
        for m in list(pos): dicht(m, K[m]["C"][rij[m][dag], -1])
    return pd.DataFrame(out, columns="dag markt r bruto kost".split())

def t(x): return x.mean() / x.std() * len(x) ** .5 if len(x) > 2 else 0
for v, naam in dict(A="volgen, elke markt", B="felste beweger volgen", C="felste beweger omdraaien", D="heel felle beweger (>2x) volgen").items():
    d = loop(v); d["netto"] = d.bruto - d.kost; print(f"\n{v} {naam}")
    for p, x in (("2015-2022", d[d.dag < "2023"]), ("2023+", d[d.dag >= "2023"])):
        g = x.groupby("dag")[["bruto", "netto"]].sum()
        print(f"  {p}: {len(x):6d} trades | bruto {x.bruto.mean():+.4f} (t {t(g.bruto):+.1f}) | kosten {x.kost.mean():.4f} | netto {x.netto.mean():+.4f} (t {t(g.netto):+.1f}) | winst {(x.netto > 0).mean() * 100:.0f}% | groene dagen {(g.netto > 0).mean() * 100:.0f}%")
    print("  per markt netto:", {m: f"{x.netto.mean():+.3f} t{t(x.netto):+.1f} bruto t{t(x.bruto):+.1f} n{len(x)}" for m, x in d.groupby("markt")})
