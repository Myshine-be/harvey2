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
# 30-12-2026: live naast de backtest leggen (per regel+markt; te weinig trades = nog geen oordeel)
VGL_N, VGL_AFWIJK, VGL_EEN = 5, 1 / 3, 1.0   # na 5 trades > 1/3 slechter, of één trade > 1R slechter -> pauze
VGL_WACHT = 48                               # uurbars wachten tot de backtest dezelfde trade ook sloot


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

    def __init__(self, sch, log=print, gepauzeerd=lambda: False):
        self.s, self.m, self.log = sch, sch.mt5, log
        self.gepauzeerd = gepauzeerd              # /pauze op Telegram
        self.boek_pad = os.path.join(sch.map, "beslissingen.jsonl")
        self.trechter, self.keuzes = {}, []       # beslissingslogboek van de laatste scan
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
        self.wacht_vgl = st.get("wacht_vgl", [])  # gesloten trades die nog naast de backtest moeten
        self.vgl = st.get("vgl", {})              # "regel|markt" -> [[live R, backtest R], ...]
        self.pauze = st.get("pauze", {})          # "regel|markt" -> reden
        self.scan_txt = st.get("scan_txt", "")    # laatste scan in gewone taal (/waarom)

    def _bewaar(self):
        tmp = self.pad + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dict(laatst=self.laatst, dagnr=self.dagnr, n_vandaag=self.n_vandaag, eq_start=self.eq_start,
                           posities=self.posities, vandaag=self.vandaag, wacht_vgl=self.wacht_vgl, vgl=self.vgl,
                           pauze=self.pauze, scan_txt=self.scan_txt), f)
        os.replace(tmp, self.pad)

    def _boek(self, soort, **kw):
        """Beslissingslogboek: één JSON-regel per gebeurtenis, met wat Harvey op dat moment zag."""
        try:
            with open(self.boek_pad, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(t=datetime.now(timezone.utc).isoformat()[:19], bar=self.laatst, soort=soort, **kw),
                                   default=float, ensure_ascii=False) + "\n")
        except (OSError, TypeError, ValueError) as e:
            self.log(f"beslissingslogboek: {type(e).__name__}: {e}")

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
        self._vergelijk()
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
        from auditor import toegelaten
        T = self.s.T
        kand = []
        mag = toegelaten()
        self.trechter = {}
        for mk in MARKTEN:
            tel = self.trechter[mk] = dict(signaal=0, niet_gekeurd=0, gepauzeerd=0, bezig=0, te_weinig=0, zwak=0, kans=0)
            try:
                df, info = self.s._bars(mk, "H1", BARS, start=0)   # incl. de net geopende bar
                if df is None:
                    tel["fout"] = "geen koersen"
                    continue
                if self.laatst and int(df.index[-1].timestamp()) != self.laatst:   # oude koers = markt dicht
                    tel["fout"] = "markt dicht of koers loopt achter"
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
                    tel["signaal"] += 1
                    if not mag(naam, mk):                           # nieuwe regel: eerst langs de auditor
                        tel["niet_gekeurd"] += 1
                        continue
                    if f"{naam}|{mk}" in self.pauze:
                        tel["gepauzeerd"] += 1
                        continue
                    open_ = []
                    tr = sim_dag(*arr, spr, atr, s, sl, tp, uur, dag, open_out=open_)
                    if not open_ or open_[0][0] != k:
                        tel["bezig"] += 1                           # regel zit al in een trade of buiten het venster
                        continue
                    R = np.array([t[3] for t in tr])
                    if len(R) < MIN_N:
                        tel["te_weinig"] += 1
                        continue
                    gem, t = float(R.mean()), tstat(R)
                    if gem < MIN_GEM or t < MIN_T:
                        tel["zwak"] += 1
                        if t > tel.get("beste", dict(t=-99))["t"]:
                            tel["beste"] = dict(naam=naam, gem=round(gem, 3), t=round(t, 2), n=len(R))
                        continue
                    tel["kans"] += 1
                    _, d, stop, doel = open_[0]
                    kand.append(dict(markt=mk, naam=naam, dir=d, stop=stop, doel=doel, gem=gem, t=t, n=len(R),
                                     winst=float((R > 0).mean()), df=df, info=info, k=k,
                                     kost=float(spr[k])))
            except Exception as e:  # noqa: BLE001 — één markt mag de rest niet stilleggen
                self.log(f"dag scan {mk}: {type(e).__name__}: {e}")
                tel["fout"] = f"{type(e).__name__}: {e}"
        kand.sort(key=lambda c: (c["gem"], c["t"]), reverse=True)
        return kand

    def _scan(self):
        self.keuzes = []
        if self.gepauzeerd():
            self.scan_txt = "⏸ Pauze staat aan (/hervat): Harvey zoekt geen nieuwe daytrades."
            self._boek("scan", overgeslagen="pauze")
            return
        eq = getattr(self.m.account_info(), "equity", 0) or 0
        if self.eq_start and eq < self.eq_start * (1 - DAGSTOP):
            if not getattr(self, "_stop_gemeld", None) == self.dagnr:
                self._stop_gemeld = self.dagnr
                self.notify(f"🛑 Dagverliesstop: -{DAGSTOP * 100:g}% vandaag. Harvey opent vandaag niets meer.")
            self.scan_txt = f"🛑 Dagverliesstop (-{DAGSTOP * 100:g}%): vandaag geen nieuwe trades."
            self._boek("scan", overgeslagen="dagstop", equity=eq)
            return
        kand = self.kandidaten()
        gekozen = 0
        for c in kand:
            if len(self.posities) >= MAX_OPEN or self.n_vandaag >= MAX_PER_DAG:
                self._keuze(c, "maximum aantal trades bereikt")
                continue
            if c["markt"] in self.posities:
                self._keuze(c, "al een trade open op deze markt")
                continue
            if self._open(c):
                gekozen += 1
        self.log(f"dag scan: {len(kand)} kansen, {gekozen} geopend, {len(self.posities)} open, "
                 f"{self.n_vandaag}/{MAX_PER_DAG} vandaag")
        self.scan_txt = self._scan_tekst()
        self._boek("scan", equity=eq, trechter=self.trechter, keuzes=self.keuzes)

    def _keuze(self, c, besluit, **kw):
        """Onthoudt per kans wat Harvey besliste en waarom. Geeft altijd False (= niet geopend)."""
        self.keuzes.append(dict(markt=c["markt"], regel=c["naam"], richting=c["dir"], gem=round(c["gem"], 3),
                                t=round(c["t"], 2), n=c["n"], stop=c["stop"], doel=c["doel"], besluit=besluit, **kw))
        return False

    def _scan_tekst(self):
        tr = self.trechter
        som = lambda k: sum(v[k] for v in tr.values())  # noqa: E731
        nu = datetime.fromtimestamp(self.laatst, timezone.utc) if self.laatst else None
        r = [f"🔎 Laatste scan{f' (bar {nu:%d-%m %H}:00 servertijd)' if nu else ''}: {len(tr)} markten, "
             f"{som('signaal')} signalen, {som('kans')} goed genoeg"]
        for lbl, k in (("al in een trade of buiten de uren", "bezig"), (f"minder dan {MIN_N} eerdere trades", "te_weinig"),
                       ("de laatste maanden niet winstgevend genoeg", "zwak"), ("gepauzeerd: live slechter dan backtest", "gepauzeerd"),
                       ("nieuwe regel, nog niet door de auditor", "niet_gekeurd")):
            if som(k):
                r.append(f"• {som(k)}× afgewezen: {lbl}")
        dicht = [mk for mk, v in tr.items() if v.get("fout")]
        if dicht:
            r.append("• Niet bekeken: " + ", ".join(f"{x} ({tr[x]['fout']})" for x in dicht))
        b = max(((v["beste"], mk) for mk, v in tr.items() if "beste" in v), key=lambda x: x[0]["t"], default=None)
        if b and not som("kans"):
            r.append(f"Dichtst erbij: {b[1]}, {b[0]['naam']}: {b[0]['gem']:+.2f}R per trade, t={b[0]['t']:.1f} (nodig: {MIN_T:g})")
        r += [f"→ {k['markt']} {'BUY' if k['richting'] == 1 else 'SELL'} ({k['regel']}): {k['besluit']}" for k in self.keuzes[:8]]
        return "\n".join(r)

    # ---------------------------------------------------------------- orders
    def _open(self, c):
        m = self.m
        sym = self.s_broker(c["markt"])
        info, d = c["info"], c["dir"]
        tick = m.symbol_info_tick(sym)
        if tick is None or not tick.bid or not tick.ask:
            return self._keuze(c, "geen actuele prijs")
        price = tick.ask if d == 1 else tick.bid
        spread = tick.ask - tick.bid
        if spread > c["kost"] * (1 + 1e-6):         # 30-12-2026: duurder dan de backtest rekende = geen voordeel meer
            return self._keuze(c, "spread te groot", spread=spread, gerekend=c["kost"])
        stop, doel = c["stop"], c["doel"]
        if d * (price - stop) <= 0 or d * (doel - price) <= 0:
            return self._keuze(c, "prijs al voorbij SL of TP", prijs=price)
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
                return self._keuze(c, "kleinste lot is te groot voor het risico", risico=vmin * per_lot)
            lots = vmin
        lots = round(min(lots, getattr(info, "volume_max", 100.0) or 100.0), 2)
        digits = getattr(info, "digits", 5)
        res = m.order_send(dict(action=m.TRADE_ACTION_DEAL, symbol=sym, volume=lots,
                                type=m.ORDER_TYPE_BUY if d == 1 else m.ORDER_TYPE_SELL, price=price,
                                sl=round(stop, digits), tp=round(doel, digits), deviation=20, magic=self.magic,
                                comment=f"H2D {c['naam']}"[:25], type_time=m.ORDER_TIME_GTC,
                                type_filling=self.s.filling(info)))
        if res is None or res.retcode != m.TRADE_RETCODE_DONE:
            fout = res.retcode if res else m.last_error()   # 24-12: None zonder reden -> nu altijd de reden erbij
            self.log(f"dag order {sym} mislukt ({fout})")
            return self._keuze(c, f"order geweigerd door MT5 ({fout})", prijs=price, lots=lots)
        self._keuze(c, "GEOPEND", prijs=res.price, lots=lots, spread=spread, ticket=res.order)
        pip = pipgrootte(c["markt"], info)
        self.posities[c["markt"]] = dict(ticket=res.order, sym=sym, dir=d, entry=res.price, sl=stop, tp=doel,
                                         naam=c["naam"], dag=self.dagnr, gem=c["gem"], pip=pip, lots=lots,
                                         bar=int(c["df"].index[c["k"]].timestamp()), sl0=stop)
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
        if ps.get("bar") and ps["entry"] != ps["sl0"]:
            live = pips * ps["pip"] / abs(ps["entry"] - ps["sl0"])
            self.wacht_vgl.append(dict(markt=mk, naam=ps["naam"], bar=ps["bar"], live=round(live, 3)))
            self._boek("gesloten", markt=mk, regel=ps["naam"], waarom=waarom, live_R=live, euro=euro, pips=pips)
        self.notify(f"🏁 {ps['sym']} dicht ({waarom}): {pips:+.0f} pips, {'+' if euro >= 0 else '−'}€{abs(euro):.2f}")

    # ---------------------------------------------------------------- live naast de backtest
    def _vergelijk(self):
        """Zoekt elke gesloten trade terug in de backtest van dezelfde regel op dezelfde uren."""
        over = []
        for w in self.wacht_vgl:
            sim = None
            try:
                df, _ = self.s._bars(w["markt"], "H1", BARS, start=0)
                if df is not None:
                    ind = self.s.T.indicatoren(df)
                    r = next((x for x in self.s.T.bibliotheek(df, ind) if x[0] == w["naam"]), None)
                    if r:
                        tr = sim_dag(*[df[x].values.astype(float) for x in ("open", "high", "low", "close")],
                                     df.spread.values * 0.01, ind.atr.fillna(0).values, r[1], r[3], r[4],
                                     df.index.hour.values, df.index.date)
                        sim = next((x[3] for x in tr if int(df.index[x[0]].timestamp()) == w["bar"]), None)
            except Exception as e:  # noqa: BLE001
                self.log(f"vergelijk {w['markt']}: {type(e).__name__}: {e}")
            if sim is None:
                w["n"] = w.get("n", 0) + 1
                if w["n"] < VGL_WACHT:
                    over.append(w)
                else:
                    self._boek("vergelijk", **w, uitkomst="niet teruggevonden in de backtest")
                continue
            self._oordeel(w, float(sim))
        self.wacht_vgl = over

    def _oordeel(self, w, sim):
        sleutel = f"{w['naam']}|{w['markt']}"
        rij = self.vgl.setdefault(sleutel, [])
        rij.append([w["live"], round(sim, 3)])
        live, bt = np.array(rij, float).T
        tekort = float(bt.mean() - live.mean())     # alleen SLECHTER dan de backtest telt
        reden = None
        if sim - w["live"] > VGL_EEN:
            reden = f"één trade {sim - w['live']:.1f}R slechter dan de backtest"
        elif len(rij) >= VGL_N and tekort > VGL_AFWIJK * float(np.abs(bt).mean()):
            reden = f"na {len(rij)} trades gemiddeld {tekort:.2f}R slechter dan de backtest"
        self._boek("vergelijk", markt=w["markt"], regel=w["naam"], live_R=w["live"], backtest_R=sim, pauze=reden)
        self.log(f"vergelijk {sleutel}: live {w['live']:+.2f}R, backtest {sim:+.2f}R" + (f" -> PAUZE ({reden})" if reden else ""))
        if reden and sleutel not in self.pauze:
            self.pauze[sleutel] = reden
            self.notify(f"⏸ Strategie gepauzeerd: {w['naam']} op {w['markt']}\nReden: {reden}.\n"
                        "Harvey handelt verder met de rest.")

    def _opgeruimd(self):
        """Posities die de broker sloot (SL/TP geraakt)."""
        pos = self.m.positions_get()
        if pos is None:                             # 30-12-2026: MT5 antwoordt niet != posities gesloten
            return
        live = {p.ticket for p in pos}
        for mk, ps in list(self.posities.items()):
            if ps["ticket"] not in live:
                self._afgesloten(mk, ps, "TP of SL geraakt")

    def _alles_plat(self, waarom):
        m = self.m
        pos = m.positions_get()
        if pos is None:
            self.log("sluiten uitgesteld: MT5 antwoordt niet")
            return
        live = {p.ticket: p for p in pos}
        for mk, ps in list(self.posities.items()):
            p = live.get(ps["ticket"])
            if p is not None:
                tick = m.symbol_info_tick(ps["sym"])
                buy = ps["dir"] == 1
                res = m.order_send(dict(action=m.TRADE_ACTION_DEAL, symbol=ps["sym"], volume=p.volume, position=p.ticket,
                                  type=m.ORDER_TYPE_SELL if buy else m.ORDER_TYPE_BUY,
                                  price=tick.bid if buy else tick.ask, deviation=20, magic=self.magic,
                                  comment="H2D einde dag", type_filling=self.s.filling(m.symbol_info(ps["sym"]))))
                if res is None or res.retcode != m.TRADE_RETCODE_DONE:   # niet dicht = niet als dicht boeken
                    fout = res.retcode if res else m.last_error()
                    self.log(f"sluiten {ps['sym']} mislukt ({fout})")
                    if not ps.get("sluit_gemeld"):
                        ps["sluit_gemeld"] = True
                        self.notify(f"❗ {ps['sym']} kon niet gesloten worden ({fout}). De trade staat nog open, met SL en "
                                    "TP. Harvey probeert het bij elke nieuwe uurbar opnieuw.")
                    continue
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
        n = sum(len(v) for v in self.vgl.values())
        if n:
            alle = np.array([x for v in self.vgl.values() for x in v], float)
            r.append(f"Live naast backtest ({n} trades): {alle[:, 0].mean():+.2f}R tegenover {alle[:, 1].mean():+.2f}R")
        r += [f"⏸ {k.replace('|', ' op ')}: {v}" for k, v in self.pauze.items()]
        return "\n".join(r)

    def waarom(self):
        return self.scan_txt or "🔎 Nog geen scan gedaan sinds de start. Harvey scant elk uur tijdens de handelsuren."


def pipgrootte(markt, info):
    if markt in ("XAUUSD",):
        return 0.1
    if markt in ("XAGUSD", "WTI"):
        return 0.01
    if markt in ("SP500", "DOW", "NASDAQ", "DAX", "FTSE"):
        return 1.0
    return 0.01 if "JPY" in markt else 0.0001
