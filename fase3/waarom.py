"""FASE 3, deel 7: waarom wordt een voorspelde beweging geen winst? Ontleding in richting, kosten, timing, grootte, uitgang en stabiliteit.
Vooraf vastgelegde proeven (alleen ontwikkeling + validatie; eindtest opent alleen als beide positief zijn):
  BEVESTIGING  na een streng alarm 5 minuten wachten en meegaan met die eerste 5 minuten, sluiten op 30 minuten
  BEIDE KANTEN na een streng alarm wachten tot de prijs 1x de normale uitslag wegloopt (omhoog of omlaag) en dan meegaan; stop = terug op het vertrekpunt; dicht na 60 min
  UITGANGEN    6 vaste uitgangen op dezelfde instappen"""
from gemeen import *
D = basis("", ""); R = {}; M = O.laad_markten("/home/claude/vijf"); T = D["T"].values; per = D.per.values; mk = D.m.values; al = X.KEN + X.RICHT
p = os.path.join(TMP, "richt.npy")
if not os.path.exists(p): np.save(p, np.stack([X.vooruit(D, "gop30", "logistisch", al)[0], X.vooruit(D, "gneer30", "logistisch", al)[0]]))
a, b = np.load(p); D["ver"] = np.log(np.maximum(a, 1e-9) / np.maximum(b, 1e-9)); ok = np.isfinite(D.y_ret30.values) & np.isfinite(D.ver.values) & np.isfinite(D.p_xgb.values); half = T % 1800 == 0
# 1. richting, kosten en grootte: welke trefkans is nodig, en welke halen we?
toon("alarm / markt: gem |beweging| bp, kosten echt, nodig om quitte te spelen, gehaald, perfecte richting netto"); R["trefkans"] = []
for nm, g in (("elk moment", ok), ("alarm (top 10%)", ok & D.alarm10.values), ("streng alarm", ok & D.streng.values), ("streng + nieuws", ok & D.streng_nws.values)):
    for m in ("alle", *MK):
        q = g & half & (per < 2) & ((mk == m) if m != "alle" else True)
        if q.sum() < 30: continue
        r = D.y_ret30.values[q]; s = np.sign(D.ver.values[q]); ab = np.abs(r); ke = D.kost_echt.values[q]; kv = D.kost.values[q]; hit = float((s * r > 0).mean()); w = float((s * r).mean() / ab.mean()); ci = X.blok_bootstrap(lambda i: (s[i] * r[i]).mean(), T[q] // 86400, 300)
        R["trefkans"].append(x := dict(alarm=nm, markt=m, n=int(q.sum()), beweging=float(ab.mean()), kost_echt=float(ke.mean()), kost_vast=float(kv.mean()), nodig=.5 + float(ke.mean() / ab.mean()) / 2, gehaald=hit, gewogen=.5 + w / 2, bruto=float((s * r).mean()), bruto_ci=ci, netto_echt=float((s * r - ke).mean()), perfect=float((ab - ke).mean()), mfe=float(np.maximum(D.y_op30.values[q], D.y_neer30.values[q]).mean())))
        toon(f"{nm:16s} {m:7s} n {x['n']:6d} |bew| {x['beweging']:5.1f} kost {x['kost_echt']:.2f} nodig {100*x['nodig']:.1f}% gehaald {100*x['gehaald']:.1f}% (gewogen {100*x['gewogen']:.1f}%) bruto {x['bruto']:+.2f} [{ci[0]:+.2f},{ci[1]:+.2f}] netto {x['netto_echt']:+.2f} perfect {x['perfect']:+.1f}")
# 2. instap te laat? hoeveel is al gebeurd vóór het alarm, en hoe snel komt de rest
q = ok & D.streng.values & (per < 2); g = q & (D.g30.values == 1); eenz = g & ((D.gop30.values == 1) != (D.gneer30.values == 1)); kant = np.where(D.gop30.values == 1, 1, -1); at = H_ = None
voor = {k: float((np.sign(D[k].values[eenz]) == kant[eenz]).mean()) for k in ("r5", "r15", "r30", "r60")}; af = {h: float(np.median(np.where(kant[eenz] > 0, D[f"y_op{h}"].values[eenz], D[f"y_neer{h}"].values[eenz]) / np.where(kant[eenz] > 0, D.y_op30.values[eenz], D.y_neer30.values[eenz]))) for h in (5, 15)}
vb = float(np.median(D.abs60.values[q])), float(np.median(D.abs60.values[ok & (per < 2)])); R["timing"] = dict(richting_voor_alarm_gelijk=voor, deel_na=af, beweging_uur_ervoor_alarm=vb[0], normaal=vb[1], n=int(eenz.sum())); toon("timing", R["timing"])
# volgt elke grote beweging op een al bezige beweging? eerste alarm van een reeks tegenover herhalingen
D["eerste"] = False
for m in MK: i = np.flatnonzero(mk == m); s = D.streng.values[i]; tt = T[i]; vor = pd.Series(np.where(s, tt, np.nan)).ffill().shift(1).values; D.loc[i, "eerste"] = s & ~(tt - vor <= 7200)
for nm, z in (("eerste alarm", D.eerste.values), ("herhaald alarm", D.streng.values & ~D.eerste.values)): q = ok & z & (per < 2); toon(nm, int(q.sum()), "precisie", round(float(D.g30.values[q].astype(float).mean()), 3)); R["timing"][nm] = (int(q.sum()), float(D.g30.values[q].astype(float).mean()))
# 3. proeven op M5-pad
def pad(m, t, n=12): s = M[m]; i = np.searchsorted(s.t5, t); return None if i + n > len(s.t5) or s.t5[i] != t or s.t5[i + n - 1] != t + (n - 1) * 300 else (s.o5[i:i + n], s.h5[i:i + n], s.l5[i:i + n], s.c5[i:i + n])
def proef(naam, g, f, kostf=1.):
    """f(pad, normaal_bp, richting) -> bruto bp of None (geen trade)."""
    L = []
    for j in np.flatnonzero(g):
        z = pad(mk[j], T[j]); 
        if z is None: continue
        v = f(z, D.nrm30.values[j], np.sign(D.ver.values[j]))
        if v is not None: L.append((per[j], T[j] // 86400, v, D.kost_echt.values[j], D.kost.values[j], mk[j]))
    L = pd.DataFrame(L, columns="per dag bruto ke kv m".split()); u = {}
    for i in (0, 1, 2):
        x = L[L.per == i]; s = st(x.bruto - x.ke, x.dag); u[PN[i]] = dict(n=len(x), bruto=float(x.bruto.mean()), netto=s["gem"], t=s["t"], lo=s["lo"], hi=s["hi"], netto_vast=float((x.bruto - x.kv).mean()), winst=s["winst"])
    if min(u[PN[0]]["netto"], u[PN[1]]["netto"]) <= 0: u[PN[2]] = None
    toon(f"{naam:46s}", *(f"{k[:3]} n{v['n']} bruto {v['bruto']:+.2f} netto {v['netto']:+.2f} t{v['t']:+.1f} |" if v else "eind dicht" for k, v in u.items())); return u
S = ok & D.streng.values & half; R["proeven"] = {}
def bevestiging(z, n, r): o, h, l, c = z; d = c[0] / o[0] - 1; return None if d == 0 else float(np.sign(d) * (c[5] / o[1] - 1) * 1e4)
def beide(z, n, r, af=1., stop=1.):
    o, h, l, c = z; e0 = o[0]; x = af * n / 1e4
    for i in range(6):
        u, d = h[i] >= e0 * (1 + x), l[i] <= e0 * (1 - x)
        if not (u or d): continue
        k = 1 if c[i] >= e0 else -1
        if u and d: return float(-(stop * n))                                            # beide kanten in één candle: eerst fout, dus verlies
        k = 1 if u else -1; e = e0 * (1 + k * x); e = max(e, o[i]) if k > 0 else min(e, o[i]); st_ = e * (1 - k * stop * n / 1e4)
        if (l[i] <= st_ if k > 0 else h[i] >= st_) and k * (c[i] - st_) <= 0: return float(-stop * n)
        for j in range(i + 1, 12):
            if (l[j] <= st_) if k > 0 else (h[j] >= st_): px = min(st_, o[j]) if k > 0 else max(st_, o[j]); return float(k * (px / e - 1) * 1e4)
        return float(k * (c[11] / e - 1) * 1e4)
    return None
def uitgang(tp, sl, n_bars=6, trail=False):
    def f(z, n, r):
        o, h, l, c = z; e = o[0]; t_, s_ = tp * n if tp else 1e9, sl * n if sl else 1e9; top = 0.
        for i in range(n_bars):
            fav = (h[i] / e - 1 if r > 0 else 1 - l[i] / e) * 1e4; adv = (l[i] / e - 1 if r > 0 else 1 - h[i] / e) * 1e4
            if adv <= (top - s_ if trail else -s_): return float(max(min(top - s_ if trail else -s_, (r * (o[i] / e - 1)) * 1e4 if i else 1e9), -1e6))
            if fav >= t_: return float(t_)
            top = max(top, fav)
        return float(r * (c[n_bars - 1] / e - 1) * 1e4)
    return f
R["proeven"]["bevestiging"] = proef("BEVESTIGING: 5 min wachten, dan meegaan", S, bevestiging); R["proeven"]["beide"] = proef("BEIDE KANTEN: uitbraak 1x normaal", S, beide)
for nm, f in {"vasthouden tot 30 min": uitgang(None, None), "stop 1x": uitgang(None, 1.), "stop 1x, doel 1x": uitgang(1., 1.), "stop 1x, doel 2x": uitgang(2., 1.), "meelopende stop 1x": uitgang(None, 1., trail=True), "vasthouden tot 60 min": uitgang(None, None, 12), "stop 1x, doel 3x, 60 min": uitgang(3., 1., 12)}.items(): R["proeven"]["uitgang " + nm] = proef("UITGANG " + nm, S, f)
# 4. stabiliteit: AUC van beweging en van richting per halfjaar
R["stabiel"] = []
for x, y in X.halfjaren(T.max()):
    q = (T >= x) & (T < y) & ok; g1 = D.g30.values[q].astype(float) > 0; w = q & ((D.gop30.values == 1) != (D.gneer30.values == 1)); h_ = q & half & D.streng.values; z = np.sign(D.ver.values[h_]) * D.y_ret30.values[h_]; R["stabiel"].append(dict(van=str(pd.Timestamp(x, unit="s").date()), auc_beweging=O.auc(D.p_xgb.values[q], g1), auc_richting=O.auc(D.ver.values[w], D.gop30.values[w] == 1), trefkans=float((z > 0).mean()), bruto=float(z.mean()), n=int(h_.sum())))
toon(pd.DataFrame(R["stabiel"]).round(3).to_string()); json.dump(R, open(os.path.join(TMP, "waarom.json"), "w"))
