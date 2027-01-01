"""FASE 3: controles op eigen uitkomsten: hoe vroeg komt het alarm per losse beweging, hoeveel hangt aan enkele dagen, en hoeveel trades zijn nodig voor een oordeel."""
from gemeen import *
D = basis("", ""); T = D["T"].values; mk = D.m.values; per = D.per.values; y = D.g30.values == 1; ok = np.isfinite(D.g30.values) & np.isfinite(D.p_xgb.values); R = {}; t = ridge_trades(D)
for nm, S in (("streng", D.streng.values), ("top 10%", D.alarm10.values)):
    R[nm] = {}
    for i in range(3):
        L = []
        for m in MK:
            g = np.flatnonzero((mk == m) & (per == i) & ok); z = g[y[g]]; e = np.cumsum(np.r_[True, np.diff(T[z]) > 1800])
            for _, x in pd.Series(z).groupby(e): a = S[x.values]; L.append((a[0], a.any(), len(a)))
        L = np.array(L, float); R[nm][PN[i]] = dict(bewegingen=len(L), bij_eerste_moment=float(L[:, 0].mean()), ooit=float(L[:, 1].mean()), nooit=float(1 - L[:, 1].mean())); toon(nm, PN[i], R[nm][PN[i]])
d = t.groupby("dag").netto.sum().sort_values(ascending=False); R["zonder"] = {}
for k in (1, 3, 5, 10): x = t[~t.dag.isin(d.index[:k])]; R["zonder"][k] = float(x.netto.mean()); toon(f"zonder beste {k} dagen", round(x.netto.mean(), 2), "per trade")
for nm, x in (("alles", t), ("goud+zilver", t[t.m.isin(["XAUUSD", "XAGUSD"])]), ("mee met laatste 30 min", t[t.r * t.r30 > 0]), ("goud+zilver zonder 30-01-2026", t[t.m.isin(["XAUUSD", "XAGUSD"]) & (t.dag != d.index[0])])):
    s = st(x.netto, x.dag); jr = (t["T"].max() - t["T"].min()) / 3.156e7; nodig = len(x) * (2.8 / abs(s["t"])) ** 2; R.setdefault("nodig", {})[nm] = dict(n=len(x), netto=s["gem"], t=s["t"], nodig=nodig, per_jaar=len(x) / jr, jaren=nodig / (len(x) / jr)); toon(nm, {k: round(v, 2) for k, v in R["nodig"][nm].items()}, {PN[p]: (len(q), round(q.netto.mean(), 2), round(st(q.netto, q.dag)["t"], 1)) for p, q in x.groupby("per")})
x = t[t.dag == d.index[0]]; toon(x[["T", "m", "r", "bruto", "kost"]].assign(T=pd.to_datetime(x["T"], unit="s")).round(1).to_string()); json.dump(R, open(os.path.join(TMP, "nacheck.json"), "w"), default=float)
