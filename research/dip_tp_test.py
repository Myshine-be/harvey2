"""Test 'koop de dip, verkoop op een klein vast doel' (zoals de trader op Mo's screenshots, 18-10-2026).
VOORAF VASTGELEGD:
  - Data: MT5 XAUUSD M5 2015-01 .. 2026-10 (bid), koop tegen ask = bid + spread. Commissie $0,08/oz (≈ €7/lot heen+terug).
  - Instap: geen positie open en slot <= hoogste high van de vorige 24 u x (1 - dip). dip in {0,25%, 0,5%, 1%}.
  - Doel: instap x (1 + tp). tp in {0,12%, 0,25%} (≈ $5 en $10 bij goud 4100).
  - Stop: geen | 2x de doelafstand | 5x de doelafstand. Stop en doel in dezelfde bar -> stop eerst. 1 positie tegelijk.
  - Account-simulatie met hefboom L (positie = L x account): L in {1, 10, 30}. Rekening 'leeg' als het
    zwevend verlies tijdens een trade het hele account opeet (1 + L x slechtste koers <= 0).
  - Periodes apart: 2015-2022 en 2023-2026 (goud steeg 2023-26 van ~$1.800 naar ~$4.100: bijna elke koopstrategie wint dan).
"""
import itertools, sys
import numpy as np, pandas as pd
from numba import njit

g = pd.read_csv(sys.argv[1], parse_dates=["time"])
t = g.time.values; o, h, l, c = (g[k].to_numpy(float) for k in ("open", "high", "low", "close"))
spr = np.maximum(g.spread.to_numpy(float) * 0.01, 0.05)
hh = pd.Series(h).rolling(288).max().shift(1).to_numpy()

@njit(cache=True)
def run(o, h, l, c, spr, hh, dip, tp, slm):
    n = len(c); ent = np.empty(n, np.int64); ext = np.empty(n, np.int64); ret = np.empty(n); mae = np.empty(n); k = 0; i = 300
    while i < n - 1:
        if not (c[i] <= hh[i] * (1 - dip)):
            i += 1; continue
        e = c[i] + spr[i]; tgt = e * (1 + tp); sl = e * (1 - slm * tp) if slm > 0 else -1.0
        worst = 0.0; j = i + 1; x = -1.0
        while j < n:
            w = l[j] / e - 1
            if w < worst: worst = w
            if sl > 0 and l[j] <= sl:
                x = min(o[j], sl); break
            if h[j] >= tgt:
                x = tgt; break
            j += 1
        if x < 0:  # data op: sluiten tegen laatste slot
            j = n - 1; x = c[j]
        ent[k] = i; ext[k] = j; ret[k] = x / e - 1 - 0.08 / e; mae[k] = worst; k += 1
        i = j + 1
    return ent[:k], ext[:k], ret[:k], mae[:k]

def account(ret, mae, L):
    eq, peak, mdd = 1.0, 1.0, 0.0
    for r, w in zip(ret, mae):
        low = eq * (1 + L * w)
        if low <= 0:
            return 0.0, -100.0, True
        mdd = min(mdd, low / peak - 1)
        eq *= (1 + L * r); peak = max(peak, eq)
    return eq, mdd * 100, False

rows = []
years = pd.DatetimeIndex(t).year
for dip, tp, slm in itertools.product([0.0025, 0.005, 0.01], [0.0012, 0.0025], [0, 2, 5]):
    ent, ext, ret, mae = run(o, h, l, c, spr, hh, dip, tp, slm)
    dur = (t[ext] - t[ent]).astype("timedelta64[h]").astype(float) / 24
    for name, m in (("2015-2022", years[ent] <= 2022), ("2023-2026", years[ent] >= 2023)):
        r, w, d = ret[m], mae[m], dur[m]
        row = dict(periode=name, dip=f"{dip*100:.2f}%", doel=f"{tp*100:.2f}%", stop="geen" if slm == 0 else f"{slm}x doel",
                   trades=len(r), winst_pct=(r > 0).mean() * 100, gem_bp=r.mean() * 1e4,
                   slechtste_zwevend=w.min() * 100, langste_dagen=d.max())
        for L in (1, 10, 30):
            eq, mdd, blown = account(r, w, L)
            row[f"L{L}"] = "LEEG" if blown else f"{(eq - 1) * 100:+.0f}% (dd {mdd:.0f}%)"
        rows.append(row)
R = pd.DataFrame(rows); pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
for p, grp in R.groupby("periode"):
    print(f"\n===== {p} =====")
    print(grp.drop(columns="periode").round(2).to_string(index=False))
bh = g.set_index("time").close
for a, b in (("2015", "2022"), ("2023", "2026")):
    s = bh[a:b]; print(f"kopen en houden {a}-{b}: {(s.iloc[-1] / s.iloc[0] - 1) * 100:+.0f}%, diepste daling {((s / s.cummax()) - 1).min() * 100:.0f}%")
R.to_csv("dip_tp_resultaten.csv", index=False)
