"""Strategietoernooi (20-12-2026): kan Harvey zelf telkens de strategieën kiezen die NU werken?

Mo's idee: Harvey scant de markt constant, draait honderden strategieën tegelijk (trend, supply/demand, bullish/bearish,
...) en handelt alleen met de strategieën die op dit moment het best passen. Doel: winstgevend.

VOORAF VASTGELEGD (20-12-2026, vóór de eerste run):
  - Data: goud (XAUUSD), 1-uurbars uit de M5-data, kosten = spread van elke bar (in- en uitstap) + stop-slippage.
  - Bibliotheek: ±250 regelgebaseerde strategieën uit 8 families (Donchian-uitbraak, MA-kruising, RSI-terugkeer,
    Bollinger terugkeer/uitbraak, momentum, Azië-range-uitbraak, Flexx-zones, plus marktregime-filters ADX/EMA200),
    elk met een paar vaste parameterkeuzes. Eén positie tegelijk per strategie, stop in ATR, R = winst / risico.
  - "Harvey kiest" (de meta-strategie): elke maandwissel kijkt Harvey alleen naar het VERLEDEN: per strategie de
    afgesloten trades van de laatste L maanden (L = 3, 6 of 12). Score = t-waarde van R (gem / sd x wortel n), minstens
    8 trades. Hij kiest de top K = 10 met score > 1,0 en handelt de volgende maand ALLEEN hun nieuwe signalen.
  - Vergelijking (de toevalstoets): 1.000 keer per maand willekeurig 10 strategieën kiezen uit dezelfde kandidaten.
  - Ontwikkelperiode 2015–2022. Keuze van L op die periode. GESLAAGD op ontwikkeling als:
      gem R per trade > 0 met t >= 2, beter dan >= 95% van de willekeurige keuzes, positief in beide helften.
    Alleen dan gaat precies die versie ÉÉN keer naar de kluis (2023–nu), met dezelfde eisen + profit factor > 1,2.

    python research/toernooi.py XAUUSD_M5.csv.gz [--kluis]

UITKOMST (20-12-2026, ontwikkelperiode 2015–2022; C-simulator gecontroleerd tegen een Python-versie: identiek;
willekeurige signalen verliezen precies de kosten):
  - Bibliotheek: 239 strategieën, 216.687 trades, samen -0,027R per trade (t -7,8). 102 van 239 licht positief,
    GEEN ENKELE met t >= 2 (bij 239 pogingen verwacht je er ±5 puur door toeval). Beste: Bollinger-uitbraak met
    ADX-filter +0,10R (t 1,94) — achteraf gekozen, dus waardeloos als bewijs.
  - Harvey kiest elke maand de top 10 (walk-forward): terugblik 3 mnd -0,037R (t -2,0, slechter dan 86% van
    willekeurig kiezen); 6 mnd -0,027R (t -1,4); 12 mnd +0,004R (t 0,16, beter dan 85% van toeval, niet 95%).
  - VERDICT: GEZAKT op de ontwikkelperiode. "Kies wat recent werkte" geeft op goud geen voorsprong. Kluis dicht.
  - Eerlijkheidsnoot: bij een controle werd per familie ook het gemiddelde over de HELE periode getoond (inclusief
    2023–nu). Dat is voor geen enkele beslissing gebruikt, maar voor trendvolgen op goud is de kluis niet meer
    helemaal "ongezien".
"""
import ctypes
import math
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEV_END = pd.Timestamp("2023-01-01")
K, MIN_N, MIN_SCORE, N_RANDOM = 10, 8, 1.0, 1000
SO = os.environ.get("SIM_SO", "/home/claude/sim.so")


def laad(path):
    g = pd.read_csv(path, parse_dates=["time"]).set_index("time").sort_index()
    return g.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last", "spread": "max"}).dropna()


def indicatoren(df):
    c, h, l = df.close, df.high, df.low
    pc = c.shift()
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    ind = pd.DataFrame(index=df.index)
    ind["atr"] = tr.rolling(14).mean()
    for n in (10, 20, 30, 50, 100, 200):
        ind[f"ema{n}"] = c.ewm(span=n, adjust=False).mean()
    d = c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    ind["rsi"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    # ADX(14)
    pdm = (h.diff()).where((h.diff() > -l.diff()) & (h.diff() > 0), 0.0)
    ndm = (-l.diff()).where((-l.diff() > h.diff()) & (-l.diff() > 0), 0.0)
    atr_w = tr.ewm(alpha=1 / 14, adjust=False).mean()
    pdi = 100 * pdm.ewm(alpha=1 / 14, adjust=False).mean() / atr_w
    ndi = 100 * ndm.ewm(alpha=1 / 14, adjust=False).mean() / atr_w
    dx = 100 * (pdi - ndi).abs() / (pdi + ndi).replace(0, np.nan)
    ind["adx"] = dx.ewm(alpha=1 / 14, adjust=False).mean()
    ind["trend"] = np.sign(c - ind["ema200"])
    return ind


def bibliotheek(df, ind):
    """Geeft een lijst (naam, s, x, sl, tp, hold, opp). s/x zijn int8-arrays; alles alleen uit bars t/m i."""
    c, h, l = df.close, df.high, df.low
    out = []
    nul = np.zeros(len(df), np.int8)
    trend = ind.trend.fillna(0).values
    adx = ind.adx.fillna(0).values

    def add(naam, s, x=None, sl=2.0, tp=0.0, hold=48, opp=0):
        s = np.nan_to_num(np.asarray(s, float)).astype(np.int8)
        out.append((naam, s, nul if x is None else np.asarray(x, np.int8), sl, tp, hold, opp))

    # 1. Donchian-uitbraak
    for N in (10, 20, 50, 100):
        hi, lo = h.rolling(N).max().shift(), l.rolling(N).min().shift()
        base = np.where(c > hi, 1, np.where(c < lo, -1, 0))
        for filt in ("geen", "ema200", "adx"):
            s = base.copy()
            if filt == "ema200":
                s = np.where(s == trend, s, 0)
            if filt == "adx":
                s = np.where(adx > 25, s, 0)
            for sl in (1.5, 3.0):
                for tp in (0.0, 2 * sl):
                    for hold in (24, 120):
                        add(f"donchian{N}_{filt}_sl{sl}_tp{tp:g}_h{hold}", s, sl=sl, tp=tp, hold=hold)
    # 2. MA-kruising
    for f, sl_ in ((10, 30), (20, 50), (50, 200)):
        ef, es = ind[f"ema{f}"], ind[f"ema{sl_}"]
        cross = np.sign(ef - es)
        s = np.where(cross != np.roll(cross, 1), cross, 0)
        for sl in (2.0, 4.0):
            for tp in (0.0, 2 * sl):
                for hold in (48, 240):
                    add(f"ma{f}_{sl_}_sl{sl}_tp{tp:g}_h{hold}", s, sl=sl, tp=tp, hold=hold, opp=1)
    # 3. RSI-terugkeer
    rsi = ind.rsi.values
    for lo_, hi_ in ((20, 80), (30, 70)):
        base = np.where(rsi < lo_, 1, np.where(rsi > hi_, -1, 0))
        for filt in ("geen", "ema200", "adx_laag"):
            s = base.copy()
            if filt == "ema200":
                s = np.where(s == trend, s, 0)
            if filt == "adx_laag":
                s = np.where(adx < 20, s, 0)
            x = ((rsi > 48) & (rsi < 52)).astype(np.int8)
            for sl in (1.5, 3.0):
                add(f"rsi{lo_}_{filt}_sl{sl}_uit50", s, x=x, sl=sl, hold=48)
                add(f"rsi{lo_}_{filt}_sl{sl}_tp1", s, sl=sl, tp=sl, hold=48)
    # 4. Bollinger
    m20, sd20 = c.rolling(20).mean(), c.rolling(20).std()
    for kk in (2.0, 2.5):
        up_, dn_ = m20 + kk * sd20, m20 - kk * sd20
        terug = np.where(c < dn_, 1, np.where(c > up_, -1, 0))
        uit = -terug
        for modus, base in (("terug", terug), ("uitbraak", uit)):
            for filt in ("geen", "adx"):
                s = base.copy()
                if filt == "adx":
                    s = np.where((adx < 20) if modus == "terug" else (adx > 25), s, 0)
                for sl in (1.5, 3.0):
                    for tp in (0.0, 2 * sl):
                        for hold in (24, 96):
                            add(f"boll{kk}_{modus}_{filt}_sl{sl}_tp{tp:g}_h{hold}", s, sl=sl, tp=tp, hold=hold)
    # 5. Momentum (alleen bij een nieuwe dag om niet elk uur in te stappen)
    dagen = df.index.normalize()
    nieuwe_dag = np.r_[True, dagen[1:] != dagen[:-1]]  # eerste bar van elke handelsdag (goud opent om 01:00 servertijd)
    for N in (24, 120, 480):
        mom = np.sign(c - c.shift(N)).values
        for richting in ("beide", "long"):
            s = np.where(nieuwe_dag, mom, 0)
            if richting == "long":
                s = np.where(s > 0, 1, 0)
            for sl in (2.0, 4.0):
                for hold in (24, 120):
                    add(f"mom{N}_{richting}_sl{sl}_h{hold}", s, sl=sl, hold=hold)
    # 6. Azië-range-uitbraak (range 00-07 UTC, uitbraak 07-16 UTC, maximaal één per dag)
    dag = df.index.normalize()
    azie = df[(df.index.hour < 7)]
    rh, rl = azie.high.groupby(azie.index.normalize()).max(), azie.low.groupby(azie.index.normalize()).min()
    RH, RL = rh.reindex(dag).values, rl.reindex(dag).values
    venster = (df.index.hour >= 7) & (df.index.hour < 16)
    raw = np.where(venster & (c.values > RH), 1, np.where(venster & (c.values < RL), -1, 0))
    eerste = pd.Series(raw, index=df.index).groupby(dag).transform(lambda z: (z != 0) & ((z != 0).cumsum() == 1)).values
    s_az = np.where(eerste, raw, 0)
    for sl in (1.0, 2.0):
        for tp in (0.0, sl, 2 * sl):
            add(f"azie_uitbraak_sl{sl}_tp{tp:g}", s_az, sl=sl, tp=tp, hold=12)
    return out


def simuleer_alles(df, ind, lib):
    lib_c = ctypes.CDLL(SO)
    f = lib_c.simuleer
    D = ctypes.POINTER(ctypes.c_double)
    f.restype = ctypes.c_int
    n = len(df)
    arr = {k: np.ascontiguousarray(df[k].values, dtype=np.float64) for k in ("open", "high", "low", "close")}
    spr = np.ascontiguousarray(df.spread.values * 0.01, dtype=np.float64)
    atr = np.ascontiguousarray(ind.atr.fillna(0).values, dtype=np.float64)
    mx = n // 2
    t_in, t_uit = np.zeros(mx, np.int32), np.zeros(mx, np.int32)
    t_dir, t_r = np.zeros(mx, np.int8), np.zeros(mx, np.float64)
    p = lambda a: a.ctypes.data_as(ctypes.c_void_p)
    rows = []
    for sid, (naam, s, x, sl, tp, hold, opp) in enumerate(lib):
        s = np.ascontiguousarray(s, np.int8)
        x = np.ascontiguousarray(x, np.int8)
        k = f(ctypes.c_int(n), p(arr["open"]), p(arr["high"]), p(arr["low"]), p(arr["close"]), p(spr), p(atr),
              p(s), p(x), ctypes.c_double(sl), ctypes.c_double(tp), ctypes.c_int(hold), ctypes.c_int(opp),
              p(t_in), p(t_uit), p(t_dir), p(t_r), ctypes.c_int(mx))
        if k:
            rows.append(pd.DataFrame(dict(sid=sid, naam=naam, t_in=df.index.values[t_in[:k]],
                                          t_uit=df.index.values[t_uit[:k]], dir=t_dir[:k].copy(), R=t_r[:k].copy())))
    return pd.concat(rows, ignore_index=True)


def flexx_trades(df):
    import zelf
    tr = zelf.backtest(df.index.values, *(df[k].values for k in ("open", "high", "low", "close")), df.spread.values * 0.01)
    return pd.DataFrame([dict(t_in=x["fill"], t_uit=x["uit"], dir=x["dir"], R=x["R"]) for x in tr])


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / x.std(ddof=1) * math.sqrt(len(x)) if len(x) > 2 and x.std(ddof=1) > 0 else 0.0


def meta(trades, maanden, L, rng=None):
    """Walk-forward: per maand de top-K uit de laatste L maanden (alleen afgesloten trades). Geeft de gekozen trades
    en, met rng, ook N_RANDOM willekeurige keuzes (gem R per keuze)."""
    gekozen, rnd_lijst = [], [[] for _ in range(N_RANDOM)] if rng is not None else None
    for m0 in maanden:
        m1 = m0 + pd.offsets.MonthBegin(1)
        hist = trades[(trades.t_uit < m0) & (trades.t_uit >= m0 - pd.DateOffset(months=L))]
        g = hist.groupby("sid").R
        cnt, mean, sd = g.count(), g.mean(), g.std(ddof=1)
        score = (mean / sd * np.sqrt(cnt)).where(cnt >= MIN_N)
        kand = score.dropna()
        top = kand[kand > MIN_SCORE].sort_values(ascending=False).index[:K]
        nu = trades[(trades.t_in >= m0) & (trades.t_in < m1)]
        gekozen.append(nu[nu.sid.isin(top)])
        if rng is not None and len(kand) >= K:
            per = {sid: v for sid, v in nu.groupby("sid").R}
            ids = kand.index.values
            for r in range(N_RANDOM):
                for sid in rng.choice(ids, size=min(K, len(top)) if len(top) else 0, replace=False):
                    if sid in per:
                        rnd_lijst[r].append(per[sid].values)
    sel = pd.concat(gekozen, ignore_index=True) if gekozen else trades.iloc[:0]
    rnd = [np.concatenate(x).mean() if x else np.nan for x in rnd_lijst] if rng is not None else None
    return sel, rnd


def rapport(naam, x):
    x = np.asarray(x, float)
    pf = x[x > 0].sum() / -x[x < 0].sum() if (x < 0).any() else float("inf")
    print(f"  {naam:34s} {len(x):6d} trades | gem {x.mean():+.4f}R (t={tstat(x):5.2f}) | PF {pf:.2f} | winst {(x > 0).mean() * 100:.0f}%")


def main():
    t0 = time.time()
    df = laad(sys.argv[1])
    ind = indicatoren(df)
    lib = bibliotheek(df, ind)
    trades = simuleer_alles(df, ind, lib)
    fx = flexx_trades(df)
    fx["sid"], fx["naam"] = len(lib), "flexx_zones_h1_chain"
    trades = pd.concat([trades, fx], ignore_index=True)
    print(f"Goud H1 {df.index[0]:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d}: {len(lib) + 1} strategieën, {len(trades):,} trades "
          f"({time.time() - t0:.0f} s)")
    dev = trades[trades.t_in < DEV_END]
    print("\nONTWIKKELING 2015-2022 — de bibliotheek zelf")
    rapport("alle strategieën samen", dev.R)
    per = dev.groupby("naam").R.agg(["count", "mean"])
    per["t"] = dev.groupby("naam").R.apply(tstat)
    print(f"  strategieën met gem > 0: {(per['mean'] > 0).sum()} van {len(per)}; met t >= 2: {(per.t >= 2).sum()}; "
          f"verwacht door toeval bij {len(per)} pogingen: ±{len(per) * 0.023:.0f}")
    print("  beste 5 (achteraf gezien — NIET te gebruiken, dit is precies de valkuil):")
    for nm, r in per.sort_values("t", ascending=False).head(5).iterrows():
        print(f"     {nm:40s} n={r['count']:5.0f} gem {r['mean']:+.3f}R t={r.t:.2f}")
    maanden = pd.date_range("2016-01-01", DEV_END - pd.DateOffset(days=1), freq="MS")
    print("\nONTWIKKELING — Harvey kiest elke maand de top 10 (walk-forward, alleen verleden)")
    res = {}
    for L in (3, 6, 12):
        sel, rnd = meta(dev, maanden, L, rng=np.random.default_rng(19))
        rnd = np.array([r for r in rnd if not np.isnan(r)])
        pct = (rnd < sel.R.mean()).mean() * 100 if len(rnd) else 0
        mid = sel.t_in.sort_values().iloc[len(sel) // 2] if len(sel) else None
        h1, h2 = sel[sel.t_in < mid].R.sum(), sel[sel.t_in >= mid].R.sum()
        rapport(f"terugblik {L} mnd", sel.R)
        print(f"      willekeurige 10: gem {np.nanmean(rnd):+.4f}R | Harvey beter dan {pct:.0f}% van de toevalskeuzes | "
              f"helften {h1:+.0f}R / {h2:+.0f}R")
        res[L] = dict(mean=sel.R.mean(), t=tstat(sel.R), pct=pct, h1=h1, h2=h2)
    L = max(res, key=lambda k: res[k]["t"])
    r = res[L]
    door = r["mean"] > 0 and r["t"] >= 2 and r["pct"] >= 95 and r["h1"] > 0 and r["h2"] > 0
    print(f"\nGekozen terugblik: {L} maanden. Naar de kluis: {'JA' if door else 'NEE'}")
    if door and "--kluis" in sys.argv:
        kl = trades
        mk = pd.date_range(DEV_END, trades.t_in.max(), freq="MS")
        sel, rnd = meta(kl, mk, L, rng=np.random.default_rng(19))
        rnd = np.array([x for x in rnd if not np.isnan(x)])
        print("\nKLUIS 2023-nu (één keer)")
        rapport(f"terugblik {L} mnd", sel.R)
        pct = (rnd < sel.R.mean()).mean() * 100
        mid = sel.t_in.sort_values().iloc[len(sel) // 2]
        h1, h2 = sel[sel.t_in < mid].R.sum(), sel[sel.t_in >= mid].R.sum()
        x = sel.R.values
        pf = x[x > 0].sum() / -x[x < 0].sum()
        print(f"      beter dan {pct:.0f}% van de toevalskeuzes, helften {h1:+.0f}/{h2:+.0f}R")
        ok = x.mean() > 0 and tstat(x) >= 2 and pct >= 95 and h1 > 0 and h2 > 0 and pf > 1.2
        print("VERDICT:", "GESLAAGD" if ok else "GEZAKT")
    elif not door:
        print("VERDICT: GEZAKT op de ontwikkelperiode -> de kluis blijft dicht")
    os.makedirs("reports", exist_ok=True)
    trades.to_csv("reports/toernooi_trades.csv.gz", index=False)


if __name__ == "__main__":
    main()
