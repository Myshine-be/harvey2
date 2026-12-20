"""20-12-2026: Harvey SCHADUW (forward test) — draait zonder orders, telt alleen trades na de start, bewaart stand."""
import sys, os, json, time
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import pandas as pd
import MetaTrader5 as m
import schaduw as S
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

def wandel(n, stap, seed):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    r = np.zeros(n, dtype=[("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"), ("spread", "<i8")])
    r["time"] = 1_600_000_000 + np.arange(n) * stap
    r["open"] = np.r_[c[0], c[:-1]]; r["close"] = c
    r["high"] = np.maximum(r["open"], c) * 1.003; r["low"] = np.minimum(r["open"], c) * 0.997; r["spread"] = 2
    return r
D, H = wandel(1500, 86400, 1), wandel(3000, 3600, 2)
m.RATES_TF[m.TIMEFRAME_D1] = D; m.RATES_TF[m.TIMEFRAME_H1] = H
orders = []
m.order_send = lambda req: orders.append(req)
meld = []
start = pd.to_datetime(D["time"][1200], unit="s")
S.AUTO_TRADE = False   # eerst: enkel meten (zelf traden wordt hieronder apart getest)
s = S.Schaduw(m, meld.append, os.getcwd(), log=lambda *_: None, start=start)
t0 = time.time(); s.tick(nu=time.mktime((2026, 12, 16, 12, 0, 0, 0, 0, 0))); dt = time.time() - t0
ok(f"eerste ronde simuleert dag- en uurregels ({len(s.trades['D1']):,} + {len(s.trades['H1']):,} trades, {dt:.0f} s)",
   len(s.trades["D1"]) > 0 and len(s.trades["H1"]) > 0)
ok("plaatst GEEN orders", orders == [])
ok("forward telt alleen trades na de start", 0 < s.forward_n("D1") < len(s.trades["D1"]))
st = json.load(open("schaduw_stand.json"))
ok("stand bewaard (start + laatste bar)", st["start"].startswith(str(start.date())) and "D1" in st["laatst"])
n = len(meld); s.tick(nu=time.mktime((2026, 12, 16, 13, 0, 0, 0, 0, 0)))
ok("zelfde bar = niet opnieuw rekenen, geen extra meldingen", len(meld) == n)
s2 = S.Schaduw(m, meld.append, os.getcwd(), log=lambda *_: None)
ok("herstart behoudt de startdatum", s2.start == s.start)
rap = s.rapport()
ok("rapport toont beide groepen", "Dagregels" in rap and "Uurregels" in rap)

# ======== 20-12-2026: Harvey trade de beste kandidaat ZELF (demo) — live moet exact de backtest volgen
import types
S.AUTO_TRADE = True
POS, DEALS = {}, []
volg = [1]
def order_send(req):
    if "position" in req:  # sluiten
        p = POS.pop(req["position"])
        DEALS.append(types.SimpleNamespace(position=p.ticket, profit=0.0, swap=0, commission=0))
        return types.SimpleNamespace(retcode=m.TRADE_RETCODE_DONE, order=p.ticket, price=req["price"])
    t = volg[0]; volg[0] += 1
    POS[t] = types.SimpleNamespace(ticket=t, type=req["type"], volume=req["volume"], price_open=req["price"],
                                   sl=req["sl"], tp=req["tp"], magic=req["magic"])
    return types.SimpleNamespace(retcode=m.TRADE_RETCODE_DONE, order=t, price=req["price"])
m.order_send = order_send
m.positions_get = lambda symbol=None: list(POS.values())
m.history_deals_get = lambda *a, position=None: [d for d in DEALS if d.position == position]
m.symbol_info = lambda sym: types.SimpleNamespace(point=0.01, digits=5, trade_stops_level=0, filling_mode=1,
                                                   trade_contract_size=100.0, volume_min=0.01, volume_step=0.01)
F = s.F
ind_vol = S.pd.DataFrame({k: D[k] for k in ("open", "high", "low", "close")})
for naam_deel in ("donchian", "ma", "rsi"):
    POS.clear(); DEALS.clear()
    for f_ in ("schaduw_stand.json",):
        os.path.exists(f_) and os.remove(f_)
    a = S.Schaduw(m, meld.append, os.getcwd(), log=lambda *_: None, start=start)
    df_vol, _ = a._bars("EURUSD", "D1", S.BARS_D1)
    kost = float(df_vol.spread.iloc[0]) * 0.01
    regels = F.regels(df_vol, a.T.indicatoren(df_vol))
    naam = next(r[0] for r in regels if r[0].startswith(naam_deel) and (naam_deel != "ma" or r[6]))
    a.actief = {f"D1:{naam}:EURUSD": dict(tf="D1", naam=naam, markt="EURUSD")}
    live_in, live_uit = [], []
    for k in range(1250, len(D)):
        # broker: stop/doel op de net gesloten bar k-1 (stop eerst, zoals de simulator)
        b = D[k - 1]
        for t, p in list(POS.items()):
            buy = p.type == m.ORDER_TYPE_BUY
            hi, lo = (b["high"], b["low"]) if buy else (b["high"] + kost, b["low"] + kost)
            if (buy and lo <= p.sl) or (not buy and hi >= p.sl) or (p.tp and ((buy and hi >= p.tp) or (not buy and lo <= p.tp))):
                POS.pop(t); DEALS.append(types.SimpleNamespace(position=t, profit=0.0, swap=0, commission=0))
        voor = set(POS)
        m.RATES_TF[m.TIMEFRAME_D1] = D[:k + 1]           # bar k = net geopend
        m.symbol_info_tick = lambda sym, k=k: types.SimpleNamespace(bid=D[k]["open"], ask=D[k]["open"] + kost)
        open_voor = {ps["ticket"]: ps for ps in a.posities.values()}
        a.handel("D1")
        open_na = {ps["ticket"]: ps for ps in a.posities.values()}
        for t in set(open_voor) - set(open_na):
            live_uit.append(int(D[k - 1]["time"]))
        for t, ps in open_na.items():
            if t not in open_voor:
                live_in.append((int(D[k]["time"]), ps["dir"]))
    m.RATES_TF[m.TIMEFRAME_D1] = D
    df_bt, _ = a._bars("EURUSD", "D1", S.BARS_D1, start=0)   # dezelfde bars als live op de laatste stap
    ind = a.T.indicatoren(df_bt); r = next(x for x in F.regels(df_bt, ind) if x[0] == naam)
    arr = [df_bt[c].values.astype(float) for c in ("open", "high", "low", "close")]
    rest = []
    tr = S.sim_py(*arr, df_bt.spread.values * 0.01, ind.atr.fillna(0).values, *r[1:], open_out=rest)
    bt_in = [(int(D[ib]["time"]), d) for ib, iu, d, R in tr if 1250 <= ib] + [(int(D[x[0]]["time"]), x[1]) for x in rest]
    bt_uit = [int(D[iu]["time"]) for ib, iu, d, R in tr if 1250 <= ib]
    ok(f"{naam}: live = backtest ({len(bt_in)} instappen, {len(bt_uit)} uitstappen, exact dezelfde bars)",
       len(bt_in) > 3 and live_in == bt_in and live_uit == bt_uit)

# promotie zonder toestemming + stoppen bij slechte live t
S.MIN_N, S.MIN_T = 1, -99.0
m.RATES_TF[m.TIMEFRAME_D1] = D; POS.clear(); meld.clear()
os.path.exists("schaduw_stand.json") and os.remove("schaduw_stand.json")
b = S.Schaduw(m, meld.append, os.getcwd(), log=lambda *_: None, start=start)
b.tick(nu=time.mktime((2026, 12, 16, 12, 0, 0, 0, 0, 0)))
ok(f"beste kandidaten worden ZELF actief, zonder ja (max {S.MAX_ACTIEF})", len(b.actief) == S.MAX_ACTIEF
   and any("trade deze regel vanaf nu ZELF" in x for x in meld))
ok(f"max {S.MAX_POS} posities tegelijk", len(b.posities) <= S.MAX_POS)
b.posities["test|EURUSD"] = dict(ticket=999, sym="EURUSD", dir=1, bar="x", naam="test")
POS[999] = types.SimpleNamespace(ticket=999, type=m.ORDER_TYPE_BUY, volume=0.01, price_open=1, sl=0, tp=0, magic=1)
eerste = next(iter(b.actief)); b.posities[eerste + "|EURUSD"] = b.posities.pop("test|EURUSD")
S.DEGRADEER_T = 1e9   # (testdata: 22 identieke markten blazen de t op)
b._kandidaten()
ok("regel met slechte live t stopt en sluit zijn posities", eerste not in b.actief and 999 not in POS
   and any("stopt met regel" in x for x in meld))
b._bewaar(); st = json.load(open("schaduw_stand.json"))
ok("actieve regels en posities overleven een herstart", "actief" in st and "posities" in st)
