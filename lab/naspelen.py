"""Speelt historische M5-candles af als live koersen (4 per candle), door exact dezelfde code als live. Dit toetst de TECHNIEK, niet de winst:
de ideeën zijn gekozen met kennis van een deel van deze periode.     python lab/naspelen.py <data_m5> <van> <tot> <database>"""
import shutil, sys, types
import numpy as np, pandas as pd
from basis import *
import handboek as H, onderzoek as O, harvey_lab as L, scanner as S, rapport as Rap

class NepMT5:
    """Leest alleen wat op het afgespeelde moment bekend was."""
    TIMEFRAME_M5 = 5; ACCOUNT_TRADE_MODE_DEMO = 0; COPY_TICKS_INFO = 1
    def __init__(s, map_, markten=("XAUUSD", "EURUSD", "GBPUSD")):
        s.d, s.nu, s.q, s.orders = {}, 0, {}, 0
        for m in markten:
            d = pd.read_csv(os.path.join(map_, f"{m}_M5.csv.gz"), parse_dates=["time"]); a = np.zeros(len(d), [("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"), ("tick_volume", "<i8"), ("spread", "<i8")])
            a["time"] = d.time.values.astype("datetime64[s]").astype("i8")
            for k in ("open", "high", "low", "close", "tick_volume", "spread"): a[k] = d[k]
            s.d[m] = a
    def account_info(s): return types.SimpleNamespace(trade_mode=0)
    def symbol_info(s, n): return types.SimpleNamespace(name=n) if n in s.d else None
    def symbol_select(s, n, a): return n in s.d
    def symbol_info_tick(s, n): return s.q.get(n)
    def copy_rates_from_pos(s, n, tf, a, k): i = np.searchsorted(s.d[n]["time"], s.nu, side="right"); return s.d[n][max(0, i - k):i]
    def order_send(s, *a): s.orders += 1

def speel(map_, van, tot, db, mt=None, log=lambda t: None, haal=None):
    mt = mt or NepMT5(map_); klok = [0.]; lab = L.Lab(mt, db, klok=lambda: klok[0], log=log, haal=haal); lab.start(); a, z = (int(pd.Timestamp(x).timestamp()) for x in (van, tot)); T = []; dag = None
    for m, d in mt.d.items():
        x = d[(d["time"] >= a) & (d["time"] < z)]; sp = np.maximum(x["spread"] * H.TICK[m], .5 * H.KOST[m]); op = x["close"] >= x["open"]
        for k, p in ((1, x["open"]), (3, x["open"]), (100, np.where(op, x["low"], x["high"])), (200, np.where(op, x["high"], x["low"])), (298, x["close"])): T += list(zip((x["time"] + k).tolist(), [m] * len(x), p.tolist(), sp.tolist()))
    T.sort(key=lambda r: r[0]); i = 0
    while i < len(T):
        t = T[i][0]; mt.nu = t
        while i < len(T) and T[i][0] == t: _, m, p, sp = T[i]; mt.q[m] = types.SimpleNamespace(time=t, time_msc=t * 1000, bid=p, ask=p + sp); i += 1
        klok[0] = S.naar_utc(t) + .1; d = dagvan(klok[0])
        if dag and d != dag: db.execute("INSERT OR REPLACE INTO dag VALUES(?,?,?,?)", (dag, lab.ri.dagstart, lab.ri.saldo, lab.ri.blok))
        dag = d; lab.stap()
    zet(db, "open", [p.__dict__ for p in lab.open]); db.commit(); return lab, mt
if __name__ == "__main__":
    map_, van, tot, pad = sys.argv[1:5]; db = verbind(pad); b = O.Bank(O.laad_markten(map_)); t0 = int(pd.Timestamp(van).timestamp())
    zet(db, "drempels", {m: {f"{k}|{w}": (lambda v: float(v) if np.isfinite(v) else None)(x["dr"][k, w][np.searchsorted(x["T"], t0)]) for k, w in x["dr"]} for m, x in b.X.items()})      # drempels van toen, niet van nu
    db.execute("INSERT INTO kalender VALUES(0,'USD','(naspelen zonder kalender)','Low','','',0,9e12)"); L.S.Scanner.extern = lambda s, nu: None; oud = S.Scanner.start
    def start(s): oud(s); s.kal = []; bronstatus(db, "KALENDER", DATA_MISSING, "niet beschikbaar voor deze periode; nieuwscontrole stond uit")
    S.Scanner.start = start; lab, mt = speel(map_, van, tot, db, log=print); print("orders naar broker:", mt.orders, "| saldo", round(lab.ri.saldo, 2), "| nog open", len(lab.open)); q = lambda x: db.execute(x).fetchall()
    print("kansen", q("SELECT besluit, COUNT(*) FROM kans GROUP BY 1")); print("papier", q("SELECT boek, plan, COUNT(netto_R), COUNT(*)-COUNT(netto_R), ROUND(AVG(bruto_R),4), ROUND(AVG(netto_R),4) FROM papier GROUP BY 1,2")); dg = q("SELECT dag FROM kans GROUP BY 1 ORDER BY COUNT(*) DESC")[0][0]; print(Rap.maak(db, dg, os.path.dirname(os.path.abspath(pad)))[1])
