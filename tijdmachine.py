"""Tijdmachine (14-12-2026): speel de volgende 24 uur van een goud-call 10.000 keer na, vóór je er iets van verwacht.

Idee overgenomen uit "trader-timemachine" van github.com/Jakeschincariol/day-trader-skill (MIT), herschreven voor
Harvey: goud (XAUUSD) op MT5, calls met meerdere TP's (één deel per TP) en één gedeelde stop.

Hoe het werkt
  1. De pool: de M5-bars van goud van de laatste POOL_DAGEN dagen VÓÓR het moment van de call. Elke bar wordt
     vier verhoudingen t.o.v. de vorige slotkoers (open/hoog/laag/slot ÷ vorige slot). Bars na een gat (weekend,
     dagpauze) tellen niet mee.
  2. Eén replay: begin op de instapprijs. Voor elke volgende 5 minuten: neem willekeurig een bar uit de pool van
     hetzelfde tijdstip van de dag (± VENSTER bars) en schaal hem naar de huidige prijs. Per bar eerst de stop,
     dan de TP's (raken beide in dezelfde bar -> stop, voorzichtig). Short sluit op de vraagprijs (+ spread).
  3. Per deel: TP eerst -> +R van dat deel, stop eerst -> -1R, na 24 uur nog open -> slotkoers. Call-R = gemiddelde
     over de delen (zoals Harvey: één positie per TP, stop blijft staan).
  4. Resultaat: kans TP1 eerst, stop eerst, niets binnen 24 u, kans op winst, verwachte R, 5-95%-band, oordeel.
  Vaste seed (19): zelfde call + zelfde data = zelfde getallen, op elke computer.

Het is een SIMULATIE uit de eigen koersen van de laatste 60 dagen, geen voorspelling. Nieuws, een crash of
een groep met informatie kan dingen doen die die 60 dagen nooit deden. Of de Tijdmachine iets voorspelt,
wordt apart getest (tools/tijdmachine_test.py) en pas dan mag Harvey er iets mee doen.
"""
import numpy as np

N_REPLAYS = 10_000
SEED = 19
POOL_DAGEN = 60
VENSTER = 2              # ± 2 bars (10 min) rond hetzelfde tijdstip van de dag
HORIZON = 288            # 24 uur aan M5-bars (Harvey sluit een call na 24 u)
SLOTS = 288              # 5-minutenslots per dag
MIN_POOL_DAGEN = 20


def maak_pool(t, o, h, l, c, voor, dagen=POOL_DAGEN):
    """t: numpy datetime64[ns]-array (servertijd), o/h/l/c: prijzen. Alleen bars strikt vóór `voor`.
    Geeft (ratios[n,4] float32, slot[n] int) of None als er te weinig data is."""
    voor = np.datetime64(voor, "ns")
    start = voor - np.timedelta64(dagen, "D")
    sel = (t >= start) & (t < voor)
    if sel.sum() < 2:
        return None
    t, o, h, l, c = t[sel], o[sel], h[sel], l[sel], c[sel]
    ok = (t[1:] - t[:-1]) == np.timedelta64(5, "m")
    pc = c[:-1][ok]
    r = np.stack([o[1:][ok] / pc, h[1:][ok] / pc, l[1:][ok] / pc, c[1:][ok] / pc], axis=1).astype(np.float32)
    minuut = ((t[1:][ok] - t[1:][ok].astype("datetime64[D]")) // np.timedelta64(1, "m")).astype(int)
    dagen_in_pool = len(np.unique(t.astype("datetime64[D]")))
    if dagen_in_pool < MIN_POOL_DAGEN or len(r) < 1000:
        return None
    return r, minuut // 5


def simuleer(d, entry, sl, tps, pool, t0, spread=0.0, n=N_REPLAYS, seed=SEED, horizon=HORIZON, venster=VENSTER):
    """d: 1 = BUY, -1 = SELL. entry = echte instapprijs, sl = stop, tps = lijst TP's. t0 = tijd van de instap
    (servertijd). spread in prijs ($). Geeft een dict met de kansen, of None als het niet kan."""
    if pool is None or not tps:
        return None
    ratios, slot = pool
    risk = d * (entry - sl)
    if risk <= 0:
        return None
    per_slot = [np.where(slot == s)[0] for s in range(SLOTS)]
    kand = []
    for s in range(SLOTS):
        idx = np.concatenate([per_slot[(s + k) % SLOTS] for k in range(-venster, venster + 1)])
        kand.append(idx if len(idx) else np.arange(len(ratios)))
    t0 = np.datetime64(t0, "m")
    slot0 = int(((t0 - t0.astype("datetime64[D]")) // np.timedelta64(1, "m")) // 5)
    rng = np.random.default_rng(seed)
    tps = np.asarray(tps, dtype=np.float64)
    P = len(tps)
    prijs = np.full(n, entry, dtype=np.float64)
    open_ = np.ones((n, P), dtype=bool)
    res = np.zeros((n, P), dtype=np.float64)
    eerste = np.zeros(n, dtype=np.int8)       # 0 = nog niets, 1 = TP1 eerst, -1 = stop eerst
    adj = spread if d == -1 else 0.0          # short sluit op de vraagprijs
    for k in range(horizon):
        if not open_.any():
            break
        kk = kand[(slot0 + 1 + k) % SLOTS]
        r = ratios[kk[rng.integers(0, len(kk), size=n)]]
        hi = prijs * r[:, 1] + adj
        lo = prijs * r[:, 2] + adj
        stop = (lo <= sl) if d == 1 else (hi >= sl)
        actief = open_.any(axis=1)
        geraakt_stop = stop & actief
        px_stop = sl - d * spread
        res[geraakt_stop] = np.where(open_[geraakt_stop], d * (px_stop - entry) / risk, res[geraakt_stop])
        eerste[(eerste == 0) & geraakt_stop] = -1
        open_[geraakt_stop] = False
        for i in range(P):
            tp_hit = ((hi >= tps[i]) if d == 1 else (lo <= tps[i])) & open_[:, i]
            res[tp_hit, i] = d * (tps[i] - entry) / risk
            open_[tp_hit, i] = False
            if i == 0:
                eerste[(eerste == 0) & tp_hit] = 1
        prijs = prijs * r[:, 3]
    if open_.any():  # na 24 uur: sluiten tegen de slotkoers
        px = prijs + adj
        rest = d * (px - entry) / risk
        res = np.where(open_, rest[:, None], res)
    call_r = res.mean(axis=1)
    ev = float(call_r.mean())
    se = float(call_r.std(ddof=1) / np.sqrt(n)) if n > 1 else 0.0
    return dict(n=n, seed=seed, tp1_eerst=float((eerste == 1).mean()), stop_eerst=float((eerste == -1).mean()),
                niets=float((eerste == 0).mean()), groen=float((call_r > 0).mean()), ev=ev, se=se,
                p5=float(np.percentile(call_r, 5)), p95=float(np.percentile(call_r, 95)),
                oordeel=oordeel(ev), delen=P)


def oordeel(ev):
    """Vooraf vastgelegd (14-12-2026), op de verwachte R van de hele call."""
    if ev >= 0.10:
        return "duidelijk positief"
    if ev >= 0.03:
        return "licht positief"
    if ev > -0.03:
        return "dicht bij break-even"
    if ev > -0.10:
        return "licht negatief"
    return "duidelijk negatief"


def tekst(res):
    """Eén regel voor Telegram."""
    if not res:
        return "🕰 Tijdmachine: niet genoeg koersdata"
    ev = f"{res['ev']:+.2f}".replace(".", ",")
    return (f"🕰 Tijdmachine ({res['n']:_} replays, seed {res['seed']}): TP1 eerst {res['tp1_eerst'] * 100:.0f}%, "
            f"stop eerst {res['stop_eerst'] * 100:.0f}%, verwacht {ev}R → {res['oordeel']}. "
            "Simulatie, geen voorspelling.").replace("_", ".")
