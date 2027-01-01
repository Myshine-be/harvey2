"""Fase 2: voorspellingen van grote bewegingen, met één specialist per markt tegenover één gezamenlijk model.

VOORAF VASTGELEGD (01-01-2027, vóór de eerste uitkomst):
  moment     elk gesloten kwartier, 06:00-19:00 UTC; instap op de open van de volgende M5-candle
  groot      binnen h minuten verwijdert de prijs zich meer dan 3x zo ver van de instap als op dat tijdstip normaal is
             (gemiddelde uitslag van de 20 vorige handelsdagen op hetzelfde tijdstip). Op = omhoog, neer = omlaag.
  horizonten 5, 15, 30, 60, 120 minuten
  leren      voortschrijdend: per half jaar opnieuw, op de 4 jaar ervoor, met 1 dag tussenruimte. Nooit op de toekomst.
  keuze      model en drempel worden gekozen op 2019 t/m jan 2022 (ontwikkeling). Daarna één keer: validatie en eindtest.
  basis      altijd mee: 'altijd de gemiddelde kans' en een logistisch model met alleen de volatiliteit.
  alarm      drempel = de hoogste 10% kansen in de leerdata (zoals voorheen); ook gemeld: de F1-beste drempel uit de leerdata
"""
import json, math, sys, time, warnings
import numpy as np, pandas as pd
from basis import *
import handboek as H, onderzoek as O
warnings.filterwarnings("ignore")
HOR = (5, 15, 30, 60, 120); K_GROOT = 3.
KEN = ["abs5", "abs15", "abs30", "abs60", "abs240", "vol", "compressie", "volume", "spread", "abs_usd15", "abs_usd60", "dagmidden", "uur_sin", "uur_cos", "norm"]
RICHT = ["r5", "r15", "r30", "r60", "r240", "dagpositie", "trend", "usd15", "usd60"]

def tabel(M, m):
    """Alle momenten van één markt: kenmerken (bekend op T) en uitkomsten (erna). Uitkomsten zitten in aparte kolommen y_*."""
    s = M[m]; F = O.kenmerken(s, list(M.values())); T = F.index.values; D = F.reset_index(drop=True); D.insert(0, "T", T); D.insert(1, "m", m)
    for k in (5, 15, 30, 60, 240): D[f"abs{k}"] = D[f"r{k}"].abs()
    for k in (15, 60): D[f"abs_usd{k}"] = D[f"usd{k}"].abs()
    D["dagmidden"] = (D.dagpositie - .5).abs(); u = (T % 86400) / 3600; D["uur_sin"], D["uur_cos"] = np.sin(u * np.pi / 12), np.cos(u * np.pi / 12); i = np.searchsorted(s.t5, T); n5 = len(s.t5); slot = pd.Series(T % 86400); ok0 = (i < n5) & (s.t5[np.minimum(i, n5 - 1)] == T); e = s.o5[np.minimum(i, n5 - 1)]
    sl = lambda x, v: pd.Series(x).groupby(slot).transform(lambda z: z.rolling(20, min_periods=15).mean().shift(1)).values
    for h in HOR:
        k = h // 5; W = lambda x, f: f(np.stack([x[np.minimum(i + j, n5 - 1)] for j in range(k)]), axis=0); z = np.minimum(i + k - 1, n5 - 1); ok = ok0 & (s.t5[z] == T + h * 60 - 300); op = np.where(ok, W(s.h5, np.max) / e - 1, np.nan) * 1e4; ne = np.where(ok, 1 - W(s.l5, np.min) / e, np.nan) * 1e4; uit = np.maximum(op, ne); nm = sl(uit, 0)
        D[f"y_op{h}"], D[f"y_neer{h}"], D[f"y_uit{h}"], D[f"y_ret{h}"], D[f"nrm{h}"] = op, ne, uit, np.where(ok, s.c5[z] / e - 1, np.nan) * 1e4, nm; D[f"g{h}"] = np.where(ok & (nm > 0), uit > K_GROOT * nm, np.nan); D[f"gop{h}"] = np.where(ok & (nm > 0), op > K_GROOT * nm, np.nan); D[f"gneer{h}"] = np.where(ok & (nm > 0), ne > K_GROOT * nm, np.nan)
    D["norm"] = D.nrm30 / pd.Series(D.nrm30).rolling(1300, min_periods=300).mean().shift(1); D["kost"] = s.kost / s.c * 1e4; return D[(u >= 6) & (u <= 19) & (T >= 1420070400 + 86400 * 120)].reset_index(drop=True)

LANDEN = dict(XAUUSD=("USD",), XAGUSD=("USD",), EURUSD=("USD", "EUR"), GBPUSD=("USD", "GBP"), USDJPY=("USD", "JPY")); NWS = ["nws_voor", "nws_na"]
def nieuws_kolommen(T, m, kal):
    """Komt er binnen 30 min gepland zwaar nieuws aan, of kwam het de laatste 30 min? kal = {land: gesorteerde tijden}. Het tijdstip staat vooraf vast; de uitkomst wordt niet gebruikt."""
    n = np.sort(np.concatenate([kal.get(l, np.array([], float)) for l in LANDEN[m]])).astype(float)
    if not len(n): return np.zeros(len(T)), np.zeros(len(T))
    j = np.searchsorted(n, T); return (np.where(j < len(n), n[np.minimum(j, len(n) - 1)] - T, 9e9) < 1800).astype(float), (np.where(j > 0, T - n[np.maximum(j - 1, 0)], 9e9) < 1800).astype(float)
def kalender_csv(pad):
    c = pd.read_csv(pad, dtype=str, on_bad_lines="skip"); c["ny"] = pd.to_datetime(c.timeofevent, format="%y/%m/%d %H:%M", errors="coerce"); c = c[(c.Impact == "3") & c.ny.notna()]; t = c.ny.dt.tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC"); c = c[t.notna()].assign(t=t.dropna().dt.as_unit("s").astype("int64")); return {l: np.sort(g.t.values.astype(float)) for l, g in c.groupby("Currency")}, int(c.t.max())

# ------------------------------------------------------------------ modellen
class Basis:
    def fit(s, X, y): s.p = y.mean(); return s
    def predict_proba(s, X): return np.c_[np.full(len(X), 1 - s.p), np.full(len(X), s.p)]
class Logit:
    """Eigen logistisch model (numpy): draait ook op de laptop zonder extra pakketten."""
    def __init__(s, kol=None, l2=10.): s.kol, s.l2 = kol, l2
    def _z(s, X): X = np.asarray(X, float)[:, s.kol] if s.kol is not None else np.asarray(X, float); X = np.where(np.isfinite(X), X, s.med); return (np.clip(X, s.lo, s.hi) - s.mu) / s.sd
    def fit(s, X, y):
        X0 = np.asarray(X, float)[:, s.kol] if s.kol is not None else np.asarray(X, float); s.med = np.nan_to_num(np.nanmedian(X0, 0)); Z = np.where(np.isfinite(X0), X0, s.med); s.lo, s.hi = np.quantile(Z, (.002, .998), axis=0); Z = np.clip(Z, s.lo, s.hi); s.mu, s.sd = Z.mean(0), np.maximum(Z.std(0), 1e-9); s.w = O.logit((Z - s.mu) / s.sd, np.asarray(y, float), s.l2); return s
    def predict_proba(s, X): p = 1 / (1 + np.exp(-np.clip(s.w[0] + s._z(X) @ s.w[1:], -30, 30))); return np.c_[1 - p, p]
    def als_dict(s): return {k: (None if getattr(s, k) is None else np.asarray(getattr(s, k)).tolist()) for k in ("kol", "med", "lo", "hi", "mu", "sd", "w")}
    @classmethod
    def uit_dict(c, d): s = c(); [setattr(s, k, None if v is None else np.array(v)) for k, v in d.items()]; return s
class HMMlogit:
    """Verborgen-regimemodel: 3 regimes op volatiliteit en bewegelijkheid; de regimekansen (alleen vooruit gefilterd) gaan in een logistisch model."""
    KH = ("vol", "compressie", "volume")
    def __init__(s, k): s.k = k
    def _obs(s, X): Z = np.log(np.clip(np.nan_to_num(np.asarray(X, float)[:, s.k], nan=1.), .05, 20)); return Z
    def _filter(s, Z):
        from scipy.stats import multivariate_normal as mn
        B = np.stack([mn.logpdf(Z, s.h.means_[i], s.h.covars_[i]) for i in range(3)], 1); B = np.exp(B - B.max(1, keepdims=True)); a = np.zeros_like(B); p = s.h.startprob_; A = s.h.transmat_
        for t in range(len(Z)): p = (p @ A if t else p) * B[t]; p = p / max(p.sum(), 1e-300); a[t] = p
        return a[:, 1:]
    def fit(s, X, y):
        from hmmlearn.hmm import GaussianHMM
        Z = s._obs(X); s.h = GaussianHMM(3, "full", n_iter=25, random_state=1, min_covar=1e-3).fit(Z[-60000:]); s.l = Logit().fit(np.c_[Z, s._filter(Z)], y); return s
    def predict_proba(s, X): Z = s._obs(X); return s.l.predict_proba(np.c_[Z, s._filter(Z)])
def maak(naam, kol, n):
    """Bewust kleine, vaste instellingen: niets is op de uitkomst afgesteld."""
    if naam == "basis": return Basis()
    if naam == "alleen volatiliteit": return Logit([kol.index("vol")])
    if naam == "logistisch": return Logit()
    if naam == "HMM": return HMMlogit([kol.index(k) for k in HMMlogit.KH])
    if naam == "random forest": from sklearn.ensemble import RandomForestClassifier as C; return _vul(C(200, max_depth=8, min_samples_leaf=200, max_samples=.3, n_jobs=2, random_state=1))
    if naam == "XGBoost": from xgboost import XGBClassifier as C; return C(n_estimators=200, max_depth=4, learning_rate=.05, subsample=.7, colsample_bytree=.7, min_child_weight=50, reg_lambda=10, n_jobs=2, random_state=1, tree_method="hist")
    if naam == "LightGBM": from lightgbm import LGBMClassifier as C; return C(n_estimators=200, num_leaves=15, learning_rate=.05, subsample=.7, subsample_freq=1, colsample_bytree=.7, min_child_samples=200, reg_lambda=10, n_jobs=2, random_state=1, verbose=-1)
    if naam == "CatBoost": from catboost import CatBoostClassifier as C; return C(iterations=200, depth=4, learning_rate=.05, l2_leaf_reg=10, random_seed=1, thread_count=2, verbose=0, allow_writing_files=False)
    if naam == "neuraal netwerk":
        from sklearn.neural_network import MLPClassifier as C; return _vul(C((16,), alpha=1., max_iter=12, batch_size=1024, random_state=1), schaal=True)      # invoer afgekapt en geschaald zoals het logistische model
class _vul:
    def __init__(s, m, schaal=False): s.m, s.sch = m, schaal
    def _v(s, X):
        X = np.asarray(X, float); X = np.where(np.isfinite(X), X, s.med); return (np.clip(X, s.lo, s.hi) - s.mu) / s.sd if s.sch else X
    def fit(s, X, y):
        X = np.asarray(X, float); s.med = np.nan_to_num(np.nanmedian(X, 0)); Z = np.where(np.isfinite(X), X, s.med); s.lo, s.hi = np.quantile(Z, (.002, .998), axis=0); Z = np.clip(Z, s.lo, s.hi); s.mu, s.sd = Z.mean(0), np.maximum(Z.std(0), 1e-9); s.m.fit(s._v(X), y); return s
    def predict_proba(s, X): return s.m.predict_proba(s._v(X))
MODELLEN = ("basis", "alleen volatiliteit", "logistisch", "HMM", "random forest", "XGBoost", "LightGBM", "CatBoost", "neuraal netwerk")

def halfjaren(tot): g = pd.date_range("2019-01-01", "2035-01-01", freq="6MS"); return [(int(a.timestamp()), int(b.timestamp())) for a, b in zip(g, g[1:]) if a.timestamp() < tot]
def vooruit(D, doel, naam, kol=KEN, per_markt=True, jaren=4):
    """Voorspelling voor elk moment vanaf 2019, telkens door een model dat alleen het verleden kent. Geeft (kans, drempel top-10%, drempel beste F1)."""
    p, d10, df = (np.full(len(D), np.nan) for _ in range(3)); T, y = D["T"].values, D[doel].values.astype(float); X = D[kol].values.astype(float); h = int("".join(c for c in doel if c.isdigit())); groepen = [D.m.values == m for m in D.m.unique()] if per_markt else [np.ones(len(D), bool)]
    for a, b in halfjaren(T.max()):
        for g in groepen:
            tr = g & (T < a - 86400 - h * 60) & (T >= a - jaren * 365 * 86400) & np.isfinite(y); te = g & (T >= a) & (T < b)
            if tr.sum() < 10000 or y[tr].sum() < 50 or not te.any(): continue
            o = np.argsort(T[tr], kind="stable"); mo = maak(naam, list(kol), tr.sum()); mo.fit(X[tr][o], y[tr][o].astype(int)); q = mo.predict_proba(X[tr])[:, 1]; p[te] = mo.predict_proba(X[te])[:, 1]; d10[te] = np.quantile(q, .9); gr = np.unique(np.quantile(q, np.linspace(.5, .995, 60))); f = [2 * (y[tr] * (q > c)).sum() / max(y[tr].sum() + (q > c).sum(), 1) for c in gr]; df[te] = gr[int(np.argmax(f))]
    return p, d10, df

# ------------------------------------------------------------------ maatstaven
def maten(y, p, d10, df):
    ok = np.isfinite(y) & np.isfinite(p); y, p, d10, df = (x[ok] for x in (y.astype(float), p, d10, df)); n, b = len(y), y.mean() if len(y) else np.nan
    if n < 100 or y.sum() < 5: return None
    o = np.argsort(-p, kind="stable"); tp = np.cumsum(y[o]); pr = tp / np.arange(1, n + 1); laatste = np.r_[np.diff(p[o]) != 0, True]; rc = tp[laatste] / y.sum(); prauc = float(np.sum(np.diff(np.r_[0, rc]) * pr[laatste])); uit = dict(n=int(n), basiskans=float(b), roc_auc=O.auc(p, y > 0), pr_auc=prauc, brier=float(((p - y) ** 2).mean()), brier_basis=float(b * (1 - b)))
    uit["brier_winst"] = 1 - uit["brier"] / uit["brier_basis"]; qs = pd.qcut(pd.Series(p).rank(method="first"), 10, labels=False).values; uit["kalibratie"] = [(float(p[qs == q].mean()), float(y[qs == q].mean())) for q in range(10)]; uit["kalibratiefout"] = float(np.mean([abs(a - c) for a, c in uit["kalibratie"]]))
    for nm, d in (("top10", d10), ("f1", df)): a = p > d; t = (a & (y > 0)).sum(); uit[nm] = dict(alarmen=int(a.sum()), precisie=float(t / max(a.sum(), 1)), recall=float(t / y.sum()), f1=float(2 * t / max(a.sum() + y.sum(), 1)), vals_positief=float((a & (y == 0)).sum() / max((y == 0).sum(), 1)))
    return uit
def blok_bootstrap(f, dag, n=300, blok=5, zaad=1):
    """95%-interval door blokken van handelsdagen te trekken: momenten binnen een dag zijn niet onafhankelijk. f(indices) -> getal."""
    d, inv = np.unique(dag, return_inverse=True); plek = np.split(np.argsort(inv, kind="stable"), np.cumsum(np.bincount(inv))[:-1]); rng = np.random.default_rng(zaad); k = math.ceil(len(d) / blok); uit = []
    for _ in range(n): s = rng.integers(0, max(len(d) - blok + 1, 1), k); ix = np.concatenate([plek[j] for a in s for j in range(a, min(a + blok, len(d)))]); uit.append(f(ix))
    return float(np.nanquantile(uit, .025)), float(np.nanquantile(uit, .975))
def periode(T): return (T >= O.GR[0]).astype(int) + (T >= O.GR[1])

# ------------------------------------------------------------------ live: bevroren specialisten (alleen numpy nodig)
class Ridge:
    def __init__(s, l2=100.): s.l2 = l2
    def _z(s, X): X = np.asarray(X, float); X = np.where(np.isfinite(X), X, s.med); return np.c_[np.ones(len(X)), (np.clip(X, s.lo, s.hi) - s.mu) / s.sd]
    def fit(s, X, y): X = np.asarray(X, float); s.med = np.nan_to_num(np.nanmedian(X, 0)); Z = np.where(np.isfinite(X), X, s.med); s.lo, s.hi = np.quantile(Z, (.002, .998), axis=0); Z = np.clip(Z, s.lo, s.hi); s.mu, s.sd = Z.mean(0), np.maximum(Z.std(0), 1e-9); A = s._z(X); s.w = np.linalg.solve(A.T @ A + s.l2 * np.eye(A.shape[1]), A.T @ np.asarray(y, float)); return s
    def predict(s, X): return s._z(X) @ s.w
    def als_dict(s): return {k: np.asarray(getattr(s, k)).tolist() for k in ("med", "lo", "hi", "mu", "sd", "w")}
    @classmethod
    def uit_dict(c, d): s = c(); [setattr(s, k, np.array(v)) for k, v in d.items()]; return s
ALLES = KEN + RICHT
class Bomen:
    """Rekent een getraind XGBoost-model na met alleen numpy, zodat de laptop geen extra pakketten nodig heeft."""
    def __init__(s, d): s.b = d["start"]; s.t = [tuple(np.array(x) for x in t) for t in d["bomen"]]
    @staticmethod
    def uit_xgb(mo, X):
        import json as J; B = []
        for t in mo.get_booster().get_dump(dump_format="json"):
            n = {}; st = [J.loads(t)]
            while st: k = st.pop(); n[k["nodeid"]] = k; st += k.get("children", [])
            K = max(n) + 1; f, g, ja, nee, mis, w = [-1] * K, [0.] * K, [0] * K, [0] * K, [0] * K, [0.] * K
            for i, k in n.items():
                if "leaf" in k: w[i] = k["leaf"]
                else: f[i], g[i], ja[i], nee[i], mis[i] = int(k["split"][1:]), float(np.float32(k["split_condition"])), k["yes"], k["no"], k["missing"]
            B.append((f, g, ja, nee, mis, w))
        d = dict(start=0., bomen=B); d["start"] = float(np.median(mo.predict(X[:500], output_margin=True) - Bomen(d).marge(X[:500]))); return d
    def marge(s, X):
        X = np.asarray(X, np.float32); uit = np.full(len(X), s.b, float); r = np.arange(len(X))
        for f, g, ja, nee, mis, w in s.t:
            i = np.zeros(len(X), int)
            while (m := f[i] >= 0).any(): x = X[r, np.maximum(f[i], 0)]; i = np.where(m, np.where(np.isnan(x), mis[i], np.where(x < g[i].astype(np.float32), ja[i], nee[i])), i)
            uit += w[i]
        return uit
    def predict_proba(s, X): p = 1 / (1 + np.exp(-s.marge(X))); return np.c_[1 - p, p]
def train_live(M, jaren=4, log=print, kal=None):
    """Hoofdmodel: één gezamenlijk XGBoost-model (won de vergelijking op de ontwikkelperiode). Ernaast, ter vergelijking, per markt een logistische
    specialist en het simpelste model. Resultaat is gewone JSON en wordt daarna bevroren."""
    uit = dict(kenmerken=KEN, alles=ALLES, k_groot=K_GROOT, modellen={}, gezamenlijk={}, nieuws={}); TB = {m: tabel(M, m) for m in M}; heel = TB; TB = {m: D[D["T"] >= D["T"].max() - jaren * 365 * 86400] for m, D in TB.items()}
    for h in HOR:
        d = pd.concat([D[D[f"g{h}"].notna()] for D in TB.values()]); XX = d[KEN].values.astype(np.float32); mo = maak("XGBoost", KEN, 0).fit(XX, d[f"g{h}"].values.astype(int)); b = Bomen.uit_xgb(mo, XX); q = mo.predict_proba(XX)[:, 1]; f = float(np.abs(Bomen(b).predict_proba(XX[:3000])[:, 1] - q[:3000]).max()); assert f < 1e-5, f
        uit["gezamenlijk"][str(h)] = dict(b, alarm=float(np.quantile(q, .9)), sterk=beste_f1(d[f"g{h}"].values.astype(float), q)); log(f"gezamenlijk {h} min: {len(d):,} momenten, narekenfout {f:.1e}")
    if kal:                                                                        # zelfde model, met de geplande nieuwskalender; leert op de jaren waarvoor een kalender bestaat
        ev, eind = kal
        for h in HOR:
            L_ = []
            for m, D in heel.items(): d = D[(D["T"] <= eind - 86400) & (D["T"] >= eind - jaren * 365 * 86400) & D[f"g{h}"].notna()].copy(); d["nws_voor"], d["nws_na"] = nieuws_kolommen(d["T"].values, m, ev); L_.append(d)
            d = pd.concat(L_); XX = d[KEN + NWS].values.astype(np.float32); y = d[f"g{h}"].values.astype(int); mo = maak("XGBoost", KEN, 0).fit(XX, y); b = Bomen.uit_xgb(mo, XX); q = mo.predict_proba(XX)[:, 1]; assert np.abs(Bomen(b).predict_proba(XX[:3000])[:, 1] - q[:3000]).max() < 1e-5; uit["nieuws"][str(h)] = dict(b, alarm=float(np.quantile(q, .9)), sterk=beste_f1(y.astype(float), q), getraind_tot=eind); log(f"met nieuws {h} min: {len(d):,} momenten")
    for m in M:
        D = TB[m]; G = uit["modellen"][m] = dict(getraind_tot=int(D["T"].max()), rijen=len(D))
        for h in HOR:
            d = D[D[f"g{h}"].notna()]; y = d[f"g{h}"].values.astype(int); a = Logit().fit(d[KEN].values, y); q = a.predict_proba(d[KEN].values)[:, 1]; z = np.clip(d[f"y_ret{h}"] / d[f"nrm{h}"], -8, 8)
            G[str(h)] = dict(groot=a.als_dict(), basis=Logit([KEN.index("vol")]).fit(d[KEN].values, y).als_dict(), op=Logit().fit(d[ALLES].values, d[f"gop{h}"].values.astype(int)).als_dict(), neer=Logit().fit(d[ALLES].values, d[f"gneer{h}"].values.astype(int)).als_dict(), basiskans=float(y.mean()), alarm=float(np.quantile(q, .9)),
                             uitslag_op=Ridge().fit(d[ALLES].values, d[f"y_op{h}"] / d[f"nrm{h}"]).als_dict(), uitslag_neer=Ridge().fit(d[ALLES].values, d[f"y_neer{h}"] / d[f"nrm{h}"]).als_dict(), rendement=Ridge().fit(d[ALLES].values, z).als_dict())
        log(f"specialist {m}: {len(D):,} momenten")
    return uit
def beste_f1(y, q): gr = np.unique(np.quantile(q, np.linspace(.5, .995, 60))); return float(gr[int(np.argmax([2 * (y * (q > c)).sum() / max(y.sum() + (q > c).sum(), 1) for c in gr]))])
class Voorspeller:
    """Doet elk kwartier voorspellingen met bevroren modellen en vult later de werkelijke uitkomst in."""
    def __init__(s, versie, data):
        s.v, s.d = versie, data; s.b = {int(h): Bomen(x) for h, x in data["gezamenlijk"].items()}; s.n = {int(h): Bomen(x) for h, x in data.get("nieuws", {}).items()}; L_, R_ = Logit.uit_dict, Ridge.uit_dict
        for x in data["modellen"].values():
            for h in HOR: g = x[str(h)]; g["_"] = {**{k: L_(g[k]) for k in ("groot", "basis", "op", "neer")}, **{k: R_(g[k]) for k in ("uitslag_op", "uitslag_neer", "rendement")}}
    def rij(s, D, j, m, kal=None):
        """Voorspelling voor rij j. Gebruikt alleen kenmerkkolommen, nooit y_* of g*."""
        X, A = D[KEN].values[[j]].astype(float), D[ALLES].values[[j]].astype(float); uit = {}
        for h in HOR:
            g = s.d["modellen"][m][str(h)]; f = g["_"]; nm = float(D[f"nrm{h}"].values[j]); p = {k: float(f[k].predict_proba(A if k in ("op", "neer") else X)[0, 1]) for k in ("groot", "basis", "op", "neer")}; pg = float(s.b[h].predict_proba(X)[0, 1]); pn = None if kal is None or h not in s.n else float(s.n[h].predict_proba(np.c_[X, *(z for z in nieuws_kolommen(np.array([float(D["T"].values[j])]), m, kal))])[0, 1]); o, n = (max(0., float(f[k].predict(A)[0])) * nm for k in ("uitslag_op", "uitslag_neer")); r = float(f["rendement"].predict(A)[0]) * nm
            uit[h] = dict(p_groot=pg, p_spec=p["groot"], p_vol=p["basis"], p_op=p["op"], p_neer=p["neer"], basiskans=g["basiskans"], alarm=int(pg > s.d["gezamenlijk"][str(h)]["alarm"]), p_nws=pn, sterk=int(pn > s.d["nieuws"][str(h)]["sterk"]) if pn is not None else int(pg > s.d["gezamenlijk"][str(h)]["sterk"]), grootte_bp=max(o, n), tegen_bp=n if r >= 0 else o, rendement_bp=r, netto_bp=abs(r) - float(D.kost.values[j]), kost_bp=float(D.kost.values[j]))
        return uit
    def doe(s, db, T, M, kost=None, kal=None):
        for m in M:
            if m not in s.d["modellen"]: continue
            D = tabel(M, m); j = np.flatnonzero(D["T"].values == T)
            if kost and len(j): D.loc[j[0], "kost"] = kost(m) or D.kost.values[j[0]]
            if len(j) and np.isfinite(D.nrm120.values[j[0]]):
                for h, p in s.rij(D, j[0], m, kal).items(): db.execute("INSERT OR IGNORE INTO voorspelling(versie,t,sym,h,p_groot,p_spec,p_vol,p_op,p_neer,basiskans,alarm,meer,dag,p_nws,sterk) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (s.v, int(T), m, h, p["p_groot"], p["p_spec"], p["p_vol"], p["p_op"], p["p_neer"], p["basiskans"], p["alarm"], json.dumps({k: round(v, 4) for k, v in p.items() if k.endswith("_bp")}), dagvan(T), p["p_nws"], p["sterk"]))
            ix = dict(zip(D["T"].values.tolist(), range(len(D))))
            for t, h in db.execute("SELECT t, h FROM voorspelling WHERE versie=? AND sym=? AND groot IS NULL AND t+h*60<=?", (s.v, m, T)).fetchall():
                i = ix.get(t)
                if i is None or not np.isfinite(D[f"g{h}"].values[i].astype(float)): continue
                db.execute("UPDATE voorspelling SET groot=?, op=?, neer=?, w_op=?, w_neer=?, w_ret=? WHERE versie=? AND t=? AND sym=? AND h=?", (*(int(D[f"{k}{h}"].values[i]) for k in ("g", "gop", "gneer")), *(float(D[f"{k}{h}"].values[i]) for k in ("y_op", "y_neer", "y_ret")), s.v, t, m, h))
        db.commit()
def stand(db, versie, van="0000", tot="9999", h=30, sym=None):
    """Alle maatstaven op echte, bevroren voorspellingen."""
    r = db.execute("SELECT p_groot, p_vol, groot, alarm, p_spec, p_nws, sterk FROM voorspelling WHERE versie=? AND h=? AND groot IS NOT NULL AND dag>=? AND dag<=?" + (" AND sym=?" if sym else ""), (versie, h, van, tot, *([sym] if sym else []))).fetchall()
    if not r: return None
    p, v, y, al, sp = (np.array([x[i] for x in r], float) for i in range(5)); b = y.mean(); raak = int((al * y).sum()); u = dict(n=len(y), grote=int(y.sum()), basiskans=float(b), alarmen=int(al.sum()), raak=raak, precisie=float(raak / al.sum()) if al.sum() else None, recall=float(raak / y.sum()) if y.sum() else None, brier=float(((p - y) ** 2).mean()), brier_vol=float(((v - y) ** 2).mean()), brier_spec=float(((sp - y) ** 2).mean()), auc_spec=O.auc(sp, y > 0) if 0 < y.sum() < len(y) else None, auc_vol=O.auc(v, y > 0) if 0 < y.sum() < len(y) else None, verwacht=float(p.mean()), auc=O.auc(p, y > 0) if 0 < y.sum() < len(y) else None, pr_auc=None)
    st = np.array([x[6] or 0 for x in r], float); u.update(sterk=int(st.sum()), sterk_raak=int((st * y).sum())); nz = np.array([np.nan if x[5] is None else x[5] for x in r], float); g = np.isfinite(nz); u["auc_nws"] = O.auc(nz[g], y[g] > 0) if g.any() and 0 < y[g].sum() < g.sum() else None
    if y.sum(): o = np.argsort(-p, kind="stable"); u["pr_auc"] = float((y[o] * np.cumsum(y[o]) / np.arange(1, len(y) + 1)).sum() / y.sum())
    return u
