#!/usr/bin/env python3
"""Adoption response over a sweep of the cost coefficient (nothing borrowed), from the cache written by adoption.py.

logit(p1_i) = logit(p0_i) + beta_c x PV x cost_i for every licensed adult i and every instrument, with beta_c swept over
GRID (fall in the log-odds of ownership, % per $1,000 of eight-year present value). Outputs, for every coefficient:
  adoption_sweep.csv         instrument: mean annual cost, change in owners (%), revenue after the response, multi-family
                             share of deterred buyers
  adoption_sweep_groups.csv  instrument x group (income band, mileage fifth, dwelling): change in owners (%) and the
                             index = group change / fleet change
Usage: adoption_sweep.py [folder]   (default week_out)"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parents[1]; D = Path(sys.argv[1]) if len(sys.argv) > 1 else H / "week_out"
GRID = [0.5, 1, 2, 3, 5, 7.5, 10, 15, 20, 30, 45]; PV = sum(1 / 1.05 ** t for t in range(1, 9))
z = np.load(D / "adoption_cache.npz", allow_pickle=True)
p0, vmt, mf, income, scale, names = z["p0"], z["vmt"], z["mf"], z["income"].astype(int), float(z["scale"]), list(z["names"])
l0 = np.log(p0 / (1 - p0)); N0 = p0.sum()
q5 = pd.qcut(pd.Series(vmt).rank(method="first"), 5, labels=False).to_numpy()
GR = {"income": income, "mileage": q5 + 1, "dwelling": np.where(mf, "Multi-family", "Single-family")}
codes = {k: pd.factorize(v, sort=True) for k, v in GR.items()}
rows, grows = [], []
for j, name in enumerate(names):
    if "half for low income" in name: continue          # not a scenario of the study (older caches hold it)
    cost = np.maximum(z["cost"][j], 0).astype(float); tax = z["tax"][j].astype(float)
    for x in GRID:
        p1 = 1 / (1 + np.exp(-(l0 - x / 100 / 1000 * PV * cost))); dp = p0 - p1; fleet = -100 * dp.sum() / N0
        rows.append(dict(coef=x, instrument=name, mean_annual_cost=(p0 * cost).sum() / N0, owners_change_pct=fleet,
                         revenue_before=(p0 * tax).sum() / 1e6 * scale, revenue_after=(p1 * tax).sum() / 1e6 * scale,
                         deterred_multifamily_share=dp[mf].sum() / dp.sum(), fleet_multifamily_share=p0[mf].sum() / N0))
        for g, (c, u) in codes.items():
            a, b = np.bincount(c, dp, len(u)), np.bincount(c, p0, len(u))
            for k in range(len(u)):
                grows.append(dict(coef=x, instrument=name, group=g, value=u[k], change_pct=-100 * a[k] / b[k], index=(a[k] / b[k]) / (dp.sum() / N0)))
t = pd.DataFrame(rows); t.round(4).to_csv(D / "adoption_sweep.csv", index=False)
G = pd.DataFrame(grows); G.round(4).to_csv(D / "adoption_sweep_groups.csv", index=False)
pd.set_option("display.width", 250)
print(t.pivot(index="instrument", columns="coef", values="owners_change_pct").round(2).to_string())
s = G.groupby(["instrument", "group", "value"])["index"].agg(["min", "max"]); s["spread"] = s["max"] - s["min"]
print("largest change of a group index across the sweep:"); print(s.sort_values("spread", ascending=False).head(8).round(2).to_string())
