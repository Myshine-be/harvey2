"""HANDBOEK FX-METALS-NL-1.0 (Mo, 01-01-2027): elke strategie apart, op historische koersen, na kosten. RESEARCH_ONLY: plaatst geen orders.

    python research/handboek.py <map met *_M5.csv.gz | pad naar kluis/harvey.db> [uitvoermap]

VOORAF VASTGELEGD (vóór de eerste uitkomst):
  data      M5 bid-candles van de broker, server = New York + 7 u -> UTC. M15/H1 daaruit opgebouwd.
  signaal   M15 (S03 en A06: M5). A = gemiddelde van 14 true ranges vóór de signaalcandle. b = max(2 ticks, 0,10A), naar boven op een tick.
            Eerste kwalificerende gebeurtenis per niveau per dag. Signalen 06:00-19:00 UTC (Tokio-fixing uitgezonderd).
  instap    open van de eerste M5-candle na sluiting; ontbreekt die, dan gemiste kans.
  kosten    per rondje: goud 0,30, zilver 0,03, EURUSD 0,8 pip, GBPUSD 1,2 pip; S03 en Tokio-fixing 3x.
  uitgangen H4  : na vier M15-candles (1 uur)                 -> meet het signaal
            ST4 : stop op 2b voorbij het niveau, doel 2x de stopafstand, uiterlijk na vier candles
            DAG : zelfde stop en doel, uiterlijk 20:00 UTC     -> de echte dagtrade
            Stop en doel in dezelfde M5-candle telt als stop (aandeel wordt gemeld).
  perioden  60% ontwikkeling / 20% validatie / 20% eindtest op één kalender voor alle markten.
  oordeel   REJECTED als ontwikkeling of validatie netto <= 0 is. Alleen dan-overlevers openen de eindtest.
            PAPER_CANDIDATE: Holm-gecorrigeerde p < 0,05 in ontwikkeling, 95%-interval eindtest boven 0, en winst bij 1,5x kosten.
            Anders INCONCLUSIVE. Minder dan 100 trades: INCONCLUSIVE.
  controle  elk signaal naast 5 willekeurige instappen: zelfde markt, tijdstip, richting en periode (H4).
"""
import json, math, os, sqlite3, sys
import numpy as np, pandas as pd

KOST = dict(XAUUSD=.30, XAGUSD=.03, EURUSD=.00008, GBPUSD=.00012)
TICK = dict(XAUUSD=.01, XAGUSD=.001, EURUSD=.00001, GBPUSD=.00001)
ROND = dict(XAUUSD=10., XAGUSD=.5, EURUSD=.005, GBPUSD=.005)
UITG = ("H4", "ST4", "DAG")

# ------------------------------------------------------------------ bouwstenen (hoofdstuk 04 en 07) — ook gebruikt door de toets
def true_range(h, l, c):
    pc = np.r_[c[0], c[:-1]]; return np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
def atr14(h, l, c):
    """Gemiddelde van de 14 afgesloten true ranges t/m candle i."""
    return pd.Series(true_range(h, l, c)).rolling(14).mean().values
def buffer(A, tick): return math.ceil(round(max(2 * tick, .10 * A) / tick, 6)) * tick
def swings(h, l):
    """top[i]/bodem[i]: strikt uiterste t.o.v. twee candles links en rechts. Pas BEKEND na sluiting van i+2."""
    n = len(h); t, b = np.zeros(n, bool), np.zeros(n, bool)
    t[2:-2] = (h[2:-2] > h[:-4]) & (h[2:-2] > h[1:-3]) & (h[2:-2] > h[3:-1]) & (h[2:-2] > h[4:])
    b[2:-2] = (l[2:-2] < l[:-4]) & (l[2:-2] < l[1:-3]) & (l[2:-2] < l[3:-1]) & (l[2:-2] < l[4:])
    return t, b
def h1_staat(h, l, c, A):
    """Per afgesloten H1-candle: trend (+1/-1/0), laatste bevestigde top/bodem, range (laag, hoog) of nan."""
    n = len(h); t, b = swings(h, l); tr = np.zeros(n, int); T, B, lo, hi = (np.full(n, np.nan) for _ in range(4)); tt, bb = [], []
    for j in range(n):
        if j >= 2:
            if t[j - 2]: tt.append(h[j - 2])
            if b[j - 2]: bb.append(l[j - 2])
        if tt: T[j] = tt[-1]
        if bb: B[j] = bb[-1]
        if len(tt) > 1 and len(bb) > 1:
            tr[j] = 1 if tt[-1] > tt[-2] and bb[-1] > bb[-2] else -1 if tt[-1] < tt[-2] and bb[-1] < bb[-2] else 0
        if j >= 34:
            H, L = h[j - 19:j + 1], l[j - 19:j + 1]; mx, mn, z = H.max(), L.min(), .15 * A[j]
            if abs(c[j] - c[j - 19]) < .3 * (mx - mn):
                def bez(x):
                    k, laatst = 0, -9
                    for q in np.flatnonzero(x):
                        if q - laatst > 3: k, laatst = k + 1, q
                    return k
                if bez(H >= mx - z) > 1 and bez(L <= mn + z) > 1: lo[j], hi[j] = mn, mx
    return tr, T, B, lo, hi
def lots(budget, ticks, tickwaarde, extra=0., stap=.01): return math.floor(budget / (ticks * tickwaarde + extra) / stap + 1e-9) * stap

# ------------------------------------------------------------------ data
def laad(bron, m):
    if bron.endswith(".db"):
        db = sqlite3.connect(f"file:{bron}?mode=ro", uri=True)
        d = pd.read_sql("SELECT t,o open,h high,l low,c close,* FROM koersen WHERE sym=? AND tf='M5' ORDER BY t", db, params=(m,))
        d = d.loc[:, ~d.columns.duplicated()]
        if len(d) < 50000: return None
        d.index = pd.to_datetime(d.t, unit="s"); vk = next((k for k in ("tick_volume", "vol", "volume", "v") if k in d), None)
        d["vol"] = d[vk] if vk else 1
    else:
        p = os.path.join(bron, f"{m}_M5.csv.gz")
        if not os.path.exists(p): return None
        d = pd.read_csv(p, parse_dates=["time"]).set_index("time").rename(columns={"tick_volume": "vol"})
    d.index = (d.index - pd.Timedelta("7h")).tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT").tz_convert("UTC")
    d = d[d.index.notna()][["open", "high", "low", "close", "vol"] + (["spread"] if "spread" in d else [])].loc["2015-01-05":]
    return d[~d.index.duplicated()].sort_index()
def bouw(d, tf): return d.resample(tf).agg(dict(open="first", high="max", low="min", close="last", vol="sum")).dropna()
ep = lambda ix: ix.as_unit("s").asi8

class Markt:
    def __init__(s, m, d):
        s.m, s.d5, s.tick, s.kost = m, d, TICK[m], KOST[m]
        s.t5 = ep(d.index); s.o5, s.h5, s.l5, s.c5 = (d[k].values for k in ("open", "high", "low", "close"))
        q = s.q = bouw(d, "15min"); s.t = ep(q.index); s.o, s.h, s.l, s.c = (q[k].values for k in ("open", "high", "low", "close"))
        s.A = np.r_[np.nan, atr14(s.h, s.l, s.c)[:-1]]; s.dag = s.t // 86400; s.uur = s.t % 86400 / 3600
        s.b = np.array([buffer(a, s.tick) if a > 0 else np.nan for a in s.A]); s.pc = np.r_[np.nan, s.c[:-1]]
        u = bouw(d, "1h"); th = ep(u.index); st = h1_staat(u.high.values, u.low.values, u.close.values, atr14(u.high.values, u.low.values, u.close.values))
        j = np.searchsorted(th + 3600, s.t, side="right") - 1          # H1 gesloten VÓÓR deze M15-candle begon
        s.tr, s.T, s.B, s.rl, s.rh = (np.where(j >= 0, x[j], np.nan) for x in st)
        lon = q.index.tz_convert("Europe/London"); s.lu = lon.hour + lon.minute / 60
        s.sma = pd.Series(s.c).rolling(20).mean().shift(1).values
        tp = (s.h + s.l + s.c) / 3; v = q.vol.values; g = pd.Series(s.dag)
        s.vwap = (pd.Series(tp * v).groupby(g).cumsum() / pd.Series(v).groupby(g).cumsum().replace(0, np.nan)).values
        D = q.groupby(s.dag).agg(h=("high", "max"), l=("low", "min"), n=("close", "size")); D = D[D.n >= 70]
        s.D = D; wk = (D.index.values + 3) // 7; W = D.groupby(wk).agg(h=("h", "max"), l=("l", "min"))
        s.ph, s.pl, s.wh, s.wl, s.ah, s.al, s.lh, s.ll = (np.full(len(s.t), np.nan) for _ in range(8)); s.i0 = {}
        for dg, ix in q.groupby(s.dag).indices.items():
            s.i0[dg] = ix; k = D.index.searchsorted(dg) - 1
            if k >= 0 and dg - D.index[k] <= 4: s.ph[ix], s.pl[ix] = D.h.iloc[k], D.l.iloc[k]
            w = (dg + 3) // 7 - 1
            if w in W.index: s.wh[ix], s.wl[ix] = W.h[w], W.l[w]
            a = ix[s.uur[ix] < 6]
            if len(a) == 24: n = ix[s.uur[ix] >= 6]; s.ah[n], s.al[n] = s.h[a].max(), s.l[a].min()
            a = ix[(s.lu[ix] >= 8) & (s.lu[ix] < 8.5)]
            if len(a) == 2: n = ix[s.lu[ix] >= 8.5]; s.lh[n], s.ll[n] = s.h[a].max(), s.l[a].min()
    def niveaus(s, i):
        r = ROND[s.m]; x = math.floor(s.pc[i] / r) * r
        return [("pdh", s.ph[i]), ("pdl", s.pl[i]), ("pwh", s.wh[i]), ("pwl", s.wl[i]), ("ah", s.ah[i]), ("al", s.al[i]), (f"r{x:.4f}", x), (f"r{x + r:.4f}", x + r)]

# ------------------------------------------------------------------ strategieën: geven (signaaltijd, richting, stop, doel of None, label)
def signalen(s, usd=None, vanaf=1500):
    """Alles in één gang langs de M15-candles; elke regel gebruikt alleen candles t/m i (gesloten om t+15 min)."""
    S = {k: [] for k in ("S01 trendvervolg", "S02 steun/weerstand", "S04 S01 + dollarfilter", "S05 S02 alleen in range", "S05 A07 alleen met trend", "A07 London breakout",
                         "A08 Aziatische range", "A09 breakout + retest", "A10 trend pullback", "A11 mean reversion", "A12 sweep zelfde candle", "A12 sweep binnen 2 candles",
                         "B13 VWAP (tickvolume-proxy)", "B14 fair value gap", "ICT change of character", "ICT order block")}
    gezien, wacht, zones, obs, dg = set(), [], [], [], None
    o, h, l, c, pc, A = s.o, s.h, s.l, s.c, s.pc, s.A
    def zet(k, i, r, stop, doel, sl, lab=""):
        sl = (k, sl)
        if sl in gezien or not 6 <= s.uur[i] + .25 < 19: return
        gezien.add(sl); S[k].append((s.t[i] + 900, r, stop, doel, lab))
    for i in range(vanaf, len(c)):
        b = s.b[i]
        if not b > 0: continue
        if s.dag[i] != dg: dg, gezien, wacht, zones, obs = s.dag[i], set(), [], [], []
        tr, T, B = s.tr[i], s.T[i], s.B[i]
        for r, L in ((1, T), (-1, B)):
            if tr == r and r * (c[i] - L) > b and r * (pc[i] - L) <= b:
                zet("S01 trendvervolg", i, r, L - r * 2 * b, None, (r, L))
                if usd is not None:
                    u = usd.get(s.t[i] + 900)
                    if u is not None and u * r < 0: zet("S04 S01 + dollarfilter", i, r, L - r * 2 * b, None, (r, L))
            if tr == -r and r * (c[i] - L) > b and r * (pc[i] - L) <= b: zet("ICT change of character", i, r, L - r * 2 * b, None, (r, L))
        for naam, L in s.niveaus(i):
            if not L > 0: continue
            for r in (1, -1):
                x = l[i] if r == 1 else h[i]
                if r * (pc[i] - L) > b and abs(x - L) <= b and r * (c[i] - L) > b:
                    zet("S02 steun/weerstand", i, r, L - r * 2 * b, None, (naam, r), naam)
                    if s.rl[i] > 0: zet("S05 S02 alleen in range", i, r, L - r * 2 * b, None, (naam, r), naam)
                if r * (pc[i] - L) <= b and r * (c[i] - L) > b and (naam, r) not in gezien and s.uur[i] >= 5:
                    gezien.add((naam, r)); wacht.append([i, r, L, b, naam])
                y = h[i] if r == -1 else l[i]                                  # sweep: r = handelsrichting
                if r * (pc[i] - L) > 0 and r * (y - L) < -b and r * (c[i] - L) > b: zet("A12 sweep zelfde candle", i, r, y - r * b, None, (naam, r), naam)
                if r * (c[i] - L) > b:
                    for k in (1, 2):
                        if r * (c[i - k] - L) < -b and r * (c[i - k - 1] - L) > 0:
                            e = l[i - k:i + 1].min() if r == 1 else h[i - k:i + 1].max()
                            zet("A12 sweep binnen 2 candles", i, r, e - r * b, None, (naam, r), naam); break
        for w in wacht[:]:
            i0, r, L, bb, naam = w
            if i == i0: continue
            x = l[i] if r == 1 else h[i]
            if r * (c[i] - L) < -bb or i - i0 > 4: wacht.remove(w)
            elif abs(x - L) <= bb and r * (c[i] - L) > bb: zet("A09 breakout + retest", i, r, L - r * 2 * bb, None, (naam, r), naam); wacht.remove(w)
        for k, hi, lo, ok in (("A07 London breakout", s.lh[i], s.ll[i], 8.5 <= s.lu[i] < 11), ("A08 Aziatische range", s.ah[i], s.al[i], 6 <= s.uur[i] < 10)):
            if ok and hi > 0 and (k, 0) not in gezien:
                r = 1 if c[i] > hi + b else -1 if c[i] < lo - b else 0
                if r:
                    L = hi if r == 1 else lo; zet(k, i, r, L - r * 2 * b, None, 0)
                    if k[:3] == "A07" and tr == r: zet("S05 A07 alleen met trend", i, r, L - r * 2 * b, None, 0)
        m = s.sma[i]
        if tr and tr * (pc[i] - s.sma[i - 1]) > 0 and tr * ((l[i] if tr == 1 else h[i]) - m) <= 0 and tr * (c[i] - m) > 0 \
                and tr * ((l[i] - B) if tr == 1 else (h[i] - T)) > 0: zet("A10 trend pullback", i, int(tr), m - tr * 2 * b, None, tr)
        if s.rl[i] > 0:
            mid = (s.rl[i] + s.rh[i]) / 2
            for r, L in ((1, s.rl[i]), (-1, s.rh[i])):
                x = l[i] if r == 1 else h[i]
                if r * (pc[i] - L) > b and abs(x - L) <= b and r * (c[i] - L) > b and r * (mid - c[i]) > 0: zet("A11 mean reversion", i, r, L - r * 2 * b, mid, (r, L))
            v, v0 = s.vwap[i], s.vwap[i - 1]
            for r in (1, -1):
                if s.dag[i - 1] == dg and r * (v0 - pc[i]) > A[i] and 0 < r * (v - c[i]) <= A[i]:
                    e = min(l[i], l[i - 1]) if r == 1 else max(h[i], h[i - 1]); zet("B13 VWAP (tickvolume-proxy)", i, r, e - r * b, v, r)
        for Z, k in ((zones, "B14 fair value gap"), (obs, "ICT order block")):
            for z in Z[:]:
                i0, r, a, e = z                                               # a = verre rand, e = eerste rand
                if i - i0 > 12: Z.remove(z); continue
                if r * ((l[i] if r == 1 else h[i]) - e) <= 0:
                    Z.remove(z)
                    if r * (c[i] - a) > 0: zet(k, i, r, a - r * 2 * b, None, r)
        if l[i] - h[i - 2] >= 2 * b: zones.append((i, 1, h[i - 2], l[i]))
        if l[i - 2] - h[i] >= 2 * b: zones.append((i, -1, l[i - 2], h[i]))
        if abs(c[i] - o[i]) > 1.5 * A[i]:
            r = 1 if c[i] > o[i] else -1; L = T if r == 1 else B
            if r * (c[i] - L) > b and r * (pc[i] - L) <= b:
                for k in range(i - 1, i - 6, -1):
                    if r * (c[k] - o[k]) < 0: obs.append((i, r, l[k] if r == 1 else h[k], h[k] if r == 1 else l[k])); break
    return S
def nfp_tijden(j0=2015, j1=2026):
    """Banencijfers: 3e vrijdag na de week (zo-za) met de 12e van de vorige maand, 08:30 New York. Juli (vaak verschoven) en shutdown 2025/26 weg."""
    for p in pd.period_range(f"{j0}-01", f"{j1}-10", freq="M"):
        d = pd.Timestamp(p.start_time + pd.Timedelta(days=11)); d += pd.Timedelta(days=(5 - d.weekday()) % 7) + pd.Timedelta(days=20)
        if d.month == 7 or "2025-10" <= f"{d:%Y-%m}" <= "2026-02": continue
        yield int((d + pd.Timedelta("8h30min")).tz_localize("America/New_York").timestamp())
def m5_signalen(s):
    S = {"S03 nieuwsmomentum (NFP)": [], "A06 dollar vóór fixing": [], "A06 omkering na fixing": []}
    ix = {t: k for k, t in enumerate(s.t5)}; Aq = dict(zip(s.t, s.A))
    for t in nfp_tijden():
        if t - 300 in ix and t + 300 in ix:                                  # ontvangst na publicatie -> eerste volledige candle 08:35
            ref, k = s.c5[ix[t - 300]], ix[t + 300]; a = Aq.get(t - t % 900)
            if a and abs(s.c5[k] - ref) > .5 * a:
                r = 1 if s.c5[k] > ref else -1; S["S03 nieuwsmomentum (NFP)"].append((t + 600, r, ref, None, "nfp"))
    if s.m in ("EURUSD", "GBPUSD"):
        for dg in s.D.index:
            d = pd.Timestamp(dg * 86400, unit="s")
            for naam, tz, hh, duur in (("Tokio", "Asia/Tokyo", "9h55min", 0), ("ECB", "Europe/Berlin", "14h15min", 0), ("Londen", "Europe/London", "15h55min", 600)):
                t = int((d + pd.Timedelta(hh)).tz_localize(tz).timestamp()); a = Aq.get(t - t % 900)
                if a: S["A06 dollar vóór fixing"].append((t + duur - 3600, -1, s.h5.max() * 9, None, naam)); S["A06 omkering na fixing"].append((t + duur, 1, 0., None, naam))
    return S

# ------------------------------------------------------------------ uitkomst per signaal
def uitkomst(s, sig, k3=1.):
    rij, mis = [], 0
    for t, r, stop, doel, lab in sig:
        i = np.searchsorted(s.t5, t)
        if i >= len(s.t5) or s.t5[i] != t: mis += 1; continue
        e4 = np.searchsorted(s.t5, t + 3600)
        if s.t5[e4 - 1] != t + 3300: mis += 1; continue
        e = s.o5[i]; kst = s.kost * k3 * (3 if lab in ("nfp", "Tokio") else 1); x = dict(t=t, m=s.m, r=r, lab=lab, H4=r * (s.c5[e4 - 1] - e) / e * 1e4, kbp=kst / e * 1e4)
        R = r * (e - stop)
        if 0 < R < .5 * e and lab not in ("Tokio", "ECB", "Londen"):
            R = max(R, 2 * kst) if R < 2 * kst else R; st = e - r * R; dl = doel if doel else e + r * 2 * R; x["dub"] = 0
            if r * (dl - e) > 0:
                x["kR"] = kst / R
                for u, eind in (("ST4", e4), ("DAG", max(e4, np.searchsorted(s.t5, t - t % 86400 + 72000)))):
                    H, L = s.h5[i:eind], s.l5[i:eind]; a = (L <= st) if r == 1 else (H >= st); g = (H >= dl) if r == 1 else (L <= dl)
                    ia = a.argmax() if a.any() else 10 ** 9; ig = g.argmax() if g.any() else 10 ** 9
                    if ia <= ig and ia < 10 ** 9:
                        gat = s.o5[i + ia]; px = (min(st, gat) if r == 1 else max(st, gat)) if ia else st; x["dub"] += ia == ig
                    else: px = dl if ig < 10 ** 9 else s.c5[eind - 1]
                    x[u] = r * (px - e) / R
        rij.append(x)
    return pd.DataFrame(rij), mis
def stat(net, dag):
    g = net.groupby(dag).sum(); n = len(net); sd = g.std(); t = g.mean() / sd * math.sqrt(len(g)) if len(g) > 2 and sd > 0 else 0.
    se = sd * math.sqrt(len(g)) / n if n else 0; w, v = net[net > 0].sum(), -net[net < 0].sum()
    return dict(n=n, gem=float(net.mean()) if n else float("nan"), t=float(t), lo=float(net.mean() - 1.96 * se) if n else 0, hi=float(net.mean() + 1.96 * se) if n else 0, winst=float((net > 0).mean()) if n else 0, pf=float(w / v) if v else float("nan"))
def holm(p):
    ix = np.argsort(p); m = len(p); uit, top = np.ones(m), 0.
    for k, i in enumerate(ix): top = max(top, min(1, (m - k) * p[i])); uit[i] = top
    return uit

def controle(s, d, g, rng):
    """Zelfde markt, tijdstip, richting en periode, andere dag: H4 netto van 5 trekkingen per signaal."""
    uit = []; tijd = s.t5 % 86400
    pos = {}
    for t, r in zip(d.t.values, d.r.values):
        per = (t >= g[0]) + (t >= g[1]); k = (t % 86400, per)
        if k not in pos:
            x = np.flatnonzero(tijd == k[0]); T = s.t5[x]; x = x[((T >= g[0]).astype(int) + (T >= g[1])) == per]; x = x[x + 11 < len(s.t5)]; pos[k] = x[s.t5[x + 11] - s.t5[x] == 3300]
        x = pos[k]
        if len(x): z = rng.choice(x, 5); uit.append(float(np.mean(r * (s.c5[z + 11] - s.o5[z]) / s.o5[z] * 1e4)))
        else: uit.append(np.nan)
    return np.array(uit)

def proef09(s, g, rng):
    """Hoofdstuk 09: afwijzing van de vorige dagbodem tegen een willekeurige controlegrens op geschaalde afstand. Lange kant, S02."""
    afst, uit = [], dict(echt=[], controle=[])
    for dg in s.D.index[30:]:
        ix = s.i0[dg]; i = ix[0]; L, a, op = s.pl[i], s.A[i], s.o[i]
        if not (L > 0 and a > 0): continue
        for naam, N in (("echt", L), ("controle", op - a * rng.choice(afst[-250:]) if len(afst) > 20 else np.nan)):
            if not op > N > 0: continue
            for j in ix[1:]:
                b = s.b[j]
                if 6 <= s.uur[j] + .25 < 19 and s.pc[j] > N + b and abs(s.l[j] - N) <= b and s.c[j] > N + b: uit[naam].append((s.t[j] + 900, 1, N - 2 * b, None, "")); break
        if op > L: afst.append((op - L) / a)
    return uit

def main(bron, uitmap):
    os.makedirs(uitmap, exist_ok=True); M = {}
    for m in KOST:
        d = laad(bron, m)
        if d is None: print(f"{m}: DATA_MISSING (geen M5)")
        else: M[m] = Markt(m, d); print(f"{m}: {len(d):,} M5-candles {d.index[0]:%Y-%m-%d} .. {d.index[-1]:%Y-%m-%d} | H1-trend op/neer/UNKNOWN {[round(float(np.mean(M[m].tr == x)), 2) for x in (1, -1, 0)]} | range {np.mean(M[m].rl > 0):.2%}")
    a, z = max(s.t5[0] for s in M.values()), min(s.t5[-1] for s in M.values()); g = (a + .6 * (z - a), a + .8 * (z - a))
    print("grenzen:", *(f"{pd.Timestamp(x, unit='s'):%Y-%m-%d}" for x in g)); rng = np.random.default_rng(2027)
    usd = None
    if "EURUSD" in M:                                                          # dollar stijgt = EURUSD daalt (proxy, geen DXY)
        e = M["EURUSD"]; usd = {int(t) + 900: -(c / p - 1) for t, c, p in zip(e.t, e.c, e.pc) if p > 0}
    AL, mis, k09 = {}, {}, {"echt": [], "controle": []}
    for m, s in M.items():
        S = signalen(s, usd if m in ("XAUUSD", "XAGUSD") else None); S.update(m5_signalen(s))
        for k, v in S.items():
            d, x = uitkomst(s, v); mis[k] = mis.get(k, 0) + x
            if len(d): d["ctrl"] = controle(s, d, g, rng); AL.setdefault(k, []).append(d)
        for k, v in proef09(s, g, rng).items(): k09[k].append(uitkomst(s, v)[0])
    AL = {k: pd.concat(v, ignore_index=True) for k, v in AL.items()}; R = []
    for k, d in sorted(AL.items()):
        d["per"] = (d.t >= g[0]).astype(int) + (d.t >= g[1]); d["dag"] = d.t // 86400
        for m in [*M]:
            y = d[d.m == m]
            if not len(y): continue
            for u in UITG:
                if u not in y or y[u].notna().sum() == 0: continue
                x = y[y[u].notna()]; ko = x.kbp if u == "H4" else x.kR; net = x[u] - ko; z2 = x.per < 2      # bruto zonder de eindtest
                r = dict(strat=k, markt=m, uit=u, bruto=float(x[u][z2].mean()), kost=float(ko[z2].mean()), dub=float((x.dub[z2] > 0).mean()) if "dub" in x and u != "H4" else 0)
                for p, pn in enumerate(("dev", "val", "eind")): q = x.per == p; r[pn] = stat(net[q], x.dag[q])
                q = x.per < 2; r["bruto_t"] = stat(x[u][q], x.dag[q])["t"]; r["stress"] = float((x[u] - 1.5 * ko).mean())
                if u == "H4": r["tov_toeval_t"] = stat((x.H4 - x.ctrl)[q].dropna(), x.dag[q])["t"]; r["tov_toeval"] = float((x.H4 - x.ctrl)[q].mean())
                R.append(r)
    ph = holm(np.array([.5 * math.erfc(r["dev"]["t"] / 2 ** .5) for r in R]))
    for r, p in zip(R, ph):
        r["holm_p"] = float(p); dv, vl, e = r["dev"], r["val"], r["eind"]; r["eind_open"] = bool(dv["gem"] > 0 and vl["gem"] > 0); N = dv["n"] + vl["n"] + e["n"]
        r["status"] = "INCONCLUSIVE" if N < 100 else "REJECTED" if not r["eind_open"] else \
            "PAPER_CANDIDATE" if p < .05 and e["lo"] > 0 and r["stress"] > 0 else "REJECTED" if e["gem"] <= 0 else "INCONCLUSIVE"
        if not r["eind_open"]: r["eind"] = None; r["stress"] = None              # eindtest dicht laten
    f = lambda q: "   (dicht)            " if q is None else f"{q['n']:5d} {q['gem']:+7.3f} t{q['t']:+5.1f}"
    print("\nstrategie                     markt   uit  | bruto   kosten | ontwikkeling        | validatie           | eindtest            | status   (H4 in basispunten, ST4/DAG in R)")
    for r in R: print(f"{r['strat']:29s} {r['markt']} {r['uit']:4s} | {r['bruto']:+.3f} {r['kost']:.3f} | {f(r['dev'])} | {f(r['val'])} | {f(r['eind'])} | {r['status']}" + (f" t.o.v. toeval {r['tov_toeval']:+.2f} t{r['tov_toeval_t']:+.1f}" if r["uit"] == "H4" else ""))
    print("\nstatus:", pd.Series([r["status"] for r in R]).value_counts().to_dict(), "| toetsen:", len(R), "| gemiste kansen:", sum(mis.values()))
    print("\nHOOFDSTUK 09 (vorige dagbodem tegen willekeurige grens, alleen ontwikkeling + validatie)"); P = []
    for m, a_, b_ in zip(M, k09["echt"], k09["controle"]):
        for u in ("H4", "ST4"):
            q = []
            for x in (a_, b_): x = x[x.t < g[1]]; q.append(((x[u] - (x.kbp if u == "H4" else x.kR)).groupby(x.t // 86400).sum(), len(x)))
            dd = pd.concat([q[0][0], q[1][0]], axis=1).fillna(0); ver = dd.iloc[:, 0] - dd.iloc[:, 1]; nd = int((M[m].D.index.values * 86400 < g[1]).sum()); t = ver.sum() / (math.sqrt((ver ** 2).sum()) or 1)
            P.append(dict(markt=m, uit=u, n_echt=q[0][1], echt=float(q[0][0].sum() / q[0][1]), n_ctrl=q[1][1], ctrl=float(q[1][0].sum() / q[1][1]), verschil_per_dag=float(ver.sum() / nd), t=float(t)))
            print("  ", {k: round(v, 3) if isinstance(v, float) else v for k, v in P[-1].items()})
    pd.concat([d.assign(strategie=k) for k, d in AL.items()]).query("per<2").to_csv(os.path.join(uitmap, "handboek_trades.csv.gz"), index=False)
    json.dump(dict(grenzen=[int(x) for x in g], toetsen=R, proef09=P, gemist=mis), open(os.path.join(uitmap, "handboek_resultaat.json"), "w"), indent=1)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "handboek_uit")
