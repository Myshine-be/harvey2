"""FASE 3, deel 2: voegt extra informatie iets toe aan de RICHTING? Per groep kenmerken, een voor een bovenop hetzelfde basismodel.
Vooraf vastgelegde regel: een groep telt alleen als de AUC-winst in ontwikkeling EN validatie boven nul ligt (95%-interval van blok-bootstrap). Alleen dan gaat de eindtest open.
M5-groepen: 2019-2026. Koerswijzigingen uit ticks: alleen vanaf 15 april 2026, dus een aparte korte meting. GEEN ervan is orderstroom."""
from gemeen import *
from sklearn.linear_model import LogisticRegression
from lightgbm import LGBMClassifier
TIK = sys.argv[1] if len(sys.argv) > 1 else "/mnt/user-data/uploads/Documents/harvey2/fase3/uit"
D = basis("", ""); M = O.laad_markten("/home/claude/vijf"); T = D["T"].values; mk = D.m.values; per = D.per.values; R = {}
RAUW = {m: pd.read_csv(f"/home/claude/vijf/{m}_M5.csv.gz") for m in MK}
def som(x, n): return pd.Series(x).rolling(n, min_periods=n).sum().values
def lag(x, n): return pd.Series(x).shift(n).values
K = {}
for m in MK:                                                    # alles hieronder kent alleen candles die VOOR T gesloten zijn
    s = M[m]; c, o, h, l, t = s.c5, s.o5, s.h5, s.l5, s.t5; r = np.r_[0, np.diff(np.log(c))] * 1e4; r[np.r_[True, np.diff(t) > 3600 * 4]] = 0; sd = pd.Series(r).rolling(1440, min_periods=500).std().values; z = r / sd; v = np.asarray(getattr(s, "v5", RAUW[m].tick_volume.values[-len(c):]), float); rng = np.maximum(h - l, 1e-12); cl = (2 * c - h - l) / rng; sg = np.sign(c - o)
    K[m] = pd.DataFrame(dict(t=t + 300, z5=z, z15=som(z, 3), z60=som(z, 12), versnel5=z - lag(z, 1), versnel15=som(z, 3) - lag(som(z, 3), 3), versnel60=som(z, 12) - lag(som(z, 12), 12), kromming=z - 2 * lag(z, 1) + lag(z, 2),
        freq5=np.log((v + 1) / (som(v, 12) / 12 + 1)), freq15=np.log((som(v, 3) + 1) / (som(v, 12) / 4 + 1)), freq5r=np.log((v + 1) / (som(v, 12) / 12 + 1)) * np.sign(z), druk15=som(sg * v, 3) / (som(v, 3) + 1), druk60=som(sg * v, 12) / (som(v, 12) + 1),
        opneer60=som(sg, 12) / 12, opneer240=som(sg, 48) / 48, slot5=cl, slot30=som(cl, 6) / 6, slot60=som(cl, 12) / 12,
        asym60=(som(np.maximum(z, 0) ** 2, 12) - som(np.minimum(z, 0) ** 2, 12)) / (som(z * z, 12) + .1), asym240=(som(np.maximum(z, 0) ** 2, 48) - som(np.minimum(z, 0) ** 2, 48)) / (som(z * z, 48) + .1), scheef240=som(z ** 3, 48) / (som(z * z, 48) + .1) ** 1.5)).set_index("t")
breed = pd.concat({m: K[m][["z5", "z15", "z60"]] for m in MK}, axis=1); usd = {k: (-breed["EURUSD"][k] - breed["GBPUSD"][k] + breed["USDJPY"][k]) / 3 for k in ("z5", "z15", "z60")}; E5 = {m: breed[m]["z5"] for m in MK}; u5 = usd["z5"]
RT = {"EURUSD": -1, "GBPUSD": -1, "USDJPY": 1, "XAUUSD": -1, "XAGUSD": -1}
for m in MK:
    k = K[m]; ix = k.index; an = [x for x in MK if x != m]; b = breed.reindex(ix)
    for a in an: k[f"ander_{MK.index(a)}_5"] = b[a]["z5"]; k[f"ander_{MK.index(a)}_15"] = b[a]["z15"]
    for a in MK: k.setdefault(f"ander_{MK.index(a)}_5", 0.) if isinstance(k, dict) else None
    for a in MK:
        for w in ("5", "15"):
            if f"ander_{MK.index(a)}_{w}" not in k: k[f"ander_{MK.index(a)}_{w}"] = 0.
    for w in ("z15", "z60"): u = usd[w].reindex(ix) * RT[m]; k[f"dollar_{w}"] = u; k[f"achter_{w}"] = u - k[w]
    eur, gbp, jpy = b["EURUSD"]["z60"], b["GBPUSD"]["z60"], -b["USDJPY"]["z60"]; gem = (eur + gbp + jpy) / 4; sterk = {"USD": -gem, "EUR": eur - gem, "GBP": gbp - gem, "JPY": jpy - gem}; k["sterkte"] = {"EURUSD": sterk["EUR"] - sterk["USD"], "GBPUSD": sterk["GBP"] - sterk["USD"], "USDJPY": sterk["USD"] - sterk["JPY"]}.get(m, b["XAUUSD"]["z60"] + gem * -1); k["kruis"] = {"EURUSD": eur - gbp, "GBPUSD": gbp - eur, "USDJPY": -(jpy - (eur + gbp) / 2), "XAUUSD": b["XAUUSD"]["z60"] - b["XAGUSD"]["z60"], "XAGUSD": b["XAGUSD"]["z60"] - b["XAUUSD"]["z60"]}[m]
    q, w = E5[m].reindex(ix), (u5 * RT[m]).reindex(ix); k["cor60"] = q.rolling(12).corr(w); k["cor_lang"] = q.rolling(288).corr(w); k["cor_verandering"] = k.cor60 - k.cor_lang; k["cor_x_dollar"] = k.cor_verandering * k["dollar_z15"]; k["cor_x_eigen"] = k.cor_verandering * k.z15
AND = [f"ander_{i}_{w}" for i in range(5) for w in ("5", "15")]
G = {"versnelling": ["versnel5", "versnel15", "versnel60", "kromming"], "aantal koerswijzigingen": ["freq5", "freq15", "freq5r", "druk15", "druk60"], "op/neer-candles en slotplek": ["opneer60", "opneer240", "slot5", "slot30", "slot60"], "scheve beweeglijkheid": ["asym60", "asym240", "scheef240"], "andere markten eerst": AND + ["dollar_z15", "dollar_z60", "achter_z15", "achter_z60"], "relatieve valutasterkte": ["sterkte", "kruis"], "veranderende samenhang": ["cor60", "cor_verandering", "cor_x_dollar", "cor_x_eigen"]}
al = sum(G.values(), [])
for k in al: D[k] = np.nan
for m in MK: g = np.flatnonzero(mk == m); D.loc[g, al] = K[m][al].reindex(T[g]).values
D[al] = D[al].replace([np.inf, -np.inf], np.nan); G["nieuws (tot maart 2023)"] = ["nws_voor", "nws_na", "na_r5", "na_r30", "voor_r30"]; D["na_r5"], D["na_r30"], D["voor_r30"] = D.nws_na * D.r5, D.nws_na * D.r30, D.nws_voor * D.r30
for i, m in enumerate(MK): D[f"is{i}"] = (mk == m).astype(float)
IS = [f"is{i}" for i in range(5)]; BAS = X.RICHT + ["vol", "volume", "compressie", "norm", "uur_sin", "uur_cos"] + IS; G["ALLES samen"] = al
een = ((D.gop30.values == 1) != (D.gneer30.values == 1)) & (D.g30.values == 1); y = (D.gop30.values == 1).astype(int); nr = D.y_ret30.values / D.nrm30.values
def model(kol, boom=False, masker=None, sub=None):
    """Kans op omhoog, gegeven een grote beweging. Getraind op eerdere grote bewegingen van alle vijf markten samen."""
    p = np.full(len(D), np.nan); A = D[kol].values.astype(float)
    for a, b in X.halfjaren(T.max()):
        tr = een & (T < a - 90000) & (T >= a - 4 * 365 * 86400); te = (T >= a) & (T < b)
        if masker is not None: tr &= masker; te &= masker
        if tr.sum() < 1000 or not te.any(): continue
        if boom: p[te] = LGBMClassifier(n_estimators=150, num_leaves=7, learning_rate=.04, subsample=.7, subsample_freq=1, colsample_bytree=.6, min_child_samples=100, reg_lambda=20, n_jobs=-1, random_state=1, verbose=-1).fit(A[tr], y[tr]).predict_proba(A[te])[:, 1]; continue
        md = np.nan_to_num(np.nanmedian(A[tr], 0)); f = lambda q: np.where(np.isfinite(q), q, md); Z = f(A[tr]); lo, hi = np.quantile(Z, (.005, .995), axis=0); Z = np.clip(Z, lo, hi); mu, sd = Z.mean(0), np.maximum(Z.std(0), 1e-9); p[te] = LogisticRegression(C=.05, max_iter=400).fit((Z - mu) / sd, y[tr]).predict_proba((np.clip(f(A[te]), lo, hi) - mu) / sd)[:, 1]
    return p
half = T % 1800 == 0; handel = D.streng.values & half & np.isfinite(D.y_ret30.values)
def meet(p, p0=None, ps=(0, 1), masker=None):
    u = {}
    for i in ps:
        g = een & (per == i) & np.isfinite(p) & ((p0 is None) | np.isfinite(p0 if p0 is not None else p)); g = g if masker is None else g & masker; d = T[g] // 86400; a = O.auc(p[g], y[g] == 1); x = dict(n=int(g.sum()), auc=a)
        if p0 is not None: f = lambda j: O.auc(p[g][j], y[g][j] == 1) - O.auc(p0[g][j], y[g][j] == 1); x["erbij"] = a - O.auc(p0[g], y[g] == 1); x["lo"], x["hi"] = X.blok_bootstrap(f, d, 300)
        q = handel & (per == i) & np.isfinite(p); q = q if masker is None else q & masker; s = np.sign(p[q] - .5) * D.y_ret30.values[q]; w = st(s - D.kost_echt.values[q], T[q] // 86400); x |= dict(trades=int(q.sum()), trefkans=float((s > 0).mean()), bruto=float(s.mean()), netto=w["gem"], t=w["t"]); u[PN[i]] = x
    return u
def regel(nm, u): toon(f"{nm:30s}", *(f"{k[:3]} n{x['n']} AUC {x['auc']:.3f}" + (f" erbij {x['erbij']:+.4f} [{x['lo']:+.4f},{x['hi']:+.4f}]" if 'erbij' in x else "") + f" bruto {x['bruto']:+.2f} netto {x['netto']:+.2f} t{x['t']:+.1f} |" for k, x in u.items()))
p0 = model(BAS); R["basis"] = meet(p0, ps=(0, 1, 2)); regel("BASIS", R["basis"]); R["groepen"] = {}; nk = T < (k2 := int(pd.Timestamp("2023-03-20").timestamp()))
for nm, kol in G.items():
    ms = nk if "nieuws" in nm else None; p = model(BAS + kol, masker=ms); pb = model(BAS, masker=ms) if ms is not None else p0; u = meet(p, pb, masker=ms); u["telt"] = all(u[PN[i]]["lo"] > 0 for i in (0, 1))
    if u["telt"]: u[PN[2]] = meet(p, pb, (2,))[PN[2]]
    R["groepen"][nm] = u; regel(nm + (" TELT" if u["telt"] else ""), {k: v for k, v in u.items() if k != "telt"})
b0 = model(BAS, True); b1 = model(BAS + al, True); R["bomen_basis"], R["bomen_alles"] = meet(b0), meet(b1, b0); regel("bomen basis", R["bomen_basis"]); regel("bomen alles", R["bomen_alles"])
# waar zit de basisrichting? effect op AUC van alleen dat kenmerk
R["enkel"] = {}
for k in X.RICHT + al:
    a = [O.auc(D[k].values[g], y[g] == 1) for i in (0, 1) if (g := een & (per == i) & np.isfinite(D[k].values)).sum() > 300]; R["enkel"][k] = a
toon("enkel, zelfde kant in beide periodes:", sorted(((round(min(abs(a[0] - .5), abs(a[1] - .5)), 3), k, [round(x, 3) for x in a]) for k, a in R["enkel"].items() if len(a) == 2 and (a[0] - .5) * (a[1] - .5) > 0), reverse=True)[:12])
# rond economisch nieuws: gaat de eerste reactie door?
R["nieuws"] = {}; kal, eind = X.kalender_csv("/home/claude/krypto/ff/events.csv")
for lb, na in ((0, 1), (1, 1)):
  for wacht, houd in ((1, 5), (3, 6), (6, 12), (-6, 6)):
    L = []
    for m in MK:
        s = M[m]
        for tt in np.unique(np.concatenate([kal.get(x, np.array([])) for x in X.LANDEN[m]])):
            i = np.searchsorted(s.t5, tt)
            if i < 300 or i + 24 >= len(s.t5) or s.t5[i] != tt: continue
            if wacht > 0: d = s.c5[i + wacht - 1] / s.o5[i] - 1; a, b = i + wacht, i + wacht + houd - 1
            else: d = s.c5[i - 1] / s.o5[i + wacht] - 1; a, b = i, i + houd - 1
            if s.t5[b] - s.t5[a] != (houd - 1) * 300 or d == 0: continue
            if tt < 1546300800: continue
            pr = s.o5[a]; L.append(((tt >= O.GR[0]) * 1, tt // 86400, np.sign(d) * (s.c5[b] / pr - 1) * 1e4, 1.2 * SPREAD[m] / pr * 1e4 + .6, m))
    L = pd.DataFrame(L, columns="per dag bruto kost m".split())
    if lb == 0: nm = f"{'na ' + str(wacht * 5) if wacht > 0 else 'vooraf ' + str(-wacht * 5)} min, {houd * 5} min mee"; R["nieuws"][nm] = {PN[i]: dict(n=len(x), bruto=float(x.bruto.mean()), t_bruto=st(x.bruto, x.dag)["t"], netto=float((x.bruto - x.kost).mean())) for i, x in L.groupby("per")}; toon("nieuws:", nm, {k: (v["n"], round(v["bruto"], 2), round(v["t_bruto"], 1), round(v["netto"], 2)) for k, v in R["nieuws"][nm].items()})
# echte richting van koerswijzigingen, uit ticks (vanaf april 2026): apart, kort
if os.path.isdir(TIK):
    TK = []
    for m in MK:
        x = pd.read_csv(os.path.join(TIK, f"{m}_tikken.csv.gz")).set_index("t").sort_index(); x = x[~x.index.duplicated()]; g = np.flatnonzero((mk == m) & (T >= x.index[0] + 7200)); j = M[m]; q = x.reindex(j.t5[j.t5 >= x.index[0]]).fillna(0); rr = pd.Series(j.c5 / j.o5 - 1, j.t5).reindex(q.index); toon(m, "controle: verband netto tickstappen met candle", round(float(np.corrcoef((q.som_op - q.som_neer), rr)[0, 1]), 3))
        f = pd.DataFrame(index=q.index + 300)
        for n in (1, 3, 12): S_ = q.rolling(n).sum(); f[f"tik_oneven{n}"] = ((S_.op - S_.neer) / (S_.op + S_.neer + 1)).values; f[f"tik_bied{n}"] = ((S_.bid_op - S_.bid_neer) / (S_.bid_op + S_.bid_neer + 1)).values; f[f"tik_laat{n}"] = ((S_.ask_op - S_.ask_neer) / (S_.ask_op + S_.ask_neer + 1)).values; f[f"tik_som{n}"] = ((S_.som_op - S_.som_neer) / (S_.som_op + S_.som_neer + 1e-12)).values; f[f"tik_keer{n}"] = (S_.keer / (S_.n + 1)).values
        f["tik_laatste_minuut"] = ((q.op_laatst - q.neer_laatst) / (q.op_laatst + q.neer_laatst + 1)).values; z = f.reindex(T[g]); z["i"] = g; TK.append(z)
    Q = pd.concat(TK).set_index("i"); i = Q.index.values; e = een[i]; R["tik"] = dict(van=str(pd.Timestamp(int(T[i].min()), unit="s").date()), grote=int(e.sum()), momenten=len(i)); toon("ticks", R["tik"])
    R["tik"]["enkel"] = {}
    for k in Q.columns:
        v = Q[k].values; ok = np.isfinite(v); h1 = ok & (T[i] < np.median(T[i])); a = [O.auc(v[w & e], y[i][w & e] == 1) for w in (h1, ok & ~h1)]; ci = X.blok_bootstrap(lambda j: O.auc(v[ok & e][j], y[i][ok & e][j] == 1), T[i][ok & e] // 86400, 300); ic = [float(np.corrcoef(v[w & np.isfinite(nr[i])], nr[i][w & np.isfinite(nr[i])])[0, 1]) for w in (h1, ok & ~h1)]; R["tik"]["enkel"][k] = dict(helft1=a[0], helft2=a[1], ci=ci, ic=ic); toon(f"  {k:20s} AUC helft1 {a[0]:.3f} helft2 {a[1]:.3f} samen [{ci[0]:.3f},{ci[1]:.3f}] verband met rendement {ic[0]:+.3f} {ic[1]:+.3f}")
    v = T[i]; gr = [int(x) for x in np.quantile(v, (.4, .55, .7, .85, 1))]; A0 = p0[i]; bt = np.full(len(i), np.nan); kol = [k for k in Q if not k.startswith("tik_keer")]; lg = np.log(np.clip(A0, 1e-4, .9999) / (1 - np.clip(A0, 1e-4, .9999)))
    for a, b in zip(gr, gr[1:]): tr = e & (v < a - 90000) & np.isfinite(Q[kol]).all(axis=1).values & np.isfinite(lg); te = (v >= a) & (v < b) & np.isfinite(Q[kol]).all(axis=1).values; Z = np.c_[lg, Q[kol].values]; mu, sd = Z[tr].mean(0), Z[tr].std(0) + 1e-9; bt[te] = LogisticRegression(C=.01, max_iter=400).fit((Z[tr] - mu) / sd, y[i][tr]).predict_proba((Z[te] - mu) / sd)[:, 1]
    w = e & np.isfinite(bt) & np.isfinite(A0); yy = y[i][w] == 1; ci = X.blok_bootstrap(lambda j: O.auc(bt[w][j], yy[j]) - O.auc(A0[w][j], yy[j]), v[w] // 86400, 400); R["tik"]["samen"] = dict(n=int(w.sum()), basis=O.auc(A0[w], yy), met_ticks=O.auc(bt[w], yy), ci=ci); toon("basis + ticks, voortschrijdend", R["tik"]["samen"])
np.save(os.path.join(TMP, "p_richt.npy"), p0); json.dump(R, open(os.path.join(TMP, "richting.json"), "w"), default=float)
