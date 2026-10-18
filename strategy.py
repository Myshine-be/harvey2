"""Harvey 2.0 — signaallogica (H4 trendvolgen).

Regels (op GESLOTEN bars):
  Long : close breekt vers boven hoogste high van N bars  EN close > EMA
  Short: close breekt vers onder laagste low van N bars   EN close < EMA
  Stop : entry -/+ atr_mult * ATR, daarna chandelier trailing (alleen strakker)
  Geen take-profit: winnaars lopen tot de trailing stop geraakt wordt.
"""
import numpy as np
import pandas as pd


def atr(df: pd.DataFrame, n: int) -> pd.Series:
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def indicators(df: pd.DataFrame, p: dict) -> pd.DataFrame:
    out = df.copy()
    out["ema"] = out["close"].ewm(span=p["ema"], adjust=False).mean()
    out["atr"] = atr(out, p["atr"])
    out["dc_hi"] = out["high"].rolling(p["donchian"]).max().shift(1)
    out["dc_lo"] = out["low"].rolling(p["donchian"]).min().shift(1)

    above = out["close"] > out["dc_hi"]
    below = out["close"] < out["dc_lo"]
    fresh_long = above & ~above.shift(1, fill_value=False)
    fresh_short = below & ~below.shift(1, fill_value=False)
    long_sig = fresh_long & (out["close"] > out["ema"])
    short_sig = fresh_short & (out["close"] < out["ema"])

    sig = np.where(long_sig, 1, np.where(short_sig, -1, 0))
    warmup = max(p["ema"], p["donchian"], p["atr"]) + 1
    sig[:warmup] = 0
    out["sig"] = sig
    return out


def initial_stop(direction: int, entry: float, atr_value: float, mult: float) -> float:
    return entry - direction * mult * atr_value


def trail_stop(direction: int, current_stop: float, extreme: float, atr_value: float, mult: float) -> float:
    """Chandelier stop: extreme (hoogste high / laagste low sinds entry) -/+ mult*ATR. Alleen strakker."""
    candidate = extreme - direction * mult * atr_value
    if direction == 1:
        return max(current_stop, candidate)
    return min(current_stop, candidate)
