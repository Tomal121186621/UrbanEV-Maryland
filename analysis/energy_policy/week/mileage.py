#!/usr/bin/env python3
"""Mileage response to the universal per-mile charge (not simulated: travel demand is fixed).
%dVMT = eps x charge / cost per mile, eps in [-0.10, -0.22], with the cost per mile taken as (a) gasoline of the
counterfactual vehicle or (b) electricity at the home price. -> week_out/mileage_response.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
GAS = 3.881; GAS_PREMIUM = 4.805
a = pd.read_csv(OUT / "bench_per_agent.csv")                 # bench.py: R* with the simulated hybrid electric share
rstar = (a.state_tax_gap_day_usd * A).sum(); vmt = a.daily_base_vmt_mi.sum() * A; rate = rstar / vmt * 100
FG = pd.read_csv(ROOT / "research/comparison_car_fuel_grade.csv").set_index("ev_type").grade_used.map({"regular": GAS, "premium": GAS_PREMIUM})   # pump price of each comparison car's fuel grade
gas_cpm = 100 * (a.vehicle_type.map(FG) * a.daily_base_vmt_mi / a.mpg_counterfactual).sum() / a.daily_base_vmt_mi.sum()
e = energy_table()
kwh_mi = e.loc[REF, "total_gwh"] * 1e6 / vmt; ele_cpm = 100 * HOME_PRICE * kwh_mi; rows = []   # the per-agent file covers the full fleet; ele_cpm = 100 * HOME_PRICE * kwh_mi; rows = []
for basis, cpm in (("gasoline", gas_cpm), ("electricity", ele_cpm)):
    for eps in (-0.10, -0.22):
        d = eps * rate / cpm; rows.append(dict(basis=basis, cost_per_mile_c=cpm, elasticity=eps, vmt_change=d, fixed_dollar_rate_c=rate / (1 + d)))
t = pd.DataFrame(rows); t.round(4).to_csv(OUT / "mileage_response.csv", index=False)
print(f"per-mile rate {rate:.3f} c/mi; kWh/mi {kwh_mi:.3f}; R* ${rstar / 1e6:.2f}M"); print(t.round(4).to_string(index=False))
