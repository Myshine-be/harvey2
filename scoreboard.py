"""Harvey 2.0 — scorebord van de kopieerbot: wat leverde kopiëren van de groep ECHT op (op demo)?

Leest de afgesloten trades van de kopieerbot uit MT5 (magic 202611) en het logboek telegram/live_log.jsonl.
    python scoreboard.py      (of dubbelklik SCOREBORD.bat)
"""
import json
import math
import os
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import MetaTrader5 as mt5

HERE = os.path.dirname(os.path.abspath(__file__))
MAGIC = 202611
LOG = os.path.join(HERE, "telegram", "live_log.jsonl")
VERDICT_MIN_CALLS = 100


def main():
    if not mt5.initialize():
        raise SystemExit(f"MT5 start niet: {mt5.last_error()}")
    events = [json.loads(l) for l in open(LOG, encoding="utf-8")] if os.path.exists(LOG) else []
    executed = {e["id"]: e for e in events if e["event"] == "uitgevoerd"}
    deleted = set(i for e in events if e["event"] == "gewist" for i in e["ids"])
    edited = set(e["id"] for e in events if e["event"] == "bewerkt")
    skipped = [e for e in events if e["event"] == "overgeslagen"]
    start = datetime(2026, 10, 1, tzinfo=timezone.utc)
    deals = mt5.history_deals_get(start, datetime.now(timezone.utc) + timedelta(days=1)) or []
    sym = mt5.symbol_info("XAUUSD")
    fx = mt5.symbol_info_tick("EURUSD")
    # 1 lot goud = contractgrootte (100 oz) x $; omrekenen naar EUR (MT5-tickwaarde voor goud is onbetrouwbaar)
    eur_per_usd_per_lot = (sym.trade_contract_size if sym else 100) / (fx.bid if fx else 1.12)

    per_call = defaultdict(lambda: dict(profit=0.0, out=0))
    pos_call = {}
    for d in deals:
        if d.magic != MAGIC:
            continue
        m = re.match(r"H2C (\d+)", d.comment or "")
        if m:
            pos_call[d.position_id] = int(m.group(1))
    for d in deals:
        if d.position_id in pos_call:
            c = per_call[pos_call[d.position_id]]
            c["profit"] += d.profit + d.swap + d.commission
            c["out"] += d.entry == mt5.DEAL_ENTRY_OUT
    rows = []
    for cid, c in per_call.items():
        e = executed.get(cid)
        if not e or c["out"] < len(e["delen"]):
            continue  # nog open
        risk = abs(e["instap"] - e["sl"]) * eur_per_usd_per_lot * 0.01 * len(e["delen"])
        rows.append(dict(id=cid, eur=c["profit"], R=c["profit"] / risk if risk else 0.0,
                         slip=e["dir"] * (e["instap"] - e["gepost"])))
    mt5.shutdown()

    print("HARVEY KOPIEERBOT — SCOREBORD (SMC ANALYSIS GOLD, demo)")
    print(f"  calls gezien en uitgevoerd: {len(executed)}, overgeslagen: {len(skipped)}, afgesloten: {len(rows)}")
    print(f"  calls die de groep achteraf BEWERKTE: {len(edited & set(executed))}, WISTE: {len(deleted & set(executed))}")
    if not rows:
        print("  nog geen afgesloten calls.")
        return
    R = [r["R"] for r in rows]
    n, mean = len(R), sum(R) / len(R)
    sd = math.sqrt(sum((x - mean) ** 2 for x in R) / (n - 1)) if n > 1 else 0
    t = mean / sd * math.sqrt(n) if sd else 0
    print(f"  winst/verlies: €{sum(r['eur'] for r in rows):+.2f}  |  winrate {sum(x > 0 for x in R) / n * 100:.0f}%")
    print(f"  gemiddeld {mean:+.3f}R per call (t={t:.2f})  |  audit-verwachting was +0,12R")
    print(f"  instap gemiddeld {sum(r['slip'] for r in rows) / n:+.2f}$ t.o.v. de geposte prijs (+ = slechter)")
    if n < VERDICT_MIN_CALLS:
        print(f"  VERDICT: nog te vroeg ({n}/{VERDICT_MIN_CALLS} calls).")
    elif mean > 0 and t >= 2:
        print("  VERDICT: kopiëren is winstgevend gebleken op data die de groep niet kon aanpassen.")
    else:
        print("  VERDICT: NIET winstgevend — niet met echt geld kopiëren.")


if __name__ == "__main__":
    main()
