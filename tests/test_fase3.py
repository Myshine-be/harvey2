"""01-01-2027: Harvey Lab fase 3 — eigen toekomsttest, tikkenteller, en het bevroren lab blijft onaangeroerd."""
import os, sys, re, json
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."); F3 = os.path.join(W, "fase3"); sys.path[:0] = [F3]; os.environ["F3TMP"] = os.path.join(os.getcwd(), "f3")
import numpy as np, pandas as pd
import toekomst as Tk, tikken as Ti, validatie as V
ok = lambda naam, c: print(f"  [{'OK' if c else 'FOUT'}] {naam}") or (c or sys.exit(1)); rng = np.random.default_rng(1)
ok("bevroren labcode v1 is niet gewijzigd", V.codehash() == "fcb3f975f85d6b71"); r = json.load(open(Tk.REG)); ok("code van de hypothesen v3 is niet gewijzigd", r["codehash"] == Tk.codehash())
ok("fase 3 bevat geen enkele orderfunctie", not any(re.search(r"order_send|order_check|positions_|allow_live", open(os.path.join(F3, f), encoding="utf-8").read()) for f in os.listdir(F3) if f.endswith(".py")))
def maak(gem, n, t0=1.8e9): T = t0 + np.arange(n) // 2 * 86400 + 36000; return pd.DataFrame(dict(T=T, dag=T // 86400, netto=rng.normal(gem, 10, n), kost=1., m="XAUUSD", r=1., r30=1.))
u = Tk.oordeel(maak(20, 400, 1.7e9), 1.8e9); ok("trades van voor de startdatum tellen niet", all(x["n"] == 0 for x in u.values()))
ok("minder dan 250 trades: geen oordeel", Tk.oordeel(maak(20, 200), 1.8e9)["A_ridge_bij_alarm"]["status"] == "TE WEINIG TRADES"); ok("sterk echt voordeel slaagt", Tk.oordeel(maak(5, 500), 1.8e9)["A_ridge_bij_alarm"]["status"] == "GESLAAGD"); ok("duidelijk verlies wordt afgewezen", Tk.oordeel(maak(-3, 500), 1.8e9)["A_ridge_bij_alarm"]["status"] == "AFGEWEZEN")
g = sum(any(x["status"] == "GESLAAGD" for x in Tk.oordeel(maak(0, 1000), 1.8e9).values()) for _ in range(200)); ok(f"puur geluk slaagt zelden ({g}/200)", g <= 12)
t = np.array([1000, 1010, 1020, 1030, 1290]); bid = np.array([1., 2, 1, 1, 3]); q = np.zeros(5, [("time", "i8"), ("bid", "f8"), ("ask", "f8")]); q["time"], q["bid"], q["ask"] = t, bid, bid + 1; z = Ti.samen(q, 0); ok("koerswijzigingen juist geteld", list(z.t) == [900, 1200] and list(z.op) == [1, 1] and list(z.neer) == [1, 0] and list(z.keer) == [1, 1])
print("KLAAR")
