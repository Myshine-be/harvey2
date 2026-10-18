"""Harvey 2.0 — test E: mechanische SMC (liquidity sweep + break of structure), in de stijl van Flexx.

VOORAF VASTGELEGD (11 okt 2026, vóór de data binnen was). Tijden = MT5-servertijd
(MetaQuotes: GMT+2/+3, loopt gelijk met New York; 10:00 server = opening Londen, 15:30 = opening New York).

  1. Azië-range: hoogste high en laagste low van de M5-bars tussen 01:00 en 09:00 server.
  2. Handelsvenster 10:00–19:00 server (Londen + New York-ochtend). Max 1 trade per dag per markt.
  3. Liquidity sweep: een M5-bar gaat boven de Azië-high (of onder de Azië-low).
  4. Structuur: de laagste low (bij sweep van de high) van de LB=12 bars vóór de sweep-bar.
  5. Break of structure: binnen 36 bars (3 uur) na de sweep sluit een M5-bar ONDER die structuur-low
     -> short (spiegelbeeld voor long). Instap op open van de volgende bar.
  6. Stop: boven het hoogste punt sinds de sweep + 0,1x ATR(14). Doel: R=2x het risico.
     Overslaan als de stopafstand < 3x de spread. Nog open om 22:00 server -> sluiten.
     Raken stop en doel in dezelfde bar -> we nemen aan: stop (voorzichtig).
  7. Kosten: spread (max van bar-spread en mediaan-spread), stop-uitvoering 1 extra spread slippage,
     €7/lot commissie op FX en goud. Risico 0,5% van equity per trade.
  Robuustheid: R in {1.5, 2, 3} x LB in {6, 12, 24}.
  Controle: dezelfde regels op Nasdaq, DAX, Dow, EURUSD, GBPUSD.

  GESLAAGD (goud, R=2, LB=12) als:
    - netto profit factor >= 1.2  en  >= 200 trades
    - positief in beide helften van de periode
    - >= 6 van 9 roosterinstellingen netto positief
    - Monte Carlo 95% drawdown < 25%
    - >= 3 van de 5 andere markten netto positief
"""
import argparse
import itertools
import json
import math
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RISK = 0.005
INITIAL = 3000.0
ASIA = (1, 9)
WINDOW = (10, 19)
CLOSE_HOUR = 22
BOS_BARS = 36
ATR_BUF = 0.1
MIN_STOP_SPREADS = 3
COMM_PER_LOT = 7.0
COMM_MARKETS = {"XAUUSD", "EURUSD", "GBPUSD"}
USD_TO_EUR = 1 / 1.12  # benadering; enkel voor commissie-omrekening en lotgrootte


def load(data_dir, name):
    df = pd.read_csv(os.path.join(data_dir, f"{name}_M5.csv.gz"), parse_dates=["time"])
    return df


def atr(h, l, c, n=14):
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    return pd.Series(tr).ewm(alpha=1 / n, adjust=False).mean().values


def eur_per_unit(meta):
    cs = meta.get("contract_size", 1.0)
    ccy = meta.get("currency_profit", "USD")
    conv = {"EUR": 1.0, "USD": USD_TO_EUR}.get(ccy, USD_TO_EUR)
    return cs * conv


def simulate(df, meta, name, R=2.0, LB=12):
    t = df["time"].values
    o, h, l, c = (df[k].values.astype(float) for k in ("open", "high", "low", "close"))
    pt = meta["point"]
    spr_bar = df["spread"].values.astype(float) * pt
    spr_med = np.median(df["spread"].values) * pt
    spr = np.maximum(spr_bar, spr_med)
    a = atr(h, l, c)
    hours = df["time"].dt.hour.values
    dates = df["time"].dt.date.values
    epu = eur_per_unit(meta)
    comm = COMM_PER_LOT if name in COMM_MARKETS else 0.0

    # dag-grenzen
    starts = np.r_[0, np.flatnonzero(dates[1:] != dates[:-1]) + 1]
    ends = np.r_[starts[1:], len(df)]
    trades = []
    for s0, e0 in zip(starts, ends):
        hr = hours[s0:e0]
        asia = np.flatnonzero((hr >= ASIA[0]) & (hr < ASIA[1])) + s0
        win = np.flatnonzero((hr >= WINDOW[0]) & (hr < WINDOW[1])) + s0
        if len(asia) < 60 or len(win) < 12:
            continue
        ah, al = h[asia].max(), l[asia].min()
        done = False
        sweep = {1: None, -1: None}  # -1 = sweep van high (short-setup), 1 = sweep van low (long-setup)
        for i in win:
            if done:
                break
            if sweep[-1] is None and h[i] > ah:
                sweep[-1] = dict(i=i, level=l[max(s0, i - LB):i].min() if i - LB >= 0 else l[:i].min(), ext=h[i])
            if sweep[1] is None and l[i] < al:
                sweep[1] = dict(i=i, level=h[max(s0, i - LB):i].max() if i - LB >= 0 else h[:i].max(), ext=l[i])
            for d in (-1, 1):
                sw = sweep[d]
                if sw is None or sw.get("dead"):
                    continue
                if i > sw["i"]:
                    sw["ext"] = max(sw["ext"], h[i]) if d == -1 else min(sw["ext"], l[i])
                if i - sw["i"] > BOS_BARS:
                    sw["dead"] = True
                    continue
                bos = c[i] < sw["level"] if d == -1 else c[i] > sw["level"]
                if not bos or i + 1 >= e0:
                    continue
                j = i + 1
                if hours[j] >= WINDOW[1]:
                    sw["dead"] = True
                    continue
                # instap
                entry = o[j] + (spr[j] if d == 1 else 0.0)  # long koopt op ask
                stop = sw["ext"] - d * ATR_BUF * a[i]
                if d == -1:
                    stop += spr[j]  # short wordt gesloten op ask
                dist = d * (entry - stop)
                if dist <= MIN_STOP_SPREADS * spr[j]:
                    sw["dead"] = True
                    continue
                target = entry + d * R * dist
                trades.append(_manage(t, o, h, l, c, spr, hours, j, e0, d, entry, stop, target, dist, epu, comm))
                done = True
                break
    return pd.DataFrame(trades)


def _manage(t, o, h, l, c, spr, hours, j, e0, d, entry, stop, target, dist, epu, comm):
    exit_px, k, why = None, j, ""
    for k in range(j, e0):
        bid_h, bid_l = h[k], l[k]
        ask_h, ask_l = h[k] + spr[k], l[k] + spr[k]
        if d == 1:
            hit_stop, hit_tp = bid_l <= stop, bid_h >= target
        else:
            hit_stop, hit_tp = ask_h >= stop, ask_l <= target
        if hit_stop:
            exit_px = stop - d * spr[k]  # 1 spread slippage
            if (d == 1 and o[k] < stop) or (d == -1 and o[k] + spr[k] > stop):
                exit_px = (o[k] if d == 1 else o[k] + spr[k]) - d * spr[k]
            why = "stop"
            break
        if hit_tp:
            exit_px, why = target, "doel"
            break
        if hours[k] >= CLOSE_HOUR:
            exit_px, why = (c[k] if d == 1 else c[k] + spr[k]), "tijd"
            break
    if exit_px is None:
        exit_px, why = (c[e0 - 1] if d == 1 else c[e0 - 1] + spr[e0 - 1]), "tijd"
    gross_R = d * (exit_px - entry) / dist
    # commissie in R: lots = risico/(dist*epu) -> commissie/risico = comm/(dist*epu)
    comm_R = comm / (dist * epu) if comm else 0.0
    return dict(time=pd.Timestamp(t[j]), dir=d, entry=entry, stop=stop, target=target, exit=exit_px,
                why=why, R=gross_R - comm_R, R_gross=gross_R, hour=pd.Timestamp(t[j]).hour,
                dist=dist)


def equity_curve(tr, risk=RISK):
    if tr.empty:
        return pd.Series([INITIAL])
    eq = INITIAL * np.cumprod(1 + risk * tr["R"].values)
    return pd.Series(eq, index=tr["time"].values)


def summary(tr):
    if tr.empty:
        return dict(trades=0)
    w, ls = tr.R[tr.R > 0].sum(), -tr.R[tr.R <= 0].sum()
    eq = equity_curve(tr)
    streak = cur = 0
    for x in tr.R <= 0:
        cur = cur + 1 if x else 0
        streak = max(streak, cur)
    return dict(trades=len(tr), winrate=round((tr.R > 0).mean() * 100, 1), gem_R=round(tr.R.mean(), 3),
                pf=round(w / ls, 2) if ls else float("inf"), som_R=round(tr.R.sum(), 1),
                eind_eur=round(eq.iloc[-1], 0), maxdd=round((eq / eq.cummax() - 1).min() * 100, 1),
                verliesreeks=streak)


def monte_carlo(tr, runs=5000, seed=1):
    r = tr.R.values * RISK
    rng = np.random.default_rng(seed)
    dds = []
    for _ in range(runs):
        eq = np.cumprod(1 + rng.permutation(r))
        dds.append((eq / np.maximum.accumulate(eq) - 1).min())
    return round(np.percentile(dds, 5) * 100, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data_m5"))
    args = ap.parse_args()
    with open(os.path.join(args.data, "symbols.json")) as f:
        meta = json.load(f)
    out = []

    def p(x=""):
        print(x)
        out.append(str(x))

    p("HARVEY 2.0 — TEST E: mechanische SMC (Azië-sweep + break of structure)")
    gold = load(args.data, "XAUUSD")
    tr = simulate(gold, meta["XAUUSD"], "XAUUSD")
    s = summary(tr)
    p(f"\nGOUD (R=2, LB=12)  {gold.time.iloc[0].date()} -> {gold.time.iloc[-1].date()}")
    p(f"  {s}")
    p(f"  zonder kosten: gem_R {tr.R_gross.mean():.3f}, som {tr.R_gross.sum():.1f}R")
    p(f"  long:  {summary(tr[tr.dir == 1])}")
    p(f"  short: {summary(tr[tr.dir == -1])}")
    p(f"  uitstap: {tr.why.value_counts().to_dict()}")
    p("  per jaar (som R): " + ", ".join(f"{y} {v:+.1f}" for y, v in tr.groupby(tr.time.dt.year).R.sum().items()))
    mid = tr.time.iloc[0] + (tr.time.iloc[-1] - tr.time.iloc[0]) / 2
    h1, h2 = tr[tr.time < mid].R.sum(), tr[tr.time >= mid].R.sum()
    p(f"  helften: 1e {h1:+.1f}R, 2e {h2:+.1f}R")
    mc = monte_carlo(tr) if len(tr) > 20 else -100
    p(f"  Monte Carlo 95% drawdown: {mc}%")

    p("\nROBUUSTHEID GOUD (som R netto)")
    grid_pos = 0
    rows = []
    for R, LB in itertools.product((1.5, 2.0, 3.0), (6, 12, 24)):
        g = simulate(gold, meta["XAUUSD"], "XAUUSD", R=R, LB=LB)
        sm = summary(g)
        rows.append(dict(R=R, LB=LB, trades=sm["trades"], pf=sm.get("pf"), som_R=sm.get("som_R"), gem_R=sm.get("gem_R")))
        grid_pos += sm.get("som_R", 0) > 0
    p(pd.DataFrame(rows).to_string(index=False))

    p("\nCONTROLE OP ANDERE MARKTEN (R=2, LB=12)")
    other_pos, n_other = 0, 0
    for m in ("NAS100", "DAX", "DOW", "EURUSD", "GBPUSD"):
        if m not in meta:
            p(f"  {m}: geen data")
            continue
        df = load(args.data, m)
        o = simulate(df, meta[m], m)
        sm = summary(o)
        n_other += 1
        other_pos += sm.get("som_R", 0) > 0
        p(f"  {m} ({df.time.iloc[0].date()}+): {sm}")

    p("\nVERDICT")
    checks = {
        "Netto profit factor >= 1.2": s.get("pf", 0) >= 1.2,
        ">= 200 trades": s.get("trades", 0) >= 200,
        "Positief in beide helften": h1 > 0 and h2 > 0,
        ">= 6 van 9 roosterinstellingen positief": grid_pos >= 6,
        "Monte Carlo 95% drawdown < 25%": mc > -25,
        ">= 3 van 5 andere markten positief": other_pos >= 3,
    }
    for k, v in checks.items():
        p(f"  [{'OK' if v else 'X '}] {k}")
    p("  => GESLAAGD: kandidaat voor demo" if all(checks.values()) else "  => GEZAKT")
    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    tr.to_csv(os.path.join(HERE, "reports", "smc_trades_goud.csv"), index=False)
    with open(os.path.join(HERE, "reports", "report_smc.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))


if __name__ == "__main__":
    main()
