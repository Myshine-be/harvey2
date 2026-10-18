"""Harvey 2.0 — test D: index-trend (Faber 10-maanden-regel) op S&P 500 en DAX.

VOORAF VASTGELEGD (10 okt 2026, vóór het zien van resultaten):
  - Markten: S&P 500 (US500) en DAX (DE40). Dow niet: kleinste lot (0,1 = ~€4.600) te groot voor €3.000.
  - Signaal: op de laatste handelsdag van de maand: close > gemiddelde van de laatste 10 maand-closes -> long,
    anders plat. Uitvoering op open van de volgende dag. Nooit short.
  - Grootte: elk 50% van equity als notioneel (totaal 1x, geen extra hefboom). Lot afronden naar beneden
    op 0,1; is 0,1 lot meer dan 2x het doel -> markt overslaan.
  - Noodstop: harde stop-loss 15% onder entry (zit in de order); na een stop pas terug in bij volgend maandsignaal.
  - Kosten: halve spread (min. 0,01% van prijs) per kant, swap/financiering per nacht volgens broker.
  - Vergelijking: gewoon kopen-en-houden met dezelfde grootte.
  - GESLAAGD als: Sharpe >= 0.5, positief in beide helften, max drawdown < 25%,
    en max drawdown kleiner dan kopen-en-houden.
  - LET OP: 2013-2026 was een sterke beursperiode. Slagen hier bewijst de regel niet; het bewijs zit in de
    lange-termijnliteratuur (aandelenpremie, Faber 2007). Deze test checkt vooral of kosten/swap/lotgrootte
    het bij €3.000 niet opeten.
"""
import argparse
import math
import os

import numpy as np
import pandas as pd

from tsmom import eur_per_unit, load, stats, swap_cost

HERE = os.path.dirname(os.path.abspath(__file__))
INITIAL = 3000.0
MARKETS = ["SP500", "DAX"]
WEIGHT = 0.5
STOP = 0.15
SPREAD_FLOOR = 0.0001
MINLOT_TOL = 2.0


def run(daily, meta, timing=True, start=None, end=None):
    syms = [s for s in MARKETS if s in daily]
    idx = pd.DatetimeIndex(sorted(set().union(*[set(daily[s].index) for s in syms])))
    o = pd.DataFrame({s: daily[s].open for s in syms}).reindex(idx)
    h = pd.DataFrame({s: daily[s].high for s in syms}).reindex(idx)
    lo = pd.DataFrame({s: daily[s].low for s in syms}).reindex(idx)
    c = pd.DataFrame({s: daily[s].close for s in syms}).reindex(idx).ffill()
    spr = pd.DataFrame({s: daily[s].spread for s in syms}).reindex(idx).ffill().fillna(0)
    month_end = np.r_[idx.month[1:] != idx.month[:-1], True]
    me_close = c[month_end]
    sma10 = me_close.rolling(10).mean()
    signal = (me_close > sma10).reindex(idx).ffill().fillna(False) if timing else pd.DataFrame(True, idx, syms)
    sig_ok = sma10.reindex(idx).ffill().notna()

    epu = {s: eur_per_unit(meta, s) for s in syms}
    pt = {s: meta[s]["point"] for s in syms}
    first = idx[sig_ok.all(axis=1).values.argmax()]
    active = idx[(idx > max(first, pd.Timestamp(start) if start else first)) & ((idx < pd.Timestamp(end)) if end else True)]

    equity, lots, entry = INITIAL, {s: 0.0 for s in syms}, {s: None for s in syms}
    stopped = {s: False for s in syms}
    pending, curve, costs, stops, trades = None, [], 0.0, 0, 0
    pnl_sym = {s: 0.0 for s in syms}
    for t in active:
        i = idx.get_loc(t)
        day = 0.0
        for s in syms:
            px_o = o.at[t, s] if not np.isnan(o.at[t, s]) else c.iat[i - 1, syms.index(s)]
            cp = c.iat[i - 1, syms.index(s)]
            old = lots[s]
            new = pending[s] if pending is not None else old
            sp = max(spr.at[t, s] * pt[s], SPREAD_FLOOR * px_o)
            p = old * (px_o - cp) * epu[s]
            cost = 0.0
            if new != old:
                trades += 1
                cost += abs(new - old) * 0.5 * sp * epu[s]
                entry[s] = px_o + 0.5 * sp if new > 0 else None
            ref = px_o
            if new > 0 and entry[s] is not None and not np.isnan(lo.at[t, s]):
                stop_px = entry[s] * (1 - STOP)
                if lo.at[t, s] <= stop_px:  # noodstop geraakt
                    fill = min(px_o, stop_px)
                    p += new * (fill - ref) * epu[s]
                    cost += new * 0.5 * sp * epu[s]
                    new, entry[s], stopped[s] = 0.0, None, True
                    stops += 1
                    trades += 1
                    ref = None
            if ref is not None and new > 0:
                p += new * (c.at[t, s] - ref) * epu[s]
                cost += swap_cost(meta[s], new, c.at[t, s], epu[s], t.dayofweek)
            lots[s] = new
            pnl_sym[s] += p - cost
            costs += cost
            day += p - cost
        pending = None
        equity += day
        curve.append((t, equity))
        if month_end[i]:
            pending = {}
            for s in syms:
                want_long = bool(signal.at[t, s])
                if not want_long:
                    pending[s] = 0.0
                    stopped[s] = False
                    continue
                if lots[s] > 0:
                    pending[s] = lots[s]  # al long: niet herschikken (minder kosten)
                    continue
                target = equity * WEIGHT / (c.at[t, s] * epu[s])
                step, vmin = meta[s]["volume_step"], meta[s]["volume_min"]
                q = math.floor(target / step + 1e-9) * step
                if q < vmin:
                    q = vmin if vmin <= MINLOT_TOL * target else 0.0
                pending[s] = round(q, 2)
                stopped[s] = False
    eq = pd.Series([v for _, v in curve], index=[t for t, _ in curve])
    return eq, pnl_sym, costs, stops, trades


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data_extra"))
    args = ap.parse_args()
    daily, meta = load(args.data)
    out = []

    def p(x=""):
        print(x)
        out.append(str(x))

    p("HARVEY 2.0 — TEST D: index-trend (10-maanden-regel) op " + " + ".join(MARKETS))
    eq, pnl, costs, stops, trades = run(daily, meta)
    bh, *_ = run(daily, meta, timing=False)
    st, sb = stats(eq), stats(bh)
    p(f"\nHARVEY (met timing)   {eq.index[0].date()} -> {eq.index[-1].date()}  |  {st}")
    p(f"  trades: {trades}, noodstops: {stops}, kosten+swap: €{costs:.0f}")
    p("  pnl per markt: " + ", ".join(f"{k} €{v:.0f}" for k, v in pnl.items()))
    p(f"KOPEN-EN-HOUDEN        |  {sb}")

    mid = eq.index[0] + (eq.index[-1] - eq.index[0]) / 2
    h1, h2 = stats(eq[eq.index < mid]), stats(eq[eq.index >= mid])
    p(f"\nHELFTEN  1e: {h1}\n         2e: {h2}")
    p("\nPER JAAR (Harvey vs kopen-en-houden, %)")
    yh = eq.resample("YE").last().pct_change().dropna() * 100
    yb = bh.resample("YE").last().pct_change().dropna() * 100
    for y in yh.index:
        p(f"  {y.year}: {yh[y]:6.1f}   {yb.get(y, float('nan')):6.1f}")

    p("\nVERDICT")
    checks = {
        "Sharpe >= 0.5": st["sharpe"] >= 0.5,
        "Positief in beide helften": h1["cagr"] > 0 and h2["cagr"] > 0,
        "Max drawdown < 25%": st["maxdd"] > -25,
        "Kleinere drawdown dan kopen-en-houden": st["maxdd"] > sb["maxdd"],
    }
    for k, v in checks.items():
        p(f"  [{'OK' if v else 'X '}] {k}")
    p("  => GESLAAGD: kandidaat voor demo" if all(checks.values()) else "  => GEZAKT")
    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    with open(os.path.join(HERE, "reports", "report_index.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out).replace("np.float64(", "").replace(")", ""))


if __name__ == "__main__":
    main()
