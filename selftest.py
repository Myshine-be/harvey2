"""Zelftest: bewijst dat de code werkt (sizing-checks + volledige run op synthetische data).
Synthetische resultaten zeggen NIETS over echte winstgevendheid — daarvoor: data.py + backtest.py.
"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

from risk import AccountGuard, PortfolioGuard, SymbolSpec, size_position

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data_synth")

# ~realistische specs voor €-account (EUR/USD ~1.16)
SPECS = {
    "EURUSD": dict(point=1e-5, tick_size=1e-5, tick_value=0.86, volume_min=0.01, volume_step=0.01, volume_max=100,
                   swap_long=-8, swap_short=3, spread_points=8),
    "GBPUSD": dict(point=1e-5, tick_size=1e-5, tick_value=0.86, volume_min=0.01, volume_step=0.01, volume_max=100,
                   swap_long=-4, swap_short=-2, spread_points=12),
    "USDJPY": dict(point=1e-3, tick_size=1e-3, tick_value=0.57, volume_min=0.01, volume_step=0.01, volume_max=100,
                   swap_long=12, swap_short=-25, spread_points=12),
    "AUDUSD": dict(point=1e-5, tick_size=1e-5, tick_value=0.86, volume_min=0.01, volume_step=0.01, volume_max=100,
                   swap_long=-3, swap_short=-2, spread_points=12),
    "XAUUSD": dict(point=0.01, tick_size=0.01, tick_value=0.86, volume_min=0.01, volume_step=0.01, volume_max=100,
                   swap_long=-60, swap_short=20, spread_points=25),
    "XAGUSD": dict(point=0.001, tick_size=0.001, tick_value=4.3, volume_min=0.01, volume_step=0.01, volume_max=100,
                   swap_long=-20, swap_short=5, spread_points=30),
}
START = {"EURUSD": 1.10, "GBPUSD": 1.30, "USDJPY": 150, "AUDUSD": 0.65, "XAUUSD": 2500, "XAGUSD": 30}
VOL = {"EURUSD": 0.0015, "GBPUSD": 0.0018, "USDJPY": 0.0018, "AUDUSD": 0.002, "XAUUSD": 0.004, "XAGUSD": 0.007}


def check(name, cond):
    print(f"  [{'OK' if cond else 'FOUT'}] {name}")
    if not cond:
        sys.exit(1)


def unit_tests():
    print("Eenheidstests")
    eu = SymbolSpec(**SPECS["EURUSD"])
    lots, risk = size_position(3000, 0.005, 0.0075, eu, 1.5)  # stop 75 pips
    check(f"EURUSD 75 pip stop -> {lots} lot, risico €{risk:.2f} (<= €15)", 0 < lots and risk <= 15.0001)
    xau = SymbolSpec(**SPECS["XAUUSD"])
    lots, _ = size_position(3000, 0.005, 45.0, xau, 1.5)  # stop $45 => 0.01 lot = €38.7
    check("goud: min-lot te groot bij €3k / 0,5% -> trade overgeslagen", lots == 0)
    lots, _ = size_position(3000, 0.005, 20.0, xau, 1.5)  # €17.2 <= 22.5
    check("goud: min-lot binnen tolerantie -> 0.01 lot", lots == 0.01)

    specs = {k: SymbolSpec(**v, base=k[:3], quote=k[3:]) for k, v in SPECS.items()}
    pg = PortfolioGuard(dict(max_total_risk=0.03, max_per_currency=2, max_margin_use=0.5), specs)
    open_ = [dict(symbol="EURUSD", dir=1, risk_eur=15, margin=200), dict(symbol="GBPUSD", dir=1, risk_eur=15, margin=200)]
    ok, why = pg.allowed(open_, "AUDUSD", 1, 15, 200, 3000)
    check(f"3e 'short USD' trade geweigerd ({why})", not ok and why == "max_per_currency")
    ok, _ = pg.allowed(open_, "USDJPY", 1, 15, 200, 3000)
    check("long USDJPY mag (dekt USD-blootstelling af)", ok)

    ag = AccountGuard(dict(daily_loss_stop=0.02, max_drawdown_halt=0.15), 3000)
    ag.start_bar("d1"); ag.update(2930)
    check("dagstop na -2,3%", ag.can_open()[0] is False)
    ag.start_bar("d2"); ag.update(2930)
    check("nieuwe dag: weer handelen", ag.can_open()[0] is True)
    ag.update(2540)
    check("harde stop na -15% vanaf top", ag.can_open() == (False, "dd_halt"))


def synth_data(years=9, seed=7):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2017-01-02", periods=int(years * 260))
    times = pd.DatetimeIndex([d + pd.Timedelta(hours=4 * k) for d in days for k in range(6)])
    os.makedirs(OUT, exist_ok=True)
    for s in SPECS:
        n = len(times)
        regime = np.repeat(rng.choice([-1, 0, 0, 1], size=n // 300 + 1), 300)[:n]
        drift = regime * VOL[s] * 0.12
        r = drift + rng.standard_t(4, n) * VOL[s] / np.sqrt(2)
        close = START[s] * np.exp(np.cumsum(r))
        opn = np.r_[START[s], close[:-1]]
        wick = np.abs(rng.normal(0, VOL[s] * 0.6, n)) * close
        high = np.maximum(opn, close) + wick
        low = np.minimum(opn, close) - np.abs(rng.normal(0, VOL[s] * 0.6, n)) * close
        spread = np.full(n, SPECS[s]["spread_points"])
        pd.DataFrame(dict(time=times, open=opn, high=high, low=low, close=close, tick_volume=1000,
                          spread=spread, real_volume=0)).to_csv(os.path.join(OUT, f"{s}_H4.csv"), index=False)
    with open(os.path.join(OUT, "symbols.json"), "w") as f:
        json.dump(SPECS, f, indent=1)
    print(f"Synthetische data: {len(times)} H4-bars x {len(SPECS)} symbolen")


if __name__ == "__main__":
    unit_tests()
    synth_data()
    res = subprocess.run([sys.executable, os.path.join(HERE, "backtest.py"), "--data", OUT,
                          "--out", os.path.join(HERE, "reports_synth")])
    check("volledige backtest-pijplijn draait zonder fouten", res.returncode == 0)
