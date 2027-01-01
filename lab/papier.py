"""Interne papertrading en risicobeheer. Virtuele posities op echte bied- en laatprijzen; er gaat niets naar de broker.

Vier manieren van beheer worden bij ELKE kans tegelijk gevolgd:
  vast      stop en doel op 2R          helft     helft dicht op 1R, rest op 2R met stop op de instap
  trailing  stop volgt op 1R afstand    tijd      alleen stop, dicht na de vaste looptijd
Boek 'schaduw' volgt alle kansen (ook afgewezen). Boek 'portefeuille' bevat alleen wat de criticus én het risicobeheer toelaten.
"""
import math, os
from basis import *
PLANNEN = ("vast", "helft", "trailing", "tijd")
CFG = dict(start=3000., vertraging=1., max_wacht=60., slip_deel=.1, commissie_bp=.3, weggelopen=.5,
           risico=.0025, dagverlies=.05, max_open_risico=.015, max_usd=3., max_posities=5, max_per_dag=8, max_spread=3., max_oud=15., afkoel=3600, max_verlies_rij=3, max_terugval=.15, max_fouten=20)

class Positie:
    def __init__(p, d): p.__dict__.update(d)
    @classmethod
    def nieuw(c, kans, boek, plan, eind): return c(dict(kans=kans["id"], boek=boek, plan=plan, sym=kans["sym"], hyp=kans["hyp"], r=kans["richting"], t_sig=kans["t"], stop=kans["stop"], doel=kans.get("doel"), eind=eind, ref=kans["prijs"],
                   t_in=None, p_in=None, m_in=None, R=None, tp=None, rest=1., bruto=0., netto=0., mfe=0., mae=0., risico=kans.get("risico", 0.), eenheden=0., dicht=None))
    def tik(p, t, bid, ask):
        """Verwerkt één koers. Geeft True als de positie klaar is (dicht of gemist)."""
        sp = ask - bid; slip = CFG["slip_deel"] * sp; mid = (bid + ask) / 2; kom = CFG["commissie_bp"] * 1e-4
        if p.p_in is None:
            if t < p.t_sig + CFG["vertraging"]: return False
            px = (ask + slip) if p.r == 1 else (bid - slip); R = p.r * (px - p.stop); R0 = p.r * (p.ref - p.stop)
            if t > p.t_sig + CFG["max_wacht"]: p.dicht = "GEMIST: geen koers op tijd"; return True
            if R <= 0 or R0 <= 0 or abs(px - p.ref) > CFG["weggelopen"] * R0 or t >= p.eind: p.dicht = "GEMIST: koers weggelopen"; return True
            p.t_in, p.p_in, p.m_in, p.R = t, px, mid, R; p.netto -= kom * px / R
            p.tp = p.doel if p.doel and p.r * (p.doel - px) > 0 else px + p.r * 2 * R; return False
        uit = bid if p.r == 1 else ask; f = p.r * (uit - p.p_in) / p.R; p.mfe, p.mae = max(p.mfe, f), min(p.mae, f)
        def sluit(deel, px, m, waarom=None):
            p.bruto += deel * p.r * (m - p.m_in) / p.R; p.netto += deel * (p.r * (px - p.p_in) / p.R - kom * px / p.R); p.rest -= deel
            if waarom: p.dicht, p.t_uit, p.p_uit = waarom, t, px
        if p.r * (uit - p.stop) <= 0: sluit(p.rest, uit - p.r * slip, mid, "stop"); return True
        if p.plan == "vast" and p.r * (uit - p.tp) >= 0: sluit(p.rest, p.tp, p.tp + p.r * sp / 2, "doel"); return True
        if p.plan == "helft":
            if p.rest == 1. and f >= 1: px = p.p_in + p.r * p.R; sluit(.5, px, px + p.r * sp / 2); p.stop = p.p_in
            if p.rest < 1. and p.r * (uit - p.p_in) >= 2 * p.R: px = p.p_in + p.r * 2 * p.R; sluit(p.rest, px, px + p.r * sp / 2, "doel"); return True
        if p.plan == "trailing": n = uit - p.r * p.R; p.stop = max(p.stop, n) if p.r == 1 else min(p.stop, n)
        if t >= p.eind: sluit(p.rest, uit - p.r * slip, mid, "tijd"); return True
        return False
    def nu_R(p, bid, ask):
        """Netto stand als hij nu dicht zou gaan, kosten inbegrepen."""
        if p.p_in is None: return 0.
        uit = bid if p.r == 1 else ask; return p.netto + p.rest * p.r * (uit - p.r * CFG["slip_deel"] * (ask - bid) - p.p_in) / p.R
    def open_risico(p):
        """Wat er nog verloren kan gaan, in R."""
        if p.p_in is None: return 1.
        return max(0., -(p.netto + p.rest * p.r * (p.stop - p.p_in) / p.R))

class Risico:
    """Harde grenzen. Inzet per trade is een vast, klein percentage: nooit hoger na winst of verlies (geen martingale)."""
    def __init__(s, db, cfg=CFG):
        s.db, s.c = db, cfg; d = lees(db, "risico", {}); s.saldo = d.get("saldo", cfg["start"]); s.piek = d.get("piek", s.saldo); s.dag = d.get("dag"); s.dagstart = d.get("dagstart", s.saldo); s.blok = d.get("blok"); s.nood = d.get("nood")
        s.rij = d.get("rij", 0); s.laatste_verlies = d.get("laatste_verlies", {}); s.n = d.get("n", 0); s.fouten = 0
    def bewaar(s): zet(s.db, "risico", dict(saldo=s.saldo, piek=s.piek, dag=s.dag, dagstart=s.dagstart, blok=s.blok, nood=s.nood, rij=s.rij, laatste_verlies=s.laatste_verlies, n=s.n))
    def nieuwe_dag(s, dag):
        if dag == s.dag: return
        if s.dag: s.db.execute("INSERT OR REPLACE INTO dag VALUES(?,?,?,?)", (s.dag, s.dagstart, s.saldo, s.blok))
        s.dag, s.dagstart, s.blok, s.rij, s.n = dag, s.saldo, None, 0, 0; s.bewaar()
    def vermogen(s, posities, koers): return s.saldo + sum(p.risico * p.nu_R(*koers[p.sym][1:3]) for p in posities if p.sym in koers)
    def bewaak(s, posities, koers):
        """Bij elke koers: dagverlies (met open verlies en kosten) en noodstop. Eenmaal geblokkeerd blijft de hele dag geblokkeerd."""
        v = s.vermogen(posities, koers); s.piek = max(s.piek, v)
        if not s.blok and v <= s.dagstart * (1 - s.c["dagverlies"]) + 1e-9: s.blok = f"dagverlies {100 * (1 - v / s.dagstart):.1f}%"; s.bewaar()
        if not s.nood:
            w = "bestand NOODSTOP gevonden" if os.path.exists(os.path.join(HERE, "NOODSTOP")) else f"terugval {100 * (1 - v / s.piek):.0f}% vanaf de top" if v <= s.piek * (1 - s.c["max_terugval"]) else f"{s.fouten} fouten op rij" if s.fouten >= s.c["max_fouten"] else None
            if w: s.nood = w; s.bewaar()
        return v
    def inzet(s): return s.c["risico"] * min(s.saldo, s.dagstart, s.c["start"])
    def mag(s, kans, posities, koers, t, spread_normaal, usd_per_eenheid):
        """Lijst met redenen waarom een nieuwe positie NIET mag. Leeg = toegestaan."""
        n = []; c = s.c; q = koers.get(kans["sym"]); inz = s.inzet(); v = s.vermogen(posities, koers)
        if s.nood: n.append("noodstop: " + s.nood)
        if s.blok: n.append("dagblokkade: " + s.blok)
        if not q or t - q[0] > c["max_oud"]: n.append("koers te oud of ontbreekt")
        if q and spread_normaal and q[2] - q[1] > c["max_spread"] * spread_normaal: n.append("extreme spread")
        o = sum(p.risico * p.open_risico() for p in posities)
        if o + inz > c["max_open_risico"] * s.saldo + 1e-9: n.append("maximaal gezamenlijk risico bereikt")
        if v - o - inz < s.dagstart * (1 - c["dagverlies"]): n.append("deze trade kan het dagverlies over de grens duwen")
        if len(posities) >= c["max_posities"]: n.append("maximaal aantal posities")
        if s.n >= c["max_per_dag"]: n.append("maximaal aantal trades vandaag")
        if any(p.sym == kans["sym"] for p in posities): n.append("al een positie in deze markt (geen bijkopen)")
        if t - s.laatste_verlies.get(kans["sym"], -1e9) < c["afkoel"]: n.append("afkoelperiode na verlies")
        if s.rij >= c["max_verlies_rij"]: n.append(f"{s.rij} verliezen op rij vandaag")
        usd = sum(p.usd for p in posities) + usd_per_eenheid * kans["eenheden"]
        if abs(usd) > c["max_usd"] * s.saldo: n.append("maximale dollarblootstelling bereikt")
        return n
    def boek(s, p, t):
        e = p.risico * p.netto; s.saldo += e; s.rij = s.rij + 1 if e < 0 else 0
        if e < 0: s.laatste_verlies[p.sym] = t
        s.bewaar(); return e
