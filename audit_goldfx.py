"""Audit GOLD FX TRADER (14-10-2026). VOORAF VASTGELEGD, voor het rekenen:
  - Lezer: "(#)GOLD|XAUUSD BUY|SELL (NOW)(:) (P1 (-|/| ) P2)", TP-regels "TP(n)(:) prijs" of "TAKE PROFIT: n (prijs)", "SL(.) prijs" / "STOP LOSS: (prijs)".
    (14-10: vorm 3 "TAKE PROFIT: 1 (4246)" en TP-nummerfout toegevoegd/hersteld na het zien van niet-herkende berichten, vóór dit resultaat.)
    Instap = P1 (eerste prijs). Zelfde call binnen 3 uur = 1 call. Stop/TP's moeten aan de juiste kant liggen.
  - Zelfde simulatie als de SMC-audit (M5, instap op open van de eerste bar na het bericht, spread, stop eerst, 24u).
  - Hoofdtest = zoals Harvey nu kopieert: delen per TP, stop van de groep blijft staan (regel D). Ook A (BE na TP1) en V1 (alles op TP1).
  - Kopieerwaardig als: >= 100 calls, gemiddeld > 0R met t >= 2, positief in beide helften.
"""
import json, re, sys, unicodedata
import numpy as np, pandas as pd
from audit_signals import to_server, tstat, MAX_HOURS, simulate
from be_varianten import sim

N = r"(\d{3,5}(?:[.,]\d+)?)"
RE_E = re.compile(r"(?:GOLD|XAU\s*USD)\w*\.?\s*(BUY|SELL)\s*(?:NOW|IDEA)?\s*[.:@]?\s*\(?\s*" + N + r"(?:\s*[-/ ]\s*" + N + r")?", re.I)
RE_TP = re.compile(r"(?:\bTP\s*\(?(?:\d(?!\d))?\)?|TAKE\s*PROFIT\s*[.:\-]?\s*(?:\d(?!\d))?)\s*[.:\-]?\s*\(?\s*" + N, re.I)  # TP-nummer = 1 cijfer
RE_SL = re.compile(r"(?:\bSL\b\.?|STOP\s*LOSS)\s*[.:\-]?\s*\(?\s*" + N, re.I)
f = lambda x: float(x.replace(",", "."))

def parse(m):
    t = unicodedata.normalize("NFKC", m.get("text") or "")
    e, sl = RE_E.search(t), RE_SL.search(t)
    tps = [f(x) for x in RE_TP.findall(t)]
    if not e or not sl or not tps: return None
    d = 1 if e.group(1).upper() == "BUY" else -1
    c = dict(id=m["id"], time_utc=pd.Timestamp(m["date"]).tz_convert("UTC"), dir=d, entry=f(e.group(2)), sl=f(sl.group(1)),
             tps=tps, edited=bool(m.get("edit_date")))
    if d * (c["entry"] - c["sl"]) <= 0 or any(d * (tp - c["entry"]) <= 0 for tp in tps): return None
    return c

def main():
    data = json.load(open(sys.argv[1], encoding="utf-8")); msgs = data["messages"]
    ids = [m["id"] for m in msgs]
    calls = []
    for c in (parse(m) for m in msgs):
        if c and not any(o["dir"] == c["dir"] and o["entry"] == c["entry"] and o["sl"] == c["sl"]
                         and abs((c["time_utc"] - o["time_utc"]).total_seconds()) < 3 * 3600 for o in calls[-10:]):
            calls.append(c)
    print(f"AUDIT {data['group']}: {len(msgs)} berichten, {len(calls)} calls herkend; gewiste ID's {max(ids)-min(ids)+1-len(ids)} van {max(ids)-min(ids)+1}; bewerkt {sum(c['edited'] for c in calls)}")
    g = pd.read_csv(sys.argv[2], parse_dates=["time"]).set_index("time").sort_index()
    sm = float(np.median(g["spread"])) * 0.01
    rows = []
    for c in calls:
        s = g.index.searchsorted(to_server(c["time_utc"]).ceil("5min")); bars = g.iloc[s:s + MAX_HOURS * 12]
        if len(bars) < 2: continue
        v1 = simulate(c, bars, sm, "V1")
        if v1 is None: continue
        rows.append(dict(id=c["id"], time=c["time_utc"], D=sim(c, bars, sm, "D"), A=sim(c, bars, sm, "A"), V1=v1[0],
                         slip=c["dir"] * (v1[1] - c["entry"]), risk=c["dir"] * (v1[1] - c["sl"]), tp1=c["dir"] * (c["tps"][0] - v1[1])))
    df = pd.DataFrame(rows).dropna()
    print(f"nagerekend: {len(df)} calls ({df.time.min():%Y-%m-%d} -> {df.time.max():%Y-%m-%d}); risico gem ${df.risk.mean():.1f}, afstand TP1 ${df.tp1.mean():.1f}, instap {df.slip.mean():+.2f}$ t.o.v. gepost")
    mid = len(df) // 2
    for k, lab in (("D", "HOOFDTEST delen, stop blijft (zoals Harvey nu)"), ("A", "delen + BE na TP1"), ("V1", "alles op TP1")):
        x = df[k]; eq = 3000 * np.prod(1 + 0.005 * x.values)
        print(f"{k:2s} {lab:44s} gem {x.mean():+.3f}R t={tstat(x):.2f} | winst-calls {(x>0).mean()*100:.0f}% | volle stop {(x<=-0.9).mean()*100:.0f}% | helften {x.iloc[:mid].sum():+.1f}/{x.iloc[mid:].sum():+.1f}R | €3000->€{eq:.0f}")
    x = df.D
    print("per maand (D, som R):", ", ".join(f"{k} {v:+.1f}" for k, v in x.groupby(df.time.dt.strftime('%Y-%m')).sum().items()))
    ok = len(df) >= 100 and x.mean() > 0 and tstat(x) >= 2 and x.iloc[:mid].sum() > 0 and x.iloc[mid:].sum() > 0
    print("VERDICT:", "KOPIEERWAARDIG -> meelezen/demo" if ok else "NIET KOPIËREN")
    df.to_csv("reports/audit_goldfx.csv", index=False)


if __name__ == "__main__":
    main()
