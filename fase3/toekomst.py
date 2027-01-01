"""FASE 3, deel 6: eigen toekomsttest, los van de bevroren versie v1.   python fase3/toekomst.py <map met *_M5.csv.gz> <kalender.csv>
Alleen candles NA de startdatum in hypothesen_v3.json tellen. Regels en code liggen vast; bij een codewijziging weigert dit programma te oordelen. Plaatst geen orders en raakt lab.db niet aan."""
from gemeen import *
import hashlib
REG = os.path.join(HIER, "hypothesen_v3.json"); CODE = [os.path.join(HIER, "gemeen.py"), *(os.path.join(W, p) for p in ("lab/onderzoek.py", "lab/modellen.py", "lab/fase2_onderzoek.py", "research/handboek.py"))]
def codehash(): h = hashlib.sha256(); [h.update(open(p, "rb").read().replace(b"\r\n", b"\n")) for p in CODE]; return h.hexdigest()[:16]
FILTER = {"A_ridge_bij_alarm": lambda t: np.ones(len(t), bool), "B_alleen_goud_zilver": lambda t: t.m.isin(["XAUUSD", "XAGUSD"]).values, "C_mee_met_laatste_30min": lambda t: (t.r * t.r30 > 0).values}
def oordeel(t, start, n_hyp=3):
    """Pas bij 250, 500 of 1000 trades een oordeel. De foutkans van 5% is verdeeld over de momenten (10/20/70%) en over alle hypothesen."""
    from scipy.stats import t as tv; uit = {}
    for k, f in FILTER.items():
        x = t[(t["T"] >= start) & f(t)]; n = len(x); u = dict(n=n)
        if n > 5: s = st(x.netto, x.dag); d = x.dag.nunique(); u |= dict(netto=s["gem"], t=s["t"], dagen=d, kosten15=float((x.netto - .5 * x.kost).mean())); g = x.groupby("dag").netto.sum().sort_values(); u["zonder_beste_5_dagen"] = float(g.iloc[:-5].sum() / n)
        m = [(a, q) for a, q in ((250, .1), (500, .2), (1000, .7)) if n >= a]
        if not m: u["status"] = "TE WEINIG TRADES"
        else: p = float(tv.sf(u["t"], max(u["dagen"] - 1, 1))); u["p"] = p; u["status"] = "GESLAAGD" if p < .05 * m[-1][1] / n_hyp and u["kosten15"] > 0 and u["zonder_beste_5_dagen"] > 0 else "AFGEWEZEN" if n >= 1000 or u["netto"] < 0 and n >= 500 else "ONBESLIST"
        uit[k] = u
    return uit
if __name__ == "__main__":
    if "--vries" in sys.argv:
        if os.path.exists(REG): raise SystemExit("bestaat al, wordt nooit overschreven")
        json.dump(dict(versie="v3", bevroren="2027-01-01", start="2027-01-04T00:00:00Z", codehash=codehash(), hypothesen=list(FILTER), herkomst="B en C zijn achteraf gevonden in fase 3 en tellen dus alleen op nieuwe data"), open(REG, "w"), indent=1); toon("bevroren", codehash()); raise SystemExit
    r = json.load(open(REG)); 
    if r["codehash"] != codehash(): raise SystemExit("CODE GEWIJZIGD NA HET BEVRIEZEN: geen oordeel")
    D = basis(*sys.argv[1:3]); toon(json.dumps(oordeel(ridge_trades(D), pd.Timestamp(r["start"]).timestamp()), indent=1))
