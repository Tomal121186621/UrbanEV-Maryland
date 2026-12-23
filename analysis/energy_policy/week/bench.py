#!/usr/bin/env python3
"""Revenue benchmark R* = A x tau x sum_i VMT_i x UF_i / mpg_cf_i, per vehicle and in total.

VMT_i, the class-matched gasoline mpg and the vehicle list (148,302 vehicles, full fleet) come from
runs_2026/baseline/shadow_tax_gap_per_agent.csv. UF_i is one for battery-electric vehicles. For plug-in hybrids the
source file assumes 0.58 for every vehicle; here it is the share of miles driven on electricity in the reference
simulation (days 2-5): 1 - gasoline miles / miles, with gasoline miles = unmet battery energy / kWh per mile.
Simulated hybrids get their own share; hybrids outside the 25% sample get the mean share of their model.
 -> week_out/bench_per_agent.csv (same columns as the source), week_out/rstar.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from extract import unmet
TAX = 0.466
a = pd.read_csv(SRC / "baseline/shadow_tax_gap_per_agent.csv")
r_assumed = (a.state_tax_gap_day_usd * A).sum() / 1e6
cost = pd.read_csv(ROOT / "research/phev_gas_fallback_costs.csv").set_index("ev_type")
u = unmet(REF); u = u[(u.t >= WIN[0]) & (u.t < WIN[1])].groupby("person").kwh.sum() / NWIN          # kWh per day
sim = set(pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person"]).person)
ph = a.ev_type == "PHEV"; insim = a.vehicle_id.isin(sim)
gas_mi = a.vehicle_id.map(u).fillna(0.0) / a.vehicle_type.map(cost.kwh_per_mi)
uf_i = (1 - gas_mi / a.daily_base_vmt_mi.where(a.daily_base_vmt_mi > 0)).clip(0, 1)
d = a[ph & insim].assign(g=gas_mi[ph & insim])
by_model = 1 - d.groupby("vehicle_type").g.sum() / d.groupby("vehicle_type").daily_base_vmt_mi.sum()
fleet_uf = 1 - d.g.sum() / d.daily_base_vmt_mi.sum()
uf = np.where(~ph, 1.0, np.where(insim, uf_i.fillna(fleet_uf), a.vehicle_type.map(by_model).fillna(fleet_uf)))
b = a.copy(); b["uf_assumed"] = a.uf; b["uf"] = np.round(uf, 4)
b["daily_elec_vmt_mi"] = b.daily_base_vmt_mi * b.uf; b["gal_displaced_day"] = b.daily_elec_vmt_mi / b.mpg_counterfactual
b["state_tax_gap_day_usd"] = TAX * b.gal_displaced_day
b.to_csv(OUT / "bench_per_agent.csv", index=False)
rstar = (b.state_tax_gap_day_usd * A).sum() / 1e6; vmt = b.daily_base_vmt_mi.sum() * A
pd.DataFrame([dict(rstar_musd=rstar, rstar_assumed_uf_musd=r_assumed, phev_uf_simulated=fleet_uf, phev_uf_assumed=0.58,
                   rstar_bev_musd=(b.state_tax_gap_day_usd[~ph] * A).sum() / 1e6, rstar_phev_musd=(b.state_tax_gap_day_usd[ph] * A).sum() / 1e6,
                   vmt_m=vmt / 1e6, n_vehicles=len(b), rate_c=100 * rstar * 1e6 / vmt, flat_fee_usd=rstar * 1e6 / len(b),
                   gallons_day=b.gal_displaced_day.sum(), phev_all_electric_share=float((uf_i[ph & insim] >= 0.99).mean()))]).round(4).to_csv(OUT / "rstar.csv", index=False)
print(f"R* ${rstar:.2f}M (with the assumed 0.58: ${r_assumed:.2f}M); simulated hybrid electric share {fleet_uf:.3f}; per-mile {100 * rstar * 1e6 / vmt:.3f} c; flat fee ${rstar * 1e6 / len(b):.0f}")
