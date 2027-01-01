"""HARVEY LAB — fundament (01-01-2027). Alleen onderzoek en intern papertraden: dit programma KAN geen orders versturen.

Alle MT5-toegang loopt via AlleenLezen: een witte lijst van leesfuncties. order_send, order_check en elke onbekende functie geven een fout.
Alles wat Harvey ziet, beslist en leert staat met tijdstippen (UTC) in lab/lab.db. Er wordt nooit iets gewist.
"""
import json, os, sqlite3, sys, time
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
for p in (ROOT, os.path.join(ROOT, "research"), HERE):
    if p not in sys.path: sys.path.insert(0, p)
DB = os.path.join(HERE, "lab.db")
REJECTED, INCONCLUSIVE, DATA_MISSING, VALIDATED = "REJECTED", "INCONCLUSIVE", "DATA_MISSING", "VALIDATED"

class OrderGeblokkeerd(PermissionError): pass
class AlleenLezen:
    """Doorgeefluik naar MT5 dat uitsluitend kan lezen."""
    LEES = {"initialize", "shutdown", "last_error", "account_info", "terminal_info", "symbol_info", "symbol_info_tick", "symbol_select", "symbols_get",
            "copy_rates_from_pos", "copy_rates_range", "copy_ticks_range", "copy_ticks_from"}
    def __init__(s, m): object.__setattr__(s, "_m", m)
    def __getattr__(s, n):
        if n in s.LEES or n.startswith(("TIMEFRAME_", "COPY_TICKS_", "ACCOUNT_TRADE_MODE_")): return getattr(s._m, n)
        raise OrderGeblokkeerd(f"Harvey Lab mag alleen lezen: {n} is geblokkeerd")
    def __setattr__(s, n, v): raise OrderGeblokkeerd("Harvey Lab mag MT5 niet wijzigen")

SCHEMA = """
CREATE TABLE IF NOT EXISTS hypothese(id TEXT PRIMARY KEY, naam TEXT, spec TEXT, bron TEXT, ouder TEXT, status TEXT, fase TEXT, reden TEXT, resultaat TEXT,
    data_tot INTEGER, pogingen INTEGER, t_maak TEXT, t_oordeel TEXT);
CREATE TABLE IF NOT EXISTS hypothese_log(t TEXT, id TEXT, status TEXT, reden TEXT, resultaat TEXT, data_tot INTEGER);
CREATE TABLE IF NOT EXISTS koers(t REAL, ontvangen REAL, sym TEXT, bid REAL, ask REAL);
CREATE INDEX IF NOT EXISTS koers_i ON koers(sym, t);
CREATE TABLE IF NOT EXISTS bron(t TEXT, ontvangen REAL, naam TEXT, waarde REAL, herkomst TEXT, PRIMARY KEY(t, naam));
CREATE TABLE IF NOT EXISTS bronstatus(naam TEXT PRIMARY KEY, status TEXT, uitleg TEXT, ontvangen REAL);
CREATE TABLE IF NOT EXISTS kalender(t REAL, land TEXT, titel TEXT, impact TEXT, verwacht TEXT, vorig TEXT, eerst_gezien REAL, laatst_gezien REAL, PRIMARY KEY(t, land, titel));
CREATE TABLE IF NOT EXISTS scan(t INTEGER, sym TEXT, kenmerken TEXT, regime TEXT, sessie TEXT, PRIMARY KEY(t, sym));
CREATE TABLE IF NOT EXISTS kans(id TEXT PRIMARY KEY, t INTEGER, sym TEXT, hyp TEXT, richting INTEGER, stop REAL, doel REAL, duur INTEGER, event TEXT, besluit TEXT, redenen TEXT, criticus TEXT, dag TEXT);
CREATE TABLE IF NOT EXISTS papier(kans TEXT, boek TEXT, plan TEXT, sym TEXT, hyp TEXT, richting INTEGER, t_in REAL, t_uit REAL, p_in REAL, p_uit REAL, eenheden REAL, risico REAL,
    bruto_R REAL, kosten_R REAL, netto_R REAL, eur REAL, uitgang TEXT, mfe REAL, mae REAL, dag TEXT, PRIMARY KEY(kans, boek, plan));
CREATE TABLE IF NOT EXISTS dag(dag TEXT PRIMARY KEY, start REAL, eind REAL, geblokkeerd TEXT);
CREATE TABLE IF NOT EXISTS ontdekking(t TEXT, soort TEXT, tekst TEXT, gegevens TEXT);
CREATE TABLE IF NOT EXISTS spreadhist(sym TEXT, t INTEGER, gem REAL, mediaan REAL, hoogste REAL, tikken INTEGER, PRIMARY KEY(sym, t));
CREATE TABLE IF NOT EXISTS voorspelling(versie TEXT, t INTEGER, sym TEXT, h INTEGER, p_groot REAL, p_spec REAL, p_vol REAL, p_op REAL, p_neer REAL, basiskans REAL, p_nws REAL, sterk INTEGER, alarm INTEGER, meer TEXT, dag TEXT, groot INTEGER, op INTEGER, neer INTEGER, w_op REAL, w_neer REAL, w_ret REAL, PRIMARY KEY(versie, t, sym, h));
CREATE TABLE IF NOT EXISTS toestand(sleutel TEXT PRIMARY KEY, waarde TEXT);
"""
def verbind(pad=None):
    db = sqlite3.connect(pad or DB, timeout=30); db.execute("PRAGMA journal_mode=WAL"); db.executescript(SCHEMA); return db
def nu_iso(): return datetime.now(timezone.utc).isoformat()[:19]
def dagvan(t): return datetime.fromtimestamp(t, timezone.utc).date().isoformat()
def lees(db, k, d=None):
    r = db.execute("SELECT waarde FROM toestand WHERE sleutel=?", (k,)).fetchone(); return json.loads(r[0]) if r else d
def zet(db, k, v): db.execute("INSERT OR REPLACE INTO toestand VALUES(?,?)", (k, json.dumps(v))); db.commit()
def bronstatus(db, naam, status, uitleg, t=None):
    db.execute("INSERT OR REPLACE INTO bronstatus VALUES(?,?,?,?)", (naam, status, uitleg, t or time.time())); db.commit()
