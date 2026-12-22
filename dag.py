"""Harvey DAGHANDELAAR (22-12-2026) — Mo: "hij moet echt een dagelijkse daytrader zijn: vandaag de hele markt zien,
wat de beste buys en sells zijn, de juiste TP's en SL's, en op het juiste moment eruit."

Elk uur, bij een nieuwe uurbar, binnen het handelsvenster:
  1. scant MARKTEN (forex, goud, zilver, olie, 5 indexen) met de volledige uurbibliotheek (238 regels)
  2. voor elke (regel, markt) die NU een signaal geeft: backtest van exact dezelfde dagtrade op de laatste
     ~5 maanden uurdata van die markt — instap op de volgende bar, SL = regel-stop, TP = regel-doel of 1,5R,
     altijd plat aan het einde van de dag — met spread
  3. kiest de beste: hoogste verwachte winst per trade (gem R) met t >= MIN_T op >= MIN_N trades
  4. opent ze (max MAX_OPEN tegelijk, max MAX_PER_DAG per dag, 1 per markt, RISICO per trade)
  5. sluit alles om DAG_EINDE; dagverliesstop: na -DAGSTOP% geen nieuwe trades meer die dag
  6. dagrapport op Telegram: elke trade, pips en euro's, en het totaal
Live = backtest: dezelfde sim_dag beslist instap, SL, TP en einde-dag (zie tests/test_dag.py).
Alleen DEMO: Harvey's verbinding weigert echte accounts (allow_live=False).
"""
import json
import math
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

MARKTEN = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURJPY", "GBPJPY", "AUDJPY",
           "EURGBP", "EURCHF", "XAUUSD", "XAGUSD", "WTI", "SP500", "DOW", "NASDAQ", "DAX", "FTSE"]
BARS = 3000              # ~5 maanden uurdata per markt voor de backtest
START_UUR = 9            # server-tijd (MetaQuotes = UTC+2): eerste instap 09:00 = 08:00 Brussel
LAATSTE_IN = 20          # laatste instap vóór 20:00 server
DAG_EINDE = 22           # alles plat om 22:00 server (21:00 Brussel)
TP_R = 1.5               # doel als de regel zelf geen doel heeft
MIN_N, MIN_T, MIN_GEM = 30, 2.0, 0.05
MAX_OPEN, MAX_PER_DAG = 5, 8
RISICO = 0.005           # 0,5% van de equity per trade
DAGSTOP = 0.02           # -2% op de dag -> geen nieuwe trades meer


def sim_dag(o, h, l, c, spr, atr, s, sl, tp, uur, dag, open_out=None):
    """Dagtrade-simulatie. Geeft [(i_in, i_uit, dir, R)]; open_out krijgt de nog open positie (i_in, dir, stop, doel)."""
    out, pos, ib, e, stop, doel, risk = [], 0, 0, 0.0, 0.0, 0.0, 0.0
    n = len(c)
    for i in range(n - 1):
        if pos:
            hi, lo = (h[i], l[i]) if pos == 1 else (h[i] + spr[i], l[i] + spr[i])
            px = None
            if (pos == 1 and lo <= stop) or (pos == -1 and hi >= stop):
                px = stop - pos * spr[i]
            elif (pos == 1 and hi >= doel) or (pos == -1 and lo <= doel):
                px = doel
            elif uur[i + 1] >= DAG_EINDE or dag[i + 1] != dag[ib]:
                px = o[i + 1] + (spr[i + 1] if pos == -1 else 0)
            if px is not None:
                out.append((ib, i, pos, pos * (px - e) / risk))
                pos = 0
        if not pos and s[i] != 0 and atr[i] > 0 and START_UUR <= uur[i + 1] < LAATSTE_IN and dag[i + 1] == dag[i]:
            pos, ib = int(s[i]), i + 1
            e = o[i + 1] + (spr[i + 1] if pos == 1 else 0)
            risk = sl * atr[i]
            stop = e - pos * risk
            doel = e + pos * (tp * atr[i] if tp > 0 else TP_R * risk)
    if open_out is not None and pos:
        open_out.append((ib, pos, stop, doel))
    return out


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / x.std(ddof=1) * math.sqrt(len(x)) if len(x) > 2 and x.std(ddof=1) > 0 else 0.0


class Dag:
    """Daghandelaar. `sch` = Schaduw-object (koersen, bibliotheek, MT5, magic, filling, notify)."""

    def __init__(self, sch, log=print):
        self.s, self.m, self.log = sch, sch.mt5, log
        self.notify = sch.notify
        self.magic = sch.magic + 1
        self.pad = os.path.join(sch.map, "dag_stand.json")
        st = {}
        try:
            with open(self.pad, encoding="utf-8") as f:
                st = json.load(f)
        except (OSError, ValueError):
            pass
        self.laatst = st.get("laatst")            # laatst verwerkte (open) uurbar, epoch
        self.dagnr = st.get("dagnr")              # handelsdag (server-datum)
        self.n_vandaag = st.get("n_vandaag", 0)
        self.eq_start = st.get("eq_start")
        self.posities = st.get("posities", {})    # markt -> {ticket, sym, dir, entry, sl, tp, naam, dag, gem, pip}
        self.vandaag = st.get("vandaag", [])      # afgesloten trades vandaag: {sym, naam, pips, euro}

    def _bewaar(self):
        tmp = self.pad + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dict(laatst=self.laatst, dagnr=self.dagnr, n_vandaag=self.n_vandaag, eq_start=self.eq_start,
                           posities=self.posities, vandaag=self.vandaag), f)
        os.replace(tmp, self.pad)

    # ---------------------------------------------------------------- elke beheerronde
    def tick(self):
        df0, _ = self.s._bars("EURUSD", "H1", 400, start=0)
        if df0 is None:
            return
        bar = int(df0.index[-1].timestamp())
        if bar == self.laatst:
            return
        self.laatst = bar
        nu = df0.index[-1]
        dagnr = nu.date().isoformat()
        self._opgeruimd()
        if self.dagnr != dagnr:                     # nieuwe handelsdag
            self._dagrapport()
            self.dagnr, self.n_vandaag, self.vandaag = dagnr, 0, []
            self.eq_start = getattr(self.m.account_info(), "equity", None)
        if nu.hour >= DAG_EINDE:
            self._alles_plat("einde handelsdag")
        elif START_UUR <= nu.hour < LAATSTE_IN:
            self._scan()
        self._bewaar()

    # ---------------------------------------------------------------- scannen en kiezen
    def kandidaten(self):
        """Alle (regel, markt) die nu een dagtrade openen, met hun backtest. Gesorteerd: beste eerst."""
        T = self.s.T
        kand = []
        for mk in MARKTEN:
            try:
                df, info = self.s._bars(mk, "H1", BARS, start=0)   # incl. de net geopende bar
                if df is None:
                    continue
                ind = T.indicatoren(df)
                lib = T.bibliotheek(df, ind)
                k = len(df) - 1
                arr = [df[x].values.astype(float) for x in ("open", "high", "low", "close")]
                spr, atr = df.spread.values * 0.01, ind.atr.fillna(0).values
                uur, dag = df.index.hour.values, df.index.date
                for naam, s, x, sl, tp, hold, opp in lib:
                    if s[k - 1] == 0:                               # alleen regels die nu vuren (snel)
                        continue
                    open_ = []
                    tr = sim_dag(*arr, spr, atr, s, sl, tp, uur, dag, open_out=open_)
                    if not open_ or open_[0][0] != k:
                        continue
                    R = np.array([t[3] for t in tr])
                    if len(R) < MIN_N:
                        continue
                    gem, t = float(R.mean()), tstat(R)
                    if gem < MIN_GEM or t < MIN_T:
                        continue
                    _, d, stop, doel = open_[0]
                    kand.append(dict(markt=mk, naam=naam, dir=d, stop=stop, doel=doel, gem=gem, t=t, n=len(R),
                                     winst=float((R > 0).mean()), df=df, info=info, k=k))
            except Exception as e:  # noqa: BLE001 — één markt mag de rest niet stilleggen
                self.log(f"dag scan {mk}: {type(e).__name__}: {e}")
        kand.sort(key=lambda c: (c["gem"], c["t"]), reverse=True)
        return kand

    def _scan(self):
        eq = getattr(self.m.account_info(), "equity", 0) or 0
        if self.eq_start and eq < self.eq_start * (1 - DAGSTOP):
            if not getattr(self, "_stop_gemeld", None) == self.dagnr:
                self._stop_gemeld = self.dagnr
                self.notify(f"🛑 Dagverliesstop: -{DAGSTOP * 100:g}% vandaag. Harvey opent vandaag niets meer.")
            return
        kand = self.kandidaten()
        gekozen = 0
        for c in kand:
            if len(self.posities) >= MAX_OPEN or self.n_vandaag >= MAX_PER_DAG:
                break
            if c["markt"] in self.posities:
                continue
            if self._open(c):
                gekozen += 1
        self.log(f"dag scan: {len(kand)} kansen, {gekozen} geopend, {len(self.posities)} open, "
                 f"{self.n_vandaag}/{MAX_PER_DAG} vandaag")

    # ---------------------------------------------------------------- orders
    def _open(self, c):
        m = self.m
        sym = self.s_broker(c["markt"])
        info, d = c["info"], c["dir"]
        tick = m.symbol_info_tick(sym)
        price = tick.ask if d == 1 else tick.bid
        stop, doel = c["stop"], c["doel"]
        if d * (price - stop) <= 0 or d * (doel - price) <= 0:
            return False
        ts = getattr(info, "trade_tick_size", 0) or getattr(info, "point", 0.01)
        tv = getattr(info, "trade_tick_value", 0) or 0
        dist = abs(price - stop)
        per_lot = dist / ts * tv if tv else dist * (getattr(info, "trade_contract_size", 100) or 100)
        eq = getattr(m.account_info(), "equity", 0) or 0
        vmin = getattr(info, "volume_min", 0.01) or 0.01
        vstep = getattr(info, "volume_step", 0.01) or 0.01
        lots = math.floor(RISICO * eq / per_lot / vstep) * vstep if per_lot > 0 else 0
        if lots < vmin:
            if vmin * per_lot > 2 * RISICO * eq:
                return False
            lots = vmin
        lots = round(min(lots, getattr(info, "volume_max", 100.0) or 100.0), 2)
        digits = getattr(info, "digits", 5)
        res = m.order_send(dict(action=m.TRADE_ACTION_DEAL, symbol=sym, volume=lots,
                                type=m.ORDER_TYPE_BUY if d == 1 else m.ORDER_TYPE_SELL, price=price,
                                sl=round(stop, digits), tp=round(doel, digits), deviation=20, magic=self.magic,
                                comment=f"H2D {c['naam']}"[:31], type_time=m.ORDER_TIME_GTC,
                                type_filling=self.s.filling(info)))
        if res is None or res.retcode != m.TRADE_RETCODE_DONE:
            self.log(f"dag order {sym} mislukt ({res.retcode if res else None})")
            return False
        pip = pipgrootte(c["markt"], info)
        self.posities[c["markt"]] = dict(ticket=res.order, sym=sym, dir=d, entry=res.price, sl=stop, tp=doel,
                                         naam=c["naam"], dag=self.dagnr, gem=c["gem"], pip=pip, lots=lots)
        self.n_vandaag += 1
        self.notify(f"{'🟢 BUY' if d == 1 else '🔴 SELL'} {sym} — daytrade #{self.n_vandaag} vandaag\n"
                    f"Instap {res.price:.{digits}f} · SL {stop:.{digits}f} ({abs(res.price - stop) / pip:.0f} pips) · "
                    f"TP {doel:.{digits}f} ({abs(doel - res.price) / pip:.0f} pips)\n"
                    f"Waarom: {c['naam']} — op de laatste {c['n']} keer {c['winst'] * 100:.0f}% raak, "
                    f"gem {c['gem']:+.2f}R per trade (t={c['t']:.1f})\n{lots:g} lot, risico {RISICO * 100:g}% · "
                    f"vanavond om 21:00 sowieso dicht")
        return True

    def s_broker(self, markt):
        import schaduw
        return schaduw.BROKER.get(markt, markt)

    def _resultaat(self, ps):
        deals = self.m.history_deals_get(position=ps["ticket"]) or []
        euro = sum(getattr(h, "profit", 0) + getattr(h, "swap", 0) + getattr(h, "commission", 0) for h in deals)
        uit = [h for h in deals if getattr(h, "entry", 1) == 1] or deals[-1:]
        px = getattr(uit[-1], "price", ps["entry"]) if uit else ps["entry"]
        pips = ps["dir"] * (px - ps["entry"]) / ps["pip"]
        return euro, pips

    def _afgesloten(self, mk, ps, waarom):
        self.posities.pop(mk, None)
        euro, pips = self._resultaat(ps)
        self.vandaag.append(dict(sym=ps["sym"], naam=ps["naam"], pips=round(pips, 1), euro=round(euro, 2)))
        self.notify(f"🏁 {ps['sym']} dicht ({waarom}): {pips:+.0f} pips, {'+' if euro >= 0 else '−'}€{abs(euro):.2f}")

    def _opgeruimd(self):
        """Posities die de broker sloot (SL/TP geraakt)."""
        live = {p.ticket for p in (self.m.positions_get() or [])}
        for mk, ps in list(self.posities.items()):
            if ps["ticket"] not in live:
                self._afgesloten(mk, ps, "TP of SL geraakt")

    def _alles_plat(self, waarom):
        m = self.m
        live = {p.ticket: p for p in (m.positions_get() or [])}
        for mk, ps in list(self.posities.items()):
            p = live.get(ps["ticket"])
            if p is not None:
                tick = m.symbol_info_tick(ps["sym"])
                buy = ps["dir"] == 1
                m.order_send(dict(action=m.TRADE_ACTION_DEAL, symbol=ps["sym"], volume=p.volume, position=p.ticket,
                                  type=m.ORDER_TYPE_SELL if buy else m.ORDER_TYPE_BUY,
                                  price=tick.bid if buy else tick.ask, deviation=20, magic=self.magic,
                                  comment="H2D einde dag", type_filling=self.s.filling(m.symbol_info(ps["sym"]))))
            self._afgesloten(mk, ps, waarom)

    def _dagrapport(self):
        if not self.dagnr or not (self.vandaag or self.posities):
            return
        self._alles_plat("einde handelsdag")       # vangnet: niets blijft over de nacht open
        v = self.vandaag
        euro, pips = sum(t["euro"] for t in v), sum(t["pips"] for t in v)
        raak = sum(t["euro"] > 0 for t in v)
        regels = [f"📊 Dagrapport {self.dagnr}: {len(v)} daytrades, {raak} winst / {len(v) - raak} verlies",
                  f"Totaal: {pips:+.0f} pips, {'+' if euro >= 0 else '−'}€{abs(euro):.2f}"]
        regels += [f"• {t['sym']}: {t['pips']:+.0f} pips, €{t['euro']:+.2f} ({t['naam']})" for t in v]
        self.notify("\n".join(regels))

    def rapport(self):
        r = [f"📈 Daghandelaar: {self.n_vandaag}/{MAX_PER_DAG} trades vandaag, {len(self.posities)} open"]
        r += [f"• {ps['sym']} {'BUY' if ps['dir'] == 1 else 'SELL'} @ {ps['entry']:g} ({ps['naam']})"
              for ps in self.posities.values()]
        if self.vandaag:
            r.append(f"Vandaag gesloten: {sum(t['pips'] for t in self.vandaag):+.0f} pips, "
                     f"€{sum(t['euro'] for t in self.vandaag):+.2f}")
        return "\n".join(r)


def pipgrootte(markt, info):
    if markt in ("XAUUSD",):
        return 0.1
    if markt in ("XAGUSD", "WTI"):
        return 0.01
    if markt in ("SP500", "DOW", "NASDAQ", "DAX", "FTSE"):
        return 1.0
    return 0.01 if "JPY" in markt else 0.0001
