"""FASE 3: gedeelde voorbereiding. Gebruikt de bevroren labcode alleen-lezen en schrijft er nooit naar."""
import json, math, os, sys, time, warnings
HIER = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(HIER); sys.path[:0] = [W, os.path.join(W, "research"), os.path.join(W, "lab")]; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
import handboek as H, onderzoek as O, modellen as X, uitvoering as U, fase2_onderzoek as F2
PN = ("ontwikkeling", "validatie", "eindtest"); MK = ("XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY"); SPREAD = dict(XAUUSD=.15, XAGUSD=.007, EURUSD=.000031, GBPUSD=.000038, USDJPY=.0043)
TMP = os.environ.get("F3TMP", "/tmp/f3"); os.makedirs(TMP, exist_ok=True)
def basis(bron, kalpad):
    """Tabel met alle momenten, de alarmen en de ridge-voorspelling uit fase 2, exact nagemaakt. Wordt bewaard zodat elke analyse dezelfde cijfers gebruikt."""
    p = os.path.join(TMP, "D.pkl")
    if os.path.exists(p): return pd.read_pickle(p)
    M = O.laad_markten(bron); D = pd.concat([X.tabel(M, m) for m in M], ignore_index=True); al = X.KEN + X.RICHT; kal, eind = X.kalender_csv(kalpad)
    D["nws_voor"] = D["nws_na"] = np.nan
    for m in M: g = (D.m.values == m) & (D["T"].values < eind); a, b = X.nieuws_kolommen(D["T"].values[g], m, kal); D.loc[g, "nws_voor"], D.loc[g, "nws_na"] = a, b
    a, b, _ = X.vooruit(D, "g30", "logistisch"); D["p_log"], D["alarm_log"] = a, a > b
    D["_z"] = np.clip(D.y_ret30 / D.nrm30, -8, 8); D["ridge"] = F2._reg(D, "_z", al) * D.nrm30
    a, b, c = X.vooruit(D, "g30", "XGBoost", per_markt=False); D["p_xgb"], D["alarm10"], D["streng"] = a, a > b, a > c
    E = D[D["T"] <= eind - 86400].reset_index(drop=True); a, b, c = X.vooruit(E, "g30", "XGBoost", X.KEN + X.NWS, per_markt=False); ix = np.flatnonzero(D["T"].values <= eind - 86400); D["p_nws"] = np.nan; D["streng_nws"] = False; D.loc[ix, "p_nws"] = a; D.loc[ix, "streng_nws"] = a > c
    D["per"] = X.periode(D["T"].values); D["dag"] = D["T"] // 86400; px = np.zeros(len(D))
    for m in M: g = D.m.values == m; px[g] = M[m].c[np.searchsorted(M[m].t, D["T"].values[g] - 900)]
    D["prijs"] = px; D["kost_echt"] = 1.2 * D.m.map(SPREAD).values / px * 1e4 + .6; D.to_pickle(p); return D
def ridge_trades(D):
    """De 1.527 trades uit fase 2: elk half uur, alarm van de logistische specialist, verwacht rendement groter dan de kosten."""
    g = np.isfinite(D.ridge) & np.isfinite(D.y_ret30) & (D.ridge.abs() > D.kost) & (D["T"] % 1800 == 0) & D.alarm_log; t = D[g].copy(); t["r"] = np.sign(t.ridge); t["bruto"] = t.r * t.y_ret30; t["netto"] = t.bruto - t.kost; t["netto_echt"] = t.bruto - t.kost_echt; return t.sort_values(["T", "m"]).reset_index(drop=True)
def st(x, dag): r = H.stat(pd.Series(np.asarray(x, float)), np.asarray(dag)); return r
def toon(*a): print(*a, flush=True)
if __name__ == "__main__":
    t0 = time.time(); D = basis(*sys.argv[1:3]); t = ridge_trades(D); toon(len(D), "momenten", round(time.time() - t0), "s"); toon({PN[p]: (len(x), round(x.netto.mean(), 2)) for p, x in t.groupby("per")})
