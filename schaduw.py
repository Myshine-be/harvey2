"""Harvey SCHADUW (20-12-2026): de forward test. Harvey draait al zijn strategieën live op alle markten, zonder geld,
en houdt bij hoe elke regel het VANAF NU doet. Wat zich live bewijst, wordt kandidaat om echt mee te traden.

Waarom: Mo wil strategieën "naar de toekomst toe" testen. Het verleden kan je bijschaven, de toekomst niet. Een regel
die vanaf de startdatum op echte, nieuwe koersen wint, is het sterkste bewijs dat er bestaat.

Hoe (zelfde code als de fabriek, dus wat de backtest doet, doet de schaduw ook):
  - Dagregels (research/fabriek.py, 62 regels) op 22 markten: forex, goud, zilver, olie, indexen.
  - Uurregels (research/toernooi.py, 239 regels) op goud, EURUSD, GBPUSD, USDJPY.
  - Na elke nieuwe gesloten bar: alle regels opnieuw simuleren op de laatste bars (dezelfde simulator, in Python).
    Alleen trades met een instap NA de startdatum tellen mee (de forward test).
  - Elke zondagavond: klassement naar Telegram. Kandidaat als een regel (dagregels: alle markten samen,
    uurregels: per markt) live >= 30 trades heeft met t >= 2,5 (strenge lat: honderden regels tegelijk).
  - 20-12-2026 (Mo: "hij moet zelf de beste kandidaat traden, zonder mijn toestemming"): een kandidaat gaat
    AUTOMATISCH echt traden op het DEMO-account (max 3 regels tegelijk, 0,5% risico per trade, max 10 posities).
    Live = backtest: dezelfde sim_py beslist instap, stop, doel en uitstap. Zakt de live t van een actieve regel
    onder 1, dan stopt Harvey ermee en sluit hij de posities van die regel. Echt geld blijft geblokkeerd (allow_live).
"""
import json
import math
import os
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

MARKTEN_D1 = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURJPY", "GBPJPY", "AUDJPY",
              "EURGBP", "EURCHF", "USDMXN", "USDNOK", "USDSEK", "USDZAR", "XAUUSD", "XAGUSD", "WTI", "SP500", "DAX", "DOW"]
MARKTEN_H1 = ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY"]
BROKER = {"SP500": "US500", "DAX": "DE40", "DOW": "US30", "NASDAQ": "USTEC", "FTSE": "UK100"}   # naam bij MetaQuotes-Demo (symbols.json)
BARS_D1, BARS_H1 = 1500, 3000
MIN_N, MIN_T = 30, 2.5
AUTO_TRADE = False    # 22-12-2026: Mo — Harvey is een DAGHANDELAAR (dag.py); de forward test meet alleen nog (leerdata)
MAX_ACTIEF = 6        # max aantal regels die tegelijk echt traden (22-12: 3 vooraf bewezen + 3 kandidaten)
RISICO = 0.005        # 0,5% van de equity per trade
MAX_POS = 10          # max open posities van de schaduw samen
DEGRADEER_T = 1.0     # live t van een actieve regel onder 1 -> stoppen
DEGRADEER_MIN_N = 10  # 22-12-2026: pas oordelen na 10 live trades (anders stopt een verse regel meteen op t=0)
# 22-12-2026 (Mo: "waarom trade hij niks?"): tweede, snellere bewijsweg — al sterk in de backtest (t >= 3 op alle
# geschiedenis vóór de start) én na de start >= 10 trades met positief gemiddelde.
SNEL_N, SNEL_BT_T = 10, 3.0
# Vooraf bewezen op ongeziene data (research/rsi2_indexen.py: 181 trades 2013-2026, t 2,64): trade meteen op demo.
VOORAF_BEWEZEN = [("D1", "connors_rsi2_sl4_ma5", m) for m in ("SP500", "DOW", "DAX")]


def sim_py(o, h, l, c, spr, atr, s, x, sl, tp, hold, opp, open_out=None):
    """Python-versie van research/sim.c (getest: identieke trades). Geeft lijst (i_in, i_uit, dir, R).
    open_out (lijst): krijgt de positie die op het einde nog open is: (i_in, dir, stop, doel) — voor live traden."""
    out, pos, ib, e, stop, doel, risk = [], 0, 0, 0.0, 0.0, 0.0, 0.0
    n = len(c)
    for i in range(n - 1):
        if pos:
            hi, lo = (h[i], l[i]) if pos == 1 else (h[i] + spr[i], l[i] + spr[i])
            px = None
            if i >= ib:
                if (pos == 1 and lo <= stop) or (pos == -1 and hi >= stop):
                    px = stop - pos * spr[i]
                elif tp > 0 and ((pos == 1 and hi >= doel) or (pos == -1 and lo <= doel)):
                    px = doel
            if px is None and (x[i] == 1 or (opp and s[i] == -pos) or i - ib + 1 >= hold):
                px = o[i + 1] + (spr[i + 1] if pos == -1 else 0)
            if px is not None:
                d = pos
                out.append((ib, i, d, d * (px - e) / risk))
                pos = 0
                if not (opp and s[i] == -d):
                    continue
        if not pos and s[i] != 0 and atr[i] > 0:
            pos, ib = int(s[i]), i + 1
            e = o[i + 1] + (spr[i + 1] if pos == 1 else 0)
            risk = sl * atr[i]
            stop, doel = e - pos * risk, e + pos * tp * atr[i]
    if open_out is not None and pos:
        open_out.append((ib, pos, stop, doel if tp > 0 else 0.0))
    return out


def simuleer(df, regels_fn, ind_fn):
    """Alle regels op één markt -> DataFrame trades (naam, t_in, t_uit, dir, R). Gebruikt sim.c als die er is."""
    ind = ind_fn(df)
    lib = regels_fn(df, ind)
    arr = [df[k].values.astype(float) for k in ("open", "high", "low", "close")]
    spr = df.spread.values * 0.01
    atr = ind.atr.fillna(0).values
    rows = []
    for naam, s, x, sl, tp, hold, opp in lib:
        for ib, iu, d, R in sim_py(*arr, spr, atr, s, x, sl, tp, hold, opp):
            rows.append((naam, df.index[ib], df.index[iu], d, R))
    return pd.DataFrame(rows, columns=["naam", "t_in", "t_uit", "dir", "R"])


def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / x.std(ddof=1) * math.sqrt(len(x))) if len(x) > 2 and x.std(ddof=1) > 0 else 0.0


def klassement(trades, start, groep):
    """trades: alle gesimuleerde trades. Alleen instap na `start` telt. groep = kolommen om per te tellen."""
    f = trades[(trades.t_in >= start)]
    if f.empty:
        return pd.DataFrame(columns=groep + ["n", "gem", "t", "som"])
    g = f.groupby(groep).R
    k = pd.DataFrame({"n": g.count(), "gem": g.mean(), "som": g.sum()})
    k["t"] = g.apply(tstat)
    return k.reset_index().sort_values(["t", "som"], ascending=False)


class Schaduw:
    """Live forward test. mt5 = MetaTrader5-module; notify = Telegram-melding; map_ = Harvey-map (voor de stand)."""

    def __init__(self, mt5, notify, map_, log=print, start=None, magic=202630, filling=None):
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "research"))  # naast schaduw.py, los van map_
        import fabriek
        import toernooi
        self.F, self.T = fabriek, toernooi
        self.mt5, self.notify, self.map, self.log = mt5, notify, map_, log
        self.pad = os.path.join(map_, "schaduw_stand.json")
        st = {}
        try:
            with open(self.pad, encoding="utf-8") as f:
                st = json.load(f)
        except (OSError, ValueError):
            pass
        self.start = pd.Timestamp(st.get("start") or start or datetime.now(timezone.utc).replace(tzinfo=None))
        self.laatst = st.get("laatst", {})           # tf -> laatste verwerkte bartijd
        self.gemeld = set(st.get("gemeld", []))      # kandidaten al gemeld
        self.week = st.get("week")                   # laatste weekrapport
        self.actief = st.get("actief", {})           # 20-12-2026: regels die zelf traden: sleutel -> {tf, naam, markt}
        self.posities = st.get("posities", {})       # "sleutel|markt" -> {ticket, sym, dir, bar, ...}
        self.magic, self.filling = magic, filling or (lambda info: 1)
        self.gestopt = set(st.get("gestopt", []))   # 22-12: regels die Harvey zelf stopte — niet opnieuw activeren
        for tf, naam, mk in (VOORAF_BEWEZEN if AUTO_TRADE else []):
            sleutel = f"{tf}:{naam}:{mk}"
            if sleutel not in self.actief and sleutel not in self.gestopt:
                self.actief[sleutel] = dict(tf=tf, naam=naam, markt=mk, sinds=datetime.now(timezone.utc).isoformat()[:16],
                                            route="vooraf bewezen")
                notify(f"🤖 Harvey trade vanaf nu ZELF (demo): {naam} op {BROKER.get(mk, mk)}\n"
                       f"Vooraf bewezen op 2013-2026 (181 trades, t 2,64). {RISICO * 100:g}% risico per trade, "
                       f"noodstop 4 ATR. Stopt vanzelf als hij live slecht doet (t < {DEGRADEER_T:g} na "
                       f"{DEGRADEER_MIN_N} trades).")
        self.trades = {"D1": pd.DataFrame(), "H1": pd.DataFrame()}
        self.fout = {}

    # ---------- data
    def _bars(self, markt, tf, count, start=1):
        m = self.mt5
        sym = BROKER.get(markt, markt)
        m.symbol_select(sym, True)
        r = m.copy_rates_from_pos(sym, m.TIMEFRAME_D1 if tf == "D1" else m.TIMEFRAME_H1, start, count)
        if r is None or len(r) < 300:
            return None, None
        df = pd.DataFrame({k: r[k] for k in ("open", "high", "low", "close")},
                          index=pd.to_datetime(np.asarray(r["time"]), unit="s"))
        info = m.symbol_info(sym)
        point = getattr(info, "point", 0.01) or 0.01
        kost = max(2 * float(np.median(r["spread"])) * point, self.F.ondergrens(markt, point))
        df["spread"] = kost / 0.01
        return df, info

    def ververs(self, tf):
        markten = MARKTEN_D1 if tf == "D1" else MARKTEN_H1
        regels = self.F.regels if tf == "D1" else self.T.bibliotheek
        ind_fn = self.T.indicatoren
        alles, laatste = [], None
        for mk in markten:
            try:
                df, info = self._bars(mk, tf, BARS_D1 if tf == "D1" else BARS_H1)
                if df is None:
                    self.fout[mk] = "geen koersen"
                    continue
                tr = simuleer(df, regels, ind_fn)
                if tf == "D1" and getattr(info, "swap_mode", 0) == 1 and len(tr):
                    ind = ind_fn(df)
                    atr = ind.atr.reindex(tr.t_in).values
                    slr = tr.naam.str.extract(r"_sl([\d.]+)")[0].astype(float).values
                    nachten = (tr.t_uit - tr.t_in).dt.days.values + 1
                    swap = np.where(tr.dir.values == 1, info.swap_long, info.swap_short) * info.point * nachten
                    tr["R"] = tr.R + np.nan_to_num(swap / (slr * atr))
                tr["markt"] = mk
                alles.append(tr)
                laatste = max(laatste or df.index[-1], df.index[-1])
            except Exception as e:  # noqa: BLE001 — één markt mag de rest niet stilleggen
                self.fout[mk] = f"{type(e).__name__}: {e}"
        if alles:
            self.trades[tf] = pd.concat(alles, ignore_index=True)
        return laatste

    # ---------- elke beheerronde
    def tick(self, nu=None):
        nu = nu or time.time()
        for tf, sym in (("H1", "XAUUSD"), ("D1", "EURUSD")):
            m = self.mt5
            r = m.copy_rates_from_pos(sym, m.TIMEFRAME_D1 if tf == "D1" else m.TIMEFRAME_H1, 1, 1)
            if r is None or not len(r):
                continue
            bt = int(r[-1]["time"])
            if self.laatst.get(tf) == bt and not self.trades[tf].empty:
                continue
            t0 = time.time()
            self.ververs(tf)
            self.laatst[tf] = bt
            self.log(f"schaduw {tf}: {len(self.trades[tf]):,} gesimuleerde trades ververst in {time.time() - t0:.1f} s, "
                     f"{self.forward_n(tf)} forward-trades sinds {self.start:%d-%m-%Y}")
            self._kandidaten()
            if AUTO_TRADE:
                self.handel(tf)
            self._bewaar()
        dt = datetime.fromtimestamp(nu, timezone.utc)
        week = dt.strftime("%G-%V")
        if dt.weekday() == 6 and dt.hour >= 18 and self.week != week:
            self.week = week
            self.notify(self.rapport())
            self._bewaar()

    def forward_n(self, tf):
        t = self.trades[tf]
        return 0 if t.empty else int((t.t_in >= self.start).sum())

    def _kl(self, tf, groep=None):
        t = self.trades[tf]
        if t.empty:
            return pd.DataFrame()
        groep = groep or (["naam"] if tf == "D1" else ["naam", "markt"])
        k = klassement(t, self.start, groep)
        # 22-12-2026: backtest-t van dezelfde groep op alle geschiedenis vóór de start (voor de snelle bewijsweg)
        bt = t[t.t_in < self.start]
        if len(k) and len(bt):
            k = k.merge(bt.groupby(groep).R.apply(tstat).rename("bt_t").reset_index(), on=groep, how="left")
        if len(k) and "bt_t" not in k:
            k["bt_t"] = 0.0
        return k.sort_values(["t", "som"], ascending=False) if len(k) else k

    def _kandidaten(self):
        for tf in ("D1", "H1"):
            k = self._kl(tf)
            if k.empty:
                continue
            # 20-12-2026: actieve regel live verslechterd -> stoppen (en zijn posities sluiten)
            k_mk = self._kl(tf, ["naam", "markt"]) if tf == "D1" else k
            for sleutel, a in list(self.actief.items()):
                if a["tf"] != tf:
                    continue
                kk = k_mk if a.get("markt") else k
                rij = kk[(kk.naam == a["naam"]) & ((kk.markt == a["markt"]) if a.get("markt") else True)]
                n_nu = int(rij.n.iloc[0]) if len(rij) else 0
                t_nu = float(rij.t.iloc[0]) if len(rij) else 0.0
                if n_nu >= DEGRADEER_MIN_N and t_nu < DEGRADEER_T:
                    self._stop_regel(sleutel, f"live t zakte naar {t_nu:.1f} na {n_nu} trades")
            streng = (k.n >= MIN_N) & (k.t >= MIN_T)
            snel = (k.n >= SNEL_N) & (k.gem > 0) & (k.bt_t.fillna(0) >= SNEL_BT_T)
            for _, r in k[streng | snel].iterrows():
                sleutel = f"{tf}:{r['naam']}" + (f":{r['markt']}" if "markt" in r else "")
                if sleutel in self.gemeld:
                    continue
                self.gemeld.add(sleutel)
                route = "streng" if (r.n >= MIN_N and r.t >= MIN_T) else f"snel: backtest t={r.bt_t:.1f}"
                txt = (f"🎓 Kandidaat uit de forward test ({route})!\n{sleutel.split(':', 1)[1]}\n"
                       f"Live sinds {self.start:%d-%m}: {int(r.n)} trades, gem {r.gem:+.2f}R, t={r.t:.1f}, "
                       f"som {r.som:+.1f}R")
                if AUTO_TRADE and len(self.actief) < MAX_ACTIEF:
                    self.actief[sleutel] = dict(tf=tf, naam=r["naam"], markt=r.get("markt") if "markt" in r else None,
                                                sinds=datetime.now(timezone.utc).isoformat()[:16])
                    txt += (f"\n🤖 Harvey trade deze regel vanaf nu ZELF op demo ({RISICO * 100:g}% risico per trade). "
                            f"Zakt de live t onder {DEGRADEER_T:g}, dan stopt hij ermee.")
                else:
                    txt += f"\n(Al {MAX_ACTIEF} regels actief: deze wacht op een vrije plaats.)"
                self.notify(txt)

    # ---------- 20-12-2026: zelf traden met de actieve regels (DEMO)
    def handel(self, tf):
        act = [(k, a) for k, a in self.actief.items() if a["tf"] == tf]
        live = {p.ticket: p for p in (self.mt5.positions_get() or [])}
        # posities die de broker sloot (stop/doel) of van een gestopte regel: opruimen
        for pk, ps in list(self.posities.items()):
            if ps["ticket"] not in live:
                self._meld_dicht(pk, ps, "stop/doel geraakt")
        if not act:
            return
        regels_fn = self.F.regels if tf == "D1" else self.T.bibliotheek
        for sleutel, a in act:
            for mk in ([a["markt"]] if a.get("markt") else (MARKTEN_D1 if tf == "D1" else MARKTEN_H1)):
                try:
                    self._handel_een(sleutel, a["naam"], mk, tf, regels_fn, live)
                except Exception as e:  # noqa: BLE001 — één markt mag de rest niet stilleggen
                    self.log(f"schaduw handel {sleutel} {mk}: {type(e).__name__}: {e}")

    def _handel_een(self, sleutel, naam, mk, tf, regels_fn, live):
        df, info = self._bars(mk, tf, BARS_D1 if tf == "D1" else BARS_H1, start=0)  # incl. de net geopende bar
        if df is None:
            return
        ind = self.T.indicatoren(df)
        r = next((x for x in regels_fn(df, ind) if x[0] == naam), None)
        if r is None:
            return
        _, s, x, sl, tp, hold, opp = r
        arr = [df[k].values.astype(float) for k in ("open", "high", "low", "close")]
        open_ = []
        sim_py(*arr, df.spread.values * 0.01, ind.atr.fillna(0).values, s, x, sl, tp, hold, opp, open_out=open_)
        want = open_[0] if open_ else None
        pk = f"{sleutel}|{mk}"
        heb = self.posities.get(pk)
        if heb and (want is None or want[1] != heb["dir"] or str(df.index[want[0]]) != heb["bar"]):
            self._sluit(pk, heb, live.get(heb["ticket"]), "de regel zegt: uit")
            heb = None
        if want and not heb and want[0] == len(df) - 1:  # verse instap op de nieuwe bar (zoals de backtest)
            self._open(pk, naam, mk, want, df, info)

    def _open(self, pk, naam, mk, want, df, info):
        m = self.mt5
        if len(self.posities) >= MAX_POS:
            self.log(f"schaduw: {pk} overgeslagen (al {MAX_POS} posities open)")
            return
        sym = BROKER.get(mk, mk)
        tick = m.symbol_info_tick(sym)
        _, d, stop, doel = want
        price = tick.ask if d == 1 else tick.bid
        if d * (price - stop) <= 0 or (doel and d * (doel - price) <= 0):
            self.log(f"schaduw: {pk} overgeslagen (prijs {price} al voorbij stop/doel)")
            return
        dist = abs(price - stop)
        ts = getattr(info, "trade_tick_size", 0) or getattr(info, "point", 0.01)
        tv = getattr(info, "trade_tick_value", 0) or 0
        per_lot = dist / ts * tv if tv else dist * (getattr(info, "trade_contract_size", 100) or 100)
        eq = getattr(m.account_info(), "equity", 0) or 0
        vmin = getattr(info, "volume_min", 0.01) or 0.01
        vstep = getattr(info, "volume_step", 0.01) or 0.01
        vmax = getattr(info, "volume_max", 100.0) or 100.0
        lots = math.floor(RISICO * eq / per_lot / vstep) * vstep if per_lot > 0 else 0
        if lots < vmin:
            if vmin * per_lot > 2 * RISICO * eq:
                self.log(f"schaduw: {pk} ZIT UIT (kleinste lot riskeert {vmin * per_lot:.0f}, >{2 * RISICO * 100:g}%)")
                return
            lots = vmin
        lots = round(min(lots, vmax), 2)
        digits = getattr(info, "digits", 5)
        req = dict(action=m.TRADE_ACTION_DEAL, symbol=sym, volume=lots,
                   type=m.ORDER_TYPE_BUY if d == 1 else m.ORDER_TYPE_SELL, price=price,
                   sl=round(stop, digits), tp=round(doel, digits) if doel else 0.0, deviation=20,
                   magic=self.magic, comment=f"H2S {naam}"[:31], type_time=m.ORDER_TIME_GTC,
                   type_filling=self.filling(info))
        res = m.order_send(req)
        if res is None or res.retcode != m.TRADE_RETCODE_DONE:
            code = res.retcode if res else None
            self.log(f"schaduw: order {pk} mislukt ({code})")
            if code == 10027 and not getattr(self, "_algo_gemeld", False):
                self._algo_gemeld = True
                self.notify("⛔ MT5 weigert de order: **Algo Trading staat UIT**. Klik in MT5 op 'Algo Trading'.")
            return
        self.posities[pk] = dict(ticket=res.order, sym=sym, dir=d, bar=str(df.index[want[0]]), lots=lots,
                                 entry=res.price, sl=stop, tp=doel, naam=naam)
        self.notify(f"{'🟢 BUY' if d == 1 else '🔴 SELL'} {sym} — Harvey trade ZELF (demo)\nRegel: {naam}\n"
                    f"Instap {res.price:g}, SL {stop:.{digits}f}" + (f", TP {doel:.{digits}f}" if doel else "")
                    + f"\n{lots:g} lot — risico ≈ {RISICO * 100:g}% van de equity")

    def _winst(self, ticket):
        deals = self.mt5.history_deals_get(position=ticket) or []
        return sum(getattr(h, "profit", 0) + getattr(h, "swap", 0) + getattr(h, "commission", 0) for h in deals)

    def _meld_dicht(self, pk, ps, waarom):
        self.posities.pop(pk, None)
        w = self._winst(ps["ticket"])
        self.notify(f"🏁 {ps['sym']} gesloten ({waarom}): {'+' if w >= 0 else '−'}€{abs(w):.2f}\nRegel: {ps['naam']}")

    def _sluit(self, pk, ps, p, waarom):
        m = self.mt5
        if p is not None:
            tick = m.symbol_info_tick(ps["sym"])
            buy = ps["dir"] == 1
            m.order_send(dict(action=m.TRADE_ACTION_DEAL, symbol=ps["sym"], volume=p.volume, position=p.ticket,
                              type=m.ORDER_TYPE_SELL if buy else m.ORDER_TYPE_BUY, price=tick.bid if buy else tick.ask,
                              deviation=20, magic=self.magic, comment="H2S uit",
                              type_filling=self.filling(m.symbol_info(ps["sym"]))))
        self._meld_dicht(pk, ps, waarom)

    def _stop_regel(self, sleutel, waarom):
        self.actief.pop(sleutel, None)
        self.gestopt.add(sleutel)
        live = {p.ticket: p for p in (self.mt5.positions_get() or [])}
        for pk, ps in list(self.posities.items()):
            if pk.startswith(sleutel + "|"):
                self._sluit(pk, ps, live.get(ps["ticket"]), "regel gestopt")
        self.notify(f"🛑 Harvey stopt met regel {sleutel.split(':', 1)[1]} ({waarom}).")

    def rapport(self, top=5):
        dagen = (pd.Timestamp.now(tz="UTC").tz_localize(None) - self.start).days
        regels = [f"🔭 Harvey forward test — dag {dagen} (sinds {self.start:%d-%m-%Y})"]
        for tf, titel in (("D1", "Dagregels (22 markten)"), ("H1", "Uurregels (goud + 3 forex)")):
            k = self._kl(tf)
            regels.append(f"\n{titel}: {self.forward_n(tf)} trades")
            if k.empty:
                regels.append("  nog geen afgesloten forward-trades")
                continue
            for _, r in k.head(top).iterrows():
                naam = r["naam"] + (f" @ {r['markt']}" if "markt" in r else "")
                regels.append(f"  {naam}: {int(r.n)} tr, {r.gem:+.2f}R, t {r.t:.1f}")
        regels.append(f"\nKandidaat: >= {MIN_N} trades en t >= {MIN_T}. Tot nu: {len(self.gemeld)}.")
        if self.actief:
            regels.append("🤖 Harvey trade zelf (demo): " + ", ".join(k.split(":", 1)[1] for k in self.actief)
                          + f" — {len(self.posities)} posities open")
        else:
            regels.append("🤖 Nog geen regel bewezen: Harvey trade pas zelf zodra er een kandidaat is.")
        if self.fout:
            regels.append("⚠️ Geen koersen voor: " + ", ".join(sorted(self.fout)))
        return "\n".join(regels)

    def _bewaar(self):
        tmp = self.pad + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dict(start=self.start.isoformat(), laatst=self.laatst, gemeld=sorted(self.gemeld),
                           week=self.week, actief=self.actief, posities=self.posities, gestopt=sorted(self.gestopt)), f)
        os.replace(tmp, self.pad)
