"""21-12-2026: Harvey Datakluis — vult koersen, kosten, rentes, COT en nieuws; bijwerken voegt alleen nieuwe data toe;
een bron die faalt stopt de rest niet; Harvey werkt de kluis 's nachts zelf bij."""
import sys, os, io, json, zipfile, tempfile, types
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from datetime import datetime, timezone
import MetaTrader5 as m
import kluis as K
ok = lambda name, cond: print(f"  [{'OK' if cond else 'FOUT'}] {name}") or (cond or sys.exit(1))

def bars(n, stap, eind):
    r = np.zeros(n, dtype=[("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"),
                           ("tick_volume", "<i8"), ("spread", "<i4")])
    r["time"] = eind - np.arange(n)[::-1] * stap
    r["open"] = r["high"] = r["low"] = r["close"] = 1.1; r["spread"] = 3; r["tick_volume"] = 10
    return r
nu = int(datetime.now(timezone.utc).timestamp()) // 3600 * 3600
DATA = {m.TIMEFRAME_D1: bars(4000, 86400, nu - 86400), m.TIMEFRAME_H1: bars(20000, 3600, nu - 3600)}
def copy_rates_range(sym, tf, van, tot):
    r = DATA.get(tf)
    if r is None or sym == "XPTUSD":
        return None
    a, b = van.timestamp(), tot.timestamp()
    return r[(r["time"] >= a) & (r["time"] < b)]
m.copy_rates_range = copy_rates_range
m.symbol_select = lambda s, b=True: s not in K.ALIASSEN["JP225"] and s not in ("BRENT", "XBRUSD", "BRN")  # Brent heet UKOIL
m.symbols_get = lambda: []
m.symbol_info = lambda s: types.SimpleNamespace(spread=12, swap_long=-6.5, swap_short=1.2, swap_mode=1, point=0.00001,
                                                 trade_contract_size=100000.0, trade_tick_value=0.86)

fin_kop = ("Market_and_Exchange_Names,As_of_Date_In_Form_YYMMDD,Report_Date_as_YYYY-MM-DD,Open_Interest_All,"
           "Dealer_Positions_Long_All,Dealer_Positions_Short_All,Asset_Mgr_Positions_Long_All,Asset_Mgr_Positions_Short_All,"
           "Lev_Money_Positions_Long_All,Lev_Money_Positions_Short_All\n")
fin = fin_kop + ('"EURO FX - CHICAGO MERCANTILE EXCHANGE",241217,2024-12-17,700000,50000,60000,300000,100000,80000,150000\n'
                 '"BITCOIN - CHICAGO MERCANTILE EXCHANGE",241217,2024-12-17,1,1,1,1,1,1,1\n'
                 '"EURO FX/BRITISH POUND XRATE - CHICAGO MERCANTILE EXCHANGE",241217,2024-12-17,2,2,2,2,2,2,2\n'
                 '"BRITISH POUND - CHICAGO MERCANTILE EXCHANGE",241217,2024-12-17,200000,1,1,1,1,30000,70000\n')
dis = ("Market_and_Exchange_Names,Report_Date_as_YYYY-MM-DD,Open_Interest_All,Prod_Merc_Positions_Long_All,"
       "Prod_Merc_Positions_Short_All,Swap_Positions_Long_All,Swap_Positions_Short_All,M_Money_Positions_Long_All,"
       "M_Money_Positions_Short_All\n"
       '"GOLD - COMMODITY EXCHANGE INC.",2024-12-17,500000,10000,90000,20000,180000,200000,40000\n'
       '"MICRO GOLD - COMMODITY EXCHANGE INC.",2024-12-17,9,9,9,9,9,9,9\n')
def zipje(t):
    b = io.BytesIO(); z = zipfile.ZipFile(b, "w"); z.writestr("x.txt", t); z.close(); return b.getvalue()
aanroepen = []
def haal(url, timeout=30):
    aanroepen.append(url)
    if "fredgraph" in url:
        if "IUDSOIA" in url:
            raise TimeoutError("FRED traag")                  # één bron faalt
        return b"observation_date,X\n2024-12-16,4.33\n2024-12-17,.\n2024-12-18,4.33\n"
    if "fut_fin" in url:
        return zipje(fin)
    if "fut_disagg" in url:
        return zipje(dis)
    if "faireconomy" in url:
        return json.dumps([{"date": "2026-12-23T14:30:00-05:00", "country": "USD", "title": "GDP", "impact": "High",
                            "forecast": "3.1%", "previous": "2.8%"}]).encode()
    raise ValueError(url)

pad = os.path.join(tempfile.mkdtemp(), "kluis", "harvey.db")
tfs = {"H1": "TIMEFRAME_H1", "D1": "TIMEFRAME_D1"}
txt = K.bijwerken(m, pad=pad, log=lambda *_: None, haal=haal, tfs=tfs)
db = K.verbind(pad)
q = lambda s, *a: db.execute(s, a).fetchone()[0]
n_mkt = len(K.SYMBOLEN) - 2   # JP225 (geen alias) en XPTUSD (geen koersen)
ok(f"koersen: {n_mkt} markten × (D1+H1) volledig binnen", q("SELECT COUNT(DISTINCT sym) FROM koersen") == n_mkt
   and q("SELECT COUNT(*) FROM koersen WHERE sym='EURUSD' AND tf='D1'") == 4000
   and q("SELECT COUNT(*) FROM koersen WHERE sym='EURUSD' AND tf='H1'") == 20000)
ok("markt die de broker niet heeft: gelogd, rest gaat door", q("SELECT COUNT(*) FROM logboek WHERE bron='koersen JP225'") == 1)
ok("Brent gevonden onder brokernaam UKOIL, bewaard als BRENT", q("SELECT COUNT(*) FROM koersen WHERE sym='BRENT'") > 0)
ok("kosten: spread en swap per markt (carry)", q("SELECT swap_long FROM kosten WHERE sym='EURUSD'") == -6.5)
ok("rente: 7 centrale banken binnen, '.' overgeslagen", q("SELECT COUNT(DISTINCT reeks) FROM rente") == 7
   and q("SELECT COUNT(*) FROM rente WHERE reeks='USD'") == 2)
ok("rente: falende bron (GBP) gelogd, niet gecrasht", q("SELECT COUNT(*) FROM logboek WHERE bron='rente GBP' AND fout LIKE '%traag%'") == 1)
ok("COT: hedgefondsen EUR (lev money) en goud (managed money)",
   q("SELECT spec_short FROM cot WHERE markt='EUR'") == 150000 and q("SELECT spec_long FROM cot WHERE markt='GOLD'") == 200000
   and q("SELECT inst_long FROM cot WHERE markt='EUR'") == 300000 and q("SELECT comm_short FROM cot WHERE markt='GOLD'") == 90000)
ok("COT: alleen de gevolgde markten (geen bitcoin, kruiskoers of micro-goud)", q("SELECT COUNT(*) FROM cot") == 3
   and q("SELECT spec_short FROM cot WHERE markt='GBP'") == 70000 and q("SELECT oi FROM cot WHERE markt='GOLD'") == 500000)
ok("nieuws: kalender opgeslagen", q("SELECT impact FROM nieuws WHERE titel='GDP'") == "High")
ok("samenvatting voor Telegram", "Datakluis bijgewerkt" in txt and "COT (big money)" in txt)

# bijwerken = alleen nieuw
DATA[m.TIMEFRAME_H1] = np.concatenate([DATA[m.TIMEFRAME_H1], bars(1, 3600, nu)])
voor = q("SELECT COUNT(*) FROM koersen")
n_cot = len([u for u in aanroepen if "fut_" in u])
K.koersen(db, m, tfs=tfs, log=lambda *_: None)
ok("tweede beurt voegt alleen de nieuwe bar toe", q("SELECT COUNT(*) FROM koersen") - voor == n_mkt)
aanroepen.clear(); K.cot(db, haal, log=lambda *_: None)
ok("COT: tweede beurt haalt alleen het laatste jaar opnieuw", len(aanroepen) == 2 * (datetime.now(timezone.utc).year - 2024 + 1))

# Harvey werkt 's nachts zelf bij (één keer per dag, na 22:00 UTC, fail-open)
sys.argv = [sys.argv[0]]
import copier
meld = []
fake = types.SimpleNamespace(mt5=m, notify=meld.append)
calls = []
K.bijwerken = lambda mt5, log=None, max_s_koersen=None: calls.append(1) or "🗄️ Datakluis bijgewerkt"
f = copier.SchaduwEngine._kluis
f(fake, nu=datetime(2026, 12, 21, 21, 0, tzinfo=timezone.utc))
ok("overdag: niets", calls == [])
f(fake, nu=datetime(2026, 12, 21, 22, 5, tzinfo=timezone.utc)); f(fake, nu=datetime(2026, 12, 21, 23, 0, tzinfo=timezone.utc))
ok("na 22:00 UTC: één keer per nacht + melding", calls == [1] and meld == ["🗄️ Datakluis bijgewerkt"])
K.bijwerken = lambda *a, **k: 1 / 0
f(fake, nu=datetime(2026, 12, 22, 22, 5, tzinfo=timezone.utc))
ok("kluis-fout legt Harvey niet stil", True)

# 22-12-2026: FRED gaf op de laptop timeouts -> _haal probeert 3 keer met browser-User-Agent
import urllib.request as UR
pogingen = []
class Antw(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): pass
def urlopen(req, timeout=None):
    pogingen.append((req.get_header("User-agent"), timeout))
    if len(pogingen) < 3:
        raise TimeoutError("traag")
    return Antw(b"ok")
UR.urlopen, K.time.sleep = urlopen, lambda s: None
ok("FRED: 2 timeouts, derde poging lukt (browser-UA, timeout 60 s)",
   K._haal("https://x") == b"ok" and len(pogingen) == 3 and "Mozilla" in pogingen[0][0] and pogingen[0][1] == 60)
