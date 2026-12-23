#!/usr/bin/env python3
"""Table for the paper: revenue of every simulated rate of every instrument, the change in what it taxes, and the error
of a forecast that holds behaviour fixed. Reads energy_by_run.csv (energy.py), static.csv and closing_rates.csv
(static.py), tolls.csv (tolls.py), response_groups.csv (response_groups.py) and rstar.csv (bench.py).
Writes energy_policy_overleaf/tables/revenue_tab.tex."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
E = pd.read_csv(OUT / "energy_by_run.csv").set_index("run"); S = pd.read_csv(OUT / "static.csv"); T = pd.read_csv(OUT / "tolls.csv").set_index("run")
G = pd.read_csv(OUT / "response_groups.csv"); G = G[G.group == "All owners"]; R = float(pd.read_csv(OUT / "rstar.csv").rstar_musd.iloc[0])
money = lambda c: f"\\${c / 100:.0f}" if c >= 100 else f"{c:g}\\,\\textcent"
neg = lambda v: f"$-${abs(v):.0f}" if round(v) else "0"
rows = []
for c in PUB_C:
    r = E.loc[f"sw_pub_{c}c"]; s = S[(S.instrument == "Public surcharge") & (S.cents == c)].iloc[0]; g = G[(G.instrument == "public") & np.isclose(G.rate, c)].iloc[0]
    rows.append(("Public surcharge, per kWh" if c == PUB_C[0] else "", money(c), neg(g.change_pct), f"{100 * r.rev_musd / R:.0f} ({100 * r.rev_planned_musd / R:.0f})", f"{s.static_overstates_pct:.0f}"))
for c in HOME_C:
    r = E.loc[f"sw_home_{c}c"]; s = S[(S.instrument == "Residential surcharge") & (S.cents == c)].iloc[0]; g = G[(G.instrument == "home") & np.isclose(G.rate, c)].iloc[0]
    rows.append(("Residential surcharge, per kWh" if c == HOME_C[0] else "", money(c), neg(g.change_pct), f"{100 * r.rev_musd / R:.0f}", f"{s.static_overstates_pct:.0f}"))
for k, lab in (("corridor", "Corridor toll, per mile"), ("interstate", "Freeway charge, per mile")):
    for i, (rate, run) in enumerate(sorted(TOLLS[k].items())):
        t = T.loc[run]; rows.append((lab if i == 0 else "", money(rate), neg(-t.diverted_pct), f"{t.pct_rstar:.0f}", f"{t.static_error_pct:.0f}"))
tex = []
for i, r in enumerate(rows):
    if r[0] and i: tex.append("\\addlinespace")
    tex.append(" & ".join(r) + " \\\\")
(H.parent / "energy_policy_overleaf/tables/revenue_tab.tex").write_text("\n".join(tex) + "\n"); print("\n".join(tex))
