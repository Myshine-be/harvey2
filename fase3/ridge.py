"""FASE 3, deel 1: waarom wisselt het Ridge-model (30 min, alleen bij alarm)? Alles hieronder is beschrijvend en achteraf: een gevonden filter is een nieuwe hypothese, geen bewijs."""
from gemeen import *
D = basis("", ""); t = ridge_trades(D); R = {}; ts = pd.to_datetime(t["T"], unit="s"); ny = {x: U.sessie_kosten(int(x)) for x in t["T"].unique()}
t["jaar"] = ts.dt.year; t["kwartaal"] = ts.dt.to_period("Q").astype(str); t["maand"] = ts.dt.to_period("M").astype(str); t["weekdag"] = ts.dt.dayofweek; t["sessie"] = t["T"].map(ny); t["volregime"] = pd.cut(t.vol, [0, 1, 1.5, 2.5, 99], labels=["rustig (<1x)", "normaal (1-1,5x)", "druk (1,5-2,5x)", "extreem (>2,5x)"]).astype(str); t["nieuws"] = np.where(t.nws_voor.isna(), "onbekend (na maart 2023)", np.where(t.nws_voor == 1, "nieuws binnen 30 min", np.where(t.nws_na == 1, "nieuws net geweest", "geen nieuws")))
t["kant"] = np.where(t.r > 0, "koop", "verkoop"); t["terug"] = np.where(t.r * t.r30 < 0, "tegen laatste 30 min in", "met laatste 30 min mee")
def maat(x, n=600):
    v, d = x.netto.values, x.dag.values; s = st(v, d); g = pd.Series(v).groupby(d).sum(); alle = g.reindex(range(int(d.min()), int(d.max()) + 1), fill_value=0); alle = alle[(alle.index + 3) % 7 < 5]; c = np.cumsum(v); dd = float((np.maximum.accumulate(np.r_[0, c]) - np.r_[0, c]).max()); rij = mx = 0
    for a in v: rij = rij + 1 if a < 0 else 0; mx = max(mx, rij)
    so = np.sort(v)[::-1]; zt = {f"zonder_top{int(q * 100)}": float(so[max(1, int(np.ceil(q * len(v)))):].mean()) for q in (.01, .05, .10)}; lo, hi = X.blok_bootstrap(lambda i: v[i].mean(), d, n); neer = np.sqrt((np.minimum(alle, 0) ** 2).mean())
    return dict(n=len(v), bruto=float(x.bruto.mean()), netto=float(v.mean()), t=s["t"], lo=lo, hi=hi, pf=s["pf"], winrate=s["winst"], gem_winst=float(v[v > 0].mean()), gem_verlies=float(v[v <= 0].mean()), max_dd_bp=dd, totaal_bp=float(v.sum()), sharpe=float(alle.mean() / alle.std() * 252 ** .5), sortino=float(alle.mean() / neer * 252 ** .5), verliesreeks=mx, kosten15=float((v - .5 * x.kost).mean()), kosten2=float((v - x.kost).mean()), netto_echt=float(x.netto_echt.mean()), **zt)
R["totaal"] = {PN[p]: maat(x) for p, x in t.groupby("per")}; R["totaal"]["alles"] = maat(t)
toon(pd.DataFrame(R["totaal"]).round(2).to_string()); S = {}
for k in ("m", "jaar", "kwartaal", "maand", "weekdag", "sessie", "volregime", "nieuws", "kant", "terug"):
    S[k] = {}
    for v, x in t.groupby(k):
        s = st(x.netto, x.dag); S[k][str(v)] = dict(n=len(x), netto=float(x.netto.mean()), t=s["t"], winrate=s["winst"], per={PN[p]: (len(y), round(float(y.netto.mean()), 2)) for p, y in x.groupby("per")})
    if k not in ("maand", "kwartaal"): toon("\n" + k); [toon(f"  {v:28s} n {q['n']:5d} netto {q['netto']:+6.2f} t{q['t']:+5.1f}  {q['per']}") for v, q in S[k].items()]
kw = [q["netto"] * q["n"] for q in S["kwartaal"].values()]; ma = [q["netto"] * q["n"] for q in S["maand"].values()]; toon("kwartalen positief", sum(a > 0 for a in kw), "/", len(kw), "maanden", sum(a > 0 for a in ma), "/", len(ma)); toon({k: (q["n"], round(q["netto"], 1)) for k, q in S["kwartaal"].items()})
g = t.groupby("dag").netto.sum().sort_values(ascending=False); R["concentratie"] = dict(totaal=float(t.netto.sum()), beste5dagen=float(g.head(5).sum()), beste10dagen=float(g.head(10).sum()), dagen=int(len(g)), lijst=[(str(pd.Timestamp(int(d) * 86400, unit="s").date()), round(float(v), 0)) for d, v in g.head(8).items()]); toon(R["concentratie"])
# is het verschil tussen de periodes groter dan toeval? schud hele weken over de periodes
wk = t["T"] // 604800; wg = t.groupby(wk).agg(s=("netto", "sum"), n=("netto", "size"), p=("per", "first")); rng = np.random.default_rng(1); f = lambda p: max(a := [wg.s[p == i].sum() / wg.n[p == i].sum() for i in range(3)]) - min(a); echt = f(wg.p.values); sch = [f(rng.permutation(wg.p.values)) for _ in range(5000)]; R["verschil"] = dict(echt=echt, p=float(np.mean(np.array(sch) >= echt))); toon("verschil beste-slechtste periode", R["verschil"])
# hoeveel van de 12 varianten zijn er bekeken? kans dat de beste van 12 willekeurige varianten er zo uitziet: teken willekeurig per week
al = D[np.isfinite(D.y_ret30) & (D["T"] % 1800 == 0) & D.alarm_log & np.isfinite(D.ridge)]; tk = []
for _ in range(2000): s = rng.choice([-1, 1], len(wg)); z = pd.Series(s, index=wg.index).reindex(wk).values * t.bruto.values - t.kost.values; tk.append(z.mean())
R["tekentoets"] = dict(echt=float(t.netto.mean()), p_een=float(np.mean(np.array(tk) >= t.netto.mean()))); R["tekentoets"]["p_beste_van_12"] = 1 - (1 - R["tekentoets"]["p_een"]) ** 12; toon(R["tekentoets"])
# zelfde regel op verschoven momenten: :15 en :45 in plaats van :00 en :30 (nooit eerder bekeken; overlapt in de tijd, dus geen nieuwe data)
g2 = np.isfinite(D.ridge) & np.isfinite(D.y_ret30) & (D.ridge.abs() > D.kost) & (D["T"] % 1800 == 900) & D.alarm_log; v = D[g2].copy(); v["bruto"] = np.sign(v.ridge) * v.y_ret30; v["netto"] = v.bruto - v.kost; R["verschoven"] = {PN[p]: st(x.netto, x.dag) | dict(bruto=float(x.bruto.mean())) for p, x in v.groupby("per")}; toon("15 minuten verschoven:", {k: (a["n"], round(a["gem"], 2), round(a["t"], 1)) for k, a in R["verschoven"].items()})
# gewichten: op welke informatie leunt ridge, en is dat stabiel per halfjaar?
al_ = X.KEN + X.RICHT; W_ = []
for a, b in X.halfjaren(D["T"].max()):
    for m in MK:
        q = (D.m == m) & (D["T"] < a - 90000) & (D["T"] >= a - 4 * 365 * 86400) & np.isfinite(D._z)
        if q.sum() > 10000: W_.append([a, m, *X.Ridge().fit(D.loc[q, al_].values, D._z[q].values).w[1:]])
W_ = pd.DataFrame(W_, columns=["a", "m", *al_]); R["gewichten"] = {k: dict(gem=float(W_[k].mean()), zelfde_teken=float(max((W_[k] > 0).mean(), (W_[k] < 0).mean()))) for k in al_}; toon("sterkste gewichten", sorted(((round(v["gem"], 3), k, round(v["zelfde_teken"], 2)) for k, v in R["gewichten"].items()), key=lambda x: -abs(x[0]))[:8])
R["delen"] = S; json.dump(R, open(os.path.join(TMP, "ridge.json"), "w"))
