"""01-01-2027: de 12 controlevragen uit het handboek (hoofdstuk 11), de rekenvoorbeelden en een toets op vooruitkijken."""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "research"))
import numpy as np, pandas as pd
import handboek as H
ok = lambda naam, c: print(f"  [{'OK' if c else 'FOUT'}] {naam}") or (c or sys.exit(1))
# willekeurige koers, M5, 120 dagen
rng = np.random.default_rng(1); ix = pd.date_range("2020-01-06", periods=120 * 288, freq="5min", tz="UTC"); ix = ix[ix.weekday < 5]
c = 1.1 * np.exp(np.cumsum(rng.normal(0, .0003, len(ix)))); o = np.r_[c[0], c[:-1]]
d = pd.DataFrame(dict(open=o, high=np.maximum(o, c) + .0001, low=np.minimum(o, c) - .0001, close=c, vol=rng.integers(1, 99, len(ix))), index=ix)
h = np.array([1, 2, 5, 3, 2, 2.]); l = h - 1
st = lambda n: H.h1_staat(h[:n], l[:n], h[:n], np.ones(n))[1]
ok("1 swingtop pas bekend na twee volgende candles", np.isnan(st(4)[-1]) and st(5)[-1] == 5)
ok("2 short EURUSD 1,10000 -> ask 1,09970 op 10.000 = +3 USD", round((1.10000 - 1.09970) * 10000, 2) == 3)
ok("3 verrassing CPI 3,1 - 3,0 = +0,1", round(3.1 - 3.0, 9) == .1)
s = H.Markt("EURUSD", d); t0 = next(H.nfp_tijden())
ok("4 nieuws telt pas na ontvangst: NFP-candle van 08:30 zelf doet niet mee", all((x[0] - t0) % 300 == 0 for x in H.m5_signalen(s)["S03 nieuwsmomentum (NFP)"]) and pd.Timestamp(t0, unit="s", tz="UTC").tz_convert("America/New_York").strftime("%F %H:%M") == "2015-02-06 08:30"
   and {"2024-01-05", "2024-03-08", "2023-02-03"} <= {f"{pd.Timestamp(t, unit='s'):%F}" for t in H.nfp_tijden()})
ok("5 terugval 10.000 -> 9.200 = 8%", round(1 - 9200 / 10000, 9) == .08)
ok("6 budget 25, 200 ticks x 1 + 10 -> 0,11 lot", round(H.lots(25, 200, 1, 10), 2) == .11)
def een(hi, lo, r=1):
    k = np.searchsorted(s.t5, s.t5[3000] // 86400 * 86400 + 36000); q = H.Markt.__new__(H.Markt); q.__dict__.update(s.__dict__); q.h5, q.l5, q.c5, q.o5 = (np.full(len(s.t5), 1.1) for _ in range(4)); q.h5[k + 1] = hi; q.l5[k + 1] = lo
    return H.uitkomst(q, [(s.t5[k], r, 1.099, None, "")])[0].iloc[0]
x = een(1.11, 1.09); ok("7 stop en doel in één candle: als stop geteld én gemeld", round(x.ST4, 6) == -1 and x.dub == 2)
ok("8 vier keer +5, één keer -30: 80% winst, -2 per trade", H.stat(pd.Series([5, 5, 5, 5, -30.]), pd.Series(range(5)))["gem"] == -2 and H.stat(pd.Series([5, 5, 5, 5, -30.]), pd.Series(range(5)))["winst"] == .8)
ok("9 tickvolume heet proxy", any("proxy" in k for k in H.signalen(s)))
leeg = H.uitkomst(s, [(int(s.t5[-1]) + 3600, 1, 1., None, "")]); ok("10 geen geldige koers = geen trade (gemiste kans)", len(leeg[0]) == 0 and leeg[1] == 1)
ok("11 gewijzigde regel: eindtest blijft dicht tot ontwikkeling en validatie slagen", "eindtest dicht laten" in open(H.__file__, encoding="utf-8").read())
S = H.signalen(s); a = [x[:2] for x in S["S02 steun/weerstand"]]; ok("12 eerste gebeurtenis per niveau per dag: geen dubbele", len({(x[0] // 86400, x[1], x[4]) for x in S["S02 steun/weerstand"]}) == len(a) > 20)
ok("doel geraakt = +2R", round(een(1.11, 1.0999).ST4, 6) == 2)
ok("buffer: L=1,08, ATR 0,00100 -> b 0,00010", round(H.buffer(.001, .00001), 9) == .0001)
ok("Holm-correctie", np.allclose(H.holm(np.array([.01, .04, .03])), [.03, .06, .06]))
# vooruitkijken: signalen tot een knip moeten gelijk blijven als de toekomst verdwijnt
for knip in (12000, 17777, 20001):
    k = H.Markt("EURUSD", d.iloc[:knip]); grens = int(k.t[-2]); A, B = H.signalen(k), S
    for n in B:
        p = [x for x in A[n] if x[0] <= grens]; q = [x for x in B[n] if x[0] <= grens]
        if p != q: ok(f"vooruitkijken {n} bij {knip}", False)
ok("geen enkele strategie kijkt vooruit (3 knippen)", True)
# positieve controle: een ingebouwd echt voordeel moet de testbank WEL zien, toeval niet
j = np.arange(3000, len(s.t5) - 400, 36); j = j[s.t5[j + 11] - s.t5[j] == 3300]; r = np.where(s.c5[j + 11] > s.o5[j], 1, -1); gok = rng.choice([-1, 1], len(j)); mengsel = np.where(rng.random(len(j)) < .25, r, gok)
def t_van(rr): x = H.uitkomst(s, [(s.t5[a], int(b), 0., None, "") for a, b in zip(j, rr)])[0]; return H.stat(x.H4, x.t // 86400)["t"]
ok(f"ingebouwd voordeel wordt gevonden (t {t_van(mengsel):.1f}), kop-of-munt niet (t {t_van(gok):.1f})", t_van(mengsel) > 4 and abs(t_van(gok)) < 3)
