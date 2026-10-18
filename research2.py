"""Harvey 2.0 — tests F en G (11 okt 2026), VOORAF VASTGELEGD, met kluis.

ONTWIKKELPERIODE: 2015-01-01 t/m 2022-12-31.  KLUIS: 2023-01-01 -> nu (alleen openen als F of G slaagt).

TEST F — Opening range breakout (Zarattini & Aziz), op Dow en DAX (5-minutendata MT5):
  - Opening: Dow 16:30 server (= 9:30 New York), DAX 10:00 server (= 9:00 Frankfurt).
  - Eerste M5-bar na de opening: groen -> long, rood -> short; |close-open| < 10% van de bar-range -> geen trade.
  - Instap op open van de tweede bar. Stop: low (long) / high (short) van de eerste bar. Doel 10R.
  - Niet geraakt -> sluiten om 23:00 server (Dow) / 18:30 server (DAX, slot Xetra).
  - Kosten: echte spread (min. mediaan), stop met 1 spread slippage.
  - SLAAGT in ontwikkelperiode als: gepoold netto gemiddelde >= +0.05R met t >= 2, en beide markten > 0.

TEST G — Maandwissel (turn-of-month), S&P 500, Dow, DAX (dagdata MT5):
  - Long op de open van de laatste handelsdag van de maand, sluiten op de close van de 3e handelsdag van de nieuwe maand.
  - Grootte: 1/3 van equity per index (totaal 1x, geen extra hefboom). Kosten: spread (min. 0,01%) + swap per nacht.
  - Vergelijking: dezelfde 4-daagse houdperiode op willekeurige momenten (gemiddelde dagrendement x 4).
  - SLAAGT in ontwikkelperiode als: gepoold netto gemiddelde per trade > 0 met t >= 2,
    beter dan de willekeurige vergelijking, en >= 6 van 8 jaren positief.
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tsmom import eur_per_unit as epu_d1, load as load_d1, swap_cost  # noqa: E402

DEV_END = pd.Timestamp("2023-01-01")
M5 = "/mnt/user-data/uploads/Documents/harvey2/data_m5"
D1 = "/mnt/user-data/uploads/Documents/harvey2/data_extra"


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / x.std(ddof=1) * math.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else 0.0


# ---------------------------------------------------------------- F: ORB
def orb(df, point, open_hm, close_hm):
    df = df.copy()
    df["d"] = df.time.dt.date
    med = np.median(df.spread) * point
    out = []
    for d, g in df.groupby("d", sort=True):
        hm = g.time.dt.hour * 60 + g.time.dt.minute
        first = g[hm == open_hm[0] * 60 + open_hm[1]]
        if first.empty:
            continue
        i0 = first.index[0]
        if i0 + 1 not in g.index:
            continue
        b = df.loc[i0]
        rng = b.high - b.low
        if rng <= 0 or abs(b.close - b.open) < 0.1 * rng:
            continue
        dr = 1 if b.close > b.open else -1
        rest = g.loc[i0 + 1:]
        rest = rest[(rest.time.dt.hour * 60 + rest.time.dt.minute) < close_hm[0] * 60 + close_hm[1]]
        if rest.empty:
            continue
        sp = lambda r: max(r.spread * point, med)  # noqa: E731
        e = rest.iloc[0]
        entry = e.open + (sp(e) if dr == 1 else 0)
        stop = b.low if dr == 1 else b.high + sp(e)
        dist = dr * (entry - stop)
        if dist <= 0:
            continue
        target = entry + dr * 10 * dist
        exit_px = None
        for _, r in rest.iterrows():
            s = sp(r)
            if dr == 1:
                if r.low <= stop:
                    exit_px = min(r.open, stop) - s
                    break
                if r.high >= target:
                    exit_px = target
                    break
            else:
                if r.high + s >= stop:
                    exit_px = max(r.open + s, stop) + s
                    break
                if r.low + s <= target:
                    exit_px = target
                    break
        if exit_px is None:
            last = rest.iloc[-1]
            exit_px = last.close if dr == 1 else last.close + sp(last)
        out.append(dict(time=b.time, dir=dr, R=dr * (exit_px - entry) / dist,
                        R_gross=dr * ((exit_px + (sp(e) if dr == -1 else 0)) - (entry - (sp(e) if dr == 1 else 0))) / dist))
    return pd.DataFrame(out)


# ---------------------------------------------------------------- G: maandwissel
def tom(daily, meta, syms):
    rows = []
    for s in syms:
        d = daily[s].copy()
        d["ym"] = d.index.to_period("M")
        epu = epu_d1(meta, s)
        months = d.groupby("ym")
        keys = list(months.groups)
        for k0, k1 in zip(keys[:-1], keys[1:]):
            a, b = months.get_group(k0), months.get_group(k1)
            if len(b) < 3:
                continue
            t_in, t_out = a.index[-1], b.index[2]
            p_in, p_out = a.open.iloc[-1], b.close.iloc[2]
            spr = max(a.spread.iloc[-1] * meta[s]["point"], 1e-4 * p_in)
            gross = (p_out - p_in) / p_in
            nights = len(d.loc[t_in:t_out]) - 1
            swap = sum(swap_cost(meta[s], 1, p_in, epu, dow) for dow in
                       [x.dayofweek for x in d.loc[t_in:t_out].index[:-1]]) / (p_in * epu)
            net = gross - spr / p_in - swap
            rows.append(dict(sym=s, time=t_in, gross=gross, net=net, nights=nights))
    return pd.DataFrame(rows)


def main():
    out = []

    def p(x=""):
        print(x)
        out.append(str(x))

    meta5 = json.load(open(os.path.join(M5, "symbols.json")))
    p("=== TEST F: opening range breakout (ontwikkelperiode 2015-2022) ===")
    pooled = []
    per = {}
    for name, open_hm, close_hm in (("DOW", (16, 30), (23, 0)), ("DAX", (10, 0), (18, 30))):
        df = pd.read_csv(os.path.join(M5, f"{name}_M5.csv.gz"), parse_dates=["time"])
        df = df[df.time < DEV_END].reset_index(drop=True)
        tr = orb(df, meta5[name]["point"], open_hm, close_hm)
        per[name] = tr.R.mean()
        pooled.append(tr.R)
        p(f"  {name}: {len(tr)} trades, netto gem {tr.R.mean():+.3f}R (t={tstat(tr.R):.2f}), "
          f"bruto {tr.R_gross.mean():+.3f}R, winrate {(tr.R > 0).mean() * 100:.0f}%, som {tr.R.sum():+.0f}R")
        p("     per jaar: " + ", ".join(f"{y} {v:+.0f}" for y, v in tr.groupby(tr.time.dt.year).R.sum().items()))
    allR = pd.concat(pooled)
    f_ok = allR.mean() >= 0.05 and tstat(allR) >= 2 and all(v > 0 for v in per.values())
    p(f"  GEPOOLD: gem {allR.mean():+.3f}R, t={tstat(allR):.2f}  =>  {'SLAAGT' if f_ok else 'GEZAKT'}")

    p("\n=== TEST G: maandwissel (ontwikkelperiode 2015-2022) ===")
    daily, meta = load_d1(D1)
    syms = ["SP500", "DOW", "DAX"]
    for s in syms:
        daily[s] = daily[s][(daily[s].index >= "2015-01-01") & (daily[s].index < DEV_END)]
    tr = tom(daily, meta, syms)
    base = []
    for s in syms:
        c = daily[s].close
        base.append((c.shift(-3) / c - 1).dropna().mean())
    rnd = float(np.mean(base))
    for s in syms:
        x = tr[tr.sym == s]
        p(f"  {s}: {len(x)} trades, netto gem {x.net.mean() * 100:+.3f}% (t={tstat(x.net):.2f}), bruto {x.gross.mean() * 100:+.3f}%")
    yearly = tr.groupby(tr.time.dt.year).net.mean()
    p("  per jaar (gem % netto): " + ", ".join(f"{y} {v * 100:+.2f}" for y, v in yearly.items()))
    p(f"  willekeurige 4-daagse periode: {rnd * 100:+.3f}%")
    g_ok = tstat(tr.net) >= 2 and tr.net.mean() > rnd and (yearly > 0).sum() >= 6
    p(f"  GEPOOLD: gem {tr.net.mean() * 100:+.3f}% per trade, t={tstat(tr.net):.2f}  =>  {'SLAAGT' if g_ok else 'GEZAKT'}")

    os.makedirs("reports", exist_ok=True)
    with open("reports/report_FG_ontwikkel.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(out))


if __name__ == "__main__":
    main()
