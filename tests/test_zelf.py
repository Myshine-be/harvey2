"""15-12-2026: Harvey ZELF — live engine = backtest (zelfde detector), orderbeheer, veiligheden, meldingen."""
import sys, os, json, tempfile, types
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import pandas as pd
import MetaTrader5 as m
import copier as C
import zelf as Z
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))
FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "xauusd_m5_2026-07-20_2026-10-01.csv.gz")
g = pd.read_csv(FIX, parse_dates=["time"]).set_index("time")
H = g.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last", "spread": "max"}).dropna()
rates = np.zeros(len(H), dtype=[("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"), ("spread", "<i8")])
rates["time"] = H.index.values.astype("datetime64[s]").astype(np.int64)
for k in ("open", "high", "low", "close"):
    rates[k] = H[k].values
rates["spread"] = int(m.SPREAD * 100)
ok(f"fixture: {len(rates)} gesloten 1-uurbars", len(rates) > 1000)

# ---- detector: bar per bar invoeren = zelfde setups, ongeacht het geheugen (maxlen)
d1, d2 = Z.FlexxDetector(), Z.FlexxDetector(maxlen=10_000)
s1 = [d1.feed(int(b["time"]), b["open"], b["high"], b["low"], b["close"]) for b in rates]
s2 = [d2.feed(int(b["time"]), b["open"], b["high"], b["low"], b["close"]) for b in rates]
setups = [s for s in s1 if s]
ok(f"detector vindt setups ({len(setups)}) en het geheugen verandert niets", len(setups) > 10 and s1 == s2)
ok("elke setup: stop aan de juiste kant, doel = 1,5R", all(s["dir"] * (s["entry"] - s["stop"]) > 0 and
   abs(s["dir"] * (s["target"] - s["entry"]) - 1.5 * s["dir"] * (s["entry"] - s["stop"])) < 1e-6 for s in setups))

# ---- backtest op dezelfde bars
spr = np.full(len(rates), m.SPREAD)
bt = Z.backtest(rates["time"], rates["open"], rates["high"], rates["low"], rates["close"], spr)
ok(f"backtest: {len(bt)} trades", len(bt) >= 5)

# ---- live engine stap voor stap door dezelfde bars, met een nep-klok
T = tempfile.mkdtemp(); os.makedirs(os.path.join(T, "telegram"))
C.STATE = os.path.join(T, "s.json"); C.LOG_JSONL = os.path.join(T, "telegram", "l.jsonl"); C.PAUSE_FLAG = os.path.join(T, "p.flag")
C.MAGIC, C.GROUP, C.MODUS, C.TIJDMACHINE = 202621, "HARVEY ZELF — Flexx-zones H1", "zelf", False
KLOK = [float(rates["time"][0])]
C.time = types.SimpleNamespace(time=lambda: KLOK[0], sleep=lambda s: None)
m.LOGIN[0] = 117155680
m.POS.clear(); m.DEALS.clear(); m.EQUITY[0] = 3000.0
notes = []
eng = Z.maak_engine(C.Copier)(m, notify=notes.append); eng.connect()
WARM = 300
m.RATES_TF[m.TIMEFRAME_H1] = rates[:WARM + 1]           # laatste = de bar die nog loopt
m.move(float(rates["open"][WARM]))
eng.tick()
ok("opwarmen met gesloten bars (zonder te handelen)", eng.opgewarmd and eng.laatste_bar == int(rates["time"][WARM - 1]) and not m.POS)
# om op elkaar te leggen: de backtest vanaf hetzelfde punt (detector wel met de hele geschiedenis)
bt_na = [x for x in bt if x["fill"] >= rates["time"][WARM]]
for k in range(WARM, len(rates)):
    m.RATES_TF[m.TIMEFRAME_H1] = rates[:k + 1]
    o, h, l, c = (float(rates[x][k]) for x in ("open", "high", "low", "close"))
    hoek = (o, l, h, c) if c >= o else (o, h, l, c)
    pad = [o]  # doorlopende koers: kleine stapjes tussen de hoekpunten (zoals echte ticks, geen sprongen)
    for a_, b_ in zip(hoek, hoek[1:]):
        n = max(1, int(abs(b_ - a_) / 0.25))
        pad += [a_ + (b_ - a_) * (q + 1) / n for q in range(n)]
    for j, px in enumerate(pad):
        KLOK[0] = float(rates["time"][k]) + j * 3600 / (len(pad) + 1)
        m.move(round(px, 2))
        eng.tick()
live = [dict(fill=int(v["opened"]) // 3600 * 3600, dir=v["dir"]) for v in eng.calls.values() if v.get("tickets")]
bt_set = {(int(x["fill"]), x["dir"]) for x in bt_na}
live_set = {(x["fill"], x["dir"]) for x in live}
overlap = len(bt_set & live_set) / max(1, len(bt_set))
ok(f"live opent dezelfde trades als de backtest ({len(live_set)} live, {len(bt_set)} backtest, {overlap:.0%} gelijk)",
   overlap >= 0.9 and abs(len(live_set) - len(bt_set)) <= max(1, 0.1 * len(bt_set)))
ev = [json.loads(x) for x in open(C.LOG_JSONL, encoding="utf-8")]
ok("log: order_klaar, uitgevoerd en afgesloten", all(any(e["event"] == k for e in ev) for k in ("order_klaar", "uitgevoerd", "afgesloten")))
ok("melding bij een setup en bij een zelfstandige instap", any("Harvey ziet zelf een setup" in n for n in notes)
   and any("Harvey handelt ZELF" in n for n in notes))
ok("elke trade heeft een stop in MT5", all(r.get("sl") for r in m.SENT if r.get("action") == m.TRADE_ACTION_DEAL and "position" not in r))

# ---- orderbeheer: vervallen, stop vóór instap, pauze, nieuws, Algo Trading uit
def verse():
    e = Z.maak_engine(C.Copier)(m, notify=notes.append); e.connect(); e.opgewarmd = True; e.laatste_bar = 10**12
    e.calls = {}
    return e
m.POS.clear()
e = verse()
e.pending = dict(dir=1, entry=4000.0, stop=3990.0, target=4015.0, bars=0, mid=1, t=0, zone=(3995, 4000), atr=5)
st = e.handle_command("/status")
ok("/status toont ORDER KLAAR", "🟡 ORDER KLAAR (BUY @ 4000.00)" in st and "Laatste nieuwe 1-uurbar" in st)
e.pending["bars"] = 49; m.move(4005.0); e._bewaak_order()
ok("order vervalt na 48 uur", e.pending is None and "48 uur zonder terugtest" in notes[-1])
e.pending = dict(dir=1, entry=4000.0, stop=3990.0, target=4015.0, bars=0, mid=2, t=0, zone=(3995, 4000), atr=5)
m.move(3989.0); e._bewaak_order()
ok("koers springt voorbij de stop -> niet instappen", e.pending is None and not m.POS)
e.pending = dict(dir=-1, entry=4000.0, stop=4010.0, target=3985.0, bars=0, mid=3, t=0, zone=(4000, 4005), atr=5)
m.move(4000.5); e._bewaak_order()
ok("SELL-limiet: instap als de bid de zone raakt", len(m.POS) == 1 and list(m.POS.values())[0].type == m.ORDER_TYPE_SELL)
s_new = dict(dir=1, entry=3990.0, stop=3980.0, target=4005.0, t=7200, zone=(3985, 3990), atr=5)
e._nieuwe_setup(s_new)
ok("nieuwe setup terwijl er een trade loopt -> genegeerd", e.pending is None)
m.POS.clear(); e.calls = {}
e.paused = True; e._nieuwe_setup(s_new)
ok("pauze -> geen nieuwe orders", e.pending is None)
e.paused = False
class NuNieuws:
    def pauze(self): return dict(titel="CPI", tijd="2026-12-10T13:30:00+00:00")
    @staticmethod
    def kort(ev): return "CPI do 14:30"
C.NIEUWS = NuNieuws()
e.pending = dict(dir=1, entry=4000.0, stop=3990.0, target=4015.0, bars=0, mid=4, t=0, zone=(3995, 4000), atr=5)
m.move(3999.8); e._bewaak_order()
ok("nieuwspauze bij de instap -> overgeslagen", not m.POS and "nieuwspauze" in notes[-1])
C.NIEUWS = None
m.FAIL_RETCODE[0] = 10027
e.pending = dict(dir=1, entry=4000.0, stop=3990.0, target=4015.0, bars=0, mid=5, t=0, zone=(3995, 4000), atr=5)
m.move(3999.8); e._bewaak_order()
m.FAIL_RETCODE[0] = None
ok("Algo Trading uit (10027) -> duidelijke melding", any("Algo Trading staat UIT" in n for n in notes) and not m.POS)
print("ALLES OK")
