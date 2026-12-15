"""Harvey ZELF (15-12-2026): Harvey handelt zelfstandig, zonder signaalgroep. Alleen demo.

Mo's wens: "laat hem maar eens zelf proberen te traden, ik wil zien hoe hij zelfstandig handelt".
Strategie: Flexx-zones v2 (research/flexx_zones.py), de variant die op de ontwikkelperiode het dichtst bij winst
kwam (+0,04R, t 0,95). NIET bewezen winstgevend: dit is een live demo-proef, geen belofte.

Regels (goud, 1-uurbars, alles bij het SLUITEN van een bar, nooit vooruitkijken):
  - Swingtop/-bodem: fractal van 2 bars links en 2 rechts.
  - BOS: een slot boven de laatste swingtop (bullish) / onder de laatste swingbodem (bearish).
  - "Chain": alleen handelen als de vorige BOS dezelfde richting had.
  - Zone: de laatste tegengestelde candle op of vóór het uiterste punt van de beweging (order block).
  - Order: BUY-limiet op de bovenkant van de demand-zone (SELL-limiet op de onderkant van de supply-zone),
    stop = zone - 0,5 ATR(14), doel = 1,5R, geldig 48 uur. Stop geraakt vóór de instap -> order vervalt.
  - Eén setup tegelijk; een nieuwe setup terwijl er een order of trade loopt, wordt genegeerd.
  - Na 24 uur nog open -> sluiten (zoals de kopieerbot).
Dezelfde detector (FlexxDetector) draait in de backtest hieronder en live in ZelfEngine. Wat de backtest ziet,
ziet de live Harvey ook (zie tests/test_zelf.py).
"""
import math
import time
from collections import deque

import numpy as np

BUF = 0.5       # stopbuffer in ATR
RR = 1.5        # doel in R
WACHT_H = 48    # uren dat een order geldig blijft
HOUD_H = 24     # uren dat een trade open mag staan
ATR_N = 14
STRATEGIE = "Flexx-zones H1 (chain, 1,5R)"


class FlexxDetector:
    """Voer gesloten bars één voor één in; geeft een setup terug bij een bruikbare BOS (anders None)."""

    def __init__(self, maxlen=600):
        self.o, self.h, self.l, self.c = (deque(maxlen=maxlen) for _ in range(4))
        self.t = deque(maxlen=maxlen)
        self.tr = deque(maxlen=ATR_N)
        self.n = 0                       # aantal ingevoerde bars (absolute index)
        self.swing_h, self.swing_l = [], []
        self.vorige_bos = 0
        self.gebruikt_h = self.gebruikt_l = -1

    def _at(self, arr, idx):             # absolute index -> waarde in de deque
        return arr[idx - (self.n - len(arr))]

    def feed(self, t, o, h, l, c):
        if self.c:
            pc = self.c[-1]
            self.tr.append(max(h - l, abs(h - pc), abs(l - pc)))
        for arr, v in ((self.t, t), (self.o, o), (self.h, h), (self.l, l), (self.c, c)):
            arr.append(v)
        i = self.n
        self.n += 1
        if len(self.c) < 5:
            return None
        k = i - 2
        H = [self._at(self.h, j) for j in range(k - 2, k + 3)]
        L = [self._at(self.l, j) for j in range(k - 2, k + 3)]
        if H[2] > max(H[0], H[1], H[3], H[4]):
            self.swing_h.append((k, H[2]))
        if L[2] < min(L[0], L[1], L[3], L[4]):
            self.swing_l.append((k, L[2]))
        self.swing_h, self.swing_l = self.swing_h[-50:], self.swing_l[-50:]
        d = 0
        if self.swing_h and c > self.swing_h[-1][1] and self.swing_h[-1][0] != self.gebruikt_h:
            self.gebruikt_h, d = self.swing_h[-1][0], 1
        elif self.swing_l and c < self.swing_l[-1][1] and self.swing_l[-1][0] != self.gebruikt_l:
            self.gebruikt_l, d = self.swing_l[-1][0], -1
        if not d:
            return None
        chain = self.vorige_bos == d
        self.vorige_bos = d
        if not chain or len(self.tr) < ATR_N:
            return None
        atr = sum(self.tr) / len(self.tr)
        start = self.swing_h[-1][0] if d == 1 else self.swing_l[-1][0]
        start = max(start, self.n - len(self.c))
        seg = range(start, i + 1)
        ext = min(seg, key=lambda j: self._at(self.l, j)) if d == 1 else max(seg, key=lambda j: self._at(self.h, j))
        zone = None
        for j in range(ext, max(start - 20, self.n - len(self.c)) - 1, -1):
            oj, cj = self._at(self.o, j), self._at(self.c, j)
            if (d == 1 and cj < oj) or (d == -1 and cj > oj):
                zone = (self._at(self.l, j), self._at(self.h, j))
                break
        if zone is None:
            return None
        zl, zh = zone
        entry = zh if d == 1 else zl
        stop = zl - BUF * atr if d == 1 else zh + BUF * atr
        risk = d * (entry - stop)
        if risk <= 0:
            return None
        return dict(dir=d, entry=float(entry), stop=float(stop), target=float(entry + d * RR * risk),
                    t=t, zone=(float(zl), float(zh)), atr=float(atr))


def backtest(t, o, h, l, c, spr):
    """Dezelfde regels op historische 1-uurbars. spr = spread in prijs per bar. Geeft een lijst trades (dict)."""
    det = FlexxDetector()
    pending = trade = None
    trades = []
    for k in range(len(c)):
        if pending is not None and trade is None:
            d = pending["dir"]
            if k - pending["k"] > WACHT_H:
                pending = None
            elif (d == 1 and l[k] + spr[k] <= pending["entry"]) or (d == -1 and h[k] + spr[k] >= pending["entry"]):
                trade = dict(pending, fill=k)
                pending = None
            elif (d == 1 and l[k] <= pending["stop"]) or (d == -1 and h[k] + spr[k] >= pending["stop"]):
                pending = None
        if trade is not None:
            d, e, s, g = trade["dir"], trade["entry"], trade["stop"], trade["target"]
            risk = d * (e - s)
            hi, lo = (h[k], l[k]) if d == 1 else (h[k] + spr[k], l[k] + spr[k])
            R = None
            if (d == 1 and lo <= s) or (d == -1 and hi >= s):
                R = d * (s - d * spr[k] - e) / risk
            elif k > trade["fill"] and ((d == 1 and hi >= g) or (d == -1 and lo <= g)):
                R = RR
            elif k - trade["fill"] >= HOUD_H:
                R = d * (c[k] + (spr[k] if d == -1 else 0) - e) / risk
            if R is not None:
                trades.append(dict(setup=trade["t"], fill=t[trade["fill"]], uit=t[k], dir=d, R=float(R)))
                trade = None
        s = det.feed(t[k], o[k], h[k], l[k], c[k])
        if s and pending is None and trade is None:
            pending = dict(s, k=k)
    return trades


def stats(R):
    x = np.asarray(R, float)
    if len(x) < 3:
        return dict(n=len(x), mean=float("nan"), t=0.0)
    return dict(n=len(x), mean=float(x.mean()), t=float(x.mean() / x.std(ddof=1) * math.sqrt(len(x))))


# ------------------------------------------------------------------------------------------------ live
def maak_engine(base):
    """ZelfEngine als subklasse van de Copier (base): hergebruikt uitvoering, ZIT UIT, dagstop, Tijdmachine,
    meldingen, 24 u-timeout, /status en het scorebord. Alleen het SIGNAAL komt hier vandaan i.p.v. Telegram."""
    import copier as C

    class ZelfEngine(base):
        def __init__(self, mt5, notify=print):
            super().__init__(mt5, notify=notify)
            self.det = FlexxDetector()
            self.laatste_bar = None
            self.pending = None
            self.opgewarmd = False
            self.last_msg = time.time()   # geen groep: het stilte-alarm kijkt naar nieuwe bars

        def _bars(self, count):
            m = self.mt5
            r = m.copy_rates_from_pos(C.SYMBOL, m.TIMEFRAME_H1, 1, count)  # vanaf 1 = alleen GESLOTEN bars
            return r if r is not None and len(r) else None

        def opwarmen(self):
            r = self._bars(600)
            if r is None:
                return False
            for b in r:
                self.det.feed(int(b["time"]), float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"]))
            self.laatste_bar = int(r[-1]["time"])
            self.opgewarmd = True
            C.log.info(f"zelf: opgewarmd met {len(r)} gesloten 1-uurbars (strategie {STRATEGIE})")
            return True

        def tick(self):
            super().tick()   # gesloten trades, 24 u-timeout, meldingen
            if not self.opgewarmd and not self.opwarmen():
                return
            r = self._bars(10)
            if r is not None:
                for b in r:
                    bt = int(b["time"])
                    if bt <= self.laatste_bar:
                        continue
                    self.laatste_bar = bt
                    self.last_msg = time.time()
                    s = self.det.feed(bt, float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"]))
                    if s:
                        self._nieuwe_setup(s)
                    elif self.pending:
                        self.pending["bars"] += 1
            self._bewaak_order()

        def _bezig(self):
            return bool(self.pending) or bool(self._open_calls())

        def _nieuwe_setup(self, s):
            if self._bezig():
                C.jlog("setup_genegeerd", dir=s["dir"], entry=s["entry"], reden="er loopt al een order of trade")
                if self.pending:
                    self.pending["bars"] += 1
                return
            if self.paused:
                C.jlog("setup_genegeerd", dir=s["dir"], entry=s["entry"], reden="pauze")
                return
            self.pending = dict(s, bars=1, mid=int(s["t"]) // 60)  # bars = uren sinds de setup-bar (zoals de backtest)
            C.jlog("order_klaar", id=self.pending["mid"], dir=s["dir"], entry=s["entry"], stop=s["stop"],
                   doel=s["target"], zone=list(s["zone"]))
            richting = "BUY" if s["dir"] == 1 else "SELL"
            C.log.info(f"zelf: setup {richting}-limiet {s['entry']:.2f}, SL {s['stop']:.2f}, doel {s['target']:.2f}")
            self.notify(f"📐 Harvey ziet zelf een setup ({STRATEGIE})\n{richting}-limiet {s['entry']:.2f}\n"
                        f"SL {s['stop']:.2f} · doel {s['target']:.2f} (1,5R)\nGeldig {WACHT_H} uur. Wacht op de terugtest.")

        def _vervalt(self, reden):
            C.jlog("order_vervallen", id=self.pending["mid"], reden=reden)
            C.log.info(f"zelf: order vervallen ({reden})")
            self.notify(f"🗑️ Setup vervallen: {reden}.")
            self.pending = None

        def _bewaak_order(self):
            p = self.pending
            if not p:
                return
            if p["bars"] > WACHT_H:
                return self._vervalt(f"{WACHT_H} uur zonder terugtest")
            tick = self.mt5.symbol_info_tick(C.SYMBOL)
            if tick is None:
                return
            d = p["dir"]
            if (d == 1 and tick.ask <= p["entry"]) or (d == -1 and tick.bid >= p["entry"]):
                if (d == 1 and tick.bid <= p["stop"]) or (d == -1 and tick.ask >= p["stop"]):
                    return self._vervalt("koers al voorbij de stop")
                mid, self.pending = p["mid"], None
                ev = C.NIEUWS.pauze() if (C.NEWS_PAUSE and C.NIEUWS) else None
                if ev:
                    return self._skip(mid, f"nieuwspauze: {C.NIEUWS.kort(ev)} (30 min voor/na)")
                if not self._daily_ok():
                    return self._skip(mid, f"dagstop geraakt (Harvey vandaag {self._eur(self.last_pnl)})")
                call = dict(dir=d, entry=p["entry"], sl=round(p["stop"], 2), tps=[round(p["target"], 2)])
                res = self._execute(mid, call)
                C.log.info(f"zelf: instap {mid}: {res}")
            elif (d == 1 and tick.bid <= p["stop"]) or (d == -1 and tick.ask >= p["stop"]):
                self._vervalt("stop geraakt vóór de instap")

        def woord_extra(self):
            if self.pending:
                return f"🟡 ORDER KLAAR ({'BUY' if self.pending['dir'] == 1 else 'SELL'} @ {self.pending['entry']:.2f})"
            return None

    return ZelfEngine


if __name__ == "__main__":
    import sys
    import pandas as pd
    g = pd.read_csv(sys.argv[1], parse_dates=["time"]).set_index("time").sort_index()
    df = g.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last", "spread": "max"}).dropna()
    df = df[df.index < "2023-01-01"]
    tr = backtest(df.index.values, *(df[k].values for k in ("open", "high", "low", "close")), df.spread.values * 0.01)
    s = stats([x["R"] for x in tr])
    R = pd.Series([x["R"] for x in tr], index=pd.to_datetime([x["fill"] for x in tr]))
    print(f"Ontwikkeling 2015-2022 (live-identieke regels, 24 u): {s['n']} trades, gem {s['mean']:+.3f}R (t={s['t']:.2f}), "
          f"winst {(R > 0).mean() * 100:.0f}%")
    for j, x in R.groupby(R.index.year):
        print(f"  {j}: {len(x):4d} trades, {x.mean():+.3f}R")
