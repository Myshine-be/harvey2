"""Nep-MT5 voor de kopieerbot-test: posities met SL/TP, prijs bewegen met move()."""
import types

ACCOUNT_TRADE_MODE_DEMO = 0
TRADE_ACTION_DEAL, TRADE_ACTION_SLTP = 1, 6
ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1
POSITION_TYPE_BUY, POSITION_TYPE_SELL = 0, 1
ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN = 0, 1, 2
ORDER_TIME_GTC = 0
TRADE_RETCODE_DONE = 10009
DEAL_REASON_SL, DEAL_REASON_TP = 4, 5
DEAL_ENTRY_IN, DEAL_ENTRY_OUT = 0, 1

MODE = [0]
BID = [4200.0]
SPREAD = 0.20
POS = {}
DEALS = []
NEXT = [1000]
SENT = []


INIT_PATH = [None]
LOGIN = [1]
def initialize(path=None):
    INIT_PATH[0] = path
    return True
def shutdown(): pass
def last_error(): return (0, "ok")
EQUITY = [3000.0]
def account_info(): return types.SimpleNamespace(login=LOGIN[0], trade_mode=MODE[0], equity=EQUITY[0], balance=3000.0, currency="EUR")
def symbol_select(s, b): return True
def symbol_info(s): return types.SimpleNamespace(point=0.01, digits=2, trade_stops_level=0, filling_mode=1, trade_contract_size=100.0)
def symbol_info_tick(s):
    if s == 'EURUSD': return types.SimpleNamespace(bid=1.12, ask=1.1201)
    return types.SimpleNamespace(bid=BID[0], ask=round(BID[0] + SPREAD, 2))
def positions_get(symbol=None): return list(POS.values())
def history_deals_get(*a, position=None):
    if position is None: return [d for d in DEALS if getattr(d,'magic',None) is not None]
    return [d for d in DEALS if d.position == position]


FAIL_RETCODE = [None]   # 15-12-2026: zet bv. op 10027 (Algo Trading uit) om geweigerde orders te testen
def order_send(req):
    SENT.append(req)
    if FAIL_RETCODE[0] and req["action"] == TRADE_ACTION_DEAL and "position" not in req:
        return types.SimpleNamespace(retcode=FAIL_RETCODE[0], order=0, price=0)
    if req["action"] == TRADE_ACTION_SLTP:
        p = POS[req["position"]]
        p.sl = req["sl"]
        return types.SimpleNamespace(retcode=TRADE_RETCODE_DONE, order=p.ticket, price=0)
    if "position" in req:  # sluiten
        p = POS.pop(req["position"])
        DEALS.append(types.SimpleNamespace(position=p.ticket, reason=0, price=req["price"], entry=1, profit=_pnl(p, req["price"]), swap=0, commission=0, magic=p.magic))
        return types.SimpleNamespace(retcode=TRADE_RETCODE_DONE, order=p.ticket, price=req["price"])
    t = NEXT[0]; NEXT[0] += 1
    POS[t] = types.SimpleNamespace(ticket=t, type=req["type"], volume=req["volume"], price_open=req["price"],
                                   sl=req["sl"], tp=req["tp"], magic=req["magic"])
    return types.SimpleNamespace(retcode=TRADE_RETCODE_DONE, order=t, price=req["price"])


def _pnl(p, px):
    d = 1 if p.type == POSITION_TYPE_BUY else -1
    return round(d * (px - p.price_open) * 100 * p.volume / 1.12, 2)


def move(bid):
    """Prijs naar 'bid' en SL/TP van posities afhandelen."""
    BID[0] = bid
    ask = bid + SPREAD
    for t, p in list(POS.items()):
        buy = p.type == POSITION_TYPE_BUY
        px = bid if buy else ask
        if (buy and px <= p.sl) or (not buy and px >= p.sl):
            POS.pop(t); DEALS.append(types.SimpleNamespace(position=t, reason=DEAL_REASON_SL, price=p.sl, entry=1, profit=_pnl(p, p.sl), swap=0, commission=0, magic=p.magic))
        elif (buy and px >= p.tp) or (not buy and px <= p.tp):
            POS.pop(t); DEALS.append(types.SimpleNamespace(position=t, reason=DEAL_REASON_TP, price=p.tp, entry=1, profit=_pnl(p, p.tp), swap=0, commission=0, magic=p.magic))

# 14-12-2026: koershistoriek voor de Tijdmachine (tests zetten RATES[0] op een numpy-structured array)
TIMEFRAME_M5 = 5
RATES = [None]
TIMEFRAME_H1 = 16385
TIMEFRAME_D1 = 16408
RATES_TF = {}   # 15-12-2026: per timeframe (zelf-modus gebruikt H1); anders RATES[0]
def copy_rates_from_pos(symbol, timeframe, start, count):
    r = RATES_TF.get(timeframe, RATES[0])
    if r is None:
        return None
    end = len(r) - start
    return r[max(0, end - count):end]
