"""Marktscanner: koersen, spreads, regime, sessie, dollarindex, rentes, VIX en kalender. Elk gegeven krijgt een bron- en een ontvangsttijd (UTC)."""
import json, math, time
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
from basis import *
import handboek as H, kluis, onderzoek as O
HANDEL = ["XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY"]
EXTRA = {"USDCAD": ["USDCAD"], "USDSEK": ["USDSEK"], "USDCHF": ["USDCHF"], "NASDAQ": ["USTEC", "NAS100", "US100"], "SP500": ["US500", "SPX500"], "WTI": ["WTI", "USOIL", "XTIUSD"], "BRENT": ["BRENT", "UKOIL", "XBRUSD"],
         "DXY_BROKER": ["DXY", "USDX", "USDIDX", "DX"], "VIX_LIVE": ["VIX", "VOLX", "VIXX"], "US10Y_LIVE": ["US10Y", "UST10Y", "TNOTE"], "US02Y_LIVE": ["US02Y", "US2Y", "UST2Y"]}
FRED = {"US02Y": "DGS2", "US10Y": "DGS10", "REELE_RENTE_10J": "DFII10", "VIX_SLOT": "VIXCLS", "WTI_SLOT": "DCOILWTICO"}
NY = ZoneInfo("America/New_York"); SRV_OFF = {}
def naar_utc(t):
    """MT5-servertijd (New York + 7 uur, geteld als UTC) naar echte UTC."""
    u = int(t // 3600)
    if u not in SRV_OFF: n = datetime.fromtimestamp(u * 3600 - 7 * 3600, timezone.utc).replace(tzinfo=NY); SRV_OFF[u] = n.timestamp() - u * 3600
    return t + SRV_OFF[u]
def dxy(k):
    """Officiële ICE-formule uit zes wisselkoersen (middenprijs)."""
    w = dict(EURUSD=-.576, USDJPY=.136, GBPUSD=-.119, USDCAD=.091, USDSEK=.042, USDCHF=.036)
    return None if any(s not in k for s in w) else 50.14348112 * math.prod(((k[s][1] + k[s][2]) / 2) ** e for s, e in w.items())
def sessie(t):
    d = datetime.fromtimestamp(t, timezone.utc); l = d.astimezone(ZoneInfo("Europe/London")); n = d.astimezone(NY); a = 8 <= l.hour < 17; b = 8 <= n.hour < 17
    return "Londen + New York" if a and b else "Londen" if a else "New York" if b and d.hour < 20 else "buiten de hoofduren" if d.hour >= 20 or d.hour < 6 else "Europese voorbeurs"

class Scanner:
    def __init__(s, m, db, log=print, haal=kluis._haal): s.m, s.db, s.log, s.haal = m, db, log, haal; s.naam = {}; s.koers = {}; s.minuut = {}; s.sp = {}; s.k_t = s.f_t = 0.; s.kal = None; s.kosten = lees(db, "kostenmodel")
    def start(s):
        for n, al in {**{x: [x] for x in HANDEL}, **EXTRA}.items():
            s.naam[n] = next((a for a in al if s.m.symbol_info(a) is not None and s.m.symbol_select(a, True)), None)
            bronstatus(s.db, n, "BESCHIKBAAR" if s.naam[n] else DATA_MISSING, f"broker: {s.naam[n]}" if s.naam[n] else "niet bij deze broker")
        bronstatus(s.db, "DXY", "BESCHIKBAAR" if all(s.naam.get(x) for x in ("EURUSD", "USDJPY", "GBPUSD", "USDCAD", "USDSEK", "USDCHF")) else DATA_MISSING, "berekend met de ICE-formule uit zes wisselkoersen; alle zes zijn nodig")
        bronstatus(s.db, "BEURSVOLUME", DATA_MISSING, "broker geeft alleen het aantal koerswijzigingen (proxy), geen echt volume"); bronstatus(s.db, "ORDERBOEKDIEPTE", DATA_MISSING, "liquiditeit geschat uit spread en aantal koerswijzigingen")
    def koersen(s, nu):
        """Leest alle prijzen. Geeft de nieuwe prijzen van de handelsmarkten terug; bewaart per markt één per minuut."""
        nieuw = []
        for n, b in s.naam.items():
            q = s.m.symbol_info_tick(b) if b else None
            if q is None or not q.bid or not q.ask or q.ask < q.bid: continue
            t = naar_utc((getattr(q, "time_msc", 0) or q.time * 1000) / 1000)
            if n in s.koers and s.koers[n][0] == t: continue
            s.koers[n] = (t, q.bid, q.ask)
            if int(t // 60) != s.minuut.get(n): s.minuut[n] = int(t // 60); s.db.execute("INSERT INTO koers VALUES(?,?,?,?,?)", (t, nu, n, q.bid, q.ask)); s.sp.setdefault(n, []).append(q.ask - q.bid); s.sp[n] = s.sp[n][-1440:]
            if n in HANDEL: nieuw.append(n)
        d = dxy(s.koers)
        if d and int(nu // 60) != s.minuut.get("DXY"): s.minuut["DXY"] = int(nu // 60); s.db.execute("INSERT INTO koers VALUES(?,?,?,?,?)", (min(s.koers[x][0] for x in ("EURUSD", "USDJPY", "GBPUSD", "USDCAD", "USDSEK", "USDCHF")), nu, "DXY", d, d))
        return nieuw
    def spread_normaal(s, n, t=None):
        """Wat nu normaal is volgens de echte spreadhistorie (sessie en weekdag); anders de laatste uren; anders de vaste aanname."""
        if t and s.kosten:
            import uitvoering; v = uitvoering.verwachte_spread(s.kosten, n, t)
            if v: return v
        x = s.sp.get(n); return float(np.median(x)) if x and len(x) >= 30 else H.KOST.get(n)
    def candles(s, n, T):
        """M5-candles die op tijdstip T gesloten waren, ~48 handelsdagen, als handboek-Markt."""
        r = s.m.copy_rates_from_pos(s.naam[n], s.m.TIMEFRAME_M5, 0, 14000)
        if r is None or len(r) < 3000: return None
        d = pd.DataFrame({k: r[k] for k in ("open", "high", "low", "close")}); d["vol"] = r["tick_volume"]; d["spread"] = r["spread"]; t = np.array([naar_utc(x) for x in r["time"]]).astype("int64"); d.index = pd.to_datetime(t, unit="s", utc=True)
        return H.Markt(n, d[t + 300 <= T])
    def extern(s, nu):
        """Kalender elk half uur, FRED-dagreeksen elke 6 uur. Mislukt een bron, dan staat hij op DATA_MISSING."""
        if nu - s.k_t > 1800:
            s.k_t = nu
            try:
                for e in json.loads(s.haal(kluis.NIEUWS_URL, timeout=15)):
                    t = datetime.fromisoformat(e["date"]).timestamp(); s.db.execute("INSERT INTO kalender VALUES(?,?,?,?,?,?,?,?) ON CONFLICT DO UPDATE SET verwacht=excluded.verwacht, vorig=excluded.vorig, laatst_gezien=excluded.laatst_gezien",
                                 (t, e.get("country", ""), e.get("title", ""), e.get("impact", ""), str(e.get("forecast", "")), str(e.get("previous", "")), nu, nu))
                bronstatus(s.db, "KALENDER", "BESCHIKBAAR", "deze week, met verwachting en vorige waarde", nu)
            except Exception as e: bronstatus(s.db, "KALENDER", DATA_MISSING, f"{type(e).__name__}", nu); s.log(f"kalender: {type(e).__name__}: {e}")
            z = s.db.execute("SELECT MAX(laatst_gezien) FROM kalender").fetchone()[0]
            s.kal = None if not z or nu - z > 2 * 86400 else [dict(t=a, land=b, titel=c) for a, b, c in s.db.execute("SELECT t, land, titel FROM kalender WHERE impact='High' AND t>?", (nu - 7200,))]
        if nu - s.f_t > 21600:
            s.f_t = nu
            for n, c in FRED.items():
                try:
                    x = kluis.lees_fred(s.haal(kluis.FRED_URL.format(c)).decode("utf-8", "replace")); s.db.executemany("INSERT OR IGNORE INTO bron VALUES(?,?,?,?,?)", [(d, nu, n, v, "FRED " + c) for d, v in x]); bronstatus(s.db, n, "BESCHIKBAAR", f"dagcijfer t/m {x[-1][0]} (niet live)", nu)
                except Exception as e: bronstatus(s.db, n, DATA_MISSING, f"FRED: {type(e).__name__}", nu)
        s.db.commit()
    def scan(s, T, markten):
        """Kenmerken en regime op een gesloten kwartier."""
        uit = {}
        for n, mk in markten.items():
            F = O.kenmerken(mk, list(markten.values()))
            if not len(F) or F.index[-1] != T: continue
            f = {k: None if not np.isfinite(v) else round(float(v), 4) for k, v in F.iloc[-1].items()}; rng = mk.rl[-1] > 0; vol = F.vol.values; vp = float(np.nanmean(vol[-1920:] <= vol[-1])) if np.isfinite(vol[-1]) else None; sn = s.spread_normaal(n, T); sp = s.koers[n][2] - s.koers[n][1] if n in s.koers else None
            re = dict(richting="range" if rng else {1: "op", -1: "neer"}.get(int(mk.tr[-1]), "onbekend"), volatiliteit=None if vp is None else "hoog" if vp > .9 else "laag" if vp < .1 else "normaal", vol_percentiel=vp,
                      liquiditeit="laag" if (f["volume"] is not None and f["volume"] < .3) or (sp and sn and sp > 2 * sn) else "normaal")
            uit[n] = dict(kenmerken=f, regime=re, sessie=sessie(T), spread=sp if sp is not None else H.KOST[n], spread_verwacht=sn, kalender=s.kal, atr=float(H.atr14(mk.h, mk.l, mk.c)[-1])); s.db.execute("INSERT OR REPLACE INTO scan VALUES(?,?,?,?,?)", (T, n, json.dumps(f), json.dumps(re), uit[n]["sessie"]))
        return uit
    def historische_spreads(s, dagen=5, nu=None):
        """Echte bied/laat-historie uit de ticks van de broker, per 5 minuten samengevat."""
        nu = nu or time.time(); n = 0
        for sym in HANDEL:
            if not s.naam.get(sym): continue
            z = s.db.execute("SELECT MAX(t) FROM spreadhist WHERE sym=?", (sym,)).fetchone()[0]
            for d in range(dagen, -1, -1):
                a = nu - d * 86400 - 86400
                if z and a + 86400 < z: continue
                r = s.m.copy_ticks_range(s.naam[sym], datetime.fromtimestamp(a, timezone.utc), datetime.fromtimestamp(a + 86400, timezone.utc), s.m.COPY_TICKS_INFO)
                if r is None or not len(r): continue
                x = pd.DataFrame(dict(b=r["bid"], a=r["ask"], t=[int(naar_utc(v)) // 300 * 300 for v in r["time"]])); x = x[(x.b > 0) & (x.a >= x.b)]; x["s"] = x.a - x.b; g = x.groupby("t").s.agg(["mean", "median", "max", "size"]); s.db.executemany("INSERT OR REPLACE INTO spreadhist VALUES(?,?,?,?,?,?)", [(sym, int(t), *map(float, v[:3]), int(v[3])) for t, v in zip(g.index, g.values)]); n += len(g)
        s.db.commit(); bronstatus(s.db, "HISTORISCHE_BID_ASK", "BESCHIKBAAR" if n or s.db.execute("SELECT 1 FROM spreadhist").fetchone() else DATA_MISSING, "uit broker-ticks, per 5 minuten"); return n
