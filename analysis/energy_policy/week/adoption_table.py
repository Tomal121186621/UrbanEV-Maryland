#!/usr/bin/env python3
"""Adoption table for the paper: every scenario's mean annual cost per owner, long-run change in the fleet under the
cost coefficients 1, 3, 10 and 30 (% fall in log-odds per $1,000), and the multi-family share of deterred buyers.
Usage: adoption_table.py [folder]   (default week_out) -> energy_policy_overleaf/tables/adoption_tab.tex"""
import sys, re
from pathlib import Path
import pandas as pd
H = Path(__file__).resolve().parents[1]; D = Path(sys.argv[1]) if len(sys.argv) > 1 else H / "week_out"
a = pd.read_csv(D / "adoption_sweep.csv")   # week/adoption_sweep.py
w = a.pivot(index="instrument", columns="coef", values="owners_change_pct")
c = a[a.coef == 3].set_index("instrument")
fleet_mf = 100 * c.fleet_multifamily_share.iloc[0]
def fam(n):
    if n.startswith(("Flat fee", "Maryland fee")): return 0
    if n.startswith("Per-mile"): return 1
    if n.startswith("Home"): return 2
    if n.startswith("Public"): return 3
    return 4
def key(n):
    m = re.search(r"([\d.]+) c", n); return (fam(n), "only" in n, "corridor" in n, "(closing)" not in n, float(m.group(1)) if m else 0)
def tex(n):
    n = n.replace("$", "\\$").replace(" c/kWh", "\\,\\textcent/kWh").replace("Home surcharge", "Residential surcharge")
    n = re.sub(r"([\d.]+) c\b", r"\1\\,\\textcent", n); n = n.replace("Per-mile \\,", "Per-mile, all roads ")
    return re.sub(r"^Per-mile ([\d.]+)", r"Per-mile, all roads \1", n)
HEAD = {0: "Fees", 1: "Distance charges", 2: "Residential surcharge", 3: "Public surcharge", 4: "Combined"}
f = lambda x: f"{x:.1f}".replace("-", "$-$")
lines, last = [], None
for n in sorted(w.index, key=key):
    if fam(n) != last:
        if last is not None: lines.append("\\addlinespace")
        last = fam(n)
    lines.append(f"{tex(n)} & {c.loc[n, 'mean_annual_cost']:.0f} & {f(w.loc[n, 1.0])} & {f(w.loc[n, 3.0])} & {f(w.loc[n, 10.0])} & {f(w.loc[n, 30.0])} & {100 * c.loc[n, 'deterred_multifamily_share']:.0f} \\\\")
(H.parent / "energy_policy_overleaf/tables/adoption_tab.tex").write_text("\n".join(lines) + "\n")
print("\n".join(lines)); print(f"fleet multi-family share {fleet_mf:.1f}%")
