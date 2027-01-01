"""CHECKLIST + TP-BEHEER op de felste bewegers (01-01-2027, Mo: "een checklist vóór elke trade ... mis ik mijn TP, is dat erg?").

VOORAF VASTGELEGD:
  kans      : |prijs - dagopening| > 2x wat op dat uur normaal is (14 d). Eerste keer per markt per dag. Meegaan.
  checklist : (1) volume tot nu > 1,5x normaal  (2) prijs in de buitenste 25% van de dagrange  (3) zelfde kant als
              het 20-daags gemiddelde  (4) kosten < 5% van de stopafstand
  stop (1R) : 0,3 x gemiddelde dagrange (14 d). TP1 = 1R, TP2 = 2R. Zelfde dag dicht. Stop telt vóór TP in een bar.
  beheer    : TP1 alles dicht | helft TP1 + rest TP2 | helft TP1, stop op instap, rest TP2 | alles trailing 1R |
              geen TP (stop of einde dag) | TP1, maar winst pakken als hij 0,8R haalde en terugvalt naar 0,5R
  keuze     : beste netto t in de ontwikkelperiode (12 combinaties per groep); daarna ÉÉN keer de kluisperiode.
  GESLAAGD  : kluis netto gem > 0 met t >= 2 (dagtotalen).
"""
import sys, os, json, numpy as np, pandas as pd
M5, KR = sys.argv[1], sys.argv[2]
BEH = ["tp1_alles", "helft_tp2", "helft_BE_tp2", "trailing", "geen_tp", "tp1_winstpakken"]

def dagen(d, van, tot, per):
    u = d.index.hour + d.index.minute / 60; d = d[(u >= van) & (u < tot)]; dag = d.index.normalize()
    n = int((tot - van) * per); s = ((d.index.hour + d.index.minute / 60 - van) * per).round().astype(int)
    X = {k: d.assign(dag=dag, s=s).pivot_table(index="dag", columns="s", values=k) for k in ("open", "high", "low", "close", "vol")}
    goed = X["close"].notna().sum(axis=1) > .9 * n
    X = {k: v[goed].reindex(columns=range(n)) for k, v in X.items()}
    X["vol"] = X["vol"].fillna(0); X["close"] = X["close"].ffill(axis=1)
    for k in ("open", "high", "low"): X[k] = X[k].fillna(X["close"])
    return X

def beheer(hi, lo, sl, e, r, R, hoe):
    """Bruto resultaat in R. Bars vanaf de instapbar."""
    fav = (hi - e) if r == 1 else (e - lo); adv = (lo - e) if r == 1 else (e - hi); slot = r * (sl - e)
    fav, adv, slot = fav / R, adv / R, slot / R
    stop, half, res, top = -1.0, False, 0.0, 0.0
    for f, a, c in zip(fav, adv, slot):
        w = .5 if half else 1.
        if a <= stop: return res + w * stop
        if hoe == "tp1_alles" and f >= 1: return 1.
        if hoe in ("helft_tp2", "helft_BE_tp2"):
            if not half and f >= 1:
                half, res = True, .5
                if hoe == "helft_BE_tp2": stop = 0.
            if half and f >= 2: return res + 1.
        top = max(top, f)
        if hoe == "trailing": stop = max(stop, top - 1)
        if hoe == "tp1_winstpakken":
            if f >= 1: return 1.
            if top >= .8: stop = max(stop, .5) if c > .5 else stop
            if top >= .8 and c <= .5: return c
    return res + (.5 if half else 1.) * slot[-1]

def trades(naam, X, per, uren, kost):
    O, Hh, L, C, V = (X[k].values for k in ("open", "high", "low", "close", "vol"))
    rng = pd.Series(Hh.max(1) - L.min(1)).rolling(14).mean().shift(1).values
    mv = C - O[:, :1]; nm = pd.DataFrame(np.abs(mv)).rolling(14).mean().shift(1).values
    cv = V.cumsum(1); cvn = pd.DataFrame(cv).rolling(14).mean().shift(1).values
    sma = pd.Series(C[:, -1]).rolling(20).mean().shift(1).values
    hh, ll = np.maximum.accumulate(Hh, 1), np.minimum.accumulate(L, 1); out = []
    for i in range(20, len(O)):
        for u in uren:
            k = u * per - 1
            if not (nm[i, k] > 0 and abs(mv[i, k]) > 2 * nm[i, k]): continue
            r = int(np.sign(mv[i, k])); e = O[i, k + 1]; R = .3 * rng[i]; kst = kost(e)
            pos = (C[i, k] - ll[i, k]) / max(hh[i, k] - ll[i, k], 1e-12); pos = pos if r == 1 else 1 - pos
            chk = cv[i, k] > 1.5 * cvn[i, k] and pos > .75 and r * (e - sma[i]) > 0 and kst < .05 * R
            out.append([X["open"].index[i], naam, chk, kst / R] + [beheer(Hh[i, k + 1:], L[i, k + 1:], C[i, k + 1:], e, r, R, b) for b in BEH])
            break
    return out

def t(x): return x.mean() / x.std() * len(x) ** .5 if len(x) > 2 and x.std() > 0 else 0
def toon(groep, T, grens):
    d = pd.DataFrame(T, columns=["dag", "m", "chk", "kost"] + BEH); print(f"\n=== {groep}: {len(d)} kansen, {d.chk.sum()} door de checklist, kosten {d.kost.mean():.3f}R")
    dev, kl = d[d.dag < grens], d[d.dag >= grens]; best = None
    def st(x, b): n = x[b] - x.kost; return n.mean(), t(n.groupby(x.dag).sum()), len(n), (n > 0).mean() * 100, x[b].mean()
    for c in (False, True):
        for b in BEH:
            x = dev[dev.chk] if c else dev; g, tt, n, w, br = st(x, b)
            print(f"  {'checklist' if c else 'alles    '} {b:16s} ontwikkel: n {n:5d} bruto {br:+.3f} netto {g:+.3f} t {tt:+.1f} winst {w:.0f}%")
            if best is None or tt > best[0]: best = (tt, c, b)
    _, c, b = best; x = kl[kl.chk] if c else kl; g, tt, n, w, br = st(x, b)
    print(f"  KEUZE {'checklist' if c else 'alles'}+{b} -> KLUIS: n {n} bruto {br:+.3f} netto {g:+.3f} t {tt:+.1f} winst {w:.0f}%  => {'GESLAAGD' if g > 0 and tt >= 2 else 'GEZAKT'}")
    print("    per jaar netto:", {int(j): round(float((y[b] - y.kost).mean()), 3) for j, y in (d[d.chk] if c else d).groupby(d.dag.dt.year)})
    return d

F = []
for m, k in dict(XAUUSD=.30, EURUSD=.00008, GBPUSD=.00012).items():
    d = pd.read_csv(f"{M5}/{m}_M5.csv.gz", parse_dates=["time"]).set_index("time").rename(columns={"tick_volume": "vol"})
    F += trades(m, dagen(d, 9, 22, 12), 12, range(1, 11), lambda e, k=k: k)
toon("GOUD + EURUSD + GBPUSD (M5)", F, "2023")
K = {os.path.basename(p)[:-4]: pd.read_pickle(f"{KR}/{p}") for p in sorted(os.listdir(KR)) if p.endswith("USDT.pkl")}
KX = {m: dagen(d, 0, 24, 1) for m, d in K.items()}
for naam, kst in (("0,10% per rondje (krappe spread)", .001), ("0,30% per rondje (gewone beurs)", .003)):
    C = []
    for m, X in KX.items(): C += trades(m, X, 1, range(3, 21), lambda e, k=kst: k * e)
    toon("CRYPTO 10 munten, kosten " + naam, C, "2025")
