"""Haalt 5-minutendata op uit MT5 voor de SMC-test (goud, Nasdaq, DAX, Dow, EURUSD, GBPUSD).
Schrijft naar data_m5/<NAAM>_M5.csv.gz + symbols.json + server_offset.txt
"""
import json
import os
import time
from datetime import datetime, timezone

import MetaTrader5 as mt5
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data_m5")
WANTED = {
    "XAUUSD": ["XAUUSD"],
    "NAS100": ["USTEC", "NAS100", "US100"],
    "DAX": ["DE40", "GER40"],
    "DOW": ["US30", "DJ30"],
    "EURUSD": ["EURUSD"],
    "GBPUSD": ["GBPUSD"],
}


def fetch(sym, start, end):
    """In jaarblokken ophalen (MT5 geeft anders soms niets terug bij grote ranges)."""
    parts, y = [], start.year
    while y <= end.year:
        a = max(start, datetime(y, 1, 1, tzinfo=timezone.utc))
        b = min(end, datetime(y + 1, 1, 1, tzinfo=timezone.utc))
        r = mt5.copy_rates_range(sym, mt5.TIMEFRAME_M5, a, b)
        if r is not None and len(r):
            parts.append(pd.DataFrame(r))
        y += 1
    if not parts:
        return None
    df = pd.concat(parts).drop_duplicates("time").sort_values("time")
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df


def main():
    if not mt5.initialize():
        raise SystemExit(f"MT5 start niet: {mt5.last_error()}")
    os.makedirs(OUT, exist_ok=True)
    names = {s.name for s in (mt5.symbols_get() or [])}
    start = datetime(2015, 1, 1, tzinfo=timezone.utc)
    end = datetime.now(timezone.utc)
    meta = {}
    for key, cands in WANTED.items():
        sym = next((c for c in cands if c in names), None)
        if sym is None:
            print(f"  -- {key}: niet bij deze broker")
            continue
        mt5.symbol_select(sym, True)
        time.sleep(0.5)
        df = fetch(sym, start, end)
        if df is None or len(df) < 10000:
            print(f"  -- {key} ({sym}): te weinig 5-minutendata")
            continue
        df.to_csv(os.path.join(OUT, f"{key}_M5.csv.gz"), index=False, compression="gzip")
        i = mt5.symbol_info(sym)
        meta[key] = dict(broker=sym, point=i.point, tick_size=i.trade_tick_size, tick_value=i.trade_tick_value,
                         contract_size=i.trade_contract_size, currency_profit=i.currency_profit,
                         volume_min=i.volume_min, volume_step=i.volume_step, volume_max=i.volume_max,
                         spread_points=i.spread, stops_level=i.trade_stops_level)
        print(f"  OK {key} ({sym}): {len(df)} bars  {df.time.iloc[0].date()} -> {df.time.iloc[-1].date()}")
    tick = mt5.symbol_info_tick("EURUSD")
    offset_h = round((tick.time - time.time()) / 3600) if tick else 0
    if abs(offset_h) > 14:  # markt dicht (weekend): laatste tick is oud, offset niet te meten
        offset_h = 0
    with open(os.path.join(OUT, "symbols.json"), "w") as f:
        json.dump(meta, f, indent=1)
    with open(os.path.join(OUT, "server_offset.txt"), "w") as f:
        f.write(f"server_minus_utc_hours={offset_h}\n")
    mt5.shutdown()
    print(f"\nKlaar ({len(meta)} markten, serverklok UTC{offset_h:+d}). "
          "Zeg tegen Claude dat het klaar is.")


if __name__ == "__main__":
    main()
