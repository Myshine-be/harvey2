"""Echte uitvoeringskosten: spreads, aantal koerswijzigingen en vertraging, per markt en per omstandigheid.

    python lab/uitvoering.py export [dagen ticks]     candles van vijf markten naar lab/export, plus tickhistorie van de broker (alleen lezen)
"""
import math, sys, time
import numpy as np, pandas as pd
from basis import *
import handboek as H, scanner as S

def tikken_terug(sc, dagen, log=print, max_s=1500):
    """Vult de echte spreadhistorie per 5 minuten naar het verleden aan, dag per dag, zolang de broker ticks heeft."""
    t0 = time.time(); nu = time.time(); tot = {}
    for sym in S.HANDEL:
        if not sc.naam.get(sym): continue
        heb = {r[0] for r in sc.db.execute("SELECT DISTINCT t/86400 FROM spreadhist WHERE sym=?", (sym,))}; leeg = n = 0
        for d in range(1, dagen + 1):
            dag = int(nu // 86400) - d
            if dag in heb or (dag + 3) % 7 in (5,): continue                      # al aanwezig, of zaterdag
            if time.time() - t0 > max_s * (S.HANDEL.index(sym) + 1) / len(S.HANDEL): break
            r = sc.m.copy_ticks_range(sc.naam[sym], datetime.fromtimestamp(dag * 86400, timezone.utc), datetime.fromtimestamp((dag + 1) * 86400, timezone.utc), sc.m.COPY_TICKS_INFO)
            if r is None or not len(r):
                leeg += 1
                if leeg > 9: break
                continue
            leeg = 0; off = S.naar_utc(float(r["time"][0])) - float(r["time"][0]); x = pd.DataFrame(dict(b=r["bid"], a=r["ask"], t=(r["time"].astype("int64") + int(off)) // 300 * 300)); x = x[(x.b > 0) & (x.a >= x.b)]; x["s"] = x.a - x.b
            g = x.groupby("t").s.agg(["mean", "median", "max", "size"]); sc.db.executemany("INSERT OR IGNORE INTO spreadhist VALUES(?,?,?,?,?,?)", [(sym, int(t), *map(float, v[:3]), int(v[3])) for t, v in zip(g.index, g.values)]); sc.db.commit(); n += 1
        tot[sym] = n; log(f"ticks {sym}: {n} dagen toegevoegd")
    return tot
def export(dagen):
    import MetaTrader5 as mt5, kluis
    db = verbind(); m = AlleenLezen(mt5); map_ = os.path.join(HERE, "export"); os.makedirs(map_, exist_ok=True)
    if not m.initialize(): raise SystemExit("MT5 niet bereikbaar")
    sc = S.Scanner(m, db); sc.start(); k = kluis.verbind(); kluis.koersen(k, m, symbolen=S.HANDEL, tfs={"M5": "TIMEFRAME_M5"}, max_s=300)
    for s in S.HANDEL:
        d = pd.read_sql("SELECT t,o open,h high,l low,c close,vol tick_volume,spread FROM koersen WHERE sym=? AND tf='M5' AND t>=? ORDER BY t", k, params=(s, 1420070400)); d.insert(0, "time", pd.to_datetime(d.pop("t"), unit="s")); d.to_csv(os.path.join(map_, f"{s}_M5.csv.gz"), index=False); print(s, len(d), d.time.iloc[-1], flush=True)
    k.close(); tikken_terug(sc, dagen, lambda t: print(t, flush=True)); pd.read_sql("SELECT * FROM spreadhist", db).to_csv(os.path.join(map_, "spreadhist.csv.gz"), index=False)
    import platform, importlib.util as u; print("python", platform.python_version(), sys.executable, {p: bool(u.find_spec(p)) for p in ("sklearn", "xgboost", "lightgbm", "catboost", "hmmlearn", "torch")}); print("KLAAR", flush=True)
# ------------------------------------------------------------------ kostenmodel per omstandigheid
COMMISSIE_BP = .6                     # per rondje. De demorekening rekent niets; een echte rekening met zulke krappe spreads meestal wel. Blijft daarom meetellen.
def sessie_kosten(t):
    """Tijdblok in New Yorkse tijd (de markt draait op die klok, ook in de zomer)."""
    n = datetime.fromtimestamp(t, timezone.utc).astimezone(S.NY); m = n.hour * 60 + n.minute
    return "rollover" if 16 * 60 + 45 <= m < 18 * 60 + 15 else "Azie" if m >= 18 * 60 + 15 or m < 180 else "Londen" if m < 480 else "Londen + New York" if m < 720 else "New York"
def maak_kostenmodel(db):
    """Mediaan en 90e percentiel van de echte spread per markt, naar sessie, weekdag, drukte en nieuws. Slaat op wat er is en zegt wat er ontbreekt."""
    d = pd.read_sql("SELECT * FROM spreadhist", db)
    if not len(d): return None
    d["week"] = d.t // 604800; ov = d[(d.t % 86400).between(25200, 54000)].groupby(["sym", "week"]).gem.median(); sprong = {}
    for m in d.sym.unique():                                                                     # de broker verandert zijn spreads soms: alleen de recente periode telt
        w = ov[m]; w = w[w > 0]; q = np.abs(np.log(w / w.shift(1))); x = q[q > math.log(1.8)]; sprong[m] = None if not len(x) else dagvan(int(x.index[-1]) * 604800)
    alles = d; d = d[d.t > d.t.max() - 42 * 86400]; d = (d if (d.t // 86400).nunique() >= 20 else alles).copy()
    u = (d.t // 900).unique(); ss = {x: sessie_kosten(int(x) * 900) for x in u}; d["sessie"] = (d.t // 900).map(ss); d["weekdag"] = ((d.t // 86400 + 3) % 7).map(dict(enumerate(("maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag")))); d["slot"] = d.t % 86400 // 900
    d["rel"] = d.tikken / d.groupby(["sym", "slot"]).tikken.transform("median"); d["beweging"] = np.where(d.rel > 1.5, "hoge volatiliteit", np.where(d.rel < .67, "lage volatiliteit", "normaal"))
    nws = np.sort([r[0] for r in db.execute("SELECT t FROM kalender WHERE impact='High'")]); j = np.searchsorted(nws, d.t.values) if len(nws) else None; d["nieuws"] = False if j is None else (np.where(j < len(nws), nws[np.minimum(j, len(nws) - 1)] - d.t, 9e9) < 300) | (np.where(j > 0, d.t - nws[np.maximum(j - 1, 0)], 9e9) < 900)
    f = lambda g: dict(n=int(len(g)), mediaan=float(g.gem.median()), p90=float(g.gem.quantile(.9)), tikken=float(g.tikken.median())); uit = dict(tot=int(d.t.max()), dagen=int((d.t // 86400).nunique()), markten={}, sprong=sprong)
    for m, g in d.groupby("sym"):
        x = uit["markten"][m] = dict(alles=f(g))
        for k in ("sessie", "weekdag", "beweging"): x[k] = {a: f(b) for a, b in (g[g.sessie != "rollover"] if k != "sessie" else g).groupby(k)}
        n = g[g.nieuws]; x["nieuws"] = f(n) if len(n) >= 60 else dict(n=int(len(n)), status=DATA_MISSING, uitleg="pas vanaf 60 metingen rond nieuws")
        x["sessie_dag"] = {f"{a}|{b}": f(c) for (a, b), c in g.groupby(["sessie", "weekdag"]) if len(c) >= 100}
    zet(db, "kostenmodel", uit); return uit
def verwachte_spread(model, sym, t):
    """Fijnste omstandigheid met genoeg metingen; anders de sessie, anders de markt."""
    if not model or sym not in model["markten"]: return None
    x = model["markten"][sym]; s = sessie_kosten(t); w = ("maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag")[int((t // 86400 + 3) % 7)]; g = x["sessie_dag"].get(f"{s}|{w}") or x["sessie"].get(s) or x["alles"]; return g["mediaan"]
def vertraging(db, na):
    """Leeftijd van de koers bij ontvangst, in seconden, per markt (inclusief de 2 s tussen twee metingen)."""
    r = db.execute("SELECT sym, ontvangen-t FROM koers WHERE ontvangen>? AND ontvangen-t BETWEEN 0 AND 60", (na,)).fetchall(); d = pd.DataFrame(r, columns=["s", "v"]); return {k: dict(n=len(g), mediaan=float(g.v.median()), p90=float(g.v.quantile(.9))) for k, g in d.groupby("s")} if len(d) else {}
if __name__ == "__main__" and sys.argv[1:2] == ["export"]: export(int(sys.argv[2]) if len(sys.argv) > 2 else 250)
