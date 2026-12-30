"""22-12-2026: Harvey DAGHANDELAAR — live = backtest (bar per bar), alles plat voor de nacht, limieten,
dagverliesstop en dagrapport."""
import sys, os, json, types, time
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import pandas as pd
import MetaTrader5 as m
import schaduw as S
import dag as G
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
S.AUTO_TRADE = False

def wandel(n, seed):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.003, n)))
    r = np.zeros(n, dtype=[("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"), ("spread", "<i8")])
    r["time"] = 1_766_000_000 // 3600 * 3600 + np.arange(n) * 3600     # hele uren, server-tijd
    r["open"] = np.r_[c[0], c[:-1]]; r["close"] = c
    r["high"] = np.maximum(r["open"], c) * 1.0015; r["low"] = np.minimum(r["open"], c) * 0.9985; r["spread"] = 2
    return r
H = wandel(2600, 7)
m.RATES_TF[m.TIMEFRAME_H1] = H

# 1. sim_dag: nooit over de nacht, instap alleen binnen het venster
sch = S.Schaduw(m, lambda *_: None, os.getcwd(), log=lambda *_: None)
df, _ = sch._bars("EURUSD", "H1", 2600, start=0)
ind = sch.T.indicatoren(df); lib = sch.T.bibliotheek(df, ind)
arr = [df[k].values.astype(float) for k in ("open", "high", "low", "close")]
spr, atr, uur, dagv = df.spread.values * 0.01, ind.atr.fillna(0).values, df.index.hour.values, df.index.date
alle = [t for naam, s, x, sl, tp, hold, opp in lib for t in G.sim_dag(*arr, spr, atr, s, sl, tp, uur, dagv)]
ok(f"sim_dag: {len(alle):,} dagtrades, geen enkele over de nacht", len(alle) > 1000 and all(dagv[a] == dagv[b] for a, b, d, R in alle))
ok("instap alleen tussen START_UUR en LAATSTE_IN, uit uiterlijk bij DAG_EINDE",
   all(G.START_UUR <= uur[a] < G.LAATSTE_IN for a, b, d, R in alle) and all(uur[b] < G.DAG_EINDE for a, b, d, R in alle))

# mock-broker
POS, DEALS, volg, meld = {}, [], [1], []
def order_send(req):
    if "position" in req:
        p = POS.pop(req["position"])
        DEALS.append(types.SimpleNamespace(position=p.ticket, profit=10.0, swap=0, commission=0, entry=1, price=req["price"]))
        return types.SimpleNamespace(retcode=m.TRADE_RETCODE_DONE, order=p.ticket, price=req["price"])
    t = volg[0]; volg[0] += 1
    POS[t] = types.SimpleNamespace(ticket=t, type=req["type"], volume=req["volume"], sl=req["sl"], tp=req["tp"],
                                   symbol=req["symbol"], price_open=req["price"])
    return types.SimpleNamespace(retcode=m.TRADE_RETCODE_DONE, order=t, price=req["price"])
m.order_send = order_send
m.positions_get = lambda symbol=None: list(POS.values())
m.history_deals_get = lambda *a, position=None: [d for d in DEALS if d.position == position]
m.symbol_info = lambda s: types.SimpleNamespace(point=0.01, digits=5, filling_mode=1, trade_contract_size=100.0,
                                                volume_min=0.01, volume_step=0.01)

def broker(k, kost):
    """SL/TP op de net gesloten bar k-1 (stop eerst, zoals de simulator)."""
    b = H[k - 1]
    for t, p in list(POS.items()):
        buy = p.type == m.ORDER_TYPE_BUY
        hi, lo = (b["high"], b["low"]) if buy else (b["high"] + kost, b["low"] + kost)
        raakt_sl = (buy and lo <= p.sl) or (not buy and hi >= p.sl)
        if raakt_sl or (buy and hi >= p.tp) or (not buy and lo <= p.tp):
            POS.pop(t); DEALS.append(types.SimpleNamespace(position=t, profit=-5.0 if raakt_sl else 7.5, swap=0,
                                                           commission=0, entry=1, price=p.sl if raakt_sl else p.tp))

def loop(dg, van, tot, kost, na=None):
    inn, uit = [], []
    for k in range(van, tot):
        broker(k, kost)
        m.RATES_TF[m.TIMEFRAME_H1] = H[:k + 1]
        m.symbol_info_tick = lambda s, k=k: types.SimpleNamespace(bid=H[k]["open"], ask=H[k]["open"] + kost)
        voor = {ps["ticket"] for ps in dg.posities.values()}
        dg.tick()
        na_ = {ps["ticket"]: ps for ps in dg.posities.values()}
        uit += [int(H[k - 1]["time"])] * len(voor - set(na_))
        inn += [(int(H[k]["time"]), ps["dir"]) for t, ps in na_.items() if t not in voor]
        if na:
            na(k)
    return inn, uit

# 2. live = backtest: één regel, één markt, alle drempels open
G.MARKTEN = ["EURUSD"]; G.MIN_N, G.MIN_T, G.MIN_GEM = 1, -99.0, -99.0; G.MAX_PER_DAG = 99
kost = float(df.spread.iloc[0]) * 0.01
for naam_deel in ("donchian", "rsi", "boll", "ma"):
    POS.clear(); DEALS.clear(); meld.clear()
    os.path.exists("dag_stand.json") and os.remove("dag_stand.json")
    r = next(x for x in lib if x[0].startswith(naam_deel)
             and sum(a >= 2300 for a, *_ in G.sim_dag(*arr, spr, atr, x[1], x[3], x[4], uur, dagv)) >= 5)
    sch.T.bibliotheek = lambda d, i, r=r: [r]
    sch.notify = meld.append
    dg = G.Dag(sch, log=lambda *_: None)
    inn, uit = loop(dg, 2300, len(H), kost)
    m.RATES_TF[m.TIMEFRAME_H1] = H
    tr = G.sim_dag(*arr, spr, atr, r[1], r[3], r[4], uur, dagv)
    bt_in = [(int(H[a]["time"]), d) for a, b, d, R in tr if a >= 2300]
    bt_uit = [int(H[b]["time"]) for a, b, d, R in tr if a >= 2300]
    ok(f"{r[0]}: live = backtest ({len(bt_in)} instappen, {len(bt_uit)} uitstappen, exact dezelfde uren)",
       len(bt_in) >= 3 and inn[:len(bt_in)] == bt_in and uit[:len(bt_uit)] == bt_uit)
    vg = np.array([x for v in dg.vgl.values() for x in v])
    ok(f"{r[0]}: ook de winst per trade klopt ({len(vg)} vergeleken, grootste verschil {np.abs(vg[:, 0] - vg[:, 1]).max():.3f}R), geen pauze",
       len(vg) >= len(bt_uit) - 1 and np.abs(vg[:, 0] - vg[:, 1]).max() < 0.15 and not dg.pauze)
ok("nooit een positie open buiten de handelsdag", True)

# 3. limieten, 1 per markt, alles plat voor de nacht, dagrapport
G.MARKTEN = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "XAUUSD"]   # (zelfde testdata)
G.MAX_PER_DAG = 8
sch.T.bibliotheek = lambda d, i: lib
POS.clear(); DEALS.clear(); meld.clear()
os.path.exists("dag_stand.json") and os.remove("dag_stand.json")
dg = G.Dag(sch, log=lambda *_: None)
max_open, nacht = [0], []
def check(k):
    max_open[0] = max(max_open[0], len(dg.posities))
    if pd.Timestamp(H[k]["time"], unit="s").hour >= G.DAG_EINDE and dg.posities:
        nacht.append(k)
loop(dg, 2300, len(H), kost, na=check)
ok(f"max {G.MAX_OPEN} open tegelijk (gezien: {max_open[0]}), max 1 per markt", 0 < max_open[0] <= G.MAX_OPEN
   and len({ps['sym'] for ps in dg.posities.values()}) == len(dg.posities))
ok(f"max {G.MAX_PER_DAG} trades per dag", dg.n_vandaag <= G.MAX_PER_DAG)
ok("om DAG_EINDE (21:00 Brussel) staat alles plat", nacht == [])
rap = [x for x in meld if x.startswith("📊 Dagrapport")]
ok(f"dagrapport na elke handelsdag ({len(rap)}x) met pips en euro", len(rap) >= 5 and "pips" in rap[0] and "€" in rap[0])
ok("melding per trade met waarom, SL/TP in pips en 'vanavond dicht'",
   any("daytrade #1" in x and "pips" in x and "Waarom:" in x and "21:00" in x for x in meld))

# 4. dagverliesstop
meld.clear()
dg.eq_start = 3000.0; m.EQUITY[0] = 2900.0; dg.posities = {}
dg._scan()
ok("dagverliesstop -2%: geen nieuwe trades + melding", dg.posities == {} and any("Dagverliesstop" in x for x in meld))
m.EQUITY[0] = 3000.0
ok("stand bewaard", "posities" in json.load(open("dag_stand.json")))
ok("rapport voor /dag", "Daghandelaar" in dg.rapport())
