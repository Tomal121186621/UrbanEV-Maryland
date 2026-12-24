#!/usr/bin/env python3
"""Fuel-cost saving and what each instrument takes of it, by group of owners and by vehicle model
(week/saving_groups.py -> week_out/saving_groups.csv). Two grids in the design of fig_who_avoids.py: rows are groups,
each cell holds the value and is shaded by it. Columns: owners (%) and saving ($ a year) before any instrument, as text;
(a) payments as a share of the group's saving (%); (b) owners whose payment is at least their saving (%).
Instruments at the rates that replace the fuel tax or the nearest simulated rate."""
import sys
from pathlib import Path
import pandas as pd, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *
W = Path(__file__).resolve().parents[1] / "week_out"; R = pd.read_csv(W / "saving_groups.csv").set_index(["dimension", "group"]); RS = pd.read_csv(W / "rstar.csv").iloc[0]
INS = [("Flat fee", f"Flat\nfee\n\\${RS.flat_fee_usd:.0f}"), ("Per-mile charge", f"Per-mile\ncharge\n{RS.rate_c:.2f}¢"),
       ("Residential surcharge", "Residential\nsurcharge\n6¢"), ("Public surcharge", "Public\nsurcharge\n50¢")]
TEXT = [("owners_pct", "Owners\n(%)", "{:.0f}"), ("saving_usd", "Saving\n(\\$ a year)", "{:,.0f}")]
BLOCKS = [("(a) Share of the saving taken (%)", [(f"taken_{k}", lab) for k, lab in INS], 100.0),
          ("(b) Owners left with no saving (%)", [("none_before_pct", "No\ninstrument\n")] + [(f"none_{k}", lab) for k, lab in INS], 60.0)]
GROUPS = [("", [("All", "All owners", "All owners")]),
          ("Powertrain", [("Powertrain", g, g) for g in ("Battery-electric", "Plug-in hybrid")]),
          ("Home charger", [("Home charger", "Home charger", "Home charger"), ("Home charger", "No home charger", "No home charger")]),
          ("Dwelling", [("Dwelling", g, g) for g in ("Detached house", "Attached house", "Apartment")]),
          ("Household income", [("Income", "Under $50,000", "Under \\$50,000"), ("Income", "$50-75,000", "\\$50,000–75,000"), ("Income", "$75-100,000", "\\$75,000–100,000"),
                                ("Income", "$100-150,000", "\\$100,000–150,000"), ("Income", "$150,000 or more", "\\$150,000 or more")]),
          ("Home", [("Home", g, g) for g in ("Metropolitan core", "Suburban", "Rural, small-town")]),
          ("Driving a day", [("Miles a day", "Under 20 miles a day", "Under 20 miles"), ("Miles a day", "20-40", "20–40 miles"), ("Miles a day", "40-80", "40–80 miles"), ("Miles a day", "80 or more", "80 miles or more")])]
models = lambda d: [(d, g, g) for g in R.loc[d].index]
MODELS = [("", [("All", "All owners", "All owners")]), ("Battery-electric", models("Model, Battery-electric")), ("Plug-in hybrid", models("Model, Plug-in hybrid"))]

def grid(name, rowsets, labw, tw=1.55, cw=1.5, gap=0.45):
    cols, x, spans = [], 0.0, []
    for c in TEXT: cols.append(("text", c, x, tw)); x += tw
    x += gap
    for title, cc, vmax in BLOCKS:
        x0 = x
        for c in cc: cols.append(("cell", (c, vmax), x, cw)); x += cw
        spans.append((title, x0, x)); x += gap
    xmax = x - gap; rows, y = [], 0.0
    for title, groups in rowsets:
        if title: rows.append(("head", title, y)); y -= 0.9
        for dim, g, lab in groups: rows.append((dim, g, y, lab)); y -= 1.0
        y -= 0.25
    fig, ax = plt.subplots(figsize=(DOUBLE, (3.6 - y) * 0.158 + 0.1))
    for r in rows:
        if r[0] == "head": ax.text(-labw, r[2], r[1], ha="left", va="center", fontsize=7, fontweight="bold"); continue
        ax.text(-labw + 0.25, r[2], r[3], ha="left", va="center", fontsize=7); q = R.loc[(r[0], r[1])]
        for kind, c, xx, w in cols:
            if kind == "text":
                ax.text(xx + w - 0.35, r[2], c[2].format(q[c[0]]), ha="right", va="center", fontsize=6.8, color=K); continue
            (key, _), vmax = c; v = q[key]; fg = "white" if v / vmax > 0.62 else K
            ax.add_patch(plt.Rectangle((xx, r[2] - 0.5), w, 1, fc=str(1.0 - 0.70 * min(max(v, 0.0) / vmax, 1.0)), ec="white", lw=0.8))
            ax.text(xx + w / 2 + 0.3, r[2], f"{v:.0f}", ha="right", va="center", fontsize=6.8, color=fg)                       # numbers share a right edge
    for kind, c, xx, w in cols:
        lab = c[1] if kind == "text" else c[0][1]
        ax.text(xx + (w - 0.35 if kind == "text" else w / 2), 0.68, lab + ("\n" if kind == "text" else ""), ha="right" if kind == "text" else "center", va="bottom", fontsize=6.5, linespacing=1.05)
    for title, x0, x1 in spans:
        ax.plot([x0 + 0.06, x1 - 0.06], [2.75, 2.75], color=K, lw=0.6, clip_on=False); ax.text((x0 + x1) / 2, 2.88, title, ha="center", va="bottom", fontsize=7.4)
    ax.set_xlim(-labw, xmax); ax.set_ylim(y + 0.7, 3.7); ax.axis("off"); fig.subplots_adjust(left=0.005, right=0.995, top=0.995, bottom=0.005)
    save(fig, name)

grid("fig_saving_groups", GROUPS, labw=4.6)
# By vehicle model: not in the manuscript. The differences between models follow from the gasoline car each model is
# compared with, which is an assumption of the analysis and not a result. Draw it with: fig_saving_grid.py models
if "models" in sys.argv[1:]: grid("fig_saving_models", MODELS, labw=5.6)
