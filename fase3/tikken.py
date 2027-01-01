"""FASE 3, alleen lezen: richting van koerswijzigingen uit de ticks van de broker, per 5 minuten.   python fase3/tikken.py [dagen]
Dit is GEEN orderstroom: de broker geeft alleen wijzigingen van bied- en laatprijs, geen uitgevoerde koop- of verkooporders.
Schrijft uitsluitend naar fase3/uit. Raakt lab/lab.db en het bevroren lab niet aan."""
import os, sys, time
from datetime import datetime, timezone
HIER = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(HIER); sys.path[:0] = [W, os.path.join(W, "research"), os.path.join(W, "lab")]
import numpy as np, pandas as pd
from basis import AlleenLezen
def samen(r, off):
    """Eén dag ticks -> per 5 minuten: aantal op/neer/gelijk van de middenprijs, op/neer van bied en laat apart, som van stijgingen en dalingen, omkeringen."""
    b, a = r["bid"].astype(float), r["ask"].astype(float); ok = (b > 0) & (a >= b); b, a = b[ok], a[ok]; t = r["time"][ok].astype("int64") + off; m = (a + b) / 2; d = np.diff(m, prepend=m[:1]); s = np.sign(d); nz = np.where(s == 0, np.nan, s); vor = pd.Series(nz).ffill().shift(1).values
    x = pd.DataFrame(dict(t=t // 300 * 300, n=1, op=s > 0, neer=s < 0, bid_op=np.diff(b, prepend=b[:1]) > 0, bid_neer=np.diff(b, prepend=b[:1]) < 0, ask_op=np.diff(a, prepend=a[:1]) > 0, ask_neer=np.diff(a, prepend=a[:1]) < 0, som_op=np.where(d > 0, d, 0), som_neer=np.where(d < 0, -d, 0), keer=(s != 0) & (vor == -s), kwad=d * d))
    half = (t % 300) >= 240; x["op_laatst"], x["neer_laatst"] = (s > 0) & half, (s < 0) & half; g = x.groupby("t").sum(); g["spread"] = pd.Series(a - b).groupby(t // 300 * 300).mean(); return g.reset_index()
def main(dagen):
    import MetaTrader5 as mt5, scanner as S
    m = AlleenLezen(mt5); uit = os.path.join(HIER, "uit"); os.makedirs(uit, exist_ok=True)
    if not m.initialize(): raise SystemExit("MT5 niet bereikbaar")
    for sym in S.HANDEL:
        L, leeg, t0 = [], 0, time.time(); m.symbol_select(sym, True)
        for d in range(0, dagen + 1):
            dag = int(time.time() // 86400) - d
            if (dag + 3) % 7 == 5: continue
            r = m.copy_ticks_range(sym, datetime.fromtimestamp(dag * 86400, timezone.utc), datetime.fromtimestamp((dag + 1) * 86400, timezone.utc), m.COPY_TICKS_INFO)
            if r is None or not len(r): leeg += 1
            else: leeg = 0; L.append(samen(r, int(S.naar_utc(float(r["time"][0])) - float(r["time"][0]))))
            if leeg > 9: break
        x = pd.concat(L).groupby("t").sum().reset_index() if L else pd.DataFrame(); x.to_csv(os.path.join(uit, f"{sym}_tikken.csv.gz"), index=False); print(sym, len(L), "dagen", len(x), "rijen", round(time.time() - t0), "s", flush=True)
    print("KLAAR", flush=True)
if __name__ == "__main__": main(int(sys.argv[1]) if len(sys.argv) > 1 else 260)
