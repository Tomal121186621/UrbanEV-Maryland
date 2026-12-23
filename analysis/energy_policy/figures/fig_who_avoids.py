#!/usr/bin/env python3
"""Who avoids each instrument: the reduction in each group's taxed base at every simulated rate (week/response_groups.py ->
week_out/response_groups.csv). Two grids of one design: charging surcharges and road tolls. Rows are groups of owners,
columns the runs; each cell holds the reduction (%) and is shaded by it. One mark:
  *   the group differs from all other owners in that run (95% bootstrap interval of the difference excludes zero)
The comparison of two runs without an instrument (the yardstick) is printed, not drawn."""
import sys
from pathlib import Path
import pandas as pd, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *
W = Path(__file__).resolve().parents[1] / "week_out"; R = pd.read_csv(W / "response_groups.csv")
ROWS = [("", "All", [("All owners", "All owners")]),
        ("Powertrain and energy", "Energy at the margin", [("Battery-electric, home charger", "Battery-electric, home charger"), ("Battery-electric, no home charger", "Battery-electric, no home charger"),
                                                            ("Hybrid, electric only", "Plug-in hybrid, no gasoline used"), ("Hybrid, uses gasoline", "Plug-in hybrid, gasoline used")]),
        ("Dwelling", "Dwelling", [(g, g) for g in ("Detached house", "Attached house", "Apartment")]),
        ("Household income", "Income", [("Under $50,000", "Under \\$50,000"), ("$50-75,000", "\\$50,000–75,000"), ("$75-100,000", "\\$75,000–100,000"), ("$100-150,000", "\\$100,000–150,000"), ("$150,000 or more", "\\$150,000 or more")]),
        ("Home", "Home", [(g, g) for g in ("Metropolitan core", "Suburban", "Rural, small-town")]),
        ("Driving a day", "Miles a day", [("Under 20 miles a day", "Under 20 miles"), ("20-40", "20–40 miles"), ("40-80", "40–80 miles"), ("80 or more", "80 miles or more")])]
money = lambda c: f"\\${c / 100:g}" if c >= 100 else f"{c:g}¢"

def grid(name, blocks, vmax, dec, width, labw=3.9, gap=0.35):
    """blocks: [(title, [(instrument, rate, column label), ...]), ...]"""
    cols, x, spans = [], 0.0, []
    for title, cc in blocks:
        x0 = x
        for c in cc: cols.append((c, x)); x += 1.0
        spans.append((title, x0 - 0.5, x - 0.5)); x += gap
    rows, y = [], 0.0
    for title, dim, groups in ROWS:
        if title: rows.append(("head", title, y)); y -= 0.9
        for g, lab in groups: rows.append((dim, g, y, lab)); y -= 1.0
        y -= 0.25
    shade = lambda v: str(1.0 - 0.70 * min(max(v, 0.0) / vmax, 1.0)); xmax = cols[-1][1] + 0.5
    fig, ax = plt.subplots(figsize=(width, (2.5 - y) * 0.158 + 0.1))
    for r in rows:
        if r[0] == "head": ax.text(-0.5 - labw, r[2], r[1], ha="left", va="center", fontsize=7, fontweight="bold"); continue
        ax.text(-0.5 - labw + 0.25, r[2], r[3], ha="left", va="center", fontsize=7)
        for (k, rate, _), xx in cols:
            q = R[(R.instrument == k) & np.isclose(R.rate, rate) & (R.dimension == r[0]) & (R.group == r[1])]
            if not len(q): ax.text(xx, r[2], "–", ha="center", va="center", fontsize=6.8, color=G2); continue
            q = q.iloc[0]; v = -q.change_pct; fg = "white" if v / vmax > 0.62 else K
            ax.add_patch(plt.Rectangle((xx - 0.5, r[2] - 0.5), 1, 1, fc=shade(v), ec="white", lw=0.8))
            txt = f"{v:.{dec}f}"; txt = txt[1:] if float(txt) == 0 and txt.startswith("-") else txt
            ax.text(xx + 0.18, r[2], txt.replace("-", "−"), ha="right", va="center", fontsize=6.8, color=fg)                    # numbers share a right edge
            if r[0] != "All" and (q.minus_rest_lo > 0 or q.minus_rest_hi < 0): ax.text(xx + 0.21, r[2] + 0.08, "*", ha="left", va="center", fontsize=6.8, color=fg)
    for (k, rate, lab), xx in cols: ax.text(xx, 0.68, lab, ha="center", va="bottom", fontsize=6.8)
    for title, x0, x1 in spans:
        ax.plot([x0 + 0.06, x1 - 0.06], [1.55, 1.55], color=K, lw=0.6, clip_on=False); ax.text((x0 + x1) / 2, 1.68, title, ha="center", va="bottom", fontsize=7.4)
    ax.set_xlim(-0.5 - labw, xmax); ax.set_ylim(y + 0.7, 2.5); ax.axis("off"); fig.subplots_adjust(left=0.005, right=0.995, top=0.995, bottom=0.005)
    save(fig, name)

grid("fig_who_charging", [("Public surcharge", [("public", c, money(c)) for c in (10, 25, 50, 100, 200, 400)]),
                          ("Residential surcharge", [("home", c, money(c)) for c in (3, 6, 10, 22)]),
                          ("Combined", [("comb_public", 5, "public"), ("comb_home", 2, "home")])], vmax=75, dec=0, width=DOUBLE, labw=5.3)
grid("fig_who_tolls", [("Corridor toll", [("corridor", c, money(c)) for c in (2.85, 5.7, 8.55)]),
                       ("Freeway charge", [("interstate", c, money(c)) for c in (1.5, 3.0, 4.5)])], vmax=11, dec=1, width=0.84 * ONEHALF, labw=4.2)

# the yardstick: the same comparison between two runs without an instrument, over the groups drawn
shown = [(d, g) for _, d, gg in ROWS for g, _ in gg if d != "All"]; N = R[R.instrument.str.startswith("none")]; N = N[[(d, g) in shown for d, g in zip(N.dimension, N.group)]]
flag = (N.minus_rest_lo > 0) | (N.minus_rest_hi < 0); print("no instrument: cells", len(N), "marked *", int(flag.sum()), "; largest group difference from the other owners, points:", N.groupby("instrument").minus_rest_pp.apply(lambda v: round(v.abs().max(), 1)).to_dict())
