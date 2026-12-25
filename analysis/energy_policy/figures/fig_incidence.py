#!/usr/bin/env python3
"""Fig. (incidence): who pays, by household income band, with every instrument scaled to raise R*.

Design follows the incidence figures in Langer, Maheshri & Winston (2017, J Public Econ, Fig. 2) and
Knittel, Metcalf & Saraf (2025, CEEPR WP 2025-10, Fig. 5): (a) annual payment per owner by band, one bar per
instrument, with the fuel tax the band displaced as a marker; (b) the payment over that fuel tax, around one.
Payments are averaged over all owners in the band, not only those who pay. Data: week_out/incidence_bands.csv
(week/incidence.py: residential surcharge from the 6 c run, public surcharge from the 50 c run, each scaled to R*).
The three-day version is fig_incidence_3day_old.py."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *
B = pd.read_csv(Path(__file__).resolve().parents[1] / "week_out/incidence_bands.csv").set_index("income_usd"); x = np.arange(len(B)); fuel = B.fuel_tax
ser = [("Flat fee", "Flat fee", BLUE, ""), ("Per-mile, all roads", "Per-mile charge", ORANGE, ""), ("Residential surcharge", "Residential surcharge", AQUA, "////"), ("Public surcharge", "Public surcharge", YELLOW, "")]
BL = {25000: "<50", 62500: "50–75", 87500: "75–100", 125000: "100–150", 200000: "≥150"}                      # household income, $ thousand
fig, axs = plt.subplots(2, 1, figsize=(DOUBLE, 0.62 * DOUBLE), sharex=True, gridspec_kw=dict(height_ratios=[1.25, 1])); bw = 0.19
for k, ax in enumerate(axs):
    for j, (col, name, fc, ht) in enumerate(ser):
        # (a) dollars per owner; (b) the same payment as a multiple of the fuel tax the group displaced, drawn from the
        # line at one: the measure the text uses (one = the group pays what it paid through the fuel tax)
        if k == 0: ax.bar(x + (j - 1.5) * bw, B[col], bw, color=fc, edgecolor=K, lw=0.4, hatch=ht, label=name, zorder=3)
        else: ax.bar(x + (j - 1.5) * bw, B[col] / fuel - 1, bw, bottom=1, color=fc, edgecolor=K, lw=0.4, hatch=ht, label=name, zorder=3)
    ax.grid(axis="y", color="0.85", lw=0.3); ax.set_axisbelow(True); panel_label(ax, k, x=-0.07)
axs[0].plot(x, fuel, ls="none", marker="D", ms=4.5, mfc=K, mec="white", mew=0.6, zorder=5, label="Fuel tax displaced"); axs[0].set_ylabel("Payment (\\$ per owner a year)")
axs[1].axhline(1, color=K, lw=0.6); axs[1].set_ylabel("Payment / fuel tax displaced"); axs[1].set_ylim(0.65, 1.95); axs[1].set_yticks([0.75, 1.0, 1.25, 1.5, 1.75])
axs[1].set_xticks(x); axs[1].set_xticklabels([f"{BL[int(b)]}\n({100 * B.owners[b] / B.owners.sum():.0f}% of owners)" for b in B.index]); axs[1].set_xlabel("Household income (\\$ thousand)")
h, l = axs[0].get_legend_handles_labels(); fig.legend(h, l, loc="upper center", ncol=5, bbox_to_anchor=(0.53, 1.04), columnspacing=1.2, fontsize=7)
fig.tight_layout(h_pad=0.8); save(fig, "fig_incidence_rates")
