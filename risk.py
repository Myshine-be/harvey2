"""Harvey 2.0 — positiegrootte en risicobewaking."""
import math
from dataclasses import dataclass


@dataclass
class SymbolSpec:
    point: float
    tick_size: float
    tick_value: float      # waarde van 1 tick voor 1 lot, in accountvaluta (EUR)
    volume_min: float
    volume_step: float
    volume_max: float
    swap_long: float = 0.0   # punten per nacht per lot
    swap_short: float = 0.0
    spread_points: float = 0.0
    base: str = ""
    quote: str = ""

    @property
    def eur_per_unit(self) -> float:
        """EUR per 1.0 prijsbeweging per lot."""
        return self.tick_value / self.tick_size


def size_position(equity: float, risk_frac: float, stop_dist: float, spec: SymbolSpec, tolerance: float):
    """Lots zodat stop-raak ~risk_frac van equity kost. Geeft (lots, risico_eur); (0,0) = overslaan."""
    target = equity * risk_frac
    per_lot = stop_dist * spec.eur_per_unit
    if per_lot <= 0 or target <= 0:
        return 0.0, 0.0
    lots = math.floor(target / per_lot / spec.volume_step + 1e-9) * spec.volume_step
    lots = min(lots, spec.volume_max)
    if lots < spec.volume_min:
        if spec.volume_min * per_lot <= tolerance * target:
            lots = spec.volume_min
        else:
            return 0.0, 0.0
    lots = round(lots, 8)
    return lots, lots * per_lot


def margin_eur(spec: SymbolSpec, lots: float, price: float, leverage: float) -> float:
    return price * spec.eur_per_unit * lots / leverage


def open_risk_eur(spec: SymbolSpec, direction: int, entry: float, stop: float, lots: float) -> float:
    """Huidig risico: wat je nog kan verliezen t.o.v. entry als de stop geraakt wordt (0 als stop in winst staat)."""
    return max(0.0, direction * (entry - stop)) * spec.eur_per_unit * lots


class PortfolioGuard:
    def __init__(self, rcfg: dict, specs: dict):
        self.r = rcfg
        self.specs = specs

    def allowed(self, open_positions, symbol, direction, new_risk, new_margin, equity):
        """open_positions: lijst dicts met symbol, dir, risk_eur, margin."""
        total_risk = sum(p["risk_eur"] for p in open_positions) + new_risk
        if total_risk > self.r["max_total_risk"] * equity:
            return False, "max_total_risk"

        expo = {}
        for p in open_positions + [{"symbol": symbol, "dir": direction}]:
            s = self.specs[p["symbol"]]
            expo[s.base] = expo.get(s.base, 0) + p["dir"]
            expo[s.quote] = expo.get(s.quote, 0) - p["dir"]
        if any(abs(v) > self.r["max_per_currency"] for v in expo.values()):
            return False, "max_per_currency"

        total_margin = sum(p["margin"] for p in open_positions) + new_margin
        if total_margin > self.r["max_margin_use"] * equity:
            return False, "max_margin"
        return True, "ok"


class AccountGuard:
    """Dagelijkse verliesstop en harde drawdown-stop."""

    def __init__(self, rcfg: dict, equity: float):
        self.r = rcfg
        self.equity = equity
        self.peak = equity
        self.day = None
        self.day_start = equity
        self.daily_stopped = False
        self.halted = False

    def start_bar(self, day):
        if day != self.day:
            self.day = day
            self.day_start = self.equity
            self.daily_stopped = False

    def update(self, equity: float):
        self.equity = equity
        self.peak = max(self.peak, equity)
        if equity < self.day_start * (1 - self.r["daily_loss_stop"]):
            self.daily_stopped = True
        if equity < self.peak * (1 - self.r["max_drawdown_halt"]):
            self.halted = True

    def can_open(self):
        if self.halted:
            return False, "dd_halt"
        if self.daily_stopped:
            return False, "daily_stop"
        return True, "ok"
