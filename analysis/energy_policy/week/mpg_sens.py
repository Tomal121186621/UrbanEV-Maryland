#!/usr/bin/env python3
"""Sensitivity to the fuel economy of the comparison vehicles. Each of the 57 model archetypes carries the EPA combined
rating of a gasoline vehicle of the same class (bench.py, mpg_counterfactual); the displaced fuel tax, and with it R*,
the closing rates and the gasoline bill in the running-cost advantage, are inversely proportional to it. Every rating
is scaled by a common factor f (f < 1: the comparison vehicles use more fuel on the road than their rating). No run is
needed: mileage, charging and the simulated revenue at each rate do not depend on the rating.
 -> week_out/sens_mpg.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
RS = pd.read_csv(OUT / "rstar.csv").iloc[0]; E = pd.read_csv(OUT / "energy_by_run.csv").set_index("run")
d = pd.read_csv(OUT / "advantage_per_agent.csv", index_col=0); v = d[d.miles > 0]
b = pd.read_csv(OUT / "bench_per_agent.csv")
def close(prefix, cents, target):
    c = np.r_[0, cents]; r = np.r_[0, [E.loc[f"sw_{prefix}_{k}c", "rev_musd"] for k in cents]]; return float(np.interp(target, r, c))
rows = []
for f in (0.8, 0.9, 1.0, 1.1, 1.2):
    R = float(RS.rstar_musd) / f; gas = v.gas_car_usd / f; adv = gas - v.ev_usd; fee = v["pay_Flat fee"] / f; pm = v["pay_Per-mile, all roads"] / f
    rows.append(dict(mpg_factor=f, mean_mpg=(b.daily_elec_vmt_mi.sum() / b.gal_displaced_day.sum()) * f, rstar_musd=R, flat_fee_usd=float(RS.flat_fee_usd) / f, per_mile_c=float(RS.rate_c) / f,
                     public_close_c=close("pub", PUB_C, R), residential_close_c=close("home", HOME_C, R),
                     mean_gas_bill_usd=gas.mean(), mean_advantage_usd=adv.mean(), none_before=(adv <= 0).mean(),
                     none_flat_fee=((adv - fee) <= 0).mean(), none_per_mile=((adv - pm) <= 0).mean(), removed_flat_fee=fee.sum() / adv.sum(), removed_per_mile=pm.sum() / adv.sum()))
t = pd.DataFrame(rows); t.round(4).to_csv(OUT / "sens_mpg.csv", index=False)
pd.set_option("display.width", 250); print(t.round(3).to_string(index=False))
