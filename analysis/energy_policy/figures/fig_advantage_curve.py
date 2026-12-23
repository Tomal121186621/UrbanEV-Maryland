#!/usr/bin/env python3
"""Fig. (advantage curve): share of owners left with no running-cost advantage against the revenue an instrument raises.
(a) all owners; (b) plug-in hybrids and owners without a home charger. The flat fee and the universal per-mile charge are
scaled from nothing to 150% of R*; other instruments are single points at their own revenue (added as their runs finish).
Data: advantage_curve.csv (week/advantage.py).  Usage: fig_advantage_curve.py [folder]   (default week_out)"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *
H = Path(__file__).resolve().parents[1]; D = Path(sys.argv[1]) if len(sys.argv) > 1 else H / "week_out"
C = pd.read_csv(D / "advantage_curve.csv"); L = C[C.kind == "line"]; P = C[C.kind == "point"].copy()
# The share of owners left with no advantage counts payments on the energy each owner's driving needs (advantage.py), so
# the revenue on the horizontal axis is put on the same basis: those payments summed, over R*. advantage_curve.csv holds
# the revenue as recorded, which for the public surcharge is a fifth lower (owners without a home charger charged about
# half of the energy they used in the measurement window); for every other instrument the two agree within a few per cent.
_a = pd.read_csv(D / "advantage_per_agent.csv", index_col=0); _a = _a[_a.miles > 0]; _R = _a["pay_Per-mile, all roads"].sum()
P["revenue_share"] = [_a[f"pay_{n}"].sum() / _R if f"pay_{n}" in _a else x for n, x in zip(P.instrument, P.revenue_share)]
LINE = {"Flat fee": ("Flat fee", "-"), "Per-mile, all roads": ("Per-mile, all roads", "--")}
PTS = [("Maryland fee (enacted)", "Maryland's enacted fee", "o", "white"), ("Residential surcharge", "Residential surcharge", "^", G2), ("Public surcharge", "Public surcharge", "D", K),
       ("Combined surcharge", "Residential 2¢ + public 5¢", "*", K),
       ("Per-mile, interstate only", "Per-mile, freeways", "v", "white"), ("Per-mile, corridor only", "Per-mile, corridors", "s", "white")]
def rates(d):                                                                              # "3¢ and 6¢", "10–50¢": the rates of a surcharge that fall inside the axis
    c = sorted(int(n.split()[-2]) for n in d.instrument); return f"{c[0]}¢" if len(c) == 1 else f"{c[0]}¢ and {c[1]}¢" if len(c) == 2 else f"{c[0]}–{c[-1]}¢"
fig, (a, b) = plt.subplots(1, 2, figsize=(DOUBLE, 0.46 * DOUBLE), sharey=False)
for n, (lab, ls) in LINE.items():
    d = L[(L.instrument == n) & (L.group == "All owners")]; a.plot(100 * d.revenue_share, 100 * d.share_no_advantage, color=K, ls=ls, lw=1.0, label=lab)
    for g, col in (("No home charger", K), ("Plug-in hybrids", G2)):
        d = L[(L.instrument == n) & (L.group == g)]; b.plot(100 * d.revenue_share, 100 * d.share_no_advantage, color=col, ls=ls, lw=1.0)
for n, lab, mk, mfc in PTS:
    sur = n in ("Residential surcharge", "Public surcharge"); many = sur or n.startswith("Per-mile,")   # every finished rate of a surcharge or toll; a point beyond the axis (e.g. 22 c, over three times R*) is not drawn or listed
    d = P[(P.instrument.str.startswith(n + " ") if many else P.instrument == n) & (P.group == "All owners") & (P.revenue_share <= 1.5)].sort_values("revenue_share")
    if len(d): a.plot(100 * d.revenue_share, 100 * d.share_no_advantage, ls="none", marker=mk, ms=4.2, mfc=mfc, mec=K, label=f"{lab}, {rates(d)}" if sur else lab)
for g, col, y in (("No home charger", K, None), ("Plug-in hybrids", G2, None)):
    d = L[(L.instrument == "Flat fee") & (L.group == g)]; b.annotate(g, (100 * d.revenue_share.iloc[-1], 100 * d.share_no_advantage.iloc[-1]), xytext=(-4, 5), textcoords="offset points", ha="right", fontsize=7, color=col)
for ax in (a, b):
    ax.axvline(100, color=G3, lw=0.6, zorder=0); ax.set_xlim(0, 150); ax.set_ylim(0, None); ax.set_xlabel("Revenue raised (% of $R^*$)"); ax.set_ylabel("Owners left with no advantage (%)")
panel_label(a, 0); panel_label(b, 1)
fig.tight_layout(w_pad=1.4); fig.subplots_adjust(bottom=0.34)                # the key of panel (a) goes under the panels: inside, it covered the lines
fig.legend(*a.get_legend_handles_labels(), loc="lower center", ncol=4, bbox_to_anchor=(0.5, 0.0), fontsize=7, frameon=False, handlelength=2.4, columnspacing=1.2)
save(fig, "fig_advantage_curve")
