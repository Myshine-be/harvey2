"""Aanvulling op fase 2: neuraal netwerk opnieuw (eerste instelling was fout), en de richtingproef. Trainen van de livemodellen.
RICHTINGPROEF, vooraf vastgelegd: elk half uur; alleen bij alarm (hoogste 10%) én als de kans op de ene kant minstens 1,5x die op de andere is; meegaan, 30 minuten.
Kosten (1) de vaste aanname en (2) de echte recente spread + 20% slippage + 0,6 bp commissie."""
import sys
from modellen import *
def main(bron, uitpad, modelpad, kalpad):
    M = O.laad_markten(bron); D = pd.concat([tabel(M, m) for m in M], ignore_index=True); T = D["T"].values; per = periode(T); mk = D.m.values; R = dict(nn=[], richting=[])
    for soort in ("specialist", "gezamenlijk"):
        x = vooruit(D, "g30", "neuraal netwerk", per_markt=soort == "specialist")
        for m in [*M, "alle"]:
            for i, n in enumerate(("ontwikkeling", "validatie", "eindtest")):
                q = (per == i) & (T >= 1546300800) & ((mk == m) if m != "alle" else True); r = maten(D.g30.values[q].astype(float), *(z[q] for z in x))
                if r: R["nn"].append(dict(doel="g30", model="neuraal netwerk", soort=soort, markt=m, periode=n, **r))
                if r and m == "alle": print("NN", soort, n, round(r["roc_auc"], 3), round(r["pr_auc"], 3), round(r["brier_winst"], 3), flush=True)
    kal = kalender_csv(kalpad); D["nws_voor"] = D["nws_na"] = 0.
    for m in M: g = mk == m; a, b = nieuws_kolommen(T[g], m, kal[0]); D.loc[g, "nws_voor"], D.loc[g, "nws_na"] = a, b
    E = D[T <= kal[1] - 86400].reset_index(drop=True); R["nieuws"] = []
    for h in HOR:
        for kol, s in ((KEN, "zonder"), (KEN + NWS, "met")):
            x = vooruit(E, f"g{h}", "XGBoost", kol, per_markt=False); Te = E["T"].values
            for i, n in ((0, "ontwikkeling"), (1, "validatie tot maart 2023")): q = periode(Te) == i; r = maten(E[f"g{h}"].values[q].astype(float), *(z[q] for z in x)); R["nieuws"].append(dict(h=h, nieuws=s, periode=n, **r)); print("nieuws", h, s, n, "AUC", round(r["roc_auc"], 3), "PR", round(r["pr_auc"], 3), "kalibratiefout", round(r["kalibratiefout"], 4), "streng", {k: round(v, 3) for k, v in r["f1"].items()}, flush=True)
            if h == 30 and s == "met":
                buiten = (E.nws_voor.values == 0) & (E.nws_na.values == 0); q = (periode(Te) == 1) & buiten; r = maten(E.g30.values[q].astype(float), *(z[q] for z in x)); R["buiten_nieuws"] = r; print("buiten nieuwsvensters", round(r["roc_auc"], 3), r["f1"], flush=True); q = (periode(Te) < 2) & (E.nws_voor.values == 1) & np.isfinite(E.g30.values.astype(float)); R["kans_voor_nieuws"] = float(E.g30.values[q].astype(float).mean()); print("kans op grote beweging vlak voor nieuws", R["kans_voor_nieuws"])
    p, d10, _ = vooruit(D, "g30", "XGBoost", per_markt=False); a, b = vooruit(D, "gop30", "logistisch", ALLES)[0], vooruit(D, "gneer30", "logistisch", ALLES)[0]; ret = D.y_ret30.values; ver = a / np.maximum(b, 1e-9); g = (T % 1800 == 0) & (p > d10) & np.isfinite(ret) & ((ver > 1.5) | (ver < 1 / 1.5)); r = np.where(ver > 1, 1, -1); px = np.concatenate([M[m].c[np.searchsorted(M[m].t, T[mk == m] - 900)] for m in M]); sp = D.m.map(dict(XAUUSD=.15, XAGUSD=.007, EURUSD=.000031, GBPUSD=.000038, USDJPY=.0042)).values; ke = 1.2 * sp / px * 1e4 + .6
    for kn, ko in (("vaste aanname", D.kost.values), ("echte recente spread + commissie", ke)):
        z = []
        for i, n in enumerate(("ontwikkeling", "validatie", "eindtest")): q = g & (per == i); s = H.stat(pd.Series(r[q] * ret[q] - ko[q]), T[q] // 86400); z.append(dict(kosten=kn, periode=n, bruto=float((r[q] * ret[q]).mean()), **s))
        if min(z[0]["gem"], z[1]["gem"]) <= 0: z[2] = dict(kosten=kn, periode="eindtest", dicht=True)
        R["richting"] += z; print(*z, sep="\n", flush=True)
    for m in M: q = g & (per < 2) & (mk == m); print(m, int(q.sum()), "bruto bp", round(float((r[q] * ret[q]).mean()), 2), "kosten", round(float(D.kost.values[q].mean()), 2), flush=True)
    json.dump(R, open(uitpad, "w")); md = train_live(M, kal=kal); tx = json.dumps(md, separators=(",", ":")); open(modelpad, "w").write(tx); print("modelbestand", round(len(tx) / 1e6, 1), "MB")
if __name__ == "__main__": main(*sys.argv[1:5])
