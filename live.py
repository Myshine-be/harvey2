"""Harvey 2.0 — live runner voor MetaTrader 5 (Windows, MT5 open, AutoTrading AAN).

    python live.py

Veiligheid:
  - weigert een echt (niet-demo) account zolang config account.allow_live: false
  - elke order gaat de markt in MET stop-loss (geen verborgen stops)
  - dagstop (-2%) en harde drawdown-stop (-15%); na een drawdown-stop moet je
    state.json zelf aanpassen ("halted": false) om verder te gaan
  - beheert alleen eigen posities (magic number)
"""
import json
import logging
import os
import sys
import time
from datetime import datetime

import MetaTrader5 as mt5
import pandas as pd

from backtest import HERE, load_config
from risk import AccountGuard, PortfolioGuard, SymbolSpec, open_risk_eur, size_position
from strategy import indicators, trail_stop

CFG = load_config()
P, R, L = CFG["strategy"], CFG["risk"], CFG["live"]
MAGIC = L["magic"]
TF = mt5.TIMEFRAME_H4
BAR_SECONDS = 4 * 3600
STALE_SECONDS = 72 * 3600  # signaal ouder dan dit -> niet meer uitvoeren
STATE_PATH = os.path.join(HERE, L["state_file"])

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                    handlers=[logging.FileHandler(os.path.join(HERE, L["log_file"]), encoding="utf-8"),
                              logging.StreamHandler(sys.stdout)])
log = logging.getLogger("harvey")


# ---------------------------------------------------------------- state
def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as f:
            return json.load(f)
    return dict(last_bar={}, pending={}, extremes={}, day=None, day_start=None, peak=None, halted=False)


def save_state(st):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, STATE_PATH)


# ---------------------------------------------------------------- mt5 helpers
def connect():
    if not mt5.initialize():
        raise SystemExit(f"MT5 start niet: {mt5.last_error()}")
    acc = mt5.account_info()
    if acc.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO and not CFG["account"]["allow_live"]:
        mt5.shutdown()
        raise SystemExit("GEWEIGERD: dit is geen demo-account en allow_live staat op false.")
    if not mt5.terminal_info().trade_allowed:
        log.warning("AutoTrading staat UIT in MT5 — zet de knop 'Algo Trading' aan.")
    log.info(f"Verbonden: account {acc.login} ({'DEMO' if acc.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO else 'LIVE'}),"
             f" equity {acc.equity:.2f} {acc.currency}, hefboom 1:{acc.leverage}")


def spec_of(name):
    sc = CFG["symbols"][name]
    mt5.symbol_select(sc["broker"], True)
    i = mt5.symbol_info(sc["broker"])
    if i is None:
        return None, None
    spec = SymbolSpec(point=i.point, tick_size=i.trade_tick_size, tick_value=i.trade_tick_value,
                      volume_min=i.volume_min, volume_step=i.volume_step, volume_max=i.volume_max,
                      swap_long=i.swap_long, swap_short=i.swap_short, spread_points=i.spread,
                      base=sc["base"], quote=sc["quote"])
    return spec, i


def closed_bars(sym, n=600):
    rates = mt5.copy_rates_from_pos(sym, TF, 1, n)  # positie 1 = laatste GESLOTEN bar
    if rates is None or len(rates) < P["ema"] + 10:
        return None
    df = pd.DataFrame(rates)
    df["ts"] = df["time"]
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df.set_index("time")


def my_positions():
    return [p for p in (mt5.positions_get() or []) if p.magic == MAGIC]


def filling(info):
    if info.filling_mode & 1:
        return mt5.ORDER_FILLING_FOK
    if info.filling_mode & 2:
        return mt5.ORDER_FILLING_IOC
    return mt5.ORDER_FILLING_RETURN


def name_of(broker_sym):
    for n, sc in CFG["symbols"].items():
        if sc["broker"] == broker_sym:
            return n
    return None


# ---------------------------------------------------------------- acties
def open_trade(name, direction, atr_val, equity, positions):
    spec, info = spec_of(name)
    sym = CFG["symbols"][name]["broker"]
    tick = mt5.symbol_info_tick(sym)
    price = tick.ask if direction == 1 else tick.bid
    sl = price - direction * P["atr_mult"] * atr_val
    min_dist = (info.trade_stops_level + 2) * info.point
    if abs(price - sl) < min_dist:
        sl = price - direction * min_dist
    sl = round(sl, info.digits)

    lots, risk = size_position(equity, R["risk_per_trade"], abs(price - sl), spec, R["min_lot_risk_tolerance"])
    if lots <= 0:
        log.info(f"{name}: signaal {'LONG' if direction == 1 else 'SHORT'} overgeslagen — min-lot te groot voor risico")
        return "skip"

    order_type = mt5.ORDER_TYPE_BUY if direction == 1 else mt5.ORDER_TYPE_SELL
    margin = mt5.order_calc_margin(order_type, sym, lots, price) or 0.0
    specs = {n: spec_of(n)[0] for n in CFG["symbols"]}
    open_list = []
    for p in positions:
        n = name_of(p.symbol)
        d = 1 if p.type == mt5.POSITION_TYPE_BUY else -1
        open_list.append(dict(symbol=n, dir=d, risk_eur=open_risk_eur(specs[n], d, p.price_open, p.sl, p.volume),
                              margin=mt5.order_calc_margin(
                                  mt5.ORDER_TYPE_BUY if d == 1 else mt5.ORDER_TYPE_SELL, p.symbol, p.volume,
                                  p.price_open) or 0.0))
    ok, why = PortfolioGuard(R, specs).allowed(open_list, name, direction, risk, margin, equity)
    if not ok:
        log.info(f"{name}: signaal geweigerd door portfolio-limiet ({why})")
        return "skip"

    req = dict(action=mt5.TRADE_ACTION_DEAL, symbol=sym, volume=lots, type=order_type, price=price, sl=sl, tp=0.0,
               deviation=20, magic=MAGIC, comment="Harvey2", type_time=mt5.ORDER_TIME_GTC,
               type_filling=filling(info))
    res = mt5.order_send(req)
    if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
        code = res.retcode if res else mt5.last_error()
        log.warning(f"{name}: order mislukt ({code}) — opnieuw bij volgende check")
        return "retry"
    log.info(f"{name}: {'LONG' if direction == 1 else 'SHORT'} {lots} lot @ {res.price}, SL {sl}, risico €{risk:.2f}")
    return "done"


def manage(pos, bar, atr_val, st):
    name = name_of(pos.symbol)
    _, info = spec_of(name)
    d = 1 if pos.type == mt5.POSITION_TYPE_BUY else -1
    key = str(pos.ticket)
    ext = st["extremes"].get(key, pos.price_open)
    ext = max(ext, bar["high"]) if d == 1 else min(ext, bar["low"])
    st["extremes"][key] = ext
    current = pos.sl if pos.sl else pos.price_open - d * P["atr_mult"] * atr_val
    new_sl = round(trail_stop(d, current, ext, atr_val, P["atr_mult"]), info.digits)
    if abs(new_sl - pos.sl) < info.point:
        return
    tick = mt5.symbol_info_tick(pos.symbol)
    px = tick.bid if d == 1 else tick.ask
    if d * (px - new_sl) < (info.trade_stops_level + 2) * info.point:
        return  # te dicht bij de prijs; broker zou weigeren
    res = mt5.order_send(dict(action=mt5.TRADE_ACTION_SLTP, position=pos.ticket, symbol=pos.symbol,
                              sl=new_sl, tp=pos.tp, magic=MAGIC))
    if res and res.retcode == mt5.TRADE_RETCODE_DONE:
        log.info(f"{name}: trailing stop {pos.sl} -> {new_sl}")
    else:
        log.warning(f"{name}: stop aanpassen mislukt ({res.retcode if res else mt5.last_error()})")


# ---------------------------------------------------------------- loop
def step(st):
    acc = mt5.account_info()
    equity = acc.equity
    today = datetime.now().date().isoformat()

    guard = AccountGuard(R, st["day_start"] or equity)
    guard.peak = st["peak"] or equity
    guard.halted = st["halted"]
    guard.day = st["day"]
    guard.start_bar(today)
    if st["day"] != today:
        guard.day_start = equity
    guard.update(equity)
    if guard.halted and not st["halted"]:
        log.error(f"DRAWDOWN-STOP: equity {equity:.2f} is >{R['max_drawdown_halt']:.0%} onder top "
                  f"{guard.peak:.2f}. Geen nieuwe trades. Open trades houden hun stops.")
    st.update(day=guard.day, day_start=guard.day_start, peak=guard.peak, halted=guard.halted)
    can_open, why = guard.can_open()

    positions = my_positions()
    live_tickets = {str(p.ticket) for p in positions}
    st["extremes"] = {k: v for k, v in st["extremes"].items() if k in live_tickets}

    for name, sc in CFG["symbols"].items():
        sym = sc["broker"]
        df = closed_bars(sym)
        if df is None:
            continue
        ind = indicators(df, P)
        last = ind.iloc[-1]
        bar_ts = int(last["ts"])
        pos = next((p for p in positions if p.symbol == sym), None)

        if st["last_bar"].get(name) != bar_ts:  # nieuwe gesloten bar
            st["last_bar"][name] = bar_ts
            st["pending"].pop(name, None)
            if pos:
                manage(pos, last, float(last["atr"]), st)
            elif int(last["sig"]) != 0:
                st["pending"][name] = dict(dir=int(last["sig"]), atr=float(last["atr"]), bar_ts=bar_ts)

        if name in st["pending"] and pos is None:
            pend = st["pending"][name]
            tick = mt5.symbol_info_tick(sym)
            age = (tick.time if tick else time.time()) - (pend["bar_ts"] + BAR_SECONDS)
            if age > STALE_SECONDS:
                log.info(f"{name}: signaal verlopen, niet uitgevoerd")
                st["pending"].pop(name)
            elif not can_open:
                log.info(f"{name}: signaal genegeerd ({why})")
                st["pending"].pop(name)
            else:
                result = open_trade(name, pend["dir"], pend["atr"], equity, positions)
                if result != "retry":
                    st["pending"].pop(name)
                positions = my_positions()


def main():
    connect()
    st = load_state()
    log.info(f"Harvey 2.0 gestart — {len(CFG['symbols'])} symbolen, H4, risico {R['risk_per_trade']:.1%}/trade")
    while True:
        try:
            if mt5.account_info() is None:
                log.warning("Verbinding weg, opnieuw verbinden...")
                mt5.shutdown()
                connect()
            step(st)
            save_state(st)
        except KeyboardInterrupt:
            log.info("Gestopt door gebruiker.")
            break
        except Exception:
            log.exception("Fout in loop — volgende poging over 60s")
            time.sleep(60)
        time.sleep(L["poll_seconds"])
    mt5.shutdown()


if __name__ == "__main__":
    main()
