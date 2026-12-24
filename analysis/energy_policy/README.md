# Analysis for the Energy Policy manuscript

*How should electric vehicles pay for roads? Revenue, incidence and adoption pressure of fuel-tax replacements in Maryland* (Tomal and Cirillo).

Everything here reads the seven-day simulation runs (`simulation/scenarios/week/`) and writes the manuscript's numbers, tables and figures.

## Design of the runs

- A 25% sample of Maryland's 148,302 electric-vehicle owners; results are scaled by 4.
- Each owner's day of travel is repeated seven times. Results are measured on days 2–5: after the start-up of the first day and before the last day, whose final overnight session is cut off. A year is 348 weekday-equivalent days.
- 50 iterations per run; no new plans in the last ten. Scenario runs start from the plans of the converged baseline.
- Two runs have no instrument: `ms_ref_base` (reference for the charging surcharges) and `sw_base_r` (with route choice; reference for the tolls).

| Runs | Instrument |
|---|---|
| `sw_pub_10c` … `sw_pub_400c` | public charging surcharge, 10 ¢ to $4 per kWh |
| `sw_home_3c` … `sw_home_22c` | residential charging surcharge, 3 to 22 ¢ per kWh |
| `sw_T4` | combined surcharge, 5 ¢ public and 2 ¢ residential |
| `sw_T5lo`, `sw_T5r`, `sw_T5hi` | toll on main corridors, 2.85, 5.7 and 8.55 ¢ per mile |
| `sw_T6lo`, `sw_T6r`, `sw_T6hi` | charge on freeways, 1.5, 3.0 and 4.5 ¢ per mile |
| `ms_lo_*`, `ms_hi_*`, `ha_lo_*`, `ha_hi_*`, `mo_*` | sensitivity: price sensitivity, home-charger access, and their baselines |

Flat fees and the per-mile charge on all roads are computed from the reference run and are not simulated: travel demand is fixed.

## Order of the analysis chain (`week/`)

Each script reads the outputs of those above it. `cfg.py` holds the shared settings (measurement window, run names, prices).

| Step | Script | What it writes |
|---|---|---|
| 1 | `extract.py` | one pass over each finished run: plan scores, energy the battery could not supply (hybrid gasoline use), tolls paid, hourly link volumes |
| 2 | `bench.py` | fuel tax displaced, R\*, per vehicle and in total |
| 3 | `energy.py`, `gas.py`, `usebasis.py` | energy by venue and surcharge revenue for every run, day-by-day energy balance, hybrid gasoline use |
| 3 | `welfare.py`, `elasticity.py`, `network.py` | cost of avoidance, price elasticity, which stations lose sales |
| 4 | `static.py`, `tolls.py`, `hybrid_bound.py`, `passthrough.py`, `mileage.py` | static forecast and closing rates, toll revenue and diversion, bounds |
| 5 | `advantage.py`, `saving_groups.py`, `adoption.py` | fuel-cost saving per owner, and by group of owners and vehicle model, with the share each instrument takes. `saving_groups.py` also gives the owners left with no saving when the enacted fee is raised or topped up to close the gap |
| 6 | `incidence.py`, `mpg_sens.py` | who pays; comparison table; fuel-economy sensitivity |
| 6 | `diversion_detail.py`, `diversion_groups.py` | where diverted traffic goes; who diverts |
| 7 | `response_groups.py` | who avoids each instrument, by group of owner, with bootstrap tests |
| 8 | `shift_map.py` | where the avoided charging and mileage go, by group |
| 9 | `revenue_table.py`, `advantage_table.py`, `adoption_table.py`, `sens.py` | tables; sensitivity runs |

`baseline_check.py` checks a finished baseline before scenario runs are released.

## Figures and tables of the manuscript

| Item | Script |
|---|---|
| Fig. 1, framework | `figures/tikz/framework.tex` |
| Fig. 2, population marginals | `figures/fig_val_population_marginals.py` |
| Fig. 3, population pairs | `figures/fig_val_summary.py` |
| Fig. 4, generated and recorded travel | `figures/fig_val_trips.py` |
| Fig. 5, public charging against the station panel | `figures/fig_val_charging.py` |
| Fig. 6, revenue from the two surcharges; Fig. 9, who buys public charging | `figures/fig_policy.py` |
| Figs. 7–8, who avoids each instrument | `week/response_groups.py` → `figures/fig_who_avoids.py`; where the avoided charging goes (text): `week/shift_map.py` |
| Fig. 10, traffic and the corridor toll | `figures/fig_diversion.py` |
| Fig. 11, who pays, by income | `week/incidence.py` → `figures/fig_incidence.py` |
| Fig. 12, fuel-cost saving by group of owners | `week/advantage.py` → `week/saving_groups.py` → `figures/fig_saving_grid.py` |
| Table 4, revenue at every simulated rate | `week/revenue_table.py` |
| Table 5, the instruments compared | `week/incidence.py` |
| Not in the manuscript: Figs. 7–8 by vehicle model | `week/response_models.py` → `figures/fig_who_avoids_models.py` |
| Not in the manuscript: fuel-cost saving by vehicle model | `figures/fig_saving_grid.py models` |

`figures/ep_style.py` is the shared figure style. `inputs/make_mdot_change_events.py` builds the hourly road speeds from the travel time index network; `inputs/build_toll_inputs.py` sums each owner's toll payments.

## Statistical tests behind Figs. 7–8

- Owners are resampled 400 times with Poisson weights. A group's statistic is the change in its taxed charging (or tolled miles) summed over its owners, divided by the same sum in the reference run.
- A star marks a group whose change differs from that of all other owners: the 95% interval of the difference excludes zero.
- Where the avoided charging goes (`shift_map.py`, reported in the text): each run is first scaled to the energy the group takes on in the reference run. Travel is the same in both runs, so what leaves one venue equals what arrives at the others.
- The same tests are applied to two runs without an instrument; the manuscript reports how many cells they mark.

## Folder layout the scripts expect

The scripts were run from one project folder. Set `URBANEV_ROOT` to it; figures go to `URBANEV_FIG_OUT` if set.

```
$URBANEV_ROOT/
├── Input/                                  network, hourly speed events, vehicle types
├── UrbanEV-Maryland/scenarios/maryland/    configurations (simulation/scenarios in this repository)
│   └── output/runs_2026/w_<run>/           run outputs
└── paper/
    ├── revision_dec2026/week_out/          analysis outputs (csv, parquet)
    └── energy_policy_overleaf/             manuscript figures and tables
```

The fuel-cost saving prices each comparison gasoline car at the grade of gasoline the EPA lists for it (`reference/comparison_car_fuel_grade.csv`, from the EPA fuel-economy data file of 20 November 2026). The scripts read it from `research/` under `URBANEV_ROOT`.
