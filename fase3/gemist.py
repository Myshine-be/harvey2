"""FASE 3, delen 3, 4 en 5: gemiste grote bewegingen, kalibratie, en verwachte nettowinst per gesimuleerde trade. Elk model kent alleen het verleden."""
from gemeen import *
from sklearn.linear_model import LogisticRegression
from sklearn.isotonic import IsotonicRegression
from xgboost import XGBClassifier
D = basis("", ""); T = D["T"].values; mk = D.m.values; per = D.per.values; R = {}; M = O.laad_markten("/home/claude/vijf"); pr = np.load(os.path.join(TMP, "p_richt.npy")); y = D.g30.values.astype(float); ok = np.isfinite(y) & np.isfinite(D.p_xgb.values); G = ok & (y == 1); S = D.streng.values & ok
# ---- basisfrequentie en PR-AUC per markt (opmerking ChatGPT)
R["basis"] = {m: {PN[i]: dict(basis=float(y[q].mean()), prauc=(a := F2.maat_pr(y[q] == 1, D.p_xgb.values[q])), keer=float(a / y[q].mean()), auc=O.auc(D.p_xgb.values[q], y[q] == 1), precisie=float(y[q & S].mean()), gevonden=float(S[q & G].mean())) for i in range(3) if (q := ok & (mk == m) & (per == i)).any()} for m in MK}
for m, v in R["basis"].items(): toon(m, {k[:3]: {a: round(b, 3) for a, b in x.items()} for k, x in v.items()})
# ---- episodes: telt een beweging als gevonden wanneer er in het halfuur ervoor al een alarm was?
ep = {}
for i in range(3):
    n = f = f2 = 0
    for m in MK:
        g = np.flatnonzero((mk == m) & (per == i) & ok); t, a, b = T[g], G[g], S[g]; z = np.flatnonzero(a); z = z[np.r_[True, np.diff(t[z]) > 1800]] if len(z) else z; at = t[b]; n += len(z); j = np.searchsorted(at, t[z], "right"); f += int((j > 0).sum() and ((t[z] - at[np.maximum(j - 1, 0)] <= 0) & (j > 0)).sum()); f2 += int(((t[z] - at[np.maximum(j - 1, 0)] <= 1800) & (j > 0)).sum())
    ep[PN[i]] = dict(episodes=n, op_tijd=f / n, half_uur_marge=f2 / n)
R["episodes"] = ep; toon("losse bewegingen", ep)
# ---- typen
D["samen"] = D.groupby("T").g30.transform("sum"); ny = {int(x): None for x in np.unique(T)}; nyt = pd.to_datetime(T, unit="s", utc=True).tz_convert("America/New_York"); nm = nyt.hour * 60 + nyt.minute; lo = pd.to_datetime(T, unit="s", utc=True).tz_convert("Europe/London"); lm = lo.hour * 60 + lo.minute
typ = np.select([D.nws_voor.values == 1, D.nws_na.values == 1, (D.abs60.values > 1.3) | (D.vol.values > 1.5), np.isin(nm, (480, 495, 510)), np.isin(nm, (555, 570, 585)), np.isin(lm, (465, 480, 495)), nm == 585, (D.samen.values >= 3)], ["1 gepland nieuws komt eraan", "2 nieuws net geweest", "3 markt was al druk", "4 cijferuur New York (8:00-8:30)", "5 opening beurs New York", "6 opening Londen", "x", "7 rustig, meerdere markten tegelijk"], "8 rustig, alleen deze markt"); D["typ"] = typ; R["typen"] = {}
for a, b in (("alles", np.ones(len(D), bool)), ("nieuws bekend", T < int(pd.Timestamp("2023-03-20").timestamp()))):
    q = G & b; u = {}
    for k in np.unique(typ[q]): z = q & (typ == k); u[k] = dict(n=int(z.sum()), deel=float(z.sum() / q.sum()), gevonden=float(S[z].mean()), deel_van_gemist=float((z & ~S).sum() / (q & ~S).sum()), grootte=float(np.median((D.y_uit30.values / D.nrm30.values)[z])), basis=float(y[ok & b & (typ == k)].mean()))
    R["typen"][a] = u; toon("\n" + a); [toon(f"  {k:38s} n {v['n']:6d} deel {v['deel']:.0%} gevonden {v['gevonden']:.0%} deel van gemist {v['deel_van_gemist']:.0%} basiskans {v['basis']:.1%} grootte {v['grootte']:.1f}x") for k, v in u.items()]
kk = ["p_xgb", "abs5", "abs15", "abs60", "abs240", "vol", "volume", "compressie", "norm", "abs_usd60", "samen"]; W_ = {n: {k: float(np.nanmedian(D[k].values[q])) for k in kk} for n, q in (("gevonden", G & S), ("gemist", G & ~S), ("geen beweging", ok & (y == 0)))}; R["kenmerken"] = W_; toon(pd.DataFrame(W_).round(3).to_string())
# ---- extra model voor de gemiste bewegingen
VER = ["nyuur", "halfuur", "weekdag", "stilte", "ander_abs15", "ander_vol", "d_volume", "samen_vorig"]; D["nyuur"] = nm; D["halfuur"] = (T % 3600) // 900; D["weekdag"] = nyt.dayofweek; D["stilte"] = D.abs15 / (D.abs240 + .1); D["ander_abs15"] = (D.groupby("T").abs15.transform("sum") - D.abs15) / 4; D["ander_vol"] = (D.groupby("T").vol.transform("sum") - D.vol) / 4
o = np.lexsort((T, mk)); v = D.volume.values[o]; D.loc[D.index[o], "d_volume"] = np.r_[0, np.where(mk[o][1:] == mk[o][:-1], np.diff(v), 0)]
vorig = D.groupby("T").apply(lambda x: np.nanmean(x.abs15 > 2)); D["samen_vorig"] = D["T"].map(vorig); kol = X.KEN + VER; A = D[kol].values.astype(float); px = np.full(len(D), np.nan); dr = {q: np.full(len(D), np.nan) for q in (.99, .98, .95)}; bz = D.p_xgb.values; los = {q: np.full(len(D), np.nan) for q in dr}
hj = X.halfjaren(T.max()); oos = [(a, b) for a, b in hj]
for n_, (a, b) in enumerate(oos):
    if n_ < 2: continue
    tr = ok & ~S & (T < a - 90000) & (T >= a - 4 * 365 * 86400); te = ok & ~S & (T >= a) & (T < b); mo = XGBClassifier(n_estimators=250, max_depth=4, learning_rate=.05, subsample=.7, colsample_bytree=.7, min_child_weight=50, reg_lambda=10, n_jobs=-1, random_state=1).fit(A[tr], y[tr]); px[te] = mo.predict_proba(A[te])[:, 1]; p_ = mo.predict_proba(A[tr])[:, 1]
    for q in dr: dr[q][te] = np.quantile(p_, q); los[q][te] = np.quantile(bz[tr], q)
R["extra"] = {}
for i in range(3):
    b = ok & (per == i) & np.isfinite(px); g0 = G & b; n0 = (ok & (per == i) & S & (T >= oos[2][0])).sum(); t0 = (G & (per == i) & S & (T >= oos[2][0])).sum(); u = dict(auc_extra=O.auc(px[b], y[b] == 1), auc_oud_op_rest=O.auc(bz[b], y[b] == 1), prauc_extra=F2.maat_pr(y[b] == 1, px[b]), prauc_oud=F2.maat_pr(y[b] == 1, bz[b]), basis=float(y[b].mean()), streng=dict(alarmen=int(n0), goed=int(t0), precisie=float(t0 / n0), gevonden=float(t0 / (t0 + g0.sum()))))
    ci = X.blok_bootstrap(lambda j: O.auc(px[b][j], y[b][j] == 1) - O.auc(bz[b][j], y[b][j] == 1), T[b] // 86400, 200); u["auc_verschil_ci"] = ci
    for q in dr:
        for n_, z in (("extra", b & (px > dr[q])), ("oude model lagere drempel", b & (bz > los[q]))): u[f"{n_} {q}"] = dict(alarmen=int(z.sum()), goed=int((z & G).sum()), vals=int((z & ~G).sum()), precisie=float(y[z].mean()), totaal_gevonden=float((t0 + (z & G).sum()) / (t0 + g0.sum())), vals_per_goed=float((z & ~G).sum() / max((z & G).sum(), 1)))
    R["extra"][PN[i]] = u; toon("\n" + PN[i], {k: (v if not isinstance(v, float) else round(v, 4)) for k, v in u.items() if not isinstance(v, dict)}); [toon(f"   {k:32s}", {a: round(c, 3) for a, c in v.items()}) for k, v in u.items() if isinstance(v, dict)]
# ---- kalibratie
lg = lambda p: np.log(np.clip(p, 1e-5, 1 - 1e-5) / (1 - np.clip(p, 1e-5, 1 - 1e-5)))
def kal(p, y_, g, eerst=2):
    uit = {k: np.full(len(p), np.nan) for k in ("ruw", "Platt", "isotoon", "beta")}
    for n_, (a, b) in enumerate(hj):
        if n_ < eerst: continue
        tr = g & (T < a - 90000) & (T >= hj[0][0]); te = g & (T >= a) & (T < b)
        if not te.any() or tr.sum() < 300: continue
        uit["ruw"][te] = p[te]; z = lg(p); uit["Platt"][te] = LogisticRegression(C=1e6).fit(z[tr, None], y_[tr]).predict_proba(z[te, None])[:, 1]; uit["isotoon"][te] = np.clip(IsotonicRegression(out_of_bounds="clip").fit(p[tr], y_[tr]).predict(p[te]), 1e-4, 1 - 1e-4); B = np.c_[np.log(np.clip(p, 1e-5, 1)), -np.log(np.clip(1 - p, 1e-5, 1))]; uit["beta"][te] = LogisticRegression(C=1e6).fit(B[tr], y_[tr]).predict_proba(B[te])[:, 1]
    return uit
def scoor(uit, y_, naam):
    u = {}
    for i in range(3):
        g = np.isfinite(uit["ruw"]) & (per == i); yy = y_[g]; d = T[g] // 86400; ll = {k: -(yy * np.log(np.clip(v[g], 1e-6, 1)) + (1 - yy) * np.log(np.clip(1 - v[g], 1e-6, 1))) for k, v in uit.items()}
        for k, v in uit.items():
            q = v[g]; r_ = pd.Series(q).rank(method="first").values; bk = ((r_ - 1) * 10 // len(q)).astype(int); e = pd.DataFrame(dict(b=bk, q=q, y=yy)).groupby("b").mean(); x = dict(n=int(g.sum()), brier=float(((q - yy) ** 2).mean()), logverlies=float(ll[k].mean()), ece=float((e.q - e.y).abs().mean()), top_voorspeld=float(e.q.iloc[-1]), top_echt=float(e.y.iloc[-1])); 
            if k != "ruw": x["verschil_ci"] = X.blok_bootstrap(lambda j: (ll[k][j] - ll["ruw"][j]).mean(), d, 300)
            u.setdefault(PN[i], {})[k] = x
        toon("\n" + naam, PN[i]); [toon(f"  {k:8s} brier {x['brier']:.5f} logverlies {x['logverlies']:.5f} ece {x['ece']:.4f} hoogste 10%: voorspeld {x['top_voorspeld']:.3f} echt {x['top_echt']:.3f}", [round(c, 6) for c in x.get("verschil_ci", [])]) for k, x in u[PN[i]].items()]
    return u
K1 = kal(D.p_xgb.values, np.nan_to_num(y), ok); R["kal_beweging"] = scoor(K1, np.nan_to_num(y), "GROTE BEWEGING")
een = ((D.gop30.values == 1) != (D.gneer30.values == 1)) & G & np.isfinite(pr); R["kal_richting"] = scoor(kal(pr, (D.gop30.values == 1).astype(float), een), (D.gop30.values == 1).astype(float), "RICHTING")
# ---- verwachte nettowinst per gesimuleerde trade (elk alarm uit de top 10%, hele en halve uren, richting van het richtingsmodel, 30 min)
H_ = ok & D.alarm10.values & (T % 1800 == 0) & np.isfinite(pr) & np.isfinite(D.y_ret30.values); s = np.sign(pr - .5); br = s * D.y_ret30.values; n30 = D.nrm30.values; sp = 1.2 * D.m.map(SPREAD).values / D.prijs.values * 1e4; spread, slip, com = sp / 1.2, sp - sp / 1.2, np.full(len(D), .6); ko = spread + slip + com; netto = br - ko; F = np.c_[np.abs(lg(pr)), lg(K1["beta"]), np.log(n30), ko / n30, D.abs60.values, D.vol.values]; F = np.where(np.isfinite(F), F, 0); E = {k: np.full(len(D), np.nan) for k in ("kans", "winst", "verlies", "netto", "onz")}; rng = np.random.default_rng(1)
for n_, (a, b) in enumerate(hj):
    if n_ < 4: continue
    g = H_ & np.isfinite(K1["beta"]); tr = np.flatnonzero(g & (T < a - 90000)); te = np.flatnonzero(g & (T >= a) & (T < b)); mu, sd = F[tr].mean(0), F[tr].std(0) + 1e-9; Z = np.clip((F - mu) / sd, -4, 4); dg = T[tr] // 86400 // 7; ud = np.unique(dg); B = []
    def schat(ix):
        w = netto[ix] > 0; k = LogisticRegression(C=.01, max_iter=300).fit(Z[ix], w).predict_proba(Z[te])[:, 1]; q = np.clip(np.abs(netto[ix]) / n30[ix], 0, 12); L = []
        for v_ in (w, ~w): A_ = np.c_[np.ones(v_.sum()), Z[ix][v_]]; L.append(np.maximum(np.c_[np.ones(len(te)), Z[te]] @ np.linalg.solve(A_.T @ A_ + 50 * np.diag([0] + [1] * F.shape[1]), A_.T @ q[v_]), .05) * n30[te])
        return k, L[0], L[1]
    k, w, l = schat(tr); E["kans"][te], E["winst"][te], E["verlies"][te] = k, w, l; E["netto"][te] = k * w - (1 - k) * l; gr = pd.Series(tr).groupby(dg).indices
    for _ in range(40): ix = tr[np.concatenate([gr[q] for q in rng.choice(ud, len(ud))])]; k2, w2, l2 = schat(ix); B.append(k2 * w2 - (1 - k2) * l2)
    E["onz"][te] = np.std(B, 0)
R["verwacht"] = {}
for i in range(3):
    g = np.isfinite(E["netto"]) & (per == i)
    if g.sum() < 200: continue
    d = T[g] // 86400; w = netto[g] > 0; e = pd.DataFrame(dict(b=pd.qcut(E["netto"][g], 5, labels=False, duplicates="drop"), e=E["netto"][g], r=netto[g])).groupby("b").mean(); pos = g & (E["netto"] > 0); z = g & (E["netto"] - 1.64 * E["onz"] > 0); u = dict(n=int(g.sum()), kans=float(E["kans"][g].mean()), kans_echt=float(w.mean()), winst=float(E["winst"][g].mean()), winst_echt=float(netto[g][w].mean()), verlies=float(E["verlies"][g].mean()), verlies_echt=float(-netto[g][~w].mean()), spread=float(spread[g].mean()), slip=float(slip[g].mean()), commissie=.6, netto=float(E["netto"][g].mean()), netto_echt=float(netto[g].mean()), onzekerheid=float(E["onz"][g].mean()), verband=float(np.corrcoef(E["netto"][g], netto[g])[0, 1]), vijfden=[[float(a), float(b)] for a, b in e.values], positief_verwacht=st(netto[pos], T[pos] // 86400) | dict(verwacht=float(E["netto"][pos].mean())) if pos.sum() > 20 else dict(n=int(pos.sum())), zeker_positief=st(netto[z], T[z] // 86400) if z.sum() > 20 else dict(n=int(z.sum()))); R["verwacht"][PN[i]] = u; toon("\nVERWACHT", PN[i]); [toon("  ", a, b) for a, b in u.items()]
# ---- waarom richting-AUC geen geld is: wat doet dezelfde richting als de grote beweging NIET komt?
R["valstrik"] = {}
for i in range(3):
    g = S & (per == i) & (T % 1800 == 0) & np.isfinite(pr) & np.isfinite(D.y_ret30.values); a, b = g & (y == 1), g & (y == 0); R["valstrik"][PN[i]] = u = dict(met_beweging=dict(n=int(a.sum()), bruto=float(br[a].mean()), trefkans=float((br[a] > 0).mean())), zonder=dict(n=int(b.sum()), bruto=float(br[b].mean()), trefkans=float((br[b] > 0).mean())), samen=float(br[g].mean()), kost=float(ko[g].mean())); toon("valstrik", PN[i], u)
json.dump(R, open(os.path.join(TMP, "gemist.json"), "w"), default=float)
