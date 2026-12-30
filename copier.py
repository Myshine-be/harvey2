"""Harvey 2.0 — kopieerbot: leest SMC ANALYSIS GOLD live mee en kopieert elke goud-call op je MT5-DEMO.

Wat hij doet:
  - Elk nieuw bericht, elke bewerking en elke wissing wordt met tijdstempel gelogd in telegram/live_log.jsonl
    (zo kan de groep het verleden niet meer opsmukken).
  - Een call (XAUUSD BUY/SELL + STOP LOSS/SL + TP1..TP5) wordt METEEN uitgevoerd: per TP één positie van
    LOTS_PER_PART lot, met de stop-loss van de call en die TP als doel.
  - Een deel waarvan de TP al voorbij is bij instap, wordt niet geopend. Staat de prijs al voorbij de stop-loss -> overslaan.
  - Stop van de groep blijft staan (geen breakeven: getest op 399 calls, +0,19R tegen +0,12R). Na 24 uur: alles sluiten.
  - Harvey volgt de EERSTE versie van een call. Latere bewerkingen worden enkel gelogd.
Veiligheid: weigert een echt account (alleen demo), max MAX_OPEN_CALLS calls tegelijk, dagstop DAILY_STOP.

    python copier.py            (of dubbelklik START_KOPIEERBOT.bat)
"""
import asyncio
import contextlib
import json
import logging
import os
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from audit_signals import parse, num, RE_SL, RE_TP, NUM  # noqa: E402  (dezelfde lezer als de audit)
import re  # noqa: E402

GROUP = "SMC ANALYSIS GOLD"
SYMBOL = "XAUUSD"
LOTS_PER_PART = 0.01
MAX_PARTS = 5
MAGIC = 202611
MAX_OPEN_CALLS = 3
DAILY_STOP = 0.05          # -5% op een dag: geen nieuwe calls meer die dag
TIMEOUT_H = 24
BREAKEVEN = False          # 13-10-2026: test op 399 calls -> zonder breakeven beter (be_varianten.py)
DEVIATION = 30             # max 30 punten ($0,30) slippage bij uitvoering
# 07-12-2026 (tips van succesvolle bots, VOORAF vastgelegd; effect wordt gemeten via de logs):
NEWS_PAUSE = True          # geen nieuwe calls rond zwaar USD-nieuws (nieuws.py: 30 min voor/na)
MAX_RISK_CALL = 0.025      # "ZIT UIT": één call riskeert (alle delen op de stop) max 2,5% van de equity
MAX_RISK_TOTAL = 0.06      # "ZIT UIT": alle open Harvey-trades samen (alle groepen) max 6% van de equity
HARVEY_MAGICS = range(202611, 202620)  # magic numbers van alle Harvey-groepen op dit account
HARTSLAG_S = 1800          # elk half uur een hartslag-regel in het log: bewijs dat Harvey leeft
DOOF_H = 12                # zo lang geen enkel bericht van een groep op een werkdag -> waarschuwing
START_TIME = time.time()
# 14-12-2026 Tijdmachine (tijdmachine.py): per call 10.000 replays van 24 u goud. Historisch getest op 619 calls
# (tools/tijdmachine_test.py): GESLAAGD als voorspeller, maar de geschiedenis is te mooi (gewiste verliezers).
# Daarom eerst LIVE IN SCHADUW: alleen in de melding en het log, nooit als filter tot >= 30 live calls het bevestigen.
TIJDMACHINE = True
TIJDMACHINE_FILTER = False  # NIET aanzetten zonder live bewijs (zie docs/IDEEEN.md)
BUILD = "dev"              # vingerafdruk van de code (bewijs.py), gezet bij de start
NIEUWS = None              # nieuws.Nieuws, gezet bij de start (gedeeld door alle groepen)
LOG_JSONL = os.path.join(HERE, "telegram", "live_log.jsonl")
STATE = os.path.join(HERE, "copier_state.json")
PAUSE_FLAG = os.path.join(HERE, "harvey_pauze.flag")  # bestaat = pauze (blijft na herstart)
# Per Harvey-instantie (14-10-2026). Zonder argument = Harvey 1, exact zoals voorheen.
# "python copier.py goldfx" = Harvey 2: leest instance_goldfx.txt en gebruikt eigen bestanden.
INSTANCE = None
MT5_PATH = None            # pad naar terminal64.exe van DE MT5 waarin dit account ingelogd is
EXPECT_LOGIN = None        # accountnummer; ander account in die MT5 -> weigeren
LABEL = ""                 # voorvoegsel in meldingen, bv. "[Harvey 2] "
LOGFILE = os.path.join(HERE, "kopieerbot.log")
SESSION = os.path.join(HERE, "harvey_telegram")
MELDING_CFG = os.path.join(HERE, "melding_config.txt")
MODUS = "kopie"            # "kopie" = Telegram-groep kopiëren, "zelf" = Harvey handelt zelfstandig (zelf.py)
COMMANDS = True            # luistert deze Harvey naar /commando's? (maar één Harvey per bot mag luisteren)


def _read_kv(path):
    cfg = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    return cfg


def configure(name):
    """Laadt instance_<name>.txt (sleutel=waarde) en zet de instellingen van deze Harvey."""
    global INSTANCE, GROUP, LOTS_PER_PART, MAGIC, LOG_JSONL, STATE, PAUSE_FLAG, MT5_PATH, EXPECT_LOGIN, LABEL
    global LOGFILE, SESSION, MELDING_CFG, COMMANDS, MODUS, parse
    _use(_DEFAULTS)  # 28-10-2026: elke instantie start van de standaard (Harvey 1), niet van de vorige
    cfg = {}
    path = os.path.join(HERE, f"instance_{name}.txt")
    if os.path.exists(path):
        cfg = _read_kv(path)
    elif name != "harvey1":
        raise SystemExit(f"{os.path.basename(path)} niet gevonden.")
    INSTANCE = name
    MT5_PATH = cfg.get("mt5_path") or None
    EXPECT_LOGIN = int(cfg["login"]) if cfg.get("login", "").isdigit() else None
    if name == "harvey1":          # Harvey 1 houdt al zijn bestaande bestanden
        return cfg
    GROUP = cfg.get("group", GROUP)
    LOTS_PER_PART = float(cfg.get("lots", LOTS_PER_PART))
    if not cfg.get("magic", "").isdigit():
        raise SystemExit("magic ontbreekt in instance-bestand")
    MAGIC = int(cfg["magic"])
    if MAGIC == 202611:
        raise SystemExit("Harvey 2 mag niet hetzelfde magic number gebruiken als Harvey 1.")
    LABEL = cfg.get("label", f"[{name}]") + " "
    LOG_JSONL = os.path.join(HERE, "telegram", f"live_log_{name}.jsonl")
    STATE = os.path.join(HERE, f"copier_state_{name}.json")
    PAUSE_FLAG = os.path.join(HERE, f"harvey_pauze_{name}.flag")
    LOGFILE = os.path.join(HERE, f"kopieerbot_{name}.log")
    SESSION = os.path.join(HERE, f"harvey_{name}")
    # 26-10-2026: "melding=melding_config.txt" = dezelfde bot als Harvey 1 gebruiken; dan "commandos=uit"
    MELDING_CFG = os.path.join(HERE, cfg.get("melding") or f"melding_config_{name}.txt")
    COMMANDS = cfg.get("commandos", "aan").lower() != "uit"
    MODUS = cfg.get("modus", "kopie").lower()  # 15-12-2026: "zelf" = zelfstandig handelen (zelf.py)
    if cfg.get("parser") == "goldfx":
        parse = parse_goldfx_live
    return cfg


# 28-10-2026: meerdere groepen in ÉÉN proces (één Telegram-login). Twee processen met een gekopieerde
# sessie werkte niet: Telegram stuurt de updates van één login maar naar één verbinding -> Harvey 1 was doof.
# Elke instantie = een "profiel" (de instellingen hierboven); alles draait in één asyncio-draad en wisselt
# het profiel vóór elke aanroep (profiel()).
_KEYS = ("MODUS", "INSTANCE", "GROUP", "LOTS_PER_PART", "MAGIC", "LOG_JSONL", "STATE", "PAUSE_FLAG", "MT5_PATH",
         "EXPECT_LOGIN", "LABEL", "LOGFILE", "SESSION", "MELDING_CFG", "COMMANDS", "parse")


def _snap():
    return {k: globals()[k] for k in _KEYS}


def _use(s):
    globals().update(s)


@contextlib.contextmanager
def profiel(s):
    oud = _snap()
    _use(s)
    try:
        yield
    finally:
        _use(oud)


def parse_goldfx_live(msg):
    """GOLD FX-lezer voor live. 28-10-2026: de groep zet BUY/SELL soms als Telegram-emoji
    ("GOLD 🔤🔤 ZONE 4024--4027", "GOLD 🔤🔤 NOW 3992_3989") -> geen richting in de tekst.
    Dan richting afleiden uit de stop-loss (onder instap = BUY) en controleren met TP's en pijlen (🔼/🔽)."""
    from audit_goldfx import parse as p_audit, RE_SL as G_SL, f as G_F
    c = p_audit(msg)
    if c is not None:
        return c
    t = unicodedata.normalize("NFKC", msg.get("text") or "")
    m = RE_GFX_EMOJI.search(t)
    sl = G_SL.search(t)
    tps = [G_F(x) for x in RE_GFX_TP.findall(t)]  # "TP¹ 🔽 4020": pijl-emoji tussen nummer en prijs
    if not m or not sl or not tps:
        return None
    entry, stop = G_F(m.group(1)), G_F(sl.group(1))
    if stop == entry:
        return None
    d = 1 if stop < entry else -1
    if (d == 1 and "🔽" in t) or (d == -1 and "🔼" in t):
        return None  # pijlen spreken de stop tegen: niet gokken
    if any(d * (tp - entry) <= 0 for tp in tps):
        return None
    return dict(id=msg["id"], dir=d, entry=entry, sl=stop, tps=tps, edited=bool(msg.get("edit_date")))


RE_GFX_EMOJI = re.compile(r"(?:GOLD|XAU\s*USD)\w*\s*[^\w\s]*\s*(?:ZONE|NOW)\s*[.:@]?\s*" + NUM
                          + r"(?:\s*[-_/]+\s*" + NUM + r")?", re.I)

RE_GFX_TP = re.compile(r"\bTP\s*(?:\d(?!\d))?\s*[^\w\s]*\s*[.:\-]?\s*\(?\s*" + NUM, re.I)

log = logging.getLogger("kopieerbot")


class _LabelFilter(logging.Filter):
    """Zet het label van het actieve profiel (bv. "[GOLD FX] ") voor elke regel van Harvey zelf."""
    def filter(self, record):
        if LABEL and isinstance(record.msg, str) and not record.msg.startswith(LABEL):
            record.msg = LABEL + record.msg
        return True


_DEFAULTS = _snap()

# VIP-vorm (doorgestuurd uit hun betaald kanaal): "#GOLD_SELL NOW 4188/4191 ... TP¹ : 4185 ... STOP LOSS : 4198"
# 13-10-2026: alleen MEEKIJKEN (niet kopiëren). Harvey logt de call + hoe oud de doorgestuurde post is,
# vip_test.py rekent later uit of verse (< VIP_FRESH_S) VIP-calls winst gaven. Pas daarna eventueel kopiëren.
RE_VIP = re.compile(r"GOLD[_\s]*(BUY|SELL)\w*\s*(?:NOW)?\s*[:@]?\s*" + NUM + r"(?:\s*[/\-]\s*" + NUM + r")?", re.I)
VIP_FRESH_S = 300


def parse_vip(msg):
    t = unicodedata.normalize("NFKC", msg.get("text") or "")
    m, sl = RE_VIP.search(t), RE_SL.search(t)
    tps = sorted((int(k), num(v)) for k, v in RE_TP.findall(t))
    if not m or not sl or not tps:
        return None
    d = 1 if m.group(1).upper() == "BUY" else -1
    call = dict(dir=d, entry=num(m.group(2)), zone=num(m.group(3)) if m.group(3) else None,
                sl=num(sl.group(1)), tps=[v for _, v in tps])
    if d * (call["entry"] - call["sl"]) <= 0 or any(d * (tp - call["entry"]) <= 0 for tp in call["tps"]):
        return None
    return call


def norm(name):
    return " ".join(unicodedata.normalize("NFKC", name or "").lower().split())


def jlog(event, **kw):
    os.makedirs(os.path.dirname(LOG_JSONL), exist_ok=True)
    rec = dict(event=event, logged_utc=datetime.now(timezone.utc).isoformat(), **kw)
    with open(LOG_JSONL, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


class Copier:
    def __init__(self, mt5, allow_live=False, notify=None):
        self.mt5 = mt5
        self.allow_live = allow_live
        self.notify = notify or (lambda text: None)
        self.calls = {}  # msg_id -> dict(opened, entry, dir, tickets, be_done, tp1_ticket)
        self.day, self.day_start = None, None
        self.paused = os.path.exists(PAUSE_FLAG)
        self.last_msg = time.time()  # laatste bericht van de groep (bewijs dat Harvey nog "hoort")
        self._load()

    # ---------------------------------------------------------- staat
    def _load(self):
        if os.path.exists(STATE):
            with open(STATE) as f:
                self.calls = {int(k): v for k, v in json.load(f).items()}

    def _save(self):
        with open(STATE + ".tmp", "w") as f:
            json.dump(self.calls, f, indent=1)
        os.replace(STATE + ".tmp", STATE)

    # ---------------------------------------------------------- MT5
    def connect(self):
        m = self.mt5
        if not (m.initialize(path=MT5_PATH) if MT5_PATH else m.initialize()):
            raise SystemExit(f"MT5 start niet: {m.last_error()}")
        acc = m.account_info()
        if EXPECT_LOGIN and acc.login != EXPECT_LOGIN:
            m.shutdown()
            raise SystemExit(f"GEWEIGERD: deze MT5 is ingelogd op account {acc.login}, verwacht {EXPECT_LOGIN}.")
        if acc.trade_mode != m.ACCOUNT_TRADE_MODE_DEMO and not self.allow_live:
            m.shutdown()
            raise SystemExit("GEWEIGERD: dit is geen demo-account. De kopieerbot draait alleen op demo.")
        if not m.symbol_select(SYMBOL, True):
            raise SystemExit(f"{SYMBOL} niet gevonden bij je broker.")
        log.info(f"MT5 verbonden: account {acc.login} (DEMO), equity {acc.equity:.2f} {acc.currency}")

    def _filling(self, info):
        if info.filling_mode & 1:
            return self.mt5.ORDER_FILLING_FOK
        if info.filling_mode & 2:
            return self.mt5.ORDER_FILLING_IOC
        return self.mt5.ORDER_FILLING_RETURN

    @staticmethod
    def _eur(x):
        return f"{'+' if x >= 0 else '-'}€{abs(x):.2f}".replace(".", ",")

    def _risk_eur(self, d, price, sl, n_parts):
        """Risico in EUR als alle delen hun stop raken (goud: contractgrootte x $, omgerekend via EURUSD)."""
        m = self.mt5
        cs = getattr(m.symbol_info(SYMBOL), "trade_contract_size", 100) or 100
        fx = getattr(m.symbol_info_tick("EURUSD"), "bid", 1.12) or 1.12
        fx = fx if 0.5 < fx < 2 else 1.12
        return abs(price - sl) * cs * LOTS_PER_PART * n_parts / fx

    def _controle_tekst(self, d, entry, sl, tps, eq, r_call, r_open):
        """14-12-2026 (idee: trader-risk): de risicocontrole van deze call als checklist, met de cijfers."""
        def pct(x):
            return f"{x / eq * 100:.1f}%".replace(".", ",") if eq else "?"
        rr1 = d * (tps[0] - entry) / (d * (entry - sl)) if tps and d * (entry - sl) > 0 else 0
        ruimte = (DAILY_STOP * self.day_start + self._harvey_pnl_today()) if self.day_start else None
        regels = ["✅ Controle:",
                  f"• stop staat in MT5 ✓",
                  f"• risico deze call {pct(r_call)} (max {MAX_RISK_CALL * 100:g}%) ✓".replace(".", ","),
                  f"• samen met open trades {pct(r_open + r_call)} (max {MAX_RISK_TOTAL * 100:g}%) ✓",
                  "• geen zwaar nieuws ✓" if NIEUWS and NEWS_PAUSE else "• nieuwskalender niet actief",
                  f"• ruimte tot dagstop {self._eur(ruimte)[1:]} ✓" if ruimte is not None else "• dagstop actief ✓",
                  f"• R:R eerste deel {rr1:.2f}".replace(".", ",") + (" (laag, alleen info)" if rr1 < 1 else "")]
        return "\n".join(regels)

    def _tijdmachine(self, mid, d, entry, sl, tps):
        """14-12-2026: 10.000 replays van de volgende 24 u uit de eigen M5-koersen van goud (alleen INFO, zie TIJDMACHINE).
        Mag Harvey nooit laten vastlopen: elke fout -> geen Tijdmachine voor deze call."""
        if not TIJDMACHINE:
            return None
        try:
            import numpy as np
            import tijdmachine as TM
            m = self.mt5
            rates = m.copy_rates_from_pos(SYMBOL, m.TIMEFRAME_M5, 0, TM.POOL_DAGEN * 288 + 300)
            if rates is None or len(rates) < 1000:
                return None
            t = np.asarray(rates["time"]).astype("datetime64[s]").astype("datetime64[ns]")
            nu = t[-1]  # de bar die nog loopt: niet in de pool, de replay begint hier
            pool = TM.maak_pool(t, rates["open"], rates["high"], rates["low"], rates["close"], nu)
            point = getattr(m.symbol_info(SYMBOL), "point", 0.01) or 0.01
            res = TM.simuleer(d, entry, sl, tps, pool, nu, spread=float(np.median(rates["spread"])) * point)
            if res:
                jlog("tijdmachine", id=mid, ev=round(res["ev"], 4), tp1_eerst=res["tp1_eerst"],
                     stop_eerst=res["stop_eerst"], groen=res["groen"], oordeel=res["oordeel"], n=res["n"], seed=res["seed"])
                log.info(f"call {mid}: tijdmachine {res['ev']:+.3f}R ({res['oordeel']}), "
                         f"TP1 eerst {res['tp1_eerst']:.0%}, stop eerst {res['stop_eerst']:.0%}")
            return res
        except Exception as e:  # noqa: BLE001 — info-functie, mag nooit een trade breken
            log.warning(f"call {mid}: tijdmachine mislukt ({type(e).__name__}: {e})")
            return None

    @staticmethod
    def _tm_schaduw(ev):
        """Live schaduwtest van de Tijdmachine: echte uitkomst van calls met verwacht > 0 vs <= 0."""
        tm = {e["id"]: e["ev"] for e in ev if e.get("event") == "tijdmachine"}
        done = [(tm[e["id"]], e["R"]) for e in ev if e.get("event") == "afgesloten" and e.get("id") in tm]
        if not done:
            return "🕰 Tijdmachine (schaduw): nog geen afgesloten calls met voorspelling"
        pos = [r for v, r in done if v > 0]
        neg = [r for v, r in done if v <= 0]
        f = lambda x: f"{sum(x) / len(x):+.2f}R (n={len(x)})" if x else "-"
        return f"🕰 Tijdmachine (schaduw, {len(done)}/30 calls): verwacht > 0 → echt {f(pos)} | ≤ 0 → echt {f(neg)}"

    def _open_risk_eur(self):
        """Risico van ALLE open Harvey-trades op dit account (alle groepen), als ze allemaal hun stop raken."""
        m = self.mt5
        cs = getattr(m.symbol_info(SYMBOL), "trade_contract_size", 100) or 100
        fx = getattr(m.symbol_info_tick("EURUSD"), "bid", 1.12) or 1.12
        fx = fx if 0.5 < fx < 2 else 1.12
        return sum(abs(p.price_open - p.sl) * cs * p.volume / fx for p in (m.positions_get(symbol=SYMBOL) or [])
                   if getattr(p, "magic", None) in HARVEY_MAGICS and getattr(p, "sl", 0))

    def _open_calls(self):
        return [k for k, v in self.calls.items() if not v.get("closed")]

    def _harvey_pnl_today(self, magic=None):
        """Winst/verlies van ENKEL Harvey's eigen trades vandaag (gesloten + nog open), in EUR.
        Andere trades op hetzelfde account (handmatig, andere bots) tellen niet mee."""
        m = self.mt5
        mg = magic or MAGIC
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            deals = m.history_deals_get(start, datetime.now(timezone.utc) + timedelta(hours=1)) or []
        except TypeError:
            deals = []
        closed = sum(getattr(d, "profit", 0) + getattr(d, "swap", 0) + getattr(d, "commission", 0)
                     for d in deals if getattr(d, "magic", None) == mg)
        floating = sum(getattr(p, "profit", 0) for p in (m.positions_get(symbol=SYMBOL) or [])
                       if getattr(p, "magic", None) == mg)
        return closed + floating

    def _daily_ok(self):
        acc = self.mt5.account_info()
        today = datetime.now(timezone.utc).date().isoformat()
        if self.day != today:
            self.day, self.day_start = today, acc.balance if hasattr(acc, "balance") else acc.equity
        pnl = self._harvey_pnl_today()
        self.last_pnl = pnl
        return pnl > -DAILY_STOP * self.day_start

    # ---------------------------------------------------------- berichten
    def on_new(self, msg):
        self.last_msg = time.time()
        jlog("nieuw", id=msg["id"], date=msg["date"], text=msg.get("text", ""))
        call = parse(msg)
        if call is None:  # VIP-meekijken alleen voor SMC ANALYSIS GOLD (Harvey 1)
            return self._vip_watch(msg) if INSTANCE in (None, "harvey1") else None
        if msg["id"] in self.calls:
            return "al gekopieerd"
        for k, v in self.calls.items():  # zelfde call opnieuw gepost/doorgestuurd binnen 3 uur
            if (not v.get("skipped") and v.get("dir") == call["dir"] and v.get("sl") == call["sl"]
                    and v.get("gepost") == call["entry"] and time.time() - v.get("opened", 0) < 3 * 3600):
                jlog("dubbel", id=msg["id"], zelfde_als=k)
                return f"dubbel (zelfde als call {k})"
        if self.paused:
            return self._skip(msg["id"], "gepauzeerd via Telegram (stuur /hervat om weer te kopiëren)")
        if len(self._open_calls()) >= MAX_OPEN_CALLS:
            return self._skip(msg["id"], "max aantal open calls")
        ev = NIEUWS.pauze() if (NEWS_PAUSE and NIEUWS) else None
        if ev:
            return self._skip(msg["id"], f"nieuwspauze: {NIEUWS.kort(ev)} (30 min voor/na)")
        if not self._daily_ok():
            return self._skip(msg["id"], f"dagstop geraakt (Harvey vandaag {self._eur(self.last_pnl)})")
        return self._execute(msg["id"], call)

    def _vip_watch(self, msg):
        """VIP-call: niet kopiëren, wel vastleggen (voor vip_test.py)."""
        vip = parse_vip(msg)
        if vip is None:
            return None
        age = None
        if msg.get("fwd_date"):
            age = (datetime.fromisoformat(msg["date"]) - datetime.fromisoformat(msg["fwd_date"])).total_seconds()
        tick = self.mt5.symbol_info_tick(SYMBOL)
        px = (tick.ask if vip["dir"] == 1 else tick.bid) if tick else None
        fresh = age is not None and age <= VIP_FRESH_S
        jlog("vip_call", id=msg["id"], date=msg["date"], fwd_date=msg.get("fwd_date"), age_s=age, vers=fresh,
             prijs_nu=px, **vip)
        oud = "onbekend" if age is None else (f"{age / 60:.0f} min" if age < 7200 else f"{age / 3600:.1f} uur")
        self.notify(f"👀 VIP-call gezien ({'BUY' if vip['dir'] == 1 else 'SELL'} {vip['entry']:g}), NIET gekopieerd — test.\n"
                    f"Origineel {oud} oud, prijs nu {px}.")
        return f"VIP-call gelogd (niet gekopieerd), {oud} oud"

    def on_edit(self, msg):
        self.last_msg = time.time()
        jlog("bewerkt", id=msg["id"], date=msg["date"], edit_date=msg.get("edit_date"), text=msg.get("text", ""))

    def on_delete(self, ids):
        self.last_msg = time.time()
        jlog("gewist", ids=list(ids))
        hit = [i for i in ids if i in self.calls]
        if hit:
            log.warning(f"De groep wiste call(s) die Harvey kopieerde: {hit}")
            self.notify(f"⚠️ De groep heeft {len(hit)} call(s) GEWIST die Harvey kopieerde. Harvey beheert ze gewoon verder.")

    def _skip(self, mid, why):
        log.info(f"call {mid} overgeslagen: {why}")
        jlog("overgeslagen", id=mid, reden=why)
        self.calls[mid] = dict(closed=True, skipped=why)
        self._save()
        self.notify(f"⏭️ Call overgeslagen\nReden: {why}")
        return "overgeslagen: " + why

    def _execute(self, mid, call):
        m = self.mt5
        info = m.symbol_info(SYMBOL)
        tick = m.symbol_info_tick(SYMBOL)
        d = call["dir"]
        price = tick.ask if d == 1 else tick.bid
        exit_side = tick.bid if d == 1 else tick.ask
        if d * (exit_side - call["sl"]) <= 0:
            return self._skip(mid, f"prijs {price} al voorbij stop-loss {call['sl']}")
        min_dist = (info.trade_stops_level + 1) * info.point
        plan = [(i, tp) for i, tp in enumerate(call["tps"][:MAX_PARTS]) if d * (tp - price) > min_dist]
        skipped_parts = [i + 1 for i, tp in enumerate(call["tps"][:MAX_PARTS]) if d * (tp - price) <= min_dist]
        eq, r_call, r_open = 0, 0.0, 0.0
        if plan:  # 07-12-2026 "ZIT UIT": zelfs het kleinste lot zou te veel riskeren -> overslaan
            eq = getattr(m.account_info(), "equity", 0) or 0
            r_call = self._risk_eur(d, price, call["sl"], len(plan))
            r_open = self._open_risk_eur()
            if eq and r_call > MAX_RISK_CALL * eq:
                return self._skip(mid, f"ZIT UIT: risico {self._eur(r_call)[1:]} = {r_call / eq * 100:.1f}% van de "
                                       f"equity (max {MAX_RISK_CALL * 100:g}%)")
            if eq and r_open + r_call > MAX_RISK_TOTAL * eq:
                return self._skip(mid, f"ZIT UIT: samen met de open trades {(r_open + r_call) / eq * 100:.1f}% "
                                       f"risico (max {MAX_RISK_TOTAL * 100:g}%)")
        tickets = []
        for i, tp in plan:
            req = dict(action=m.TRADE_ACTION_DEAL, symbol=SYMBOL, volume=LOTS_PER_PART,
                       type=m.ORDER_TYPE_BUY if d == 1 else m.ORDER_TYPE_SELL, price=price,
                       sl=round(call["sl"], info.digits), tp=round(tp, info.digits), deviation=DEVIATION,
                       magic=MAGIC, comment=f"H2C {mid} TP{i + 1}", type_time=m.ORDER_TIME_GTC,
                       type_filling=self._filling(info))
            res = m.order_send(req)
            if res is None or res.retcode != m.TRADE_RETCODE_DONE:
                log.warning(f"call {mid} TP{i + 1}: order mislukt ({res.retcode if res else m.last_error()})")
                if res is not None and res.retcode == 10027 and not getattr(self, "_algo_gemeld", False):
                    self._algo_gemeld = True  # 15-12-2026: MT5 weigerde alles omdat Algo Trading uit stond
                    self.notify("⛔ MT5 weigert de order: **Algo Trading staat UIT**.\n"
                                "Klik in MT5 bovenaan op 'Algo Trading' (groen = aan). Zonder dat kan Harvey niets openen.")
                continue
            tickets.append(dict(tp_nr=i + 1, ticket=res.order, price=res.price))
        if not tickets:
            return self._skip(mid, f"geen enkel deel geopend (TP's al voorbij: {skipped_parts})")
        entry = sum(t["price"] for t in tickets) / len(tickets)
        risk = self._risk_eur(d, entry, call["sl"], len(tickets))
        self.calls[mid] = dict(opened=time.time(), dir=d, entry=entry, gepost=call["entry"], sl=call["sl"], tps=call["tps"],
                               tickets=tickets, be_done=False, closed=False, risk_eur=risk)
        tp_txt = " / ".join(f"{tp:g}" for tp in call["tps"][:MAX_PARTS])
        extra = f"\n(TP{', TP'.join(map(str, skipped_parts))} al voorbij: niet geopend)" if skipped_parts else ""
        open_tps = [call["tps"][t["tp_nr"] - 1] for t in tickets]
        controle = self._controle_tekst(d, entry, call["sl"], open_tps, eq, risk, r_open)
        tm = self._tijdmachine(mid, d, entry, call["sl"], open_tps)
        if tm:
            self.calls[mid]["tm_ev"] = tm["ev"]
        self.notify(f"{'🟢 BUY' if d == 1 else '🔴 SELL'} XAUUSD — "
                    f"{'Harvey handelt ZELF' if MODUS == 'zelf' else 'Harvey kopieert'}\n"
                    f"Instap {entry:.2f} ({'limiet' if MODUS == 'zelf' else 'gepost'} {call['entry']:g})\nSL {call['sl']:g}\nTP {tp_txt}\n"
                    f"{len(tickets)} × {LOTS_PER_PART} lot — risico ≈ {self._eur(risk)[1:]}{extra}\n\n{controle}"
                    + (f"\n{__import__('tijdmachine').tekst(tm)}" if TIJDMACHINE else ""))
        self._save()
        jlog("uitgevoerd", id=mid, dir=d, gepost=call["entry"], instap=entry, sl=call["sl"], tps=call["tps"],
             delen=[t["tp_nr"] for t in tickets], overgeslagen_delen=skipped_parts)
        log.info(f"call {mid}: {'BUY' if d == 1 else 'SELL'} {len(tickets)}x{LOTS_PER_PART} @ {entry:.2f} "
                 f"(gepost {call['entry']}), SL {call['sl']}, delen {[t['tp_nr'] for t in tickets]}")
        return f"uitgevoerd ({len(tickets)} delen)"

    # ---------------------------------------------------------- beheer (elke paar seconden)
    def tick(self):
        m = self.mt5
        live = {p.ticket: p for p in (m.positions_get(symbol=SYMBOL) or []) if p.magic == MAGIC}
        changed = False
        for mid, c in self.calls.items():
            if c.get("closed"):
                continue
            open_t = [t for t in c["tickets"] if t["ticket"] in live]
            # timeout (eerst, zodat de gesloten delen meteen in deze ronde verwerkt worden)
            if open_t and time.time() - c["opened"] > TIMEOUT_H * 3600:
                for t in open_t:
                    self._close(live.pop(t["ticket"]))
                jlog("timeout", id=mid)
                log.info(f"call {mid}: 24 uur voorbij -> gesloten")
                self.notify("⏱️ 24 uur voorbij — Harvey sluit de rest van deze call.")
                open_t = []
            for t in c["tickets"]:  # melding per gesloten deel
                if t.get("done") or t["ticket"] in live:
                    continue
                hist = m.history_deals_get(position=t["ticket"]) or []
                outs = [h for h in hist if getattr(h, "entry", 1) == getattr(m, "DEAL_ENTRY_OUT", 1)]
                if not outs:
                    continue  # MT5-geschiedenis nog niet bijgewerkt: volgende ronde
                pr = sum(getattr(h, "profit", 0) + getattr(h, "swap", 0) + getattr(h, "commission", 0) for h in outs)
                reason = getattr(outs[-1], "reason", None)
                if reason == getattr(m, "DEAL_REASON_TP", -1):
                    what = f"✅ TP{t['tp_nr']} geraakt"
                elif reason == getattr(m, "DEAL_REASON_SL", -2):
                    what = "⚖️ Breakeven" if c.get("be_done") else "🛑 Stop-loss"
                else:
                    what = "⏱️ Gesloten"
                t["done"], t["profit"] = True, pr
                changed = True
                self.notify(f"{what} (deel TP{t['tp_nr']}): {self._eur(pr)}")
            first = min(c["tickets"], key=lambda t: t["tp_nr"])
            # breakeven: zodra het eerste deel (laagste TP) dicht is en de prijs zijn TP raakte
            if BREAKEVEN and not c["be_done"] and first["ticket"] not in live and open_t:
                tick = m.symbol_info_tick(SYMBOL)
                tp_first = c["tps"][first["tp_nr"] - 1]
                px = tick.bid if c["dir"] == 1 else tick.ask
                hist = m.history_deals_get(position=first["ticket"]) or []
                by_tp = any(getattr(h, "reason", None) == m.DEAL_REASON_TP for h in hist)
                if by_tp or c["dir"] * (px - tp_first) >= 0:
                    for t in open_t:
                        p = live[t["ticket"]]
                        r = m.order_send(dict(action=m.TRADE_ACTION_SLTP, position=p.ticket, symbol=SYMBOL,
                                              sl=p.price_open, tp=p.tp, magic=MAGIC))
                        ok = r is not None and r.retcode == m.TRADE_RETCODE_DONE
                        log.info(f"call {mid}: TP1 geraakt -> stop naar breakeven ({'ok' if ok else 'mislukt'})")
                    c["be_done"] = True
                    jlog("breakeven", id=mid)
                    self.notify("🔒 TP1 binnen — stop van de rest staat nu op breakeven (risicovrij).")
                    changed = True
            if not open_t:
                c.setdefault("gone_at", time.time())
            if not open_t and (all(t.get("done") for t in c["tickets"]) or time.time() - c["gone_at"] > 120):
                c["closed"] = True
                changed = True
                total = sum(t.get("profit", 0) for t in c["tickets"])
                r = total / c["risk_eur"] if c.get("risk_eur") else 0.0
                jlog("afgesloten", id=mid, eur=total, R=r)
                acc = m.account_info()
                saldo = f"{acc.equity:,.2f}".replace(",", " ").replace(".", ",")
                self.notify(f"🏁 Call afgesloten: {self._eur(total)} ({r:+.2f}R)\nSaldo demo: €{saldo}")
        if changed:
            self._save()

    def _close(self, p, comment="H2C timeout"):
        m = self.mt5
        tick = m.symbol_info_tick(SYMBOL)
        buy = p.type == m.POSITION_TYPE_BUY
        m.order_send(dict(action=m.TRADE_ACTION_DEAL, symbol=SYMBOL, volume=p.volume, position=p.ticket,
                          type=m.ORDER_TYPE_SELL if buy else m.ORDER_TYPE_BUY,
                          price=tick.bid if buy else tick.ask, deviation=DEVIATION, magic=MAGIC,
                          comment=comment, type_filling=self._filling(m.symbol_info(SYMBOL))))

    # ---------------------------------------------------------- Telegram-commando's van Mo
    def _events(self):
        if not os.path.exists(LOG_JSONL):
            return []
        with open(LOG_JSONL, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]

    @staticmethod
    def _today(e):
        return e.get("logged_utc", "")[:10] == datetime.now(timezone.utc).date().isoformat()

    def _live(self):
        return {p.ticket: p for p in (self.mt5.positions_get(symbol=SYMBOL) or []) if p.magic == MAGIC}

    def _open_lines(self, detail=False):
        live, out = self._live(), []
        for mid in self._open_calls():
            c = self.calls[mid]
            if c.get("skipped"):
                continue
            parts = [t for t in c["tickets"] if t["ticket"] in live]
            fl = sum(getattr(live[t["ticket"]], "profit", 0.0) for t in parts)
            line = (f"{'🟢 BUY' if c['dir'] == 1 else '🔴 SELL'} @ {c['entry']:.2f} — {len(parts)} delen open, "
                    f"zwevend {self._eur(fl)}")
            if detail:
                tps = " / ".join(f"TP{t['tp_nr']} {c['tps'][t['tp_nr'] - 1]:g}" for t in parts)
                uur = (time.time() - c["opened"]) / 3600
                line += f"\n   SL {c['sl']:g} | {tps}\n   open sinds {uur:.1f} u (sluit na {TIMEOUT_H} u)"
            out.append(line)
        return out

    def _score(self):
        ev = self._events()
        done = [e for e in ev if e["event"] == "afgesloten"]
        R = [e["R"] for e in done]
        n = len(R)
        mean = sum(R) / n if n else 0.0
        sd = (sum((x - mean) ** 2 for x in R) / (n - 1)) ** 0.5 if n > 1 else 0.0
        t = mean / sd * n ** 0.5 if sd else 0.0
        return ev, done, n, mean, t

    def _andere_groepen(self):
        """26-10-2026: Harvey 1 beantwoordt de commando's; hij toont ook de cijfers van de andere groepen
        die op dit account meedraaien (instance_<naam>.txt met commandos=uit), uit hun eigen bestanden."""
        if INSTANCE not in (None, "harvey1"):
            return []
        out = []
        for fn in sorted(os.listdir(HERE)):
            if not (fn.startswith("instance_") and fn.endswith(".txt")) or fn == "instance_harvey1.txt":
                continue
            name = fn[len("instance_"):-4]
            cfg = _read_kv(os.path.join(HERE, fn))
            if cfg.get("commandos", "aan").lower() != "uit" or not cfg.get("magic", "").isdigit():
                continue  # eigen bot/account: die Harvey antwoordt zelf
            calls, ev = {}, []
            try:
                with open(os.path.join(HERE, f"copier_state_{name}.json")) as f:
                    calls = json.load(f)
            except (OSError, ValueError):
                pass
            try:
                with open(os.path.join(HERE, "telegram", f"live_log_{name}.jsonl"), encoding="utf-8") as f:
                    ev = [json.loads(l) for l in f if l.strip()]
            except (OSError, ValueError):
                pass
            done = [e for e in ev if e.get("event") == "afgesloten"]
            out.append(dict(naam=cfg.get("group", name), magic=int(cfg["magic"]), ev=ev,
                            laatste=self._laatste_bericht(ev),
                            paused=os.path.exists(os.path.join(HERE, f"harvey_pauze_{name}.flag")),
                            open=sum(1 for c in calls.values() if not c.get("closed") and not c.get("skipped")),
                            vandaag=[e for e in ev if self._today(e)], done=done,
                            R=[e["R"] for e in done]))
        return out

    @staticmethod
    def _geleden(ts):
        if not ts:
            return "nog niets"
        s_ = max(0, time.time() - ts)
        return f"{s_ / 60:.0f} min geleden" if s_ < 5400 else f"{s_ / 3600:.1f} u geleden"

    @staticmethod
    def _laatste_bericht(ev):
        """Tijd (epoch) van het laatste bericht/bewerking/wissing van de groep in het log."""
        for e in reversed(ev):
            if e.get("event") in ("nieuw", "bewerkt", "gewist"):
                try:
                    return datetime.fromisoformat(e["logged_utc"]).timestamp()
                except (KeyError, ValueError):
                    return None
        return None

    def _engine_woord(self, paused, n_open, zwevend, magic=None):
        """07-12-2026: één woord per groep ("engine"), zoals de status van een succesvolle bot."""
        if paused:
            return "⏸ PAUZE"
        extra = self.woord_extra() if hasattr(self, "woord_extra") else None
        if n_open:
            return f"📈 IN TRADE ({n_open} call{'s' if n_open > 1 else ''}, zwevend {self._eur(zwevend)})"
        if extra:
            return extra
        ev = NIEUWS.pauze() if (NEWS_PAUSE and NIEUWS) else None
        if ev:
            return f"📰 NIEUWSPAUZE ({NIEUWS.kort(ev)})"
        if self.day_start and self._harvey_pnl_today(magic) <= -DAILY_STOP * self.day_start:
            return "🛑 DAGSTOP"
        return "👀 KIJKT"

    @staticmethod
    def _dertig_dagen(ev):
        grens = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        d = [e for e in ev if e.get("event") == "afgesloten" and e.get("logged_utc", "") >= grens]
        if not d:
            return "30 dagen: geen afgesloten calls"
        return (f"30 dagen: {len(d)} calls, winst-calls {sum(e['R'] > 0 for e in d) / len(d) * 100:.0f}%, "
                f"{Copier._eur(sum(e['eur'] for e in d))}")

    def handle_command(self, text):
        cmd = text.strip().lower().split()
        word, arg = (cmd[0].split("@")[0] if cmd else ""), (cmd[1] if len(cmd) > 1 else "")
        m = self.mt5
        if word == "/status":
            acc = m.account_info()
            ev, done, n, mean, t = self._score()
            today = [e for e in ev if self._today(e)]
            pnl = self._harvey_pnl_today()
            ruimte = DAILY_STOP * (self.day_start or acc.balance) + pnl
            live = self._live()
            n_open = len([k for k in self._open_calls() if not self.calls[k].get("skipped")])
            zw = sum(getattr(p, "profit", 0.0) for p in live.values())
            lines = [f"📊 Harvey status — {'⏸ PAUZE (stuur /hervat)' if self.paused else '▶️ ACTIEF'}",
                     f"Demo-saldo €{acc.balance:,.2f} | equity €{acc.equity:,.2f}".replace(",", " ").replace(".", ","),
                     "",
                     f"— {GROUP} — {self._engine_woord(self.paused, n_open, zw)}",
                     (f"Laatste nieuwe 1-uurbar: {self._geleden(self.last_msg)}" if MODUS == "zelf" else
                      f"Laatste bericht van de groep: {self._geleden(self.last_msg)}"),
                     f"Vandaag: Harvey {self._eur(pnl)}",
                     f"  calls uitgevoerd {sum(e['event'] == 'uitgevoerd' for e in today)}, "
                     f"afgesloten {sum(e['event'] == 'afgesloten' for e in today)}, "
                     f"overgeslagen {sum(e['event'] == 'overgeslagen' for e in today)}",
                     f"  dagstop: nog {self._eur(ruimte)[1:]} ruimte"]
            open_l = self._open_lines()
            lines += ["", f"Open calls: {len(open_l)}"] + [f"  {x}" for x in open_l]
            lines.append(self._dertig_dagen(ev))
            if n:
                lines += [f"Sinds start: {n} calls, {self._eur(sum(e['eur'] for e in done))}, "
                          f"gem {mean:+.2f}R, winst-calls {sum(e['R'] > 0 for e in done) / n * 100:.0f}%",
                          f"Oordeel na 100 calls: nu {n}/100"]
            for g in self._andere_groepen():
                k = len(g["R"])
                gzw = sum(getattr(p, "profit", 0.0) for p in (m.positions_get(symbol=SYMBOL) or [])
                          if getattr(p, "magic", None) == g["magic"])
                woord = self._engine_woord(g["paused"], g["open"], gzw, g["magic"])
                lines += ["", f"— {g['naam']} {woord} —",
                          f"Laatste bericht van de groep: {self._geleden(g['laatste'])}",
                          f"Vandaag: {self._eur(self._harvey_pnl_today(g['magic']))}, "
                          f"calls uitgevoerd {sum(e['event'] == 'uitgevoerd' for e in g['vandaag'])}, "
                          f"open {g['open']}",
                          self._dertig_dagen(g["ev"])]
                if k:
                    lines.append(f"Sinds start: {k} calls, {self._eur(sum(e['eur'] for e in g['done']))}, "
                                 f"gem {sum(g['R']) / k:+.2f}R, winst-calls {sum(r > 0 for r in g['R']) / k * 100:.0f}%")
            volg = NIEUWS.volgende() if NIEUWS else None
            lines += ["", f"📰 Volgend zwaar nieuws: {NIEUWS.kort(volg)}" if volg else
                      ("📰 Nieuwskalender: " + ("niet bereikbaar" if (NIEUWS and NIEUWS.fout) else "geen zwaar nieuws gepland")),
                      f"🔖 Build {BUILD}"]
            return "\n".join(lines)
        if word == "/dag":
            return DAG.rapport() if DAG else "📈 De daghandelaar draait niet (start Harvey met START_HARVEY.bat)."
        if word == "/waarom":
            return DAG.waarom() if DAG else "🔎 De daghandelaar draait niet (start Harvey met START_HARVEY.bat)."
        if word == "/schaduw":
            return SCHADUW.rapport() if SCHADUW else "🔭 De forward test draait niet (start Harvey met START_HARVEY.bat)."
        if word == "/versie":
            import bewijs
            ok, fout = bewijs.controleer(HERE)
            up = time.time() - START_TIME
            return (f"🔖 Harvey build {BUILD}\n"
                    f"Bestanden: {'✅ kloppen met MANIFEST.json' if ok else '⚠️ ' + '; '.join(fout)}\n"
                    f"Draait sinds {datetime.fromtimestamp(START_TIME, timezone.utc):%d-%m %H:%M} UTC "
                    f"({up / 3600:.1f} u)\nLaatste bericht van de groep: {self._geleden(self.last_msg)}")
        if word == "/open":
            open_l = self._open_lines(detail=True)
            return "📂 Open calls\n" + ("\n".join(open_l) if open_l else "Geen open calls.")
        if word == "/vandaag":
            ev = [e for e in self._events() if self._today(e)]
            done = [e for e in ev if e["event"] == "afgesloten"]
            skip = [e for e in ev if e["event"] == "overgeslagen"]
            lines = ["📅 Vandaag"]
            lines += [f"🏁 call {e['id']}: {self._eur(e['eur'])} ({e['R']:+.2f}R)" for e in done] or ["Nog geen afgesloten calls."]
            lines += [f"⏭️ call {e['id']} overgeslagen: {e['reden']}" for e in skip]
            if done:
                lines.append(f"Totaal: {self._eur(sum(e['eur'] for e in done))}")
            return "\n".join(lines)
        if word == "/score":
            ev, done, n, mean, t = self._score()
            extra = ""
            for g in self._andere_groepen():
                k = len(g["R"])
                if k:
                    gm = sum(g["R"]) / k
                    gsd = (sum((x - gm) ** 2 for x in g["R"]) / (k - 1)) ** 0.5 if k > 1 else 0.0
                    extra += (f"\n\n🏆 {g['naam']}: {k}/100 calls, {self._eur(sum(e['eur'] for e in g['done']))}, "
                              f"gem {gm:+.3f}R (t={gm / gsd * k ** 0.5 if gsd else 0.0:.2f}), "
                              f"winst-calls {sum(r > 0 for r in g['R']) / k * 100:.0f}%")
                else:
                    extra += f"\n\n🏆 {g['naam']}: nog geen afgesloten calls."
                extra += "\n" + self._tm_schaduw(g["ev"])
            if not n:
                return "🏆 Nog geen afgesloten calls.\n" + self._tm_schaduw(ev) + extra
            verdict = ("nog te vroeg" if n < 100 else
                       "WINSTGEVEND gebleken" if mean > 0 and t >= 2 else "NIET winstgevend gebleken")
            return (f"🏆 Scorebord {GROUP} (demo, {LOTS_PER_PART:g} lot per deel)\n"
                    f"Afgesloten calls: {n}/100\nResultaat: {self._eur(sum(e['eur'] for e in done))}\n"
                    f"Gemiddeld: {mean:+.3f}R per call (t={t:.2f})\n"
                    f"Winst-calls: {sum(e['R'] > 0 for e in done) / n * 100:.0f}% | "
                    f"beste {self._eur(max(e['eur'] for e in done))}, slechtste {self._eur(min(e['eur'] for e in done))}\n"
                    f"Gewiste calls door de groep: {len({i for e in ev if e['event'] == 'gewist' for i in e['ids']} & {e['id'] for e in ev if e['event'] == 'uitgevoerd'})}\n"
                    f"Oordeel: {verdict}\n{self._tm_schaduw(ev)}" + extra)
        if word == "/pauze":
            open(PAUSE_FLAG, "w").close()
            self.paused = True
            jlog("pauze")
            if DAG:
                return "⏸ Pauze: Harvey opent GEEN nieuwe daytrades meer. Open trades beheert en sluit hij gewoon.\nStuur /hervat om weer te handelen."
            return "⏸ Pauze: Harvey kopieert GEEN nieuwe calls meer. Open trades worden gewoon verder beheerd.\nStuur /hervat om weer te kopiëren."
        if word == "/hervat":
            if os.path.exists(PAUSE_FLAG):
                os.remove(PAUSE_FLAG)
            self.paused = False
            jlog("hervat")
            if DAG:
                return "▶️ Harvey zoekt weer daytrades vanaf de volgende uurscan."
            return "▶️ Harvey kopieert weer elke nieuwe call."
        if word == "/sluitalles":
            live = self._live()
            if not live:
                return "Geen open trades van Harvey."
            if arg != "ja":
                return (f"⚠️ Dit sluit NU alle {len(live)} open delen van Harvey tegen de marktprijs "
                        f"(zwevend {self._eur(sum(getattr(p, 'profit', 0.0) for p in live.values()))}).\nZeker? Stuur: /sluitalles ja")
            for p in live.values():
                self._close(p, comment="H2C handmatig")
            jlog("sluitalles", tickets=list(live))
            return f"🛑 {len(live)} delen gesloten op jouw vraag. De resultaten volgen in de gewone meldingen."
        return ("🤖 Harvey-commando's\n"
                "/status — stand van vandaag, open calls en totaal\n"
                "/open — open calls met SL en TP's\n"
                "/vandaag — calls van vandaag\n"
                "/score — scorebord sinds de start\n"
                "/pauze — geen nieuwe calls meer kopiëren\n"
                "/hervat — weer kopiëren\n"
                "/sluitalles — alle open trades nu sluiten (vraagt bevestiging)\n"
                "/versie — welke build draait er (bewijs)\n"
                "/dag — daghandelaar: trades van vandaag en open posities\n"
                "/waarom — waarom Harvey bij de laatste scan wel of niet handelde\n"
                "/schaduw — klassement van de forward test (alle strategieën, alle markten)\n"
                "/help — dit overzicht")


# -------------------------------------------------------------- Telegram-lijm
def msg_dict(m):
    return dict(id=m.id, date=m.date.astimezone(timezone.utc).isoformat(),
                edit_date=m.edit_date.astimezone(timezone.utc).isoformat() if m.edit_date else None,
                text=m.message or "",
                fwd_date=m.fwd_from.date.astimezone(timezone.utc).isoformat()
                if getattr(m, "fwd_from", None) and getattr(m.fwd_from, "date", None) else None)


def beheer_ronde(cp, mt5, notify, state={"last_err": 0, "down": False}):
    """Eén beheerronde. 26-10-2026: MT5 weg -> NIET meer stilletjes stoppen (SystemExit uit connect() doodde
    de beheertaak op 23-10), maar elke ronde opnieuw proberen, met een melding bij uitval en bij herstel."""
    import wachter
    try:
        if mt5.account_info() is None:
            if not state["down"]:
                log.warning("MT5-verbinding weg, opnieuw verbinden...")
                wachter.klop("MT5-verbinding weg, opnieuw verbinden")   # hangt dit, dan slaat de wachter alarm
            mt5.shutdown()
            cp.connect()
        if state["down"]:
            log.info("MT5 weer verbonden.")
            notify("✅ MT5 weer verbonden — Harvey kopieert en beheert weer.")
            state["down"] = False
        cp.tick()
        while not notify.commands.empty():  # /commando's van Mo (hier verwerkt: MT5 maar vanuit één draad)
            cmd = notify.commands.get()
            log.info(f"Telegram-commando: {cmd}")
            notify(cp.handle_command(cmd))
        controles(cp, mt5, notify, state)
        wachter.klop("ok")
    except (Exception, SystemExit) as e:
        wachter.klop(f"fout: {type(e).__name__}")   # Harvey leeft en meldt dit hieronder zelf
        mt5_weg = isinstance(e, SystemExit) or mt5.account_info() is None
        if mt5_weg and not state["down"]:
            state["down"] = True
            log.warning(f"MT5 niet bereikbaar ({e}); Harvey blijft opnieuw proberen.")
            notify(f"❗ MT5 niet bereikbaar ({e}).\nHarvey blijft het elke paar seconden opnieuw proberen. "
                   "Staat MT5 nog open op de laptop?")
        elif not mt5_weg:
            log.exception("fout in beheer")
            if time.time() - state["last_err"] > 600:
                state["last_err"] = time.time()
                notify(f"❗ Harvey: fout in beheer ({type(e).__name__}). Kijk even naar de laptop.")


def gelijkaardige_chats(groep, dialogs, maks=8):
    """Chatnamen met een woord uit de groepsnaam (bv. 'gold', 'smc'), om een hernoemde groep terug te vinden."""
    woorden = [w for w in norm(groep).split() if len(w) >= 3]
    return [d.name for d in dialogs if any(w in norm(d.name) for w in woorden)][:maks]


def markt_open(dt):
    """Goud handelt van zondag ±23:00 tot vrijdag ±22:00 UTC."""
    wd, h = dt.weekday(), dt.hour
    return not (wd == 5 or (wd == 4 and h >= 22) or (wd == 6 and h < 23))


def controles(cp, mt5, notify, state, nu=None):
    """07-12-2026 "bewijs, geen geruststelling": hartslag in het log, waarschuwing als een groep stil valt
    (op 26-10 hoorde Harvey 1 dagenlang niets zonder dat iemand het merkte) en de nieuwskalender verversen."""
    nu = nu or time.time()
    if nu - state.get("hartslag", 0) >= HARTSLAG_S:
        state["hartslag"] = nu
        acc = mt5.account_info()
        log.info(f"hartslag: build {BUILD}, MT5 ok (equity {getattr(acc, 'equity', 0):.2f}), "
                 f"open calls {len(cp._open_calls())}, laatste bericht {cp._geleden(cp.last_msg)}")
    dt = datetime.fromtimestamp(nu, timezone.utc)
    stil = nu - cp.last_msg
    if (stil > DOOF_H * 3600 and markt_open(dt) and markt_open(dt - timedelta(hours=DOOF_H))
            and nu - state.get("doof_meld", 0) > DOOF_H * 3600):
        state["doof_meld"] = nu
        log.warning(f"{GROUP}: al {stil / 3600:.0f} u geen enkel bericht ontvangen")
        notify(f"👂 {GROUP}: al {stil / 3600:.0f} uur geen enkel bericht ontvangen terwijl de markt open is.\n"
               "Leest Harvey nog mee? Stuur /versie, of kijk even naar de laptop.")
    if COMMANDS and NIEUWS:  # één profiel ververst de gedeelde kalender
        fout = NIEUWS.ververs(nu)
        if fout and not state.get("nieuws_fout"):
            state["nieuws_fout"] = True
            log.warning(f"nieuwskalender niet bereikbaar: {fout}")
            notify("📰 Nieuwskalender niet bereikbaar: de nieuwspauze werkt even niet (Harvey kopieert gewoon).")
        elif not NIEUWS.fout:
            state["nieuws_fout"] = False


class SchaduwEngine(Copier):
    """Profiel modus=schaduw: Harvey de DAGHANDELAAR (dag.py, 22-12-2026) + de forward test op de achtergrond als
    leerdata (schaduw.py). Alleen demo."""

    def __init__(self, mt5, notify=print):
        super().__init__(mt5, notify=notify)
        global SCHADUW, DAG
        from schaduw import Schaduw
        SCHADUW = self.schaduw = Schaduw(mt5, notify, HERE, log=log.info, magic=MAGIC, filling=self._filling)
        from dag import Dag
        DAG = self.dag = Dag(self.schaduw, log=log.info, gepauzeerd=lambda: self.paused)
        self.last_msg = time.time()

    def tick(self):
        super().tick()
        try:
            self.dag.tick()               # 22-12-2026: hoofdtaak — daghandelaar
        except Exception as e:  # noqa: BLE001
            log.warning(f"daghandelaar: {type(e).__name__}: {e}")
        self.schaduw.tick()
        if any(self.schaduw.laatst.values()):
            self.last_msg = time.time()
        self._kluis()

    def _kluis(self, nu=None):
        """21-12-2026: Datakluis (kluis.py) elke nacht na 22:00 UTC (New Yorkse slot) bijwerken. Fail-open."""
        nu = nu or datetime.now(timezone.utc)
        dag = nu.date().isoformat()
        if nu.hour < 22 or getattr(self, "kluis_dag", None) == dag:
            return
        self.kluis_dag = dag
        try:
            import kluis
            import wachter
            wachter.klop("kluis bijwerken", bezig_s=3600)
            self.notify(kluis.bijwerken(self.mt5, log=log.info, max_s_koersen=900))
        except Exception as e:  # noqa: BLE001 — de kluis mag Harvey nooit stilleggen
            log.warning(f"kluis bijwerken mislukt: {type(e).__name__}: {e}")


SCHADUW = None
DAG = None   # 22-12-2026: daghandelaar (dag.py)


def maak_copiers(mt5, names, Notifier):
    """Zet per instantie (profiel) een Copier op met eigen bestanden, magic en meldingen.
    Eén Notifier per bot-config; alleen een profiel met commandos=aan krijgt de /commando's."""
    import queue
    profs = []
    for n in names:
        configure(n)
        profs.append(_snap())
    _use(profs[0])
    bots, out = {}, []
    for s in profs:
        with profiel(s):
            key = os.path.normcase(os.path.abspath(MELDING_CFG))
            if key not in bots:
                bots[key] = Notifier(cfg_path=MELDING_CFG, listen=COMMANDS)
            nb, lab = bots[key], LABEL

            def notify(text, nb=nb, lab=lab):
                nb(lab + text)
            notify.commands = nb.commands if COMMANDS else queue.Queue()
            if MODUS == "zelf":
                from zelf import maak_engine
                cp = maak_engine(Copier)(mt5, notify=notify)
            elif MODUS == "schaduw":  # 20-12-2026: forward test van alle strategieën op alle markten (geen orders)
                cp = SchaduwEngine(mt5, notify=notify)
            else:
                cp = Copier(mt5, notify=notify)
            cp.connect()
            out.append(dict(s=s, cp=cp, notify=notify, st={"last_err": 0, "down": False}))
    return out


async def run():
    import MetaTrader5 as mt5
    from telethon import TelegramClient, events
    from tg_export import read_cfg
    from notify import Notifier

    # "python copier.py" = Harvey 1; "python copier.py harvey1 goldfx" = beide groepen in één proces
    names = sys.argv[1:] or ["harvey1"]
    configure(names[0])
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                        handlers=[logging.FileHandler(LOGFILE, encoding="utf-8"),
                                  logging.StreamHandler(sys.stdout)])
    log.addFilter(_LabelFilter())
    global BUILD, NIEUWS
    import bewijs
    from nieuws import Nieuws
    BUILD = bewijs.build_id(HERE)
    bestanden_ok, afwijkingen = bewijs.controleer(HERE)
    log.info(f"Harvey build {BUILD} — bestanden "
             + ("kloppen met MANIFEST.json" if bestanden_ok else "WIJKEN AF: " + "; ".join(afwijkingen)))
    NIEUWS = Nieuws(os.path.join(HERE, "nieuws_cache.json"), aan=NEWS_PAUSE)
    fout = NIEUWS.ververs(forceer=True)
    log.info("nieuwskalender: " + (f"NIET bereikbaar ({fout})" if fout else
                                   f"{len(NIEUWS.events)} zware USD-cijfers deze week"))
    import wachter
    wachter.klop("opstarten", bezig_s=600)
    if wachter.start_wachter(MELDING_CFG):
        log.info(f"wachter gestart: alarm op Telegram na {wachter.MAX_STIL // 60} minuten zonder teken van leven")
    else:
        log.warning("wachter kon niet starten: geen alarm als Harvey vastloopt")
    items = maak_copiers(mt5, names, Notifier)
    # 15-12-2026: profielen met modus=zelf hebben geen Telegram-groep (en dus geen Telegram-login) nodig
    zelf_items = [it for it in items if it["s"]["MODUS"] in ("zelf", "schaduw")]
    groep_items = [it for it in items if it["s"]["MODUS"] not in ("zelf", "schaduw")]
    for it in zelf_items:
        with profiel(it["s"]):
            if MODUS == "schaduw":
                import dag as DG
                log.info(f"Harvey DAGHANDELAAR gestart: {len(DG.MARKTEN)} markten, elk uur scannen, "
                         f"max {DG.MAX_OPEN} open / {DG.MAX_PER_DAG} per dag, plat om {DG.DAG_EINDE}:00 server.")
                it["notify"](f"📈 Harvey DAGHANDELAAR gestart (demo)\nElk uur scant hij {len(DG.MARKTEN)} markten "
                             f"(forex, goud, zilver, olie, indexen) met al zijn strategieën en opent de beste "
                             f"daytrades met SL en TP.\nMax {DG.MAX_OPEN} tegelijk, {DG.MAX_PER_DAG} per dag, "
                             f"{DG.RISICO * 100:g}% risico per trade. Om 21:00 gaat alles dicht; dan krijg je het "
                             f"dagrapport.\n/dag voor de stand.\nBuild {BUILD}")
                continue
            from zelf import STRATEGIE
            log.info(f"Harvey ZELF gestart: strategie {STRATEGIE}, magic {MAGIC}, {LOTS_PER_PART:g} lot per trade. "
                     "Stoppen: Ctrl+C.")
            it["notify"](f"🤖 Harvey ZELF gestart — handelt zelfstandig (DEMO)\nStrategie: {STRATEGIE}\nBuild {BUILD}"
                         f"{'' if bestanden_ok else chr(10) + '⚠️ Bestanden wijken af van de build: ' + '; '.join(afwijkingen)}"
                         f"{chr(10) + 'Stuur /help voor de commando' + chr(39) + 's.' if COMMANDS else ''}")
    client, dialogs = None, []
    if groep_items:
        api_id, api_hash = read_cfg()
        # Eén Telegram-login (die van het eerste profiel). Een ontbrekende sessie = nieuw inloggen (code via Telegram);
        # NOOIT een sessie kopiëren: één login op twee verbindingen -> één van beide krijgt geen berichten.
        client = TelegramClient(SESSION, api_id, api_hash)
        await client.start()
        dialogs = [d async for d in client.iter_dialogs()]

    def koppel(it):
        with profiel(it["s"]):
            target = next((d for d in dialogs if norm(GROUP) in norm(d.name)), None)
            cp, notify, s = it["cp"], it["notify"], it["s"]
            if target is None:  # 14-12-2026: één ontbrekende groep mag de andere niet stilleggen
                kand = gelijkaardige_chats(GROUP, dialogs)
                log.warning(f"Groep '{GROUP}' niet gevonden -> deze groep wordt NIET gekopieerd. "
                            f"Gelijkaardige chats: {', '.join(kand) if kand else 'geen'}")
                notify(f"⚠️ Groep '{GROUP}' niet gevonden in je Telegram: deze groep wordt NIET gekopieerd.\n"
                       f"Gelijkaardige namen: {', '.join(kand) if kand else 'geen'}\n"
                       "Zit je nog in die groep, of heet ze nu anders?")
                return False
            log.info(f"Meelezen in: {target.name}. Harvey kopieert elke goud-call op demo "
                     f"({LOTS_PER_PART:g} lot per deel, magic {MAGIC}). Stoppen: Ctrl+C.")
            notify(f"🤖 Harvey kopieerbot gestart\nLeest mee: {norm(GROUP).upper()}\nAccount: DEMO\nBuild {BUILD}"
                   f"{'' if bestanden_ok else chr(10) + '⚠️ Bestanden wijken af van de build: ' + '; '.join(afwijkingen)}"
                   f"{chr(10) + '⏸ PAUZE staat aan (/hervat)' if cp.paused else ''}"
                   f"{chr(10) + 'Stuur /help voor de commando' + chr(39) + 's.' if COMMANDS else ''}")

        @client.on(events.NewMessage(chats=target.entity))
        async def _new(ev):
            with profiel(s):
                r = cp.on_new(msg_dict(ev.message))
                if r:
                    log.info(f"bericht {ev.message.id}: {r}")

        @client.on(events.MessageEdited(chats=target.entity))
        async def _edit(ev):
            with profiel(s):
                cp.on_edit(msg_dict(ev.message))

        @client.on(events.MessageDeleted(chats=target.entity))
        async def _deleted(ev):
            with profiel(s):
                cp.on_delete(ev.deleted_ids)
        return True

    items = zelf_items + [it for it in groep_items if koppel(it)]
    if not items:
        raise SystemExit("Geen enkele groep gevonden in Telegram: Harvey heeft niets om te kopiëren.")

    async def beheer():
        while True:
            for it in items:
                with profiel(it["s"]):
                    beheer_ronde(it["cp"], mt5, it["notify"], it["st"])
            await asyncio.sleep(3)

    if client is None:     # alleen zelf-modus: geen Telegram-groepen
        await beheer()
        return
    asyncio.get_running_loop().create_task(beheer())
    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        import wachter
        wachter.klop("gestopt")
        print("Gestopt.")
