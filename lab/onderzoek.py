"""Zelfstandig onderzoek: bedenkt hypothesen, toetst ze voortschrijdend (walk-forward), verwerpt ze, en bouwt verder op wat bijna werkte.

    python lab/onderzoek.py <map met *_M5.csv.gz | kluis/harvey.db> [aantal nieuwe ideeën] [pad naar kalender events.csv]

VOORAF VASTGELEGD: drempels komen per kwartaal uit de 24 maanden ervóór. Ontwikkeling tot 25-01-2022, validatie tot 02-06-2024, daarna eindtest.
REJECTED   ontwikkeling, validatie of eindtest netto <= 0
INCONCLUSIVE  overal positief maar niet sterk genoeg, < 100 trades, of sterk genoeg maar nog niet bewezen op TOEKOMSTIGE papertrades
VALIDATED  Holm p < 0,05 over ALLE toetsen ooit + 95%-interval eindtest > 0 + winst bij 1,5x kosten + >= 30 latere papertrades met interval > 0
"""
import itertools, math, random, sys, warnings
warnings.filterwarnings("ignore", message="Mean of empty slice")
import numpy as np, pandas as pd
from basis import *
import handboek as H, register as Reg
H.KOST.setdefault("USDJPY", .012); H.TICK.setdefault("USDJPY", .001); H.ROND.setdefault("USDJPY", .5)
GR = (1643072400, 1717286400)                       # zelfde grenzen als het handboek
USDKANT = dict(XAUUSD=-1, XAGUSD=-1, EURUSD=-1, GBPUSD=-1, USDJPY=1)     # +1: stijgt als de dollar stijgt
KENM = ["r5", "r15", "r30", "r60", "r240", "vol", "compressie", "volume", "spread", "dagpositie", "trend", "usd15", "usd60"]

def kenmerken(s, andere=()):
    """Eén rij per gesloten M15-candle; alles was bekend op de sluiting. Zelfde functie voor backtest en live."""
    T = s.t + 900; k = np.searchsorted(s.t5, T) - 1; c = s.c5; A = H.atr14(s.h, s.l, s.c) / s.c; F = {}
    for m in (5, 15, 30, 60, 240): F[f"r{m}"] = (c[k] / c[np.maximum(k - m // 5, 0)] - 1) / A
    P = lambda x: pd.Series(x)
    F["vol"] = (P(A) / P(A).rolling(1920, min_periods=960).mean()).values
    hr = (P(s.h).rolling(4).max() - P(s.l).rolling(4).min()) / s.c; F["compressie"] = (hr / hr.rolling(1920, min_periods=960).mean()).values
    v = P(s.q.vol.values.astype(float)); slot = P(s.t % 86400); F["volume"] = (v / v.groupby(slot).transform(lambda x: x.rolling(20, min_periods=10).mean().shift(1))).values
    if "spread" in s.d5: sp = P(s.d5.spread.values.astype(float)[k]); F["spread"] = (sp / sp.rolling(1920, min_periods=960).median().clip(lower=1)).values
    else: F["spread"] = np.full(len(T), np.nan)
    dh, dl = P(s.h).groupby(P(s.dag)).cummax().values, P(s.l).groupby(P(s.dag)).cummin().values; F["dagpositie"] = (s.c - dl) / np.maximum(dh - dl, 1e-12)
    F["trend"] = s.tr.astype(float)
    for m in (15, 60):
        u = []
        for a in andere:
            if a.m == s.m: continue
            j = np.searchsorted(a.t5, T) - 1; ok = (j >= m // 5) & (T - a.t5[np.maximum(j, 0)] <= 600); j = np.maximum(j, m // 5)
            u.append(np.where(ok, USDKANT[a.m] * (a.c5[j] / a.c5[j - m // 5] - 1), np.nan))
        with np.errstate(all="ignore"): F[f"usd{m}"] = np.nanmean(u, axis=0) / A if u else np.full(len(T), np.nan)
    return pd.DataFrame(F, index=T).replace([np.inf, -np.inf], np.nan)

class Bank:
    """Houdt per markt de kenmerken, voortschrijdende drempels en uitkomsten klaar, zodat duizenden ideeën snel te toetsen zijn."""
    def __init__(b, markten):
        b.M = markten; b.X = {}; b.tot = int(min(s.t5[-1] for s in markten.values()))
        for m, s in markten.items():
            F = kenmerken(s, list(markten.values())); T = F.index.values; i = np.searchsorted(s.t5, T); i = np.minimum(i, len(s.t5) - 1); ok = s.t5[i] == T
            uit = {}
            for d in (60, 240):
                j = i + d // 5 - 1; g = ok & (j < len(s.t5)); j = np.minimum(j, len(s.t5) - 1); g &= s.t5[j] == T + d * 60 - 300
                u = (T % 86400) / 3600; uit[d] = np.where(g & (np.isin(u, range(6, 19)) if d == 60 else np.isin(u, (7, 11, 15))), (s.c5[j] / s.o5[i] - 1) * 1e4, np.nan)
            kw = pd.PeriodIndex(pd.to_datetime(T, unit="s"), freq="Q"); Q = {}
            for q in kw.unique():
                a, z = int((q - 8).start_time.timestamp()), int(q.start_time.timestamp()); tr = F[(T >= a) & (T < z)]
                if len(tr) > 20000: Q[q] = tr.quantile([.1, .9])
            dr = {(k, w): np.full(len(T), np.nan) for k in KENM for w in (.1, .9)}
            for q, t in Q.items():
                x = kw == q
                for k in KENM: dr[k, .1][x], dr[k, .9][x] = t.loc[.1, k], t.loc[.9, k]
            b.X[m] = dict(F=F, T=T, uit=uit, dr=dr, kost=s.kost / s.c * 1e4, dag=T // 86400, nu={k: dr[k][-1] for k in dr})
    def masker(b, sp):
        x = b.X[sp["markt"]]; m = np.ones(len(x["T"]), bool)
        for k, op in sp["als"]:
            f = x["F"][k].values
            with np.errstate(invalid="ignore"): m &= (f == (1 if op == ">" else -1)) if k == "trend" else f > x["dr"][k, .9] if op == ">" else f < x["dr"][k, .1]
        return m
    def toets(b, sp):
        x = b.X[sp["markt"]]; u = x["uit"][sp["duur"]]; m = b.masker(sp) & np.isfinite(u); r = richting(sp["doe"], x["F"]["r60"].values)[m]
        if not isinstance(r, np.ndarray): r = np.full(m.sum(), r)
        br = r * u[m]; ko = x["kost"][m]; T = x["T"][m]; d = x["dag"][m]; R = {}; per = (T >= GR[0]).astype(int) + (T >= GR[1])
        for p, n in enumerate(("dev", "val", "eind")): q = per == p; R[n] = H.stat(pd.Series((br - ko)[q]), d[q])
        q = per == 0; R["bruto_t"] = H.stat(pd.Series(br[q]), d[q])["t"]; R["bruto"] = float(br[per < 2].mean()) if (per < 2).any() else 0.; R["kost"] = float(ko.mean()) if len(ko) else 0.
        R["stress"] = float((br - 1.5 * ko).mean()) if len(br) else 0.; R["n"] = int(len(br)); R["reeks"] = (T, br - ko); return R
def richting(doe, r60):
    if doe == "long": return np.ones(len(r60))
    if doe == "short": return -np.ones(len(r60))
    z = np.where(np.nan_to_num(r60) >= 0, 1., -1.); return z if doe == "mee" else -z
def naam(sp): return f"{sp['markt']}: als " + " en ".join(f"{k} {'hoog' if o == '>' else 'laag'}" for k, o in sp["als"]) + f" -> {sp['doe']}, {sp['duur']} min"

def bedenk(markten, n, zaad, ouders=()):
    """Nieuwe ideeën: eerst alle enkelvoudige, daarna uitbreidingen van ideeën met het sterkste spoor vóór kosten, daarna vrije combinaties."""
    for m, k, o, d, u in itertools.product(markten, KENM, "<>", ("long", "short", "mee", "tegen"), (60, 240)): yield dict(soort="lab", markt=m, als=[[k, o]], doe=d, duur=u), None
    for sp in ouders:
        for k, o in itertools.product(KENM, "<>"):
            if k not in [x[0] for x in sp["als"]] and len(sp["als"]) < 3: yield dict(sp, als=sorted(sp["als"] + [[k, o]])), Reg.vingerafdruk(sp)
    rng = random.Random(zaad)
    for _ in range(n * 20):
        ks = rng.sample(KENM, rng.choice((2, 3))); yield dict(soort="lab", markt=rng.choice(list(markten)), als=sorted([k, rng.choice("<>")] for k in ks), doe=rng.choice(("long", "short", "mee", "tegen")), duur=rng.choice((60, 240))), None

def oordeel(R, p):
    d, v, e = R["dev"], R["val"], R["eind"]
    if R["n"] < 100 or min(d["n"], v["n"]) < 30: return INCONCLUSIVE, f"te weinig trades ({R['n']})", False
    if d["gem"] <= 0: return REJECTED, f"ontwikkeling {d['gem']:+.2f} bp na kosten", False
    if v["gem"] <= 0: return REJECTED, f"validatie {v['gem']:+.2f} bp na kosten", False
    if e["gem"] <= 0: return REJECTED, f"eindtest {e['gem']:+.2f} bp na kosten", True
    if p < .05 and e["lo"] > 0 and R["stress"] > 0: return INCONCLUSIVE, "KANDIDAAT: wacht op toekomstige papertrades", True
    return INCONCLUSIVE, f"positief maar niet te onderscheiden van geluk (Holm p {p:.2f})", True
def ronde(db, bank, n, zaad=0, log=print):
    """Eén onderzoeksronde. Elke toets telt voor altijd mee in de correctie voor toeval."""
    def reeks(bron, k):
        uit = []
        for sp, ou in bron:
            i = Reg.vingerafdruk(sp)
            if i in gezien or not Reg.mag_testen(db, sp, bank.tot): continue
            gezien.add(i); uit.append((sp, ou, bank.toets(sp)))
            if len(uit) >= k: break
        return uit
    gezien = set(); m = list(bank.M); enkel = 4 * 2 * 2 * len(KENM) * len(m)
    R = reeks(itertools.islice(bedenk(m, 0, zaad), enkel), n)
    sterk = [sp for sp, _, r in sorted(R, key=lambda x: -x[2]["bruto_t"]) if r["dev"]["n"] >= 200][:30]
    if not sterk:
        oud = db.execute("SELECT spec, resultaat FROM hypothese WHERE bron='lab'").fetchall(); oud.sort(key=lambda x: -json.loads(x[1]).get("bruto_t", 0)); sterk = [json.loads(x[0]) for x in oud[:30]]
    if len(R) < n: R += reeks(itertools.islice(bedenk(m, n, zaad, sterk), enkel, None), n - len(R))
    if not R: return []
    eerder = Reg.aantal_toetsen(db); pw = np.array([.5 * math.erfc(r["dev"]["t"] / 2 ** .5) for _, _, r in R]); ix = np.argsort(pw); ph = np.ones(len(R)); top = 0.; N = len(R) + eerder
    for k, i in enumerate(ix): top = max(top, min(1., (N - k) * pw[i])); ph[i] = top
    for (sp, ou, r), p in zip(R, ph):
        st, reden, open_ = oordeel(r, p); r["holm_p"] = float(p); r["reeks_"] = r.pop("reeks")
        bew = {k: v for k, v in r.items() if k != "reeks_"}
        if not open_: bew["eind"] = None; bew["stress"] = None
        bew["netto"] = r["val"]["gem"] if r["val"]["n"] else None
        Reg.leg_vast(db, sp, naam(sp), "lab", st, reden, bew, bank.tot, ou, "toekomsttest" if reden.startswith("KANDIDAAT") else ""); r["status"], r["reden"] = st, reden
    db.commit(); log(f"onderzoek: {len(R)} nieuwe ideeën getoetst, {N} toetsen ooit"); return R

def overfit(R):
    """Hoeveel zegt een goede ontwikkelperiode over de validatie? Rangcorrelatie, en waar de beste 10% terechtkomt."""
    x = pd.DataFrame([(r["dev"]["t"], r["val"]["t"], r["val"]["gem"]) for _, _, r in R if min(r["dev"]["n"], r["val"]["n"]) >= 30], columns=["d", "v", "g"])
    top = x.nlargest(max(len(x) // 10, 1), "d"); return dict(n=len(x), rang=float(x.d.corr(x.v, method="spearman")), top_boven_mediaan=float((top.v > x.v.median()).mean()), top_winst=float((top.g > 0).mean()))
def monte_carlo(net, dag, blokken=(1, 5, 20), n=2000, risico=.0025, zaad=1):
    """Trekt hele handelsdagen in blokken met teruglegging. net in R (of bp/stop). Geeft kans op verlies en de grootste terugval."""
    g = pd.Series(net).groupby(dag).sum().values; rng = np.random.default_rng(zaad); uit = {}
    for b in blokken:
        k = math.ceil(len(g) / b); s = rng.integers(0, max(len(g) - b + 1, 1), (n, k)); p = g[(s[:, :, None] + np.arange(b)).reshape(n, -1) % len(g)][:, :len(g)]
        e = np.cumprod(1 + risico * p, 1); dd = (1 - e / np.maximum.accumulate(np.c_[np.ones(n), e], 1)[:, 1:]).max(1)
        uit[b] = dict(kans_verlies=float((e[:, -1] < 1).mean()), eind_mediaan=float(np.median(e[:, -1]) - 1), eind_5=float(np.quantile(e[:, -1], .05) - 1), terugval_mediaan=float(np.median(dd)), terugval_95=float(np.quantile(dd, .95)))
    return uit

# ------------------------------------------------------------------ wat ging er vooraf aan uitzonderlijke bewegingen?
def auc(x, y):
    ok = np.isfinite(x); x, y = x[ok], y[ok]; n1 = y.sum(); n0 = len(y) - n1
    return float((pd.Series(x).rank().values[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)) if n1 and n0 else float("nan")
def logit(X, y, l2=1., it=30):
    X = np.c_[np.ones(len(X)), X]; w = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -30, 30))); g = X.T @ (p - y) + l2 * np.r_[0, w[1:]]; h = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.eye(len(w)); w -= np.linalg.solve(h, g)
    return w
def voorlopers(bank, nieuws=None, zaad=3):
    """Uitzonderlijk = in de volgende 30 min beweegt de prijs > 4x wat op dat tijdstip normaal is (20 dagen ervoor).
    Controle = 5 momenten op hetzelfde tijdstip, zelfde markt en periode, zonder zo'n beweging. Model leert alleen op de ontwikkelperiode."""
    rng = np.random.default_rng(zaad); alles = []
    for m, s in bank.M.items():
        x = bank.X[m]; T = x["T"]; i = np.searchsorted(s.t5, T); ok = (i + 5 < len(s.t5)); i = np.minimum(i, len(s.t5) - 6); ok &= (s.t5[i] == T) & (s.t5[i + 5] == T + 1500)
        f = np.where(ok, s.c5[i + 5] / s.o5[i] - 1, np.nan); slot = pd.Series(T % 86400); nrm = pd.Series(np.abs(f)).groupby(slot).transform(lambda z: z.rolling(20, min_periods=15).mean().shift(1)).values
        D = x["F"].reset_index(drop=True).copy(); D["T"] = T; D["m"] = m; D["f"] = f; D["groot"] = np.abs(f) > 4 * nrm; D["goed"] = np.isfinite(f) & (nrm > 0)
        for k in (5, 15, 30, 60): D[f"abs{k}"] = D[f"r{k}"].abs()
        D["abs_usd15"] = D.usd15.abs()
        if nieuws is not None:
            n = np.sort(nieuws); j = np.searchsorted(n, T); tot = np.where(j < len(n), n[np.minimum(j, len(n) - 1)] - T, 9e9); D["nieuws"] = np.where(T < n[-1], (tot < 1800).astype(float), np.nan)
        else: D["nieuws"] = np.nan
        alles.append(D[D.goed & ((T % 86400) >= 21600) & ((T % 86400) <= 68400)])
    D = pd.concat(alles, ignore_index=True); per = (D["T"] >= GR[0]).astype(int) + (D["T"] >= GR[1]); K = ["abs5", "abs15", "abs30", "abs60", "vol", "compressie", "volume", "spread", "abs_usd15", "nieuws"]
    groep = D.groupby([D.m, D["T"] % 86400, per]); keus = np.zeros(len(D), bool)
    for _, ix in groep.indices.items():
        g = D.groot.values[ix]; n = g.sum()
        if n: keus[ix[g]] = True; nc = ix[~g]; keus[rng.choice(nc, min(5 * n, len(nc)), replace=False)] = True
    tab = []; C = D[keus & (per < 2)]
    for k in K:
        y = C.groot.values; v = C[k].values.astype(float); a, b = v[y], v[~y]; ok = np.isfinite(a).sum() > 50
        tab.append(dict(kenmerk=k, voor_grote=float(np.nanmean(a)) if ok else None, controle=float(np.nanmean(b)) if ok else None, auc=auc(v, y) if ok else None))
    md = D[KM := ["abs5", "abs15", "abs30", "abs60", "vol", "compressie", "volume", "abs_usd15"]].clip(upper=D[KM].quantile(.995), axis=1); tr = (per == 0).values; md = md.fillna(md[tr].median()); mu, sd = md[tr].mean(), md[tr].std(); Z = ((md - mu) / sd).values
    if tr.sum() < 5000 or D.groot.values[tr].sum() < 50: return dict(tabel=tab, model=None, richting=None, n=0, reden="te weinig historie vóór 2022")
    w = logit(Z[tr], D.groot.values[tr].astype(float)); sc = Z @ w[1:]; gr = np.quantile(sc[tr], .9); uit = {}
    for p, n in enumerate(("ontwikkeling", "validatie", "eindtest")):
        q = (per == p).values; h = q & (sc > gr); y = D.groot.values; uit[n] = dict(momenten=int(q.sum()), grote=int(y[q].sum()), basis=float(y[q].mean()), auc=auc(sc[q], y[q]), kans_bij_alarm=float(y[h].mean()), loos_alarm=float(1 - y[h].mean()))
    E = D[D.groot & (per < 2)]; rt = {k: auc(E[k].values.astype(float), (E.f > 0).values) for k in ("r5", "r15", "r30", "r60", "r240", "usd15", "usd60", "dagpositie", "trend")}
    return dict(tabel=tab, model=uit, richting=rt, n=int(len(E)))

def alarmproef(bank):
    """Kun je het 'grote beweging'-alarm verhandelen? Eén vaste regel: bij een hoge score elk heel uur meegaan met het laatste uur, 60 minuten."""
    uit = {}
    for m in bank.M:
        x = bank.X[m]; F = x["F"]; T = x["T"]
        dr = x["dr"]; al = (F.vol.values > dr["vol", .9]).astype(int) + (F.compressie.values > dr["compressie", .9]) + (F.volume.values > dr["volume", .9]); u = x["uit"][60]; g = (al >= 2) & np.isfinite(u)
        r = np.where(F.r60.values >= 0, 1, -1)[g]; net = r * u[g] - x["kost"][g]; per = (T[g] >= GR[0]).astype(int) + (T[g] >= GR[1]); uit[m] = dict(bruto=float((r * u[g])[per < 2].mean()), **{n: H.stat(pd.Series(net[per == p]), x["dag"][g][per == p]) for p, n in enumerate(("dev", "val", "eind"))})
        if min(uit[m]["dev"]["gem"], uit[m]["val"]["gem"]) <= 0: uit[m]["eind"] = None
    return uit

# ------------------------------------------------------------------ nieuwsverrassing (hoofdstuk 05 en S03 met verwachting)
def getal(x):
    try: x = str(x).strip().replace(",", "").replace("<", ""); f = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12, "%": 1}.get(x[-1:], None); return float(x[:-1]) * f if f else float(x)
    except ValueError: return np.nan
def kalender(pad):
    d = pd.read_csv(pad, dtype=str, on_bad_lines="skip"); d["ny"] = pd.to_datetime(d.timeofevent, format="%y/%m/%d %H:%M", errors="coerce"); d = d[(d.Currency == "USD") & d.ny.notna()]
    t = d.ny.dt.tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC"); d = d[t.notna()].copy(); d["t"] = t.dropna().dt.as_unit("s").astype("int64"); d["ver"] = d.actual.map(getal) - d.forcast.map(getal); return d
GROOT = {"Non-Farm Employment Change": 1, "CPI m/m": 1, "Core CPI m/m": 1, "Core Retail Sales m/m": 1, "ISM Manufacturing PMI": 1, "ISM Services PMI": 1, "Core Durable Goods Orders m/m": 1, "CB Consumer Confidence": 1, "ADP Non-Farm Employment Change": 1, "Unemployment Claims": -1}
def nieuwsproef(M, kal):
    """Verrassing = cijfer - verwachting, gedeeld door de standaardafwijking van EERDERE verrassingen. Instap 5 min na het cijfer, 1 uur, kosten 3x."""
    rij = []
    for ti, teken in GROOT.items():
        e = kal[kal.title.str.strip() == ti].sort_values("t"); e = e.assign(z=teken * e.ver / e.ver.expanding(12).std().shift(1))
        for t, z in zip(e.t, e.z):
            if not np.isfinite(z) or z == 0: continue
            for m, s in M.items():
                i = np.searchsorted(s.t5, t)
                if 0 < i < len(s.t5) - 14 and s.t5[i] == t and s.t5[i + 12] == t + 3600:
                    v = USDKANT[m]; rij.append(dict(t=t, ti=ti, m=m, z=z, r5=v * (s.c5[i] / s.c5[i - 1] - 1) * 1e4, na=v * (s.c5[i + 12] / s.o5[i + 1] - 1) * 1e4, kost=3 * s.kost / s.c5[i] * 1e4))
    d = pd.DataFrame(rij); uit = {}
    if not len(d): return uit
    for m, x in d.groupby("m"):
        g = x[x.z.abs() > 1]; sg = np.sign(g.z); uit[m] = dict(n=int(len(x)), corr_eerste5=float(np.corrcoef(x.z.clip(-3, 3), x.r5)[0, 1]), n_groot=int(len(g)), eerste5=float((sg * g.r5).mean()), daarna_bruto=float((sg * g.na).mean()), daarna=H.stat(sg * g.na - g.kost, g.t // 86400))
    return uit

def laad_markten(bron, welke=("XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY"), log=print):
    M = {}
    for m in welke:
        d = H.laad(bron, m)
        if d is None: log(f"{m}: DATA_MISSING")
        else: M[m] = H.Markt(m, d)
    return M
if __name__ == "__main__":
    db = verbind(os.environ.get("LAB_DB")); print("geschiedenis geladen:", Reg.laad_geschiedenis(db)); M = laad_markten(sys.argv[1]); b = Bank(M); n = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    R = ronde(db, b, n, int(b.tot // 86400)); kal = kalender(sys.argv[3]) if len(sys.argv) > 3 else None
    if R:
        print("status:", pd.Series([r["status"] for *_, r in R]).value_counts().to_dict()); print("overfitting:", overfit(R))
        for sp, _, r in sorted(R, key=lambda x: -x[2]["dev"]["t"])[:12]: print(f"{naam(sp):75s} bruto {r['bruto']:+.2f} kost {r['kost']:.2f} | dev {r['dev']['gem']:+.2f} t{r['dev']['t']:+.1f} n{r['dev']['n']} | val {r['val']['gem']:+.2f} t{r['val']['t']:+.1f} | {r['reden']}")
        for sp, _, r in R:
            if r["status"] == INCONCLUSIVE and r["n"] >= 100 and min(r["dev"]["n"], r["val"]["n"]) >= 30: print("OVER:", naam(sp), r["reden"], {k: (round(r[k]["gem"], 2), round(r[k]["t"], 1), r[k]["n"]) for k in ("dev", "val", "eind")}, "stress", round(r["stress"], 2))
    v = voorlopers(b, kal[kal.Impact == "3"].t.values if kal is not None else None); print(pd.DataFrame(v["tabel"]).round(3).to_string()); print(pd.DataFrame(v["model"]).round(3).to_string()); print("richting (0,5 = gokken):", {k: round(x, 3) for k, x in v["richting"].items()}, "n", v["n"])
    print("alarmproef:", json.dumps(alarmproef(b)))
    zet(db, "drempels", {m: {f"{k}|{w}": (None if not np.isfinite(v) else float(v)) for (k, w), v in x["nu"].items()} for m, x in b.X.items()}); zet(db, "onderzoek_tot", b.tot)
    np_ = nieuwsproef(M, kal) if kal is not None else None; print("nieuws:", json.dumps(np_, indent=1) if np_ else "DATA_MISSING")
    db.execute("INSERT INTO ontdekking VALUES(?,?,?,?)", (nu_iso(), "voorlopers", "Wat ging vooraf aan grote bewegingen", json.dumps(v))); db.execute("INSERT INTO ontdekking VALUES(?,?,?,?)", (nu_iso(), "nieuws", "Reactie op verrassingen", json.dumps(np_))); db.commit()
