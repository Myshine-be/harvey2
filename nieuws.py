"""Nieuwspauze (07-12-2026): geen NIEUWE calls kopiëren rond zwaar USD-nieuws (NFP, CPI, rente/FOMC, ...).

VOORAF VASTGELEGD (07-12-2026, vóór enige meting):
  - Bron: de publieke weekkalender van ForexFactory (JSON), alleen land USD en impact "High".
  - Venster: VOOR_MIN minuten vóór tot NA_MIN minuten na het tijdstip van het cijfer.
  - Open trades blijven gewoon lopen (stop en TP's staan al in MT5); alleen nieuwe calls worden overgeslagen.
  - Elke overgeslagen call wordt gelogd (reden "nieuwspauze: ..."), zodat we later met koersdata kunnen meten of
    de pauze geld bespaarde of kostte. Pas dan beslissen of ze blijft.
  - Kalender niet bereikbaar -> GEEN pauze (Harvey kopieert gewoon) + één waarschuwing. Liever een gemiste
    pauze dan een Harvey die door een kapotte website stopt met kopiëren.
"""
import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone

URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
VOOR_MIN = 30
NA_MIN = 30
VERVERS_S = 6 * 3600          # kalender elke 6 uur opnieuw ophalen (de bron weigert te vaak vragen)
LANDEN = {"USD"}


def _haal(url=URL, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "Harvey/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _tijd(s):
    t = datetime.fromisoformat(s)
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


class Nieuws:
    def __init__(self, cache_path, fetch=_haal, aan=True):
        self.cache_path, self.fetch, self.aan = cache_path, fetch, aan
        self.events, self.opgehaald, self.fout = [], 0.0, None
        try:
            with open(cache_path, encoding="utf-8") as f:
                c = json.load(f)
            self.events, self.opgehaald = self._filter(c["events"]), c["opgehaald"]
        except (OSError, ValueError, KeyError):
            pass

    @staticmethod
    def _filter(raw):
        out = []
        for e in raw or []:
            try:
                if e.get("country") in LANDEN and str(e.get("impact", "")).lower() == "high":
                    out.append(dict(titel=e.get("title", "?"), land=e["country"], tijd=_tijd(e["date"]).isoformat()))
            except (KeyError, ValueError, TypeError):
                continue
        return sorted(out, key=lambda e: e["tijd"])

    def ververs(self, nu=None, forceer=False):
        """Haalt de kalender op als hij ouder is dan VERVERS_S. Geeft een foutmelding terug of None."""
        nu = nu or time.time()
        if not forceer and nu - self.opgehaald < VERVERS_S:
            return None
        try:
            raw = self.fetch()
            self.events, self.opgehaald, self.fout = self._filter(raw), nu, None
            tmp = self.cache_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict(opgehaald=nu, events=raw), f)
            os.replace(tmp, self.cache_path)
        except Exception as e:  # netwerk, JSON, ... -> geen pauze, wel melden
            self.fout = f"{type(e).__name__}: {e}"
            self.opgehaald = nu - VERVERS_S + 1800  # binnen 30 min opnieuw proberen
        return self.fout

    def pauze(self, nu_dt=None):
        """Het nieuws-event waarvoor nu gepauzeerd wordt, of None."""
        if not self.aan:
            return None
        nu_dt = nu_dt or datetime.now(timezone.utc)
        for e in self.events:
            t = _tijd(e["tijd"])
            if t - timedelta(minutes=VOOR_MIN) <= nu_dt <= t + timedelta(minutes=NA_MIN):
                return e
        return None

    def volgende(self, nu_dt=None):
        nu_dt = nu_dt or datetime.now(timezone.utc)
        for e in self.events:
            if _tijd(e["tijd"]) + timedelta(minutes=NA_MIN) >= nu_dt:
                return e
        return None

    @staticmethod
    def kort(e, tz_offset_h=None):
        """'Non-Farm Employment Change vr 14:30' in Belgische tijd (CET/CEST)."""
        t = _tijd(e["tijd"])
        if tz_offset_h is None:  # Europese zomertijd: laatste zondag maart t/m laatste zondag oktober
            j = t.year
            start = max(datetime(j, 3, d, 1, tzinfo=timezone.utc) for d in range(25, 32)
                        if datetime(j, 3, d).weekday() == 6)
            eind = max(datetime(j, 10, d, 1, tzinfo=timezone.utc) for d in range(25, 32)
                       if datetime(j, 10, d).weekday() == 6)
            tz_offset_h = 2 if start <= t < eind else 1
        lt = t + timedelta(hours=tz_offset_h)
        dag = ["ma", "di", "wo", "do", "vr", "za", "zo"][lt.weekday()]
        return f"{e['titel']} {dag} {lt:%H:%M}"
