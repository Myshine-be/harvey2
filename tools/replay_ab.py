"""A/B-test per build (07-12-2026): speel ECHTE berichten uit de live-logs opnieuw af door twee versies van
Harvey en vergelijk elke beslissing. Een nieuwe build mag alleen anders beslissen waar de wijziging dat bedoelt.

    python tools/replay_ab.py OUD_DIR NIEUW_DIR live_log.jsonl[:profiel] [live_log_goldfx.jsonl:goldfx ...]

  - Elke build draait met de nep-MT5 (tests/mock_mt5), in een eigen lege map; niets raakt MT5 of Telegram.
  - De klok volgt de tijd van de berichten (dubbel-detectie werkt zoals live).
  - Prijs bij een call = de geposte instap (de echte koers van toen is niet in het log).
  - Elke call wordt na de beslissing meteen gesloten: we vergelijken beslissingen, geen koersverloop.
  - Nieuwspauze staat uit (de kalender van toen is er niet meer); die wordt apart getest.
Uitvoer: per build het aantal uitgevoerd/overgeslagen/dubbel, en ELK verschil met bericht-id en reden.
"""
import importlib
import json
import os
import shutil
import sys
import tempfile
import types
from datetime import datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODS = ("copier", "audit_signals", "audit_goldfx", "be_varianten", "nieuws", "bewijs", "MetaTrader5")


def laad(build_dir):
    for mname in MODS:
        sys.modules.pop(mname, None)
    sys.path[:] = [p for p in sys.path if p not in (build_dir,)]
    sys.path.insert(0, os.path.join(REPO, "tests", "mock_mt5"))
    sys.path.insert(0, build_dir)
    C = importlib.import_module("copier")
    m = importlib.import_module("MetaTrader5")
    return C, m


def speel(build_dir, logs):
    C, m = laad(build_dir)
    out = {}
    for path, prof in logs:
        tmp = tempfile.mkdtemp()
        if prof != "harvey1":
            C.configure(prof)
        else:
            C.configure("harvey1") if hasattr(C, "configure") else None
        C.STATE, C.LOG_JSONL = os.path.join(tmp, "s.json"), os.path.join(tmp, "l.jsonl")
        C.PAUSE_FLAG = os.path.join(tmp, "p.flag")
        if hasattr(C, "NIEUWS"):
            C.NIEUWS = None
        klok = [0.0]
        C.time = types.SimpleNamespace(time=lambda: klok[0], sleep=lambda s: None)
        m.LOGIN[0] = getattr(C, "EXPECT_LOGIN", None) or 1
        m.POS.clear(); m.DEALS.clear(); m.EQUITY[0] = 3000.0
        cp = C.Copier(m, notify=lambda t: None)
        cp.connect()
        with open(path, encoding="utf-8") as f:
            ev = [json.loads(l) for l in f if l.strip()]
        for e in ev:
            if e.get("event") != "nieuw":
                continue
            msg = dict(id=e["id"], date=e["date"], edit_date=None, text=e.get("text", ""), fwd_date=None)
            klok[0] = datetime.fromisoformat(e["date"]).timestamp()
            call = C.parse(msg)
            if call:
                m.BID[0] = call["entry"] if call["dir"] == -1 else round(call["entry"] - m.SPREAD, 2)
            r = cp.on_new(msg)
            if r is None:
                continue
            dele = [t["tp_nr"] for t in cp.calls.get(msg["id"], {}).get("tickets", [])]
            out[(prof, e["id"])] = (r.split(":")[0].split(" (")[0], tuple(dele), r)
            for t in list(m.POS):  # meteen sluiten: volgende beslissing los van deze
                cp._close(m.POS[t])
            for c in cp.calls.values():
                c["closed"] = True
            cp._save()
    return out


def main():
    oud, nieuw = sys.argv[1], sys.argv[2]
    logs = [(a.split(":")[0], a.split(":")[1] if ":" in a[2:] else "harvey1") for a in sys.argv[3:]]
    A, B = speel(oud, logs), speel(nieuw, logs)
    for naam, res in (("OUD", A), ("NIEUW", B)):
        tel = {}
        for k, (soort, _, _) in res.items():
            tel[soort] = tel.get(soort, 0) + 1
        print(f"{naam:5s}: {len(res)} beslissingen — " + ", ".join(f"{k} {v}" for k, v in sorted(tel.items())))
    diff = [k for k in sorted(set(A) | set(B)) if A.get(k, (None, None))[:2] != B.get(k, (None, None))[:2]]
    print(f"VERSCHILLEN: {len(diff)}")
    for k in diff:
        print(f"  {k[0]} bericht {k[1]}:\n    oud:   {A.get(k, (None, None, '-'))[2]}\n    nieuw: {B.get(k, (None, None, '-'))[2]}")
    return 0 if not diff else 1


if __name__ == "__main__":
    sys.exit(main())
