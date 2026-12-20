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
  - Harvey plaatst in schaduw GEEN orders. Een kandidaat gaat pas echt traden als Mo ja zegt.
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
BROKER = {"SP500": "US500", "DAX": "DE40", "DOW": "US30"}   # naam bij MetaQuotes-Demo (symbols.json)
BARS_D1, BARS_H1 = 1500, 3000
MIN_N, MIN_T = 30, 2.5


def sim_py(o, h, l, c, spr, atr, s, x, sl, tp, hold, opp):
    """Python-versie van research/sim.c (getest: identieke trades). Geeft lijst (i_in, i_uit, dir, R)."""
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

    def __init__(self, mt5, notify, map_, log=print, start=None):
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
        self.trades = {"D1": pd.DataFrame(), "H1": pd.DataFrame()}
        self.fout = {}

    # ---------- data
    def _bars(self, markt, tf, count):
        m = self.mt5
        sym = BROKER.get(markt, markt)
        m.symbol_select(sym, True)
        r = m.copy_rates_from_pos(sym, m.TIMEFRAME_D1 if tf == "D1" else m.TIMEFRAME_H1, 1, count)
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

    def _kl(self, tf):
        t = self.trades[tf]
        if t.empty:
            return pd.DataFrame()
        return klassement(t, self.start, ["naam"] if tf == "D1" else ["naam", "markt"])

    def _kandidaten(self):
        for tf in ("D1", "H1"):
            k = self._kl(tf)
            if k.empty:
                continue
            for _, r in k[(k.n >= MIN_N) & (k.t >= MIN_T)].iterrows():
                sleutel = f"{tf}:{r['naam']}" + (f":{r['markt']}" if "markt" in r else "")
                if sleutel not in self.gemeld:
                    self.gemeld.add(sleutel)
                    self.notify(f"🎓 Kandidaat uit de forward test!\n{sleutel.split(':', 1)[1]}\n"
                                f"Live sinds {self.start:%d-%m}: {int(r.n)} trades, gem {r.gem:+.2f}R, t={r.t:.1f}, "
                                f"som {r.som:+.1f}R\nZeg ja als Harvey hiermee op demo mag traden.")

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
        if self.fout:
            regels.append("⚠️ Geen koersen voor: " + ", ".join(sorted(self.fout)))
        return "\n".join(regels)

    def _bewaar(self):
        tmp = self.pad + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dict(start=self.start.isoformat(), laatst=self.laatst, gemeld=sorted(self.gemeld),
                           week=self.week), f)
        os.replace(tmp, self.pad)
