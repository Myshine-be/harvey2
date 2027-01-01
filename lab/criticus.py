"""De criticus: probeert elke trade onderuit te halen. Eén 'blok' of een ontbrekend verplicht gegeven is genoeg om de trade te stoppen."""
import json
from basis import *
OK, BLOK, ONB = "ok", "blok", "onbekend"
LAND = dict(XAUUSD={"USD"}, XAGUSD={"USD"}, EURUSD={"USD", "EUR"}, GBPUSD={"USD", "GBP"}, USDJPY={"USD", "JPY"})

def beoordeel(k, hyp, ctx, recent):
    """k = kans; hyp = rij uit het register; ctx = scan van dit moment; recent = netto R van de laatste papertrades van deze hypothese. Geeft [(vraag, oordeel, uitleg)]."""
    u = []; res = hyp["resultaat"]; st = hyp["status"]; f = ctx["kenmerken"]; r = k["richting"]; R = abs(k["prijs"] - k["stop"]); kost = (ctx["spread"] * 1.2 + .6e-4 * k["prijs"]) / R if R else 9.
    w = []
    if r * (f.get("trend") or 0) < 0: w.append("tegen de uurtrend in")
    if (f.get("vol") or 0) > 1.5: w.append("zeer beweeglijk: stop sneller geraakt")
    if (f.get("volume") or 1) < .5: w.append("weinig activiteit")
    if r * ((f.get("dagpositie") or .5) - .5) > .4: w.append("koopt bij de dagtop of verkoopt bij de dagbodem")
    if kost > .1: w.append(f"kosten {100 * kost:.0f}% van het risico")
    u.append(("Waarom kan deze trade mislukken?", OK, "; ".join(w) or "stop geraakt vóór het doel, geen bijzondere extra risico's gezien"))
    u.append(("Is het signaal statistisch onderbouwd?", *((OK, "gevalideerd") if st == VALIDATED else (OK, "onbewezen: mag alleen oefenen met virtueel geld") if st == INCONCLUSIVE else (BLOK, f"{st}: {hyp['reden']}"))))
    u.append(("Zijn de kosten te hoog?", BLOK if kost > .25 else OK, f"{100 * kost:.0f}% van het risico (grens 25%)" + (f"; spread is {ctx['spread'] / ctx['spread_verwacht']:.1f}x normaal op dit uur" if ctx.get("spread_verwacht") else "")))
    o = []
    if ctx["sessie"] == "buiten de hoofduren": o.append("buiten de hoofduren")
    if ctx["regime"].get("liquiditeit") == "laag": o.append("lage liquiditeit")
    if hyp["type"] == "range" and ctx["regime"].get("richting") in ("op", "neer"): o.append("range-regel in een trendmarkt")
    if hyp["type"] == "trend" and ctx["regime"].get("richting") == "range": o.append("trendregel in een rangemarkt")
    u.append(("Is de markt ongeschikt voor deze strategie?", BLOK if o else OK, "; ".join(o) or f"regime: {ctx['regime'].get('richting', 'onbekend')}"))
    u.append(("Zijn bevestigingen dubbele informatie?", BLOK if k.get("zelfde") else OK, f"zelfde beweging al meegeteld via {k['zelfde']}" if k.get("zelfde") else f"{ctx.get('samen', 1)} signaal/signalen op dit event, geteld als één"))
    kal = ctx["kalender"]
    if kal is None: u.append(("Komt er belangrijk nieuws aan?", ONB, "kalender ontbreekt"))
    else:
        nb = [e for e in kal if e["land"] in LAND.get(k["sym"], {"USD"}) and -900 <= e["t"] - k["t"] <= 1800]; u.append(("Komt er belangrijk nieuws aan?", BLOK if nb else OK, ", ".join(f"{e['land']} {e['titel']}" for e in nb) or "geen zwaar nieuws binnen 30 minuten"))
    n = res.get("n") or 0; u.append(("Is er genoeg onafhankelijke historie?", OK if n >= 100 else BLOK, f"{n} eerdere gevallen (minstens 100)"))
    v = res.get("netto"); u.append(("Is de verwachte netto-opbrengst positief?", ONB if v is None else OK if v > 0 else BLOK, "geen schatting" if v is None else f"{v:+.3f} na kosten in de validatieperiode"))
    if len(recent) < 10: u.append(("Is de strategie recent verslechterd?", OK, f"pas {len(recent)} papertrades, nog geen oordeel"))
    else:
        g = sum(recent) / len(recent); sd = (sum((x - g) ** 2 for x in recent) / (len(recent) - 1)) ** .5; t = g / sd * len(recent) ** .5 if sd else 0.; u.append(("Is de strategie recent verslechterd?", BLOK if t < -1 else OK, f"laatste {len(recent)} papertrades {g:+.2f}R (t {t:+.1f})"))
    return u
def blokkades(u): return [f"{'ONTBREEKT' if o == ONB else 'criticus'}: {q[:-1].lower()} — {x}" for q, o, x in u if o != OK]
