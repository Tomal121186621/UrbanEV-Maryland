#!/usr/bin/env python3
"""Fuel-cost saving by group of owners and by vehicle model, and what each instrument takes of it.

Per owner (week/advantage.py -> week_out/advantage_per_agent.csv): the saving is the annual gasoline bill of the comparable
gasoline car less the annual cost of fuelling the electric vehicle in the reference run; the payment under an instrument
is the fee or per-mile charge, or the change in the cost of fuelling the vehicle between the reference run and the
scenario run (so it includes what the owner does to avoid a surcharge). Owners with no driving are left out, as there.

For every group and instrument:
  taken_pct   payments of the group / saving of the group (above 100 the group pays more than it saves)
  none_pct    share of the group's owners whose payment is at least their saving
and before any instrument: owners_pct, saving_usd (mean), none_before_pct.
Groups: the owner groups of Figs. 7-8 (week/response_groups.py), with powertrain and home charger as separate rows, and
the vehicle models assigned to at least MIN_SHARE of owners (names from archetype_names.py).
 -> week_out/saving_groups.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
import diversion_groups as dg
from archetype_names import NAMES
INS = {"Flat fee": "pay_Flat fee", "Per-mile charge": "pay_Per-mile, all roads", "Residential surcharge": "pay_Residential surcharge 6 c/kWh",
       "Public surcharge": "pay_Public surcharge 50 c/kWh", "Freeway charge": "pay_Per-mile, interstate only 3 c", "Corridor toll": "pay_Per-mile, corridor only 5.7 c",
       "Maryland fee": "pay_Maryland fee (enacted)"}
MIN_SHARE = {"BEV": 0.02, "PHEV": 0.015}
d = pd.read_csv(OUT / "advantage_per_agent.csv").set_index("person"); v = d[d.miles > 0].copy()
G = pd.read_parquet(OUT / "response_groups_agents.parquet").reindex(v.index)
per = pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person", "evModel"]).set_index("person").reindex(v.index)
DIMS = ["Powertrain", "Home charger", "Dwelling", "Income", "Home", "Miles a day"]

def row(dim, group, m):
    a = v.advantage_usd[m]; r = dict(dimension=dim, group=group, owners=int(m.sum() * SAMPLE), owners_pct=100 * m.mean(), miles=v.miles[m].mean(), saving_usd=a.mean(), none_before_pct=100 * (a <= 0).mean())
    for n, c in INS.items():
        p = v[c][m]; r[f"taken_{n}"] = 100 * p.sum() / a.sum(); r[f"none_{n}"] = 100 * ((a - p) <= 0).mean()
    return r

rows = [row("All", "All owners", np.ones(len(v), bool))]
for dim in DIMS: rows += [row(dim, g, (G[dim] == g).to_numpy()) for g in dg.ORDER[dim]]
share = per.evModel.value_counts(normalize=True)
for pt, lab in (("BEV", "Battery-electric"), ("PHEV", "Plug-in hybrid")):
    mods = [m for m in share.index if share[m] >= MIN_SHARE[pt] and (v.ev_type[per.evModel == m] == pt).all()]
    rows += [row(f"Model, {lab}", NAMES[m], (per.evModel == m).to_numpy()) for m in mods]
    rest = (v.ev_type == pt).to_numpy() & ~per.evModel.isin(mods).to_numpy(); rows.append(row(f"Model, {lab}", f"Other {lab.lower()} models", rest))
R = pd.DataFrame(rows); R.round(3).to_csv(OUT / "saving_groups.csv", index=False)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 80)
print(R.drop(columns=["owners", "miles"]).round(0).to_string(index=False))
m = R.dimension.str.startswith("Model") & ~R.group.str.startswith("Other"); print(f"models shown: {int(m.sum())}, {R.owners_pct[m].sum():.0f}% of owners")
