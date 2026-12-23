#!/usr/bin/env python3
"""Gasoline burned by plug-in hybrids when the battery is empty, and the fuel tax it pays.

Battery shortfalls are logged per leg (kWh the battery could not supply). Gallons = kWh / (kWh per mile x
charge-sustaining mpg), per model (research/phev_gas_fallback_costs.csv). Measured on days 2-5, annualised.
Also reports battery-electric vehicles' unmet energy (driven at zero charge), which the model does not charge for.
 -> week_out/gas.csv, week_out/unmet_bev.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from extract import unmet
TAX = 0.466
cost = pd.read_csv(ROOT / "research/phev_gas_fallback_costs.csv").set_index("ev_type")
galkwh = 1 / (cost.kwh_per_mi * cost.cs_mpg)
veh = dict(re.findall(r'id="([^"]+)"[^>]*vehicle_type="([^"]+)"', (SC / "sample_25pct/electric_vehicles_25pct_phev.xml").read_text()))
gpk = pd.Series({p: galkwh[m] for p, m in veh.items() if m in galkwh.index})
K = SAMPLE * A / NWIN
def gal(run):
    d = unmet(run); d = d[(d.t >= WIN[0]) & (d.t < WIN[1])]
    ph = d[d.person.isin(gpk.index)]; be = d[~d.person.isin(gpk.index)]
    return (ph.kwh * ph.person.map(gpk)).sum() * K, ph.kwh.sum() * K, be.kwh.sum() * K, be.person.nunique()
# share of the hybrids' miles driven on electricity, as in bench.py: 1 - gasoline miles / miles of the simulated hybrids
a = pd.read_csv(SRC / "baseline/shadow_tax_gap_per_agent.csv"); a = a[(a.ev_type == "PHEV") & a.vehicle_id.isin(gpk.index)].set_index("vehicle_id"); kpm = a.vehicle_type.map(cost.kwh_per_mi)
def share(run):
    d = unmet(run); d = d[(d.t >= WIN[0]) & (d.t < WIN[1])].groupby("person").kwh.sum() / NWIN
    return float(1 - (d.reindex(a.index).fillna(0.0) / kpm).sum() / a.daily_base_vmt_mi.sum())
E_ = energy_table()
g0, k0, b0, n0 = gal(REF); rows = [dict(run=REF, phev_gallons_m=g0 / 1e6, extra_gallons_m=0.0, extra_gallons_pct=0.0, phev_electric_share=share(REF))]; ub = [dict(run=REF, bev_unmet_gwh=b0 / 1e6, bev_owners_with_unmet=n0, total_charged_gwh=E_.loc[REF, "total_gwh"])]
for run in [f"sw_pub_{c}c" for c in PUB_C] + [f"sw_home_{c}c" for c in HOME_C] + ["sw_T4"]:
    if not done(run): continue
    g, k, b, n = gal(run); rev = E_.loc[run, "rev_musd"]
    rows.append(dict(run=run, phev_gallons_m=g / 1e6, extra_gallons_m=(g - g0) / 1e6, extra_gallons_pct=100 * (g / g0 - 1), phev_electric_share=share(run),
                     extra_gas_tax_musd=TAX * (g - g0) / 1e6, surcharge_rev_musd=rev, gas_tax_share_of_surcharge=TAX * (g - g0) / 1e6 / rev,
                     net_rev_musd=rev + TAX * (g - g0) / 1e6))
    ub.append(dict(run=run, bev_unmet_gwh=b / 1e6, bev_owners_with_unmet=n, total_charged_gwh=E_.loc[run, "total_gwh"]))
t = pd.DataFrame(rows); t.round(4).to_csv(OUT / "gas.csv", index=False)
u = pd.DataFrame(ub); u["unmet_share_of_charged"] = u.bev_unmet_gwh / u.total_charged_gwh; u.round(4).to_csv(OUT / "unmet_bev.csv", index=False)
print(f"reference hybrid gasoline: {g0 / 1e6:.2f} M gal/yr"); pd.set_option("display.width", 220); print(t.round(3).to_string(index=False)); print(u.round(3).to_string(index=False))
