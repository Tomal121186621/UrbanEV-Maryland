#!/usr/bin/env python3
"""Table for the paper: running-cost advantage by owner group and, for each instrument, the share of the group's
advantage removed and the share of owners left with none.

Every column but the last prices the energy each owner's driving needs over a year (advantage.py, advantage_groups.csv),
which is the basis of the advantage itself. The last column repeats the public surcharge with the tax as recorded on
days 2-5 (tax_per_agent.csv), the basis of the revenue figures: owners without a home charger charged about half of the
energy they used in that window, so their recorded payments are smaller.
Usage: advantage_table.py [folder]   (default week_out) -> energy_policy_overleaf/tables/advantage_tab.tex"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parents[1]; D = Path(sys.argv[1]) if len(sys.argv) > 1 else H / "week_out"
G = pd.read_csv(D / "advantage_groups.csv"); PUBLIC = "Public surcharge 50 c/kWh"
COLS = [n for n in ["Flat fee", "Per-mile, all roads", "Residential surcharge 6 c/kWh", PUBLIC] if n in set(G.instrument)]
ROWS = [("all", "all", "All owners"), None, ("powertrain", "BEV", "Battery-electric"), ("powertrain", "PHEV", "Plug-in hybrid"), None,
        ("home_charger", "Home charger", "Home charger"), ("home_charger", "No home charger", "No home charger"), None,
        ("mileage", "<5", "Under 5,000 mi/yr"), ("mileage", "10–15", "10,000--15,000"), ("mileage", ">30", "Over 30,000")]
# the public surcharge as recorded: tax paid on days 2-5, annualised, against the same advantage and the same groups
d = pd.read_csv(D / "advantage_per_agent.csv", index_col=0); T = pd.read_csv(D / "tax_per_agent.csv", index_col=0); v = d[d.miles > 0].copy()
v["tax"] = T[f"tax_{PUBLIC}"].reindex(v.index)
v["mileage"] = pd.cut(v.miles, [0, 5000, 7500, 10000, 15000, 20000, 30000, 1e6], labels=["<5", "5–7.5", "7.5–10", "10–15", "15–20", "20–30", ">30"]).astype(str)
v["all"] = "all"; v["powertrain"] = v.ev_type; v["home_charger"] = v.home_charger.map({True: "Home charger", False: "No home charger"})
def recorded(group, value):
    q = v[v[group] == value]; return 100 * q.tax.sum() / q.advantage_usd.sum(), 100 * ((q.advantage_usd - q.tax) <= 0).mean()
out, rec = [], []
for r in ROWS:
    if r is None: out.append("\\addlinespace"); continue
    g = G[(G.group == r[0]) & (G.value == r[1])].set_index("instrument"); a = g.iloc[0]
    cells = [f"{100 * a.owners / G[(G.group == 'all')].owners.iloc[0]:.0f}", f"{a.mean_advantage:,.0f}", f"{100 * a.share_no_advantage_before:.0f}"]
    for c in COLS: cells += [f"{100 * g.loc[c, 'removed_of_group_total']:,.0f}", f"{100 * g.loc[c, 'share_advantage_gone']:.0f}"]
    rm, none = recorded(r[0], r[1]); cells += [f"{rm:,.0f}", f"{none:.0f}"]; rec.append(dict(group=r[0], value=r[1], removed_pct=rm, none_pct=none))
    out.append(f"{r[2]} & " + " & ".join(cells) + " \\\\")
pd.DataFrame(rec).round(2).to_csv(D / "advantage_public_recorded.csv", index=False)
(H.parent / "energy_policy_overleaf/tables/advantage_tab.tex").write_text("\n".join(out) + "\n"); print("\n".join(out)); print(COLS + [PUBLIC + " (recorded)"])
print(f"public surcharge 50 c: payments on energy needed ${d[f'pay_{PUBLIC}'].sum() * 4 / 1e6:.1f}M, tax recorded ${T[f'tax_{PUBLIC}'].sum() * 4 / 1e6:.1f}M, ratio {d[f'pay_{PUBLIC}'].sum() / T[f'tax_{PUBLIC}'].sum():.2f}")
