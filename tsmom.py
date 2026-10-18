"""Harvey 2.0 — test B: time-series momentum (zoals in het AQR-onderzoek).

VOORAF VASTGELEGD (niet aanpassen na het zien van resultaten):
  - Dagbars (uit H4 samengevoegd), start na 1 jaar opwarming.
  - Signaal: long als close > close van 12 maanden (252 dagen) geleden, anders short.
  - Bijsturen: alleen op de laatste handelsdag van de week, uitvoering op open van de volgende dag.
  - Grootte: volatiliteit-gestuurd; per instrument 10%/sqrt(N) jaarvolatiliteit van equity.
    EWMA-volatiliteit (60 dagen). Alleen herschikken bij teken-wissel of >25% afwijking.
  - Min-lot: is 0,01 lot meer dan 2x de doelgrootte -> instrument blijft plat.
  - Kosten: halve spread + €3,50/lot per kant, swap per nacht (woensdag x3).
  - Robuustheid: dezelfde regels met 3 en 6 maanden lookback.
  - GESLAAGD als: Sharpe (12m) >= 0.5, positief in beide helften,
    >= 2 van 3 lookbacks positief, max drawdown < 25%.

    python tsmom.py --data data
"""
import argparse
import json
import math
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
INITIAL = 3000.0
PORT_VOL = 0.10
COMM_SIDE = 3.5
BUFFER = 0.25
MINLOT_TOL = 2.0
SPREAD_FLOOR = 0.0001  # min. spread = 0,01% van de prijs (~1 pip EURUSD)


def load(data_dir):
    with open(os.path.join(data_dir, "symbols.json")) as f:
        meta = json.load(f)
    daily = {}
    for s in meta:
        p = os.path.join(data_dir, f"{s}_H4.csv")
        p_d1 = os.path.join(data_dir, f"{s}_D1.csv")
        if os.path.exists(p):
            h4 = pd.read_csv(p, parse_dates=["time"]).set_index("time")
            d = h4.resample("1D").agg(dict(open="first", high="max", low="min", close="last", spread="mean")).dropna()
        elif os.path.exists(p_d1):
            d = pd.read_csv(p_d1, parse_dates=["time"]).set_index("time")[["open", "high", "low", "close", "spread"]]
            d.index = d.index.normalize()
        else:
            continue
        d = d[d.index.dayofweek < 5]
        daily[s] = d
    return daily, meta


def eur_per_unit(meta, s):
    """EUR per 1.0 prijsbeweging per lot. Uit contractgrootte x wisselkoers als die gegevens er zijn
    (MT5 tick_value is voor sommige CFD's niet omgerekend), anders tick_value/tick_size."""
    m = meta[s]
    if "contract_size" not in m or "currency_profit" not in m:
        return m["tick_value"] / m["tick_size"]
    rates = {"EUR": 1.0}
    for k, v in meta.items():  # wisselkoers per munt uit de gewone FX-paren
        b = v.get("broker", k)
        if v.get("contract_size") == 100000 and len(b) == 6 and b.isalpha():
            rates.setdefault(v["currency_profit"], v["tick_value"] / (v["contract_size"] * v["tick_size"]))
    return m["contract_size"] * rates[m["currency_profit"]]


def swap_cost(m, lots, price, epu, dow):
    """Swap-kost (positief = kost) voor 1 nacht, volgens MT5 swap_mode."""
    sw = m["swap_long"] if lots > 0 else m["swap_short"]
    mode = m.get("swap_mode", 1)
    triple_dow = (m.get("swap_rollover3days", 3) - 1) % 7  # MT5: 0=zondag; pandas: 0=maandag
    mult = 3 if dow == triple_dow else 1
    if mode == 0:
        return 0.0
    if mode == 1:
        amount = sw * m["point"] * epu * abs(lots)
    elif mode in (5, 6):  # jaarlijkse rente in %
        amount = sw / 100 / 360 * price * epu * abs(lots)
    else:  # geldbedrag per lot (benadering: in accountvaluta)
        amount = sw * abs(lots)
    return -amount * mult


def backtest(daily, meta, lookback, use_costs=True, fractional=False, start=None, end=None):
    syms = list(daily)
    n = len(syms)
    inst_vol = PORT_VOL / math.sqrt(n)
    idx = sorted(set().union(*[set(d.index) for d in daily.values()]))
    idx = pd.DatetimeIndex(idx)
    close = pd.DataFrame({s: daily[s].close for s in syms}).reindex(idx).ffill()
    opn = pd.DataFrame({s: daily[s].open for s in syms}).reindex(idx)
    spread = pd.DataFrame({s: daily[s].spread for s in syms}).reindex(idx).ffill()
    rets = close.pct_change()
    vol = rets.ewm(span=60, min_periods=60).std() * math.sqrt(252)
    mom = close / close.shift(lookback) - 1
    week = idx.isocalendar().week.values
    last_of_week = np.r_[week[1:] != week[:-1], True]

    first = idx[lookback + 60]
    s0 = max(first, pd.Timestamp(start)) if start else first
    active = idx[(idx >= s0) & ((idx < pd.Timestamp(end)) if end else True)]

    epu = {s: eur_per_unit(meta, s) for s in syms}
    pt = {s: meta[s]["point"] for s in syms}
    equity, lots = INITIAL, {s: 0.0 for s in syms}
    pending = None
    curve, pnl_sym, costs_total, trades = [], {s: 0.0 for s in syms}, 0.0, 0
    prev_t = None
    for t in active:
        day_pnl = 0.0
        i = idx.get_loc(t)
        new = pending if pending is not None else lots
        for s in syms:
            c, cp, o = close.at[t, s], close.iat[i - 1, syms.index(s)], opn.at[t, s]
            if np.isnan(o):
                o = cp
            old, nw = lots[s], new[s]
            if old == 0 and nw == 0:
                continue  # geen positie (of markt nog niet gestart): geen pnl, geen kosten
            p = old * (o - cp) * epu[s] + nw * (c - o) * epu[s]
            cost = 0.0
            if use_costs:
                d = abs(nw - old)
                if d > 0:
                    spr = max(spread.at[t, s] * pt[s], SPREAD_FLOOR * o)  # dagdata-spread is te optimistisch
                    cost += d * (0.5 * spr * epu[s] + COMM_SIDE)
                if nw != 0 and prev_t is not None:
                    cost += swap_cost(meta[s], nw, c, epu[s], t.dayofweek)
            if nw != old:
                trades += 1
            pnl_sym[s] += p - cost
            costs_total += cost
            day_pnl += p - cost
        lots = dict(new)
        pending = None
        equity += day_pnl
        curve.append((t, equity))
        prev_t = t
        if equity <= 0:
            break
        if last_of_week[i]:
            tgt = {}
            for s in syms:
                v, m = vol.at[t, s], mom.at[t, s]
                if np.isnan(v) or np.isnan(m) or v <= 0:
                    tgt[s] = 0.0
                    continue
                direction = 1.0 if m > 0 else -1.0
                notional = equity * inst_vol / v
                raw = notional / (close.at[t, s] * epu[s])
                if fractional:
                    q = raw
                else:
                    step = meta[s].get("volume_step", 0.01)
                    vmin = meta[s].get("volume_min", 0.01)
                    q = math.floor(raw / step + 1e-9) * step
                    if q < vmin:
                        q = vmin if vmin <= MINLOT_TOL * raw else 0.0
                tgt[s] = round(direction * q, 4)
            changed = {}
            for s in syms:
                cur, want = lots[s], tgt[s]
                flip = (cur == 0) != (want == 0) or np.sign(cur) != np.sign(want)
                big = abs(want - cur) > BUFFER * abs(want) if want else cur != 0
                changed[s] = want if (flip or big) else cur
            pending = changed

    eq = pd.Series([v for _, v in curve], index=[t for t, _ in curve])
    return eq, pnl_sym, costs_total, trades


def stats(eq):
    r = eq.pct_change().dropna()
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    return dict(
        eind=round(eq.iloc[-1], 0),
        cagr=round(((eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1) * 100, 2) if eq.iloc[-1] > 0 else -100,
        sharpe=round(r.mean() / r.std() * math.sqrt(252), 2) if r.std() > 0 else 0,
        maxdd=round((eq / eq.cummax() - 1).min() * 100, 1),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data"))
    ap.add_argument("--exclude", default="", help="komma-lijst markten met slechte data")
    args = ap.parse_args()
    daily, meta = load(args.data)
    for s in filter(None, args.exclude.split(",")):
        daily.pop(s, None)
    out = []

    def p(x=""):
        print(x)
        out.append(str(x))

    p(f"HARVEY 2.0 — TEST B: 12-maanden momentum, dagbars, wekelijks  ({', '.join(daily)})")
    eq, pnl, costs, tr = backtest(daily, meta, 252)
    st = stats(eq)
    p(f"\nHOOFDTEST (12m, met kosten, echte lotgroottes, start €{INITIAL:.0f})")
    p(f"  periode {eq.index[0].date()} -> {eq.index[-1].date()}  |  {st}")
    p(f"  aanpassingen: {tr}, totale kosten+swap: €{costs:.0f}")
    p("  pnl per symbool: " + ", ".join(f"{k} {v:.0f}" for k, v in pnl.items()))
    plat = [k for k, v in pnl.items() if v == 0]
    if plat:
        p(f"  nooit verhandeld (kleinste lot te groot voor €{INITIAL:.0f}): {', '.join(plat)}")

    eq_g, *_ = backtest(daily, meta, 252, use_costs=False)
    eq_f, *_ = backtest(daily, meta, 252, fractional=True)
    p(f"  ter info — zonder kosten: {stats(eq_g)}")
    p(f"  ter info — fractionele lots (alsof account groot genoeg is): {stats(eq_f)}")

    mid = eq.index[0] + (eq.index[-1] - eq.index[0]) / 2
    h1, h2 = stats(eq[eq.index < mid]), stats(eq[eq.index >= mid])
    p(f"\nHELFTEN  1e: {h1}\n         2e: {h2}")

    p("\nROBUUSTHEID (zelfde regels, andere lookback)")
    res = {}
    for lb, name in ((63, "3m"), (126, "6m"), (252, "12m")):
        e, *_ = backtest(daily, meta, lb)
        res[name] = stats(e)
        p(f"  {name}: {res[name]}")

    p("\nVERDICT")
    checks = {
        "Sharpe 12m >= 0.5": st["sharpe"] >= 0.5,
        "Positief in beide helften": h1["cagr"] > 0 and h2["cagr"] > 0,
        ">= 2 van 3 lookbacks positief": sum(v["cagr"] > 0 for v in res.values()) >= 2,
        "Max drawdown < 25%": st["maxdd"] > -25,
    }
    for k, v in checks.items():
        p(f"  [{'OK' if v else 'X '}] {k}")
    ok = all(checks.values())
    p("  => GESLAAGD: kandidaat voor demo" if ok else "  => GEZAKT: geen bewezen edge")

    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    with open(os.path.join(HERE, "reports", "report_tsmom.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))


if __name__ == "__main__":
    main()
