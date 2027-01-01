"""Draait de modelvergelijking van fase 2 en schrijft lab/fase2_resultaat.json.  python lab/fase2_onderzoek.py <map candles> <uitvoer.json> [events.csv]"""
import sys
from modellen import *
def toon(*a): print(*a, flush=True)
def _reg(D, doel, kol, jaren=4, lgb=False):
    """Voortschrijdende voorspelling van een grootte of rendement (ridge, of LightGBM)."""
    p = np.full(len(D), np.nan); T = D["T"].values; y = D[doel].values.astype(float); X = D[kol].values.astype(float)
    for a, b in halfjaren(T.max()):
        for m in D.m.unique():
            g = D.m.values == m; tr = g & (T < a - 90000) & (T >= a - jaren * 365 * 86400) & np.isfinite(y); te = g & (T >= a) & (T < b)
            if tr.sum() < 10000 or not te.any(): continue
            if lgb: from lightgbm import LGBMRegressor as C; p[te] = C(n_estimators=200, num_leaves=15, learning_rate=.05, subsample=.7, subsample_freq=1, colsample_bytree=.7, min_child_samples=200, reg_lambda=10, n_jobs=2, random_state=1, verbose=-1).fit(X[tr], y[tr]).predict(X[te]); continue
            md = np.nan_to_num(np.nanmedian(X[tr], 0)); Z = np.where(np.isfinite(X), X, md); lo, hi = np.quantile(Z[tr], (.002, .998), axis=0); Z = np.clip(Z, lo, hi); mu, sd = Z[tr].mean(0), np.maximum(Z[tr].std(0), 1e-9); Z = np.c_[np.ones(len(Z)), (Z - mu) / sd]; A = Z[tr]; w = np.linalg.solve(A.T @ A + 100 * np.eye(A.shape[1]), A.T @ y[tr]); p[te] = Z[te] @ w
    return p
def main(bron, uitpad, kal=None):
    M = O.laad_markten(bron, log=toon); D = pd.concat([tabel(M, m) for m in M], ignore_index=True); T = D["T"].values; per = periode(T); mk = D.m.values; R = dict(markten=list(M), rijen=len(D), tot=int(T.max()), vergelijk=[], horizon=[], ablatie=[], richting=[], grootte=[], netto=[], nieuws=None); bew = lambda: json.dump(R, open(uitpad, "w")); t0 = time.time()
    P = {}
    def score(doel, naam, soort, p, d10, df, lijst, **extra):
        y = D[doel].values.astype(float)
        for m in [*M, "alle"]:
            for i, n in enumerate(("ontwikkeling", "validatie", "eindtest")):
                q = (per == i) & (T >= 1546300800) & ((mk == m) if m != "alle" else True); r = maten(y[q], p[q], d10[q], df[q])
                if r: lijst.append(dict(doel=doel, model=naam, soort=soort, markt=m, periode=n, **extra, **r))
    for naam in MODELLEN:
        for soort in ("specialist", "gezamenlijk"):
            if naam in ("basis",) and soort == "gezamenlijk": continue
            t = time.time(); x = vooruit(D, "g30", naam, per_markt=soort == "specialist"); P["g30", naam, soort] = x; score("g30", naam, soort, *x, R["vergelijk"]); z = [r for r in R["vergelijk"] if r["model"] == naam and r["soort"] == soort and r["markt"] == "alle"]; toon(f"{naam:20s} {soort:11s}", *(f"{r['periode'][:3]} AUC {r['roc_auc']:.3f} PR {r['pr_auc']:.3f} Brier {r['brier_winst']:+.3f} prec {r['top10']['precisie']:.3f} rec {r['top10']['recall']:.3f} |" for r in z), f"{time.time() - t:.0f}s"); bew()
    for h in HOR:
        for naam in ("alleen volatiliteit", "logistisch", "CatBoost"):
            x = P["g30", naam, "specialist"] if h == 30 else vooruit(D, f"g{h}", naam); P[f"g{h}", naam, "specialist"] = x; score(f"g{h}", naam, "specialist", *x, R["horizon"]); r = [r for r in R["horizon"] if r["doel"] == f"g{h}" and r["model"] == naam and r["markt"] == "alle"]; toon(h, naam, *(f"{z['roc_auc']:.3f}/{z['pr_auc']:.3f}" for z in r))
    bew(); y = D.g30.values.astype(float); q0 = (per < 2) & (T >= 1546300800) & np.isfinite(y)                     # met en zonder elk kenmerk
    vol = P["g30", "logistisch", "specialist"][0]
    for k in KEN:
        p = vooruit(D, "g30", "logistisch", [c for c in KEN if c != k])[0]; q = q0 & np.isfinite(p) & np.isfinite(vol); ix = np.flatnonzero(q); f = lambda s: maat_pr(y[ix[s]], vol[ix[s]]) - maat_pr(y[ix[s]], p[ix[s]]); lo, hi = blok_bootstrap(f, T[ix] // 86400, 60); R["ablatie"].append(dict(kenmerk=k, verlies_pr=f(np.arange(len(ix))), lo=lo, hi=hi)); toon("zonder", k, {a: round(b, 4) for a, b in R["ablatie"][-1].items() if a != "kenmerk"})
    bew(); al = KEN + RICHT                                                                                              # richting, grootte, tegenbeweging, netto
    for h in (30, 60, 120):
        for naam in ("logistisch", "LightGBM"):
            a, b = vooruit(D, f"gop{h}", naam, al)[0], vooruit(D, f"gneer{h}", naam, al)[0]; y1, y2 = D[f"gop{h}"].values.astype(float), D[f"gneer{h}"].values.astype(float); r60 = D.r60.values
            for i, n in enumerate(("ontwikkeling", "validatie", "eindtest")):
                q = (per == i) & np.isfinite(a) & np.isfinite(y1); een = q & ((y1 > 0) != (y2 > 0)); s = np.log(np.maximum(a, 1e-9) / np.maximum(b, 1e-9)); up = y1[een] > 0; rr = dict(h=h, model=naam, periode=n, auc_op=O.auc(a[q], y1[q] > 0), auc_neer=O.auc(b[q], y2[q] > 0), pr_op=maat_pr(y1[q], a[q]), basis_op=float(y1[q].mean()), pr_neer=maat_pr(y2[q], b[q]), basis_neer=float(y2[q].mean()), richting_als_groot=O.auc(s[een], up), n_groot=int(een.sum()))
                e = np.flatnonzero(een); rr["richting_ci"] = blok_bootstrap(lambda z: O.auc(s[e[z]], y1[e[z]] > 0), T[e] // 86400, 200); R["richting"].append(rr); toon({k: (round(v, 3) if isinstance(v, float) else v) for k, v in rr.items()})
            bew()
    for h in (30, 60, 120):
        for doel, n in ((f"y_uit{h}", "grootte"), (f"y_op{h}", "uitslag omhoog"), (f"y_neer{h}", "uitslag omlaag")):
            p = _reg(D, doel, al + [f"nrm{h}"]); y_ = D[doel].values
            for i, pn in enumerate(("ontwikkeling", "validatie", "eindtest")):
                q = (per == i) & np.isfinite(p) & np.isfinite(y_); nm = D[f"nrm{h}"].values; q &= np.isfinite(nm); R["grootte"].append(dict(h=h, wat=n, periode=pn, fout=float(np.abs(p[q] - y_[q]).mean()), fout_normaal=float(np.abs(nm[q] - y_[q]).mean()), corr=float(np.corrcoef(p[q], y_[q])[0, 1]), corr_normaal=float(np.corrcoef(nm[q], y_[q])[0, 1])))
    for h in (30, 60, 120):
        nm = D[f"nrm{h}"].values; D["_z"] = np.clip(D[f"y_ret{h}"].values / nm, -8, 8)
        for lg in (False, True):
            p = _reg(D, "_z", al, lgb=lg) * nm; ret, ko = D[f"y_ret{h}"].values, D.kost.values; raster = (T % (h * 60)) == 0
            for alarm in (False, True):
                g = np.isfinite(p) & np.isfinite(ret) & (np.abs(p) > ko) & raster & ((P[f"g{h}", "logistisch", "specialist"][0] > P[f"g{h}", "logistisch", "specialist"][1]) if alarm else True)
                for i, pn in enumerate(("ontwikkeling", "validatie", "eindtest")): q = g & (per == i); net = np.sign(p[q]) * ret[q] - ko[q]; R["netto"].append(dict(h=h, model="LightGBM" if lg else "ridge", alarm=alarm, periode=pn, bruto=float((net + ko[q]).mean()) if q.any() else None, **H.stat(pd.Series(net), T[q] // 86400))); toon({k: (round(v, 3) if isinstance(v, float) else v) for k, v in R["netto"][-1].items()})
    bew()
    if kal:                                                                                                                # helpt de geplande nieuwskalender tegen valse alarmen?
        c = pd.read_csv(kal, dtype=str, on_bad_lines="skip"); c["ny"] = pd.to_datetime(c.timeofevent, format="%y/%m/%d %H:%M", errors="coerce"); c = c[(c.Impact == "3") & c.ny.notna()]; t = c.ny.dt.tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC"); c = c[t.notna()].assign(t=t.dropna().dt.as_unit("s").astype("int64")); eind = int(c.t.max()); LA = dict(XAUUSD=["USD"], XAGUSD=["USD"], EURUSD=["USD", "EUR"], GBPUSD=["USD", "GBP"], USDJPY=["USD", "JPY"]); D["nws_voor"] = 0.; D["nws_na"] = 0.
        for m in M: n = np.sort(c[c.Currency.isin(LA[m])].t.values); g = mk == m; Tm = T[g]; j = np.searchsorted(n, Tm); vo = np.where(j < len(n), n[np.minimum(j, len(n) - 1)] - Tm, 9e9); na = np.where(j > 0, Tm - n[np.maximum(j - 1, 0)], 9e9); D.loc[g, "nws_voor"] = (vo < 1800).astype(float); D.loc[g, "nws_na"] = (na < 1800).astype(float)
        E = D[T <= eind - 86400].reset_index(drop=True); U = []
        for naam in ("logistisch", "CatBoost"):
            for kol, s in ((KEN, "zonder"), (KEN + ["nws_voor", "nws_na"], "met")):
                x = vooruit(E, "g30", naam, kol); Te = E["T"].values
                for i, pn in ((0, "ontwikkeling"), (1, "validatie tot maart 2023")): q = periode(Te) == i; r = maten(E.g30.values[q].astype(float), *(z[q] for z in x)); U.append(dict(model=naam, nieuws=s, periode=pn, **r)); toon(naam, s, pn, round(r["roc_auc"], 3), round(r["pr_auc"], 3), {k: round(v, 3) for k, v in r["top10"].items()}, {k: round(v, 3) for k, v in r["f1"].items()})
        R["nieuws"] = U
    bew(); toon("klaar in", round(time.time() - t0), "s")
def maat_pr(y, p):
    o = np.argsort(-p, kind="stable"); tp = np.cumsum(y[o]); n = y.sum(); return float((y[o] * tp / np.arange(1, len(y) + 1)).sum() / n) if n else float("nan")
if __name__ == "__main__": main(*sys.argv[1:4])
