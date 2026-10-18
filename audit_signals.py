"""Harvey 2.0 — audit van een Telegram-signaalgroep tegen echte MT5-goudkoersen.

VOORAF VASTGELEGD (11 okt 2026, vóór de export van de groep):
  - Alleen XAUUSD-calls van de vorm "ENTRY: BUY/SELL <prijs> Limit <prijs> / STOP LOSS / TP1..TPn"
    of "#XAUUSD BUY/SELL <prijs> / TP1..TPn / SL <prijs>" (11 okt: tweede vorm toegevoegd na zien export,
    vóór enige uitkomst berekend was). Zelfde call meermaals gepost binnen 3 uur = 1 call.
  - Instap zoals een kopieerbot: op de open van de eerste M5-bar NA het tijdstip van het bericht
    (buy op ask = bid + spread). Telegram-tijd (UTC) -> MT5-servertijd = New York-tijd + 7 uur.
  - Risico (1R) = afstand instap -> stop-loss. Geen uitkomst binnen 24 uur -> sluiten tegen marktprijs.
  - Raken stop en doel in dezelfde 5-minutenbar -> stop eerst (voorzichtig). Stop met 1 spread slippage.
  - Drie manieren van beheren:
      V1  alles sluiten op TP1
      V2  (HOOFDTEST) positie in gelijke delen per TP; na TP1 stop naar instap (breakeven)
      V3  gelijke delen per TP, stop blijft staan
  - Extra controles: hoe ver de markt al van de geposte instap zat bij het posten,
    hoeveel berichten achteraf bewerkt werden, en hoeveel bericht-ID's ontbreken (= gewist).
  - GESLAAGD als (V2): >= 100 calls, gemiddeld > 0R met t >= 2, positief in beide helften.
"""
import json
import math
import os
import re
import sys
import unicodedata

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_HOURS = 24

NUM = r"(\d{3,5}(?:[.,]\d+)?)"
RE_ENTRY = re.compile(r"XAU\s*USD\s*ENTRY\s*[:\-]?\s*(BUY|SELL)\s*" + NUM + r"(?:\s*LIMIT\s*" + NUM + r")?", re.I)
RE_ENTRY_B = re.compile(r"#?XAU\s*USD\s+(BUY|SELL)\s*[:@]?\s*" + NUM, re.I)  # vorm "#XAUUSD BUY 4372.70"
RE_SL = re.compile(r"(?:STOP\s*LOSS|\bSL)\s*[:\-]?\s*" + NUM, re.I)
RE_TP = re.compile(r"TP\s*(\d)\s*[:\-]?\s*" + NUM, re.I)


def num(x):
    return float(x.replace(",", "."))


def parse(msg):
    t = unicodedata.normalize("NFKC", msg.get("text") or "")  # sierletters -> gewone letters
    m = RE_ENTRY.search(t) or RE_ENTRY_B.search(t)
    sl = RE_SL.search(t)
    if not m or not sl:
        return None
    tps = sorted(((int(k), num(v)) for k, v in RE_TP.findall(t)))
    if not tps:
        return None
    d = 1 if m.group(1).upper() == "BUY" else -1
    call = dict(id=msg["id"], time_utc=pd.Timestamp(msg["date"]).tz_convert("UTC"), dir=d,
                entry=num(m.group(2)), limit=num(m.group(3)) if m.lastindex >= 3 and m.group(3) else None, sl=num(sl.group(1)),
                tps=[v for _, v in tps], edited=bool(msg.get("edit_date")))
    # sanity: stop aan de juiste kant, doelen aan de juiste kant
    if d * (call["entry"] - call["sl"]) <= 0 or any(d * (tp - call["entry"]) <= 0 for tp in call["tps"]):
        return None
    return call


def to_server(ts_utc):
    """MetaQuotes-servertijd = New York + 7 uur (GMT+2 winter / GMT+3 zomer, mee met US-zomertijd)."""
    return (ts_utc.tz_convert("America/New_York") + pd.Timedelta(hours=7)).tz_localize(None)


def simulate(call, bars, spread_med, variant):
    """bars: M5 vanaf de eerste bar na het bericht. Geeft R terug (gemiddeld over de delen)."""
    d = call["dir"]
    o, h, l, c = (bars[k].values for k in ("open", "high", "low", "close"))
    spr = np.maximum(bars["spread"].values * 0.01, spread_med)
    entry = o[0] + (spr[0] if d == 1 else 0.0)
    stop = call["sl"]
    risk = d * (entry - stop)
    if risk <= 0:
        return None
    tps = call["tps"][:1] if variant == "V1" else call["tps"]
    n = len(tps)
    open_parts = list(range(n))
    results = []
    cur_stop = stop
    for k in range(len(o)):
        # prijzen waartegen gesloten wordt: long sluit op bid, short op ask
        hi_exit, lo_exit = (h[k], l[k]) if d == 1 else (h[k] + spr[k], l[k] + spr[k])
        stop_hit = lo_exit <= cur_stop if d == 1 else hi_exit >= cur_stop
        if stop_hit:
            px = cur_stop - d * spr[k]
            for _ in open_parts:
                results.append(d * (px - entry) / risk)
            open_parts = []
            break
        for i in list(open_parts):
            tp = tps[i]
            if (d == 1 and hi_exit >= tp) or (d == -1 and lo_exit <= tp):
                results.append(d * (tp - entry) / risk)
                open_parts.remove(i)
                if variant == "V2" and i == 0:
                    cur_stop = entry
        if not open_parts:
            break
    if open_parts:  # tijd voorbij
        px = c[len(o) - 1] + (spr[len(o) - 1] if d == -1 else 0.0)
        for _ in open_parts:
            results.append(d * (px - entry) / risk)
    return float(np.mean(results)), entry


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / x.std(ddof=1) * math.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else 0.0


def main():
    msgs_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "telegram", "berichten.json")
    gold_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "data_m5", "XAUUSD_M5.csv.gz")
    data = json.load(open(msgs_path, encoding="utf-8"))
    msgs = data["messages"]
    out = []

    def p(x=""):
        print(x)
        out.append(str(x))

    ids = [m["id"] for m in msgs]
    missing = (max(ids) - min(ids) + 1 - len(ids)) if ids else 0
    parsed = [c for c in (parse(m) for m in msgs) if c]
    calls = []  # dubbele posts (doorgestuurd/herhaald) van dezelfde call binnen 3 uur maar één keer tellen
    for c in parsed:
        if not any(o["dir"] == c["dir"] and o["entry"] == c["entry"] and o["sl"] == c["sl"]
                   and abs((c["time_utc"] - o["time_utc"]).total_seconds()) < 3 * 3600 for o in calls[-10:]):
            calls.append(c)
    p(f"AUDIT: {data.get('group', '?')}  —  {len(msgs)} berichten, {len(calls)} XAUUSD-calls herkend")
    p(f"  ontbrekende bericht-ID's (gewist): {missing} van {max(ids) - min(ids) + 1 if ids else 0}")
    p(f"  achteraf bewerkte calls: {sum(c['edited'] for c in calls)}")
    if not calls:
        return

    g = pd.read_csv(gold_path, parse_dates=["time"]).set_index("time").sort_index()
    spread_med = float(np.median(g["spread"])) * 0.01
    rows = []
    for c in calls:
        t_srv = to_server(c["time_utc"])
        start = g.index.searchsorted(t_srv.ceil("5min"))
        bars = g.iloc[start:start + MAX_HOURS * 12]
        if len(bars) < 2:
            continue
        rec = dict(id=c["id"], time=t_srv, dir=c["dir"], posted=c["entry"], sl=c["sl"], tp1=c["tps"][0],
                   n_tp=len(c["tps"]), edited=c["edited"])
        for v in ("V1", "V2", "V3"):
            r = simulate(c, bars, spread_med, v)
            if r is None:
                rec[v] = np.nan
                continue
            rec[v], rec["fill"] = r
        rec["slip_vs_post"] = c["dir"] * (rec.get("fill", np.nan) - c["entry"])  # + = slechter dan gepost
        rec["risk_usd"] = c["dir"] * (rec.get("fill", np.nan) - c["sl"])
        rows.append(rec)
    df = pd.DataFrame(rows).dropna(subset=["V2"])
    p(f"  nagerekend met koersdata: {len(df)} calls ({df.time.min():%Y-%m-%d} -> {df.time.max():%Y-%m-%d})")
    p(f"  gemiddeld risico per call: ${df.risk_usd.mean():.1f}; afstand TP1: ${(df.dir * (df.tp1 - df.fill)).mean():.1f}")
    p(f"  instap kopieerbot vs geposte prijs: gemiddeld {df.slip_vs_post.mean():+.2f}$ (+ = slechter)")

    for v, label in (("V1", "alles op TP1"), ("V2", "delen + breakeven (HOOFDTEST)"), ("V3", "delen, vaste stop")):
        x = df[v]
        eq = 3000 * np.cumprod(1 + 0.005 * x.values)
        p(f"\n{v} {label}: winrate {(x > 0).mean() * 100:.0f}%, gem {x.mean():+.3f}R (t={tstat(x):.2f}), "
          f"som {x.sum():+.1f}R, €3.000 -> €{eq[-1]:.0f} bij 0,5% risico")
    x = df["V2"]
    p("\nPER MAAND (V2, som R): " + ", ".join(f"{k} {v:+.1f}" for k, v in x.groupby(df.time.dt.to_period('M')).sum().items()))
    mid = len(df) // 2
    h1, h2 = x.iloc[:mid].sum(), x.iloc[mid:].sum()
    p("\nVERDICT (V2)")
    checks = {">= 100 calls": len(df) >= 100, "gemiddeld > 0R met t >= 2": x.mean() > 0 and tstat(x) >= 2,
              "positief in beide helften": h1 > 0 and h2 > 0}
    for k, ok in checks.items():
        p(f"  [{'OK' if ok else 'X '}] {k}")
    p("  => KOPIEERWAARDIG: naar demo" if all(checks.values()) else "  => NIET KOPIËREN")
    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    df.to_csv(os.path.join(HERE, "reports", "audit_calls.csv"), index=False)
    with open(os.path.join(HERE, "reports", "report_audit.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))


if __name__ == "__main__":
    main()
