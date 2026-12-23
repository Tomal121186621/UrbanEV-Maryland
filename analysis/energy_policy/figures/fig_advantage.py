#!/usr/bin/env python3
"""Fig. (advantage): share of the electric vehicle's running-cost advantage removed by each instrument, by annual
mileage: (a) payments as a share of the group's advantage; (b) share of owners left with no advantage.
Data: advantage_groups.csv (week/advantage.py).  Usage: fig_advantage.py [folder]   (default week_out)"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *
H = Path(__file__).resolve().parents[1]; D = Path(sys.argv[1]) if len(sys.argv) > 1 else H / "week_out"
G = pd.read_csv(D / "advantage_groups.csv"); M = G[G.group == "mileage"]; names = list(G.instrument.unique())
BINS = ["<5", "5–7.5", "7.5–10", "10–15", "15–20", "20–30", ">30"]
STY = [("Flat fee", "Flat fee", K, "-", "o", K), ("Maryland fee (enacted)", "Maryland's enacted fee", G2, "-", "o", "white"), ("Per-mile, all roads", "Per-mile charge", K, "--", "s", "white"),
       ("Per-mile, interstate only 3 c", "Freeway charge", G2, "--", "v", "white"), ("Residential surcharge 6 c/kWh", "Residential surcharge, 6¢", G2, "-", "^", G2),
       ("Public surcharge 50 c/kWh", "Public surcharge, 50¢", K, ":", "D", K)]
fig, (a, b) = plt.subplots(1, 2, figsize=(DOUBLE, 0.44 * DOUBLE))
for n, lab, c, ls, mk, mfc in STY:
    if n not in names: continue
    d = M[M.instrument == n].set_index("value").reindex(BINS)
    a.plot(range(len(BINS)), 100 * d.removed_of_group_total, color=c, ls=ls, marker=mk, ms=3.4, mfc=mfc, mec=c, lw=0.9, label=lab)
    b.plot(range(len(BINS)), 100 * d.share_advantage_gone, color=c, ls=ls, marker=mk, ms=3.4, mfc=mfc, mec=c, lw=0.9)
base = M[M.instrument == names[0]].set_index("value").reindex(BINS)
none, = b.plot(range(len(BINS)), 100 * base.share_no_advantage_before, color=G3, lw=0.8, ls="-", label="No instrument (b)")
for ax, yl in ((a, "Advantage removed (%)"), (b, "Owners left with no advantage (%)")):
    ax.set_xticks(range(len(BINS))); ax.set_xticklabels(BINS, fontsize=7); ax.set_xlabel("Annual mileage (thousand miles)"); ax.set_ylabel(yl); ax.set_ylim(0, None)
# one legend for both panels, below them: every line of (a) is also in (b), which adds the share before any instrument
h, l = a.get_legend_handles_labels(); panel_label(a, 0); panel_label(b, 1)
fig.tight_layout(w_pad=1.2, rect=(0, 0.13, 1, 1)); fig.legend(h + [none], l + [none.get_label()], loc="lower center", ncol=4, fontsize=7, frameon=False, handlelength=2.6, columnspacing=1.4)
save(fig, "fig_advantage")
