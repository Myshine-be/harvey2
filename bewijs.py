"""Bewijs i.p.v. geruststelling (07-12-2026).

- build_id(): korte vingerafdruk (sha256) van alle code die Harvey draait. Staat bij elke start in het log,
  in de Telegram-startmelding en in /versie. Zo is altijd te bewijzen WELKE versie draait.
- MANIFEST.json: sha256 van elk bestand dat naar de laptop gaat. Harvey controleert bij de start of de bestanden
  op schijf exact die van de build zijn (eerder kwamen er oude versies op de laptop terecht).

    python bewijs.py maak      -> MANIFEST.json opnieuw maken (doet de ontwikkelaar vóór het overzetten)
    python bewijs.py controleer -> vergelijkt de bestanden in deze map met MANIFEST.json
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# Alles wat Harvey live gebruikt. Geen geheimen (configs met tokens, .session) en geen data.
CODE = ["copier.py", "notify.py", "audit_signals.py", "audit_goldfx.py", "be_varianten.py", "nieuws.py", "bewijs.py", "tijdmachine.py", "zelf.py", "schaduw.py", "research/fabriek.py", "research/toernooi.py", "kluis.py", "dag.py", "auditor.py", "wachter.py", "basisregels.json"]
EXTRA = ["KLUIS_VULLEN.bat", "instance_schaduw.txt", "START_HARVEY.bat", "instance_goldfx.txt", "instance_harvey1.txt", "instance_zelf.txt", "START_HARVEY_ZELF.bat", "START_HARVEY_BEIDE.bat", "START_KOPIEERBOT.bat"]
MANIFEST = "MANIFEST.json"


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(65536), b""):
            h.update(blok)
    return h.hexdigest()


def build_id(here=HERE):
    """Vingerafdruk van de code (10 tekens). Zelfde code = zelfde build, op elke computer."""
    h = hashlib.sha256()
    for fn in CODE:
        p = os.path.join(here, fn)
        h.update(fn.encode() + b"=" + (sha(p).encode() if os.path.exists(p) else b"ONTBREEKT") + b";")
    return h.hexdigest()[:10]


def maak(here=HERE):
    files = {fn: sha(os.path.join(here, fn)) for fn in CODE + EXTRA if os.path.exists(os.path.join(here, fn))}
    data = dict(build=build_id(here), files=files)
    with open(os.path.join(here, MANIFEST), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    return data


def controleer(here=HERE):
    """Geeft (ok, afwijkingen). Geen manifest = niet te bewijzen -> niet ok."""
    p = os.path.join(here, MANIFEST)
    if not os.path.exists(p):
        return False, ["MANIFEST.json ontbreekt"]
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    fout = []
    for fn, h in data["files"].items():
        fp = os.path.join(here, fn)
        if not os.path.exists(fp):
            fout.append(f"{fn} ontbreekt")
        elif sha(fp) != h:
            fout.append(f"{fn} wijkt af")
    if data.get("build") != build_id(here):
        fout.append(f"build {build_id(here)} ≠ manifest {data.get('build')}")
    return not fout, fout


if __name__ == "__main__":
    if sys.argv[1:] == ["maak"]:
        d = maak()
        print(f"MANIFEST.json gemaakt: build {d['build']}, {len(d['files'])} bestanden")
    else:
        ok, fout = controleer()
        print(f"build {build_id()}: " + ("OK, alle bestanden kloppen" if ok else "AFWIJKING: " + "; ".join(fout)))
        sys.exit(0 if ok else 1)
