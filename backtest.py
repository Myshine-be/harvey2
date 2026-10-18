"""Harvey 2.0 — portfolio-backtest, gevoeligheid, walk-forward en Monte Carlo.

Gebruik:
    python backtest.py --data data           # alles, rapport in reports/
    python backtest.py --data data --quick   # alleen basisbacktest
Kosten zitten erin: spread (per bar uit MT5), commissie per lot, swap per nacht.
"""
import argparse
import itertools
import json
import math
import os
from collections import Counter

import numpy as np
import pandas as pd
import yaml

from risk import AccountGuard, PortfolioGuard, SymbolSpec, margin_eur, open_risk_eur, size_position
from strategy import indicators, trail_stop

HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- data
def load_config(path=None):
    with open(path or os.path.join(HERE, "config.yaml")) as f:
        return yaml.safe_load(f)


def load_data(data_dir, cfg):
    with open(os.path.join(data_dir, "symbols.json")) as f:
        meta = json.load(f)
    data, specs = {}, {}
    for name, sc in cfg["symbols"].items():
        path = os.path.join(data_dir, f"{name}_H4.csv")
        if not os.path.exists(path) or name not in meta:
            print(f"! {name}: geen data, overgeslagen")
            continue
        df = pd.read_csv(path, parse_dates=["time"]).set_index("time").sort_index()
        data[name] = df
        specs[name] = SymbolSpec(**meta[name], base=sc["base"], quote=sc["quote"])
    if not data:
        raise SystemExit("Geen data gevonden. Draai eerst data.py op je Windows-pc met MT5.")
    return data, specs


# ---------------------------------------------------------------- engine
def run(data, specs, cfg, params, start=None, end=None, initial=None):
    rc, lev = cfg["risk"], cfg["account"]["leverage"]
    commission = cfg["costs"]["commission_per_lot"]
    initial = initial or cfg["account"]["initial_equity"]
    mult = params["atr_mult"]

    arrs = {}
    for s, df in data.items():
        ind = indicators(df, params)
        spec = specs[s]
        if "spread" in ind:
            spr_pts = np.where(ind["spread"].values > 0, ind["spread"].values, spec.spread_points)
        else:
            spr_pts = np.full(len(ind), spec.spread_points)
        arrs[s] = dict(
            o=ind["open"].values, h=ind["high"].values, l=ind["low"].values, c=ind["close"].values,
            spr=spr_pts * spec.point, atr=ind["atr"].values, sig=ind["sig"].values,
            idx={ts: i for i, ts in enumerate(ind.index)},
        )

    times = sorted(set().union(*[set(df.index) for df in data.values()]))
    if start is not None:
        times = [t for t in times if t >= start]
    if end is not None:
        times = [t for t in times if t < end]

    pg, ag = PortfolioGuard(rc, specs), AccountGuard(rc, initial)
    cash, positions, pending = initial, {}, {}
    trades, curve, skipped = [], [], Counter()

    def close(s, p, px, t):
        nonlocal cash
        spec = specs[s]
        gross = p["dir"] * (px - p["entry"]) * spec.eur_per_unit * p["lots"]
        cost = commission * p["lots"]
        cash += gross - cost
        pnl = gross - cost + p["swap"]
        trades.append(dict(symbol=s, dir=p["dir"], entry_time=p["t"], exit_time=t, entry=p["entry"], exit=px,
                           lots=p["lots"], pnl=pnl, swap=p["swap"], risk_eur=p["risk0"],
                           R=pnl / p["risk0"] if p["risk0"] else 0.0))
        del positions[s]

    for t in times:
        day = t.date()
        ag.start_bar(day)
        for s, a in arrs.items():
            i = a["idx"].get(t)
            if i is None:
                continue
            spec = specs[s]
            o, h, l, c, spr = a["o"][i], a["h"][i], a["l"][i], a["c"][i], a["spr"][i]
            p = positions.get(s)

            # swap per nacht
            if p and p["last_day"] != day:
                nights = (day - p["last_day"]).days
                sw = spec.swap_long if p["dir"] == 1 else spec.swap_short
                amount = sw * spec.point * spec.eur_per_unit * p["lots"] * nights
                cash += amount
                p["swap"] += amount
                p["last_day"] = day

            # entry op open van deze bar (signaal kwam van vorige gesloten bar)
            if s in pending and p is None:
                d, atr_sig = pending.pop(s)
                entry = o + spr if d == 1 else o
                stop = entry - d * mult * atr_sig
                lots, risk = size_position(ag.equity, rc["risk_per_trade"], abs(entry - stop), spec,
                                           rc["min_lot_risk_tolerance"])
                if lots <= 0:
                    skipped["min_lot_te_groot"] += 1
                else:
                    ok, why = ag.can_open()
                    if ok:
                        open_list = [dict(symbol=k, dir=q["dir"], margin=q["margin"],
                                          risk_eur=open_risk_eur(specs[k], q["dir"], q["entry"], q["stop"], q["lots"]))
                                     for k, q in positions.items()]
                        ok, why = pg.allowed(open_list, s, d, risk, margin_eur(spec, lots, o, lev), ag.equity)
                    if ok:
                        positions[s] = p = dict(dir=d, entry=entry, stop=stop, lots=lots, risk0=risk, t=t,
                                                ext=o, swap=0.0, last_day=day, mark=c,
                                                margin=margin_eur(spec, lots, o, lev))
                    else:
                        skipped[why] += 1

            # stop geraakt?
            if p is not None:
                exit_px = None
                if p["dir"] == 1:
                    if o <= p["stop"]:
                        exit_px = o
                    elif l <= p["stop"]:
                        exit_px = p["stop"]
                else:
                    if o + spr >= p["stop"]:
                        exit_px = o + spr
                    elif h + spr >= p["stop"]:
                        exit_px = p["stop"]
                if exit_px is not None:
                    close(s, p, exit_px, t)
                    p = None
                else:
                    p["ext"] = max(p["ext"], h) if p["dir"] == 1 else min(p["ext"], l)
                    p["stop"] = trail_stop(p["dir"], p["stop"], p["ext"], a["atr"][i], mult)
                    p["mark"] = c if p["dir"] == 1 else c + spr

            # nieuw signaal -> entry volgende bar
            if p is None and s not in pending and a["sig"][i] != 0:
                pending[s] = (int(a["sig"][i]), a["atr"][i])

        upnl = sum(q["dir"] * (q["mark"] - q["entry"]) * specs[k].eur_per_unit * q["lots"] for k, q in positions.items())
        ag.update(cash + upnl)
        curve.append((t, cash + upnl))

    for s in list(positions):
        close(s, positions[s], positions[s]["mark"], times[-1])
    if curve:
        curve[-1] = (curve[-1][0], cash)

    eq = pd.Series([v for _, v in curve], index=[t for t, _ in curve], name="equity")
    return dict(equity=eq, trades=pd.DataFrame(trades), skipped=skipped, halted=ag.halted,
                metrics=metrics(eq, pd.DataFrame(trades), initial))


# ---------------------------------------------------------------- metrics
def max_streak(losses):
    best = cur = 0
    for x in losses:
        cur = cur + 1 if x else 0
        best = max(best, cur)
    return best


def metrics(eq, trades, initial):
    if len(eq) < 2:
        return dict(trades=0)
    daily = eq.resample("1D").last().dropna()
    rets = daily.pct_change().dropna()
    years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    final = eq.iloc[-1]
    m = dict(
        eind_equity=round(final, 2),
        rendement_pct=round((final / initial - 1) * 100, 2),
        cagr_pct=round(((final / initial) ** (1 / years) - 1) * 100, 2) if final > 0 else -100.0,
        max_dd_pct=round((eq / eq.cummax() - 1).min() * 100, 2),
        sharpe=round(rets.mean() / rets.std() * math.sqrt(252), 2) if rets.std() > 0 else 0.0,
        trades=len(trades),
    )
    if len(trades):
        wins, losses = trades.pnl[trades.pnl > 0], trades.pnl[trades.pnl <= 0]
        m.update(
            winrate_pct=round(len(wins) / len(trades) * 100, 1),
            profit_factor=round(wins.sum() / abs(losses.sum()), 2) if losses.sum() != 0 else float("inf"),
            gem_R=round(trades.R.mean(), 2),
            max_verliesreeks=max_streak(list(trades.pnl <= 0)),
        )
    return m


# ---------------------------------------------------------------- analyses
def grid_params(cfg):
    base, g = dict(cfg["strategy"]), cfg["walkforward"]["grid"]
    for d, m in itertools.product(g["donchian"], g["atr_mult"]):
        yield {**base, "donchian": d, "atr_mult": m}


def sensitivity(data, specs, cfg):
    rows = []
    for p in grid_params(cfg):
        m = run(data, specs, cfg, p)["metrics"]
        rows.append(dict(donchian=p["donchian"], atr_mult=p["atr_mult"], **{k: m.get(k) for k in
                    ("cagr_pct", "max_dd_pct", "sharpe", "profit_factor", "trades")}))
    return pd.DataFrame(rows)


def walk_forward(data, specs, cfg):
    wf = cfg["walkforward"]
    first = min(df.index[0] for df in data.values()) + pd.DateOffset(months=6)  # indicator-opwarming
    last = max(df.index[-1] for df in data.values())
    IS, OOS = pd.DateOffset(months=wf["is_months"]), pd.DateOffset(months=wf["oos_months"])
    rows, oos_trades, cursor = [], [], first
    while cursor + IS < last:
        is_end = cursor + IS
        oos_end = min(is_end + OOS, last)
        best, best_sh, best_m = None, -1e9, None
        for p in grid_params(cfg):
            m = run(data, specs, cfg, p, cursor, is_end)["metrics"]
            if m.get("sharpe", -1e9) > best_sh:
                best, best_sh, best_m = p, m["sharpe"], m
        r = run(data, specs, cfg, best, is_end, oos_end)
        om = r["metrics"]
        if len(r["trades"]):
            oos_trades.append(r["trades"])
        rows.append(dict(oos_van=is_end.date(), oos_tot=oos_end.date(), donchian=best["donchian"],
                         atr_mult=best["atr_mult"], is_cagr=best_m.get("cagr_pct"), oos_rend=om.get("rendement_pct"),
                         oos_cagr=om.get("cagr_pct"), oos_dd=om.get("max_dd_pct"), oos_trades=om.get("trades")))
        cursor += OOS
    df = pd.DataFrame(rows)
    trades = pd.concat(oos_trades) if oos_trades else pd.DataFrame()
    if df.empty:
        return df, trades, dict()
    compounded = float(np.prod(1 + df.oos_rend.fillna(0) / 100) - 1) * 100
    mean_is = df.is_cagr.mean()
    wfe = df.oos_cagr.mean() / mean_is if mean_is and mean_is > 0 else float("nan")
    pf = None
    if len(trades):
        w, l = trades.pnl[trades.pnl > 0].sum(), abs(trades.pnl[trades.pnl <= 0].sum())
        pf = round(w / l, 2) if l else float("inf")
    summary = dict(oos_rendement_samengesteld_pct=round(compounded, 2), wfe=round(wfe, 2),
                   oos_profit_factor=pf, oos_trades=len(trades),
                   positieve_oos_vensters=f"{int((df.oos_rend > 0).sum())}/{len(df)}")
    return df, trades, summary


def monte_carlo(trades, risk_per_trade, runs=5000, seed=42):
    if len(trades) < 10:
        return dict()
    r = trades.R.values * risk_per_trade
    rng = np.random.default_rng(seed)
    dds, streaks, finals = [], [], []
    for _ in range(runs):
        seq = rng.permutation(r)
        eq = np.cumprod(1 + seq)
        dds.append((eq / np.maximum.accumulate(eq) - 1).min())
        streaks.append(max_streak(seq <= 0))
        finals.append(eq[-1] - 1)
    return dict(mc_dd_mediaan_pct=round(np.median(dds) * 100, 1),
                mc_dd_95pct=round(np.percentile(dds, 5) * 100, 1),
                mc_verliesreeks_95pct=int(np.percentile(streaks, 95)),
                mc_kans_verlies_pct=round(np.mean(np.array(finals) < 0) * 100, 1))


def verdict(wf_sum, mc):
    checks = {
        "OOS profit factor >= 1.2": (wf_sum.get("oos_profit_factor") or 0) >= 1.2,
        "Walk-forward efficiency >= 0.5": (wf_sum.get("wfe") or 0) >= 0.5,
        "Min. 100 OOS trades": wf_sum.get("oos_trades", 0) >= 100,
        "Monte Carlo 95% DD kleiner dan 25%": mc.get("mc_dd_95pct", -100) > -25,
    }
    return checks, all(checks.values())


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data"))
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=os.path.join(HERE, "reports"))
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()

    cfg = load_config(args.config)
    data, specs = load_data(args.data, cfg)
    os.makedirs(args.out, exist_ok=True)
    lines = []

    def out(x=""):
        print(x)
        lines.append(str(x))

    out(f"HARVEY 2.0 — BACKTEST  |  data: {args.data}")
    for s, df in data.items():
        out(f"  {s}: {df.index[0].date()} -> {df.index[-1].date()}  ({len(df)} bars)")

    base = run(data, specs, cfg, cfg["strategy"])
    base["equity"].to_csv(os.path.join(args.out, "equity.csv"))
    base["trades"].to_csv(os.path.join(args.out, "trades.csv"), index=False)
    out("\n1) BASISBACKTEST (config-parameters, volledige periode)")
    for k, v in base["metrics"].items():
        out(f"  {k}: {v}")
    if len(base["trades"]):
        out("  pnl per symbool (EUR): " + ", ".join(f"{k} {v:.0f}" for k, v in
                                                 base["trades"].groupby("symbol").pnl.sum().items()))
    out(f"  overgeslagen signalen: {dict(base['skipped'])}")
    out(f"  drawdown-halt geraakt: {base['halted']}")

    if not args.quick:
        out("\n2) PARAMETER-GEVOELIGHEID (robuust = buren ook goed, geen enkele piek)")
        out(sensitivity(data, specs, cfg).to_string(index=False))

        out("\n3) WALK-FORWARD (optimaliseer op IS, test blind op OOS)")
        wf_df, wf_trades, wf_sum = walk_forward(data, specs, cfg)
        out(wf_df.to_string(index=False) if not wf_df.empty else "  te weinig data")
        for k, v in wf_sum.items():
            out(f"  {k}: {v}")

        out("\n4) MONTE CARLO (5000x tradevolgorde schudden, OOS-trades)")
        mc = monte_carlo(wf_trades if len(wf_trades) else base["trades"], cfg["risk"]["risk_per_trade"])
        for k, v in mc.items():
            out(f"  {k}: {v}")

        out("\n5) VERDICT")
        checks, ok = verdict(wf_sum, mc)
        for k, v in checks.items():
            out(f"  [{'OK' if v else 'X '}] {k}")
        out("  => KLAAR VOOR DEMO (4-8 weken)" if ok else "  => NIET live zetten: edge niet bewezen op deze data")

    with open(os.path.join(args.out, "report.txt"), "w") as f:
        f.write("\n".join(lines))
    print(f"\nRapport: {os.path.join(args.out, 'report.txt')}")


if __name__ == "__main__":
    main()
