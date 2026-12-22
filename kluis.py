"""Harvey Datakluis (21-12-2026) — Mo: "een database waar je bijna wauw tegen zegt" (zoals Chip Krenn's backend).

Eén SQLite-bestand naast Harvey: kluis/harvey.db. Harvey en de onderzoeksscripts lezen eruit.
Vult zichzelf:
  - KLUIS_VULLEN.bat     : de grote eerste vulling (alle markten, M5/H1/D1 zo ver terug als de broker gaat)
  - in Harvey (schaduw)  : elke nacht na de New Yorkse slot bijwerken (alleen wat nieuw is)

Tabellen
  koersen(sym, tf, t, o, h, l, c, spread, vol)    MT5-koersen: 30+ markten (forex, metalen, olie, indexen)
  kosten(sym, datum, spread, swap_long, swap_short, ...)  dagelijkse foto van wat een trade écht kost
  rente(reeks, datum, waarde)                     FRED: beleidsrentes van 8 centrale banken (voor carry)
  cot(rapport, markt, datum, oi, spec_long, spec_short, inst_long, inst_short, comm_long, comm_short)
                                                  CFTC: posities van de grote spelers ('big money'): hedgefondsen,
                                                  vermogensbeheerders, banken/producenten — per week, sinds 2010
  nieuws(t, land, titel, impact, verwacht, vorig) economische kalender (ForexFactory, zoals nieuws.py)
  logboek(t, bron, rijen, fout)                   wat elke bijwerkbeurt deed

Netwerk: urllib met korte timeouts; een bron die faalt wordt gelogd en overgeslagen (fail-open), de rest gaat door.
"""
import csv
import io
import json
import os
import sqlite3
import time
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "kluis", "harvey.db")

# Alle markten in de kluis (MetaQuotes-Demo-namen; ontbrekende worden overgeslagen en gelogd)
SYMBOLEN = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURJPY", "GBPJPY", "AUDJPY",
            "EURGBP", "EURCHF", "EURAUD", "EURCAD", "GBPCHF", "CADJPY", "CHFJPY", "NZDJPY", "AUDNZD", "AUDCAD",
            "USDMXN", "USDNOK", "USDSEK", "USDZAR", "USDSGD", "XAUUSD", "XAGUSD", "XPTUSD", "WTI", "BRENT",
            "US500", "US30", "USTEC", "DE40", "UK100", "JP225"]
TFS = {"M5": "TIMEFRAME_M5", "H1": "TIMEFRAME_H1", "D1": "TIMEFRAME_D1"}
# 22-12-2026: sommige markten heten bij de broker anders — eerste naam die de broker kent, wint
ALIASSEN = {"BRENT": ["BRENT", "UKOIL", "XBRUSD", "BRN", "BRENTCash", "UKOUSD"],
            "JP225": ["JP225", "JPN225", "NIKKEI", "NI225", "N225", "JP225Cash", "JPN225Cash"],
            "WTI": ["WTI", "USOIL", "XTIUSD", "CL", "WTICash"], "UK100": ["UK100", "FTSE100", "UK100Cash"],
            "USTEC": ["USTEC", "NAS100", "US100", "NDX100", "USTECCash"]}
VANAF = datetime(2010, 1, 1, tzinfo=timezone.utc)

# FRED (geen sleutel nodig): kortetermijn-/beleidsrente per munt
FRED = {"USD": "DFF", "EUR": "ECBDFR", "GBP": "IUDSOIA", "JPY": "IRSTCI01JPM156N", "CHF": "IRSTCI01CHM156N",
        "AUD": "IRSTCI01AUM156N", "CAD": "IRSTCI01CAM156N", "NZD": "IRSTCI01NZM156N"}
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"

# CFTC Commitments of Traders — jaarbestanden (zip met één csv-txt)
COT_URL = {"fin": "https://www.cftc.gov/files/dea/history/fut_fin_txt_{}.zip",       # valuta + aandelenindexen
           "dis": "https://www.cftc.gov/files/dea/history/fut_disagg_txt_{}.zip"}    # goud, zilver, olie
COT_MARKTEN = {  # BEGIN van 'Market_and_Exchange_Names' (zo vallen kruiskoersen 'EURO FX/BRITISH POUND XRATE'
    # en kleine contracten 'MICRO GOLD' vanzelf weg) -> kluisnaam. Oude en nieuwe CFTC-namen staan er allebei.
    "EURO FX -": "EUR", "BRITISH POUND": "GBP", "JAPANESE YEN": "JPY", "SWISS FRANC": "CHF",
    "AUSTRALIAN DOLLAR": "AUD", "CANADIAN DOLLAR": "CAD", "NZ DOLLAR": "NZD", "NEW ZEALAND DOLLAR": "NZD",
    "MEXICAN PESO": "MXN", "E-MINI S&P 500": "SP500", "DJIA X $5": "DOW", "DOW JONES INDUSTRIAL AVG- X $5": "DOW",
    "NASDAQ-100 CONSOLIDATED": "NASDAQ", "NASDAQ-100 STOCK INDEX (MINI)": "NASDAQ",
    "GOLD - COMMODITY EXCHANGE": "GOLD", "SILVER - COMMODITY EXCHANGE": "SILVER",
    "CRUDE OIL, LIGHT SWEET - NEW YORK MERCANTILE": "WTI"}
# kolommen (hoofdletterongevoelig): rol -> kandidaten per rapport
COT_KOL = {"fin": {"spec": "lev_money_positions", "inst": "asset_mgr_positions", "comm": "dealer_positions"},
           "dis": {"spec": "m_money_positions", "inst": "swap_positions", "comm": "prod_merc_positions"}}
NIEUWS_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

SCHEMA = """
CREATE TABLE IF NOT EXISTS koersen(sym TEXT, tf TEXT, t INTEGER, o REAL, h REAL, l REAL, c REAL, spread INTEGER,
    vol INTEGER, PRIMARY KEY(sym, tf, t)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS kosten(sym TEXT, datum TEXT, spread REAL, swap_long REAL, swap_short REAL, swap_mode INTEGER,
    punt REAL, contract REAL, tick_value REAL, PRIMARY KEY(sym, datum));
CREATE TABLE IF NOT EXISTS rente(reeks TEXT, datum TEXT, waarde REAL, PRIMARY KEY(reeks, datum));
CREATE TABLE IF NOT EXISTS cot(rapport TEXT, markt TEXT, datum TEXT, oi REAL, spec_long REAL, spec_short REAL,
    inst_long REAL, inst_short REAL, comm_long REAL, comm_short REAL, PRIMARY KEY(rapport, markt, datum));
CREATE TABLE IF NOT EXISTS nieuws(t TEXT, land TEXT, titel TEXT, impact TEXT, verwacht TEXT, vorig TEXT,
    PRIMARY KEY(t, land, titel));
CREATE TABLE IF NOT EXISTS logboek(t TEXT, bron TEXT, rijen INTEGER, fout TEXT);
"""


def verbind(pad=None):
    pad = pad or DB
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    db = sqlite3.connect(pad, timeout=60)
    db.execute("PRAGMA journal_mode=WAL")   # Harvey leest terwijl de vulling schrijft
    db.executescript(SCHEMA)
    return db


def _haal(url, timeout=30, pogingen=3):
    """22-12-2026: FRED gaf timeouts/verbroken verbindingen -> browser-User-Agent, langere timeout, 3 pogingen."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Harvey/1.0",
                                               "Accept": "text/csv,application/json,*/*"})
    for p in range(pogingen):
        try:
            with urllib.request.urlopen(req, timeout=max(timeout, 60)) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            if p == pogingen - 1:
                raise
            time.sleep(5 * (p + 1))


def _log(db, bron, rijen, fout="", log=print):
    db.execute("INSERT INTO logboek VALUES(?,?,?,?)", (datetime.now(timezone.utc).isoformat()[:19], bron, rijen, fout))
    db.commit()
    log(f"kluis {bron}: {rijen:,} rijen" + (f" — FOUT: {fout}" if fout else ""))


# ---------------------------------------------------------------- MT5-koersen
def broker_naam(mt5, sym):
    """Naam waaronder de broker deze markt kent (kluis bewaart altijd onder de vaste kluisnaam)."""
    for kand in ALIASSEN.get(sym, [sym]):
        if mt5.symbol_select(kand, True):
            return kand
    try:  # laatste kans: zoek in alle symbolen van de broker (hoofdletterongevoelig)
        alles = {s.name.upper(): s.name for s in (mt5.symbols_get() or [])}
        for kand in ALIASSEN.get(sym, [sym]):
            if kand.upper() in alles and mt5.symbol_select(alles[kand.upper()], True):
                return alles[kand.upper()]
    except Exception:  # noqa: BLE001
        pass
    return None


def koersen(db, mt5, symbolen=SYMBOLEN, tfs=TFS, vanaf=VANAF, log=print, max_s=None):
    """Haalt per markt/tijdvak alles na de laatste opgeslagen bar (of vanaf `vanaf`), in stukken van een jaar."""
    t_start = time.time()
    totaal = 0
    for sym in symbolen:
        bsym = broker_naam(mt5, sym)
        if bsym is None:
            _log(db, f"koersen {sym}", 0, "markt niet bij deze broker (ook geen alias)", log)
            continue
        for tfn, attr in tfs.items():
            tf = getattr(mt5, attr)
            laatst = db.execute("SELECT MAX(t) FROM koersen WHERE sym=? AND tf=?", (sym, tfn)).fetchone()[0]
            van = datetime.fromtimestamp(laatst + 1, timezone.utc) if laatst else vanaf
            n = 0
            leeg = 0
            while van < datetime.now(timezone.utc):
                tot = min(van + timedelta(days=366 if tfn != "M5" else 92), datetime.now(timezone.utc) + timedelta(days=1))
                r = mt5.copy_rates_range(bsym, tf, van, tot)
                if r is not None and len(r):
                    db.executemany("INSERT OR REPLACE INTO koersen VALUES(?,?,?,?,?,?,?,?,?)",
                                   [(sym, tfn, int(x["time"]), float(x["open"]), float(x["high"]), float(x["low"]),
                                     float(x["close"]), int(x["spread"]), int(x["tick_volume"])) for x in r])
                    n += len(r)
                    leeg = 0
                else:
                    leeg += 1
                van = tot
                if max_s and time.time() - t_start > max_s:
                    break
            db.commit()
            totaal += n
            if n:
                log(f"kluis koersen {sym} {tfn}: +{n:,}")
            if max_s and time.time() - t_start > max_s:
                _log(db, "koersen", totaal, f"tijdslimiet {max_s} s — rest bij de volgende beurt", log)
                return totaal
    _log(db, "koersen", totaal, "", log)
    return totaal


def kosten(db, mt5, symbolen=SYMBOLEN, log=print):
    """Dagelijkse foto van spread en swap: wat een trade bij déze broker echt kost (carry zit in de swap)."""
    datum = datetime.now(timezone.utc).date().isoformat()
    rijen = []
    for sym in symbolen:
        bsym = broker_naam(mt5, sym)
        i = mt5.symbol_info(bsym) if bsym else None
        if i is None:
            continue
        rijen.append((sym, datum, float(getattr(i, "spread", 0) or 0), float(getattr(i, "swap_long", 0) or 0),
                      float(getattr(i, "swap_short", 0) or 0), int(getattr(i, "swap_mode", 0) or 0),
                      float(getattr(i, "point", 0) or 0), float(getattr(i, "trade_contract_size", 0) or 0),
                      float(getattr(i, "trade_tick_value", 0) or 0)))
    db.executemany("INSERT OR REPLACE INTO kosten VALUES(?,?,?,?,?,?,?,?,?)", rijen)
    _log(db, "kosten", len(rijen), "", log)
    return len(rijen)


# ---------------------------------------------------------------- FRED-rentes
def lees_fred(tekst):
    """FRED-csv -> [(datum, waarde)]. Eerste kolom = datum, tweede = waarde ('.' = ontbreekt)."""
    out = []
    rd = csv.reader(io.StringIO(tekst))
    next(rd, None)
    for rij in rd:
        if len(rij) >= 2 and rij[1] not in ("", "."):
            try:
                out.append((rij[0][:10], float(rij[1])))
            except ValueError:
                pass
    return out


def rente(db, haal=_haal, log=print):
    totaal = 0
    for munt, reeks in FRED.items():
        try:
            rijen = lees_fred(haal(FRED_URL.format(reeks)).decode("utf-8", "replace"))
            db.executemany("INSERT OR REPLACE INTO rente VALUES(?,?,?)", [(munt, d, v) for d, v in rijen])
            db.commit()
            totaal += len(rijen)
        except Exception as e:  # noqa: BLE001 — één bron mag de rest niet stoppen
            _log(db, f"rente {munt}", 0, f"{type(e).__name__}: {e}", log)
    _log(db, "rente", totaal, "", log)
    return totaal


# ---------------------------------------------------------------- CFTC COT
def lees_cot(tekst, rapport):
    """COT-jaarbestand (csv) -> rijen voor de tabel cot. Kolomnamen hoofdletterongevoelig."""
    rd = csv.DictReader(io.StringIO(tekst))
    if not rd.fieldnames:
        return []
    kol = {k.strip().lower(): k for k in rd.fieldnames}

    def zoek(*stukken):
        for lk, k in kol.items():
            if all(s in lk for s in stukken):
                return k
        return None
    k_naam = zoek("market_and_exchange")
    k_dat = zoek("report_date_as_yyyy") or zoek("as_of_date_in_form_yyyy")
    k_oi = zoek("open_interest_all")
    rollen = {}
    for rol, stam in COT_KOL[rapport].items():
        rollen[rol] = (zoek(stam, "long_all"), zoek(stam, "short_all"))
    if not (k_naam and k_dat):
        raise ValueError(f"onbekende COT-kolommen: {list(kol)[:8]}")

    def getal(r, k):
        try:
            return float(str(r.get(k, "")).replace(",", "").strip()) if k else None
        except ValueError:
            return None
    out = []
    for r in rd:
        naam = r.get(k_naam, "")
        markt = next((v for s, v in COT_MARKTEN.items() if naam.strip().upper().startswith(s)), None)
        if not markt:
            continue
        d = str(r.get(k_dat, ""))[:10]
        out.append((rapport, markt, d, getal(r, k_oi),
                    getal(r, rollen["spec"][0]), getal(r, rollen["spec"][1]),
                    getal(r, rollen["inst"][0]), getal(r, rollen["inst"][1]),
                    getal(r, rollen["comm"][0]), getal(r, rollen["comm"][1])))
    return out


def cot(db, haal=_haal, van_jaar=2010, log=print):
    nu = datetime.now(timezone.utc).year
    totaal = 0
    for rapport, url in COT_URL.items():
        laatst = db.execute("SELECT MAX(datum) FROM cot WHERE rapport=?", (rapport,)).fetchone()[0]
        start = int(laatst[:4]) if laatst else van_jaar
        for jaar in range(start, nu + 1):
            try:
                z = zipfile.ZipFile(io.BytesIO(haal(url.format(jaar), timeout=60)))
                tekst = z.read(z.namelist()[0]).decode("latin-1")
                rijen = lees_cot(tekst, rapport)
                db.executemany("INSERT OR REPLACE INTO cot VALUES(?,?,?,?,?,?,?,?,?,?)", rijen)
                db.commit()
                totaal += len(rijen)
            except Exception as e:  # noqa: BLE001
                _log(db, f"cot {rapport} {jaar}", 0, f"{type(e).__name__}: {e}", log)
    _log(db, "cot", totaal, "", log)
    return totaal


# ---------------------------------------------------------------- nieuws
def nieuws(db, haal=_haal, log=print):
    try:
        items = json.loads(haal(NIEUWS_URL, timeout=15))
        rijen = [(str(i.get("date", "")), i.get("country", ""), i.get("title", ""), i.get("impact", ""),
                  str(i.get("forecast", "")), str(i.get("previous", ""))) for i in items]
        db.executemany("INSERT OR REPLACE INTO nieuws VALUES(?,?,?,?,?,?)", rijen)
        _log(db, "nieuws", len(rijen), "", log)
        return len(rijen)
    except Exception as e:  # noqa: BLE001
        _log(db, "nieuws", 0, f"{type(e).__name__}: {e}", log)
        return 0


# ---------------------------------------------------------------- samen
def bijwerken(mt5, pad=None, log=print, haal=_haal, max_s_koersen=None, tfs=TFS):
    """Alles bijwerken. Geeft een korte samenvatting terug (voor Telegram)."""
    db = verbind(pad)
    t0 = time.time()
    n = dict(koersen=koersen(db, mt5, log=log, max_s=max_s_koersen, tfs=tfs), kosten=kosten(db, mt5, log=log),
             rente=rente(db, haal, log=log), cot=cot(db, haal, log=log), nieuws=nieuws(db, haal, log=log))
    s = samenvatting(db, pad)
    db.close()
    return f"🗄️ Datakluis bijgewerkt in {time.time() - t0:.0f} s: " + ", ".join(f"+{v:,} {k}" for k, v in n.items()) + "\n" + s


def samenvatting(db=None, pad=None):
    eigen = db is None
    db = db or verbind(pad)
    q = lambda sql: db.execute(sql).fetchone()[0] or 0  # noqa: E731
    mb = os.path.getsize(pad or DB) / 1e6 if os.path.exists(pad or DB) else 0
    regels = [f"Kluis: {mb:,.0f} MB",
              f"• koersen: {q('SELECT COUNT(*) FROM koersen'):,} bars, {q('SELECT COUNT(DISTINCT sym) FROM koersen')} markten",
              f"• rentes: {q('SELECT COUNT(*) FROM rente'):,} dagen/maanden, {q('SELECT COUNT(DISTINCT reeks) FROM rente')} centrale banken",
              f"• COT (big money): {q('SELECT COUNT(*) FROM cot'):,} weken×markten, {q('SELECT COUNT(DISTINCT markt) FROM cot')} markten",
              f"• kostenfoto's: {q('SELECT COUNT(*) FROM kosten'):,}, nieuwsitems: {q('SELECT COUNT(*) FROM nieuws'):,}"]
    if eigen:
        db.close()
    return "\n".join(regels)


if __name__ == "__main__":  # KLUIS_VULLEN.bat: grote eerste vulling
    import MetaTrader5 as mt5
    if not mt5.initialize():
        raise SystemExit(f"MT5 niet bereikbaar: {mt5.last_error()} — open MetaTrader 5 en probeer opnieuw.")
    print("Harvey Datakluis — eerste vulling. Dit kan een uur duren; Harvey mag gewoon blijven draaien.")
    print(bijwerken(mt5))
    mt5.shutdown()
