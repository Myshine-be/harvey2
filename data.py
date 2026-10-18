"""Download H4-historiek + symboolspecs uit MetaTrader 5 (Windows, MT5 open en ingelogd).

    python data.py               # vanaf 2014 naar ./data
    python data.py --from 2016-01-01

Tip: zet in MT5 Extra > Opties > Grafieken "Max. bars in grafiek" op Unlimited,
anders krijg je minder historiek.
"""
import argparse
import json
import os
from datetime import datetime, timezone

import MetaTrader5 as mt5
import pandas as pd

from backtest import HERE, load_config


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2014-01-01")
    ap.add_argument("--out", default=os.path.join(HERE, "data"))
    args = ap.parse_args()

    cfg = load_config()
    if not mt5.initialize():
        raise SystemExit(f"MT5 start niet: {mt5.last_error()}")
    acc = mt5.account_info()
    if acc.currency != cfg["account"]["currency"]:
        print(f"! Let op: account in {acc.currency}, config zegt {cfg['account']['currency']}")
    os.makedirs(args.out, exist_ok=True)

    start = datetime.fromisoformat(args.start).replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    meta = {}
    for name, sc in cfg["symbols"].items():
        sym = sc["broker"]
        if not mt5.symbol_select(sym, True):
            print(f"! {sym} niet gevonden bij je broker (pas 'broker:' aan in config.yaml)")
            continue
        info = mt5.symbol_info(sym)
        rates = mt5.copy_rates_range(sym, mt5.TIMEFRAME_H4, start, now)
        if rates is None or len(rates) == 0:
            print(f"! {sym}: geen bars ({mt5.last_error()})")
            continue
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s")
        df.to_csv(os.path.join(args.out, f"{name}_H4.csv"), index=False)

        if info.swap_mode != mt5.SYMBOL_SWAP_MODE_POINTS:
            print(f"! {sym}: swap staat niet in punten (mode {info.swap_mode}); swap-schatting is grof")
        meta[name] = dict(point=info.point, tick_size=info.trade_tick_size, tick_value=info.trade_tick_value,
                          volume_min=info.volume_min, volume_step=info.volume_step, volume_max=info.volume_max,
                          swap_long=info.swap_long, swap_short=info.swap_short, spread_points=info.spread)
        print(f"  {name}: {len(df)} bars  {df.time.iloc[0].date()} -> {df.time.iloc[-1].date()}")

    with open(os.path.join(args.out, "symbols.json"), "w") as f:
        json.dump(meta, f, indent=1)
    mt5.shutdown()
    print(f"Klaar. Nu: python backtest.py --data {args.out}")


if __name__ == "__main__":
    main()
