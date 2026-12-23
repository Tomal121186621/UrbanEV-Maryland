#!/usr/bin/env python3
"""Who avoids each instrument and where the avoided charging or mileage goes, by group of owner. Two grids of one design:
charging surcharges (fig_who_charging) and road tolls (fig_who_tolls). Rows are groups of owners. Each instrument has
  avoided   the reduction (%) in the group's taxed base at every simulated rate (week/response_groups.py -> response_groups.csv);
            * = the group differs from all other owners in that run (95% bootstrap interval of the difference excludes zero)
  moves to  at one rate (its column head is bold), where it goes, per 100 kWh of the group's taxed charging or per 100 of its
            tolled miles in the reference run (week/shift_map.py -> shift_map_groups.csv); a dot = the 95% bootstrap interval
            over owners includes zero. For charging, both runs are set to the same total energy, so what leaves the taxed
            venue equals what arrives elsewhere
Cells are shaded by size on one scale per figure. The comparison of two runs without an instrument (the yardstick) is printed."""
import sys
from pathlib import Path
import pandas as pd, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *
W = Path(__file__).resolve().parents[1] / "week_out"; R = pd.read_csv(W / "response_groups.csv"); S = pd.read_csv(W / "shift_map_groups.csv")
ROWS = [("", "All", [("All owners", "All owners")]),
        ("Powertrain and energy", "Energy at the margin", [("Battery-electric, home charger", "Battery-electric, home charger"), ("Battery-electric, no home charger", "Battery-electric, no home charger"),
                                                            ("Hybrid, electric only", "Plug-in hybrid, no gasoline used"), ("Hybrid, uses gasoline", "Plug-in hybrid, gasoline used")]),
        ("Dwelling", "Dwelling", [(g, g) for g in ("Detached house", "Attached house", "Apartment")]),
        ("Household income", "Income", [("Under $50,000", "Under \\$50,000"), ("$50-75,000", "\\$50,000–75,000"), ("$75-100,000", "\\$75,000–100,000"), ("$100-150,000", "\\$100,000–150,000"), ("$150,000 or more", "\\$150,000 or more")]),
        ("Home", "Home", [(g, g) for g in ("Metropolitan core", "Suburban", "Rural, small-town")]),
        ("Driving a day", "Miles a day", [("Under 20 miles a day", "Under 20 miles"), ("20-40", "20–40 miles"), ("40-80", "40–80 miles"), ("80 or more", "80 miles or more")])]
money = lambda c: f"\\${c / 100:g}" if c >= 100 else f"{c:g}¢"
avoid = lambda head, ins, rates, at=None, dec=0, w=1.0, lab=None: dict(kind="avoid", head=head, dec=dec, w=w, cols=[(ins, c, (lab or money)(c), c == at) for c in rates])
moves = lambda head, blk, cols, dec=0, w=1.4: dict(kind="moves", head=head, dec=dec, w=w, cols=[(blk, c, lab, False) for c, lab in cols])

def grid(name, blocks, vmax, width, labw, sub=0.3, gap=0.7, fs=6.8):
    """blocks: [(instrument title, [sub-block, ...]), ...]; a sub-block is avoid(...) or moves(...)"""
    cols, x, heads, spans = [], 0.0, [], []
    for title, subs in blocks:
        b0 = x
        for s in subs:
            s0 = x
            for c in s["cols"]: cols.append((s, c, x + s["w"] / 2)); x += s["w"]
            heads.append((s["head"], s0, x)); x += sub
        x -= sub; spans.append((title, b0, x)); x += gap
    xmax = x - gap; rows, y = [], 0.0
    for title, dim, groups in ROWS:
        if title: rows.append(("head", title, y)); y -= 0.9
        for g, lab in groups: rows.append((dim, g, y, lab)); y -= 1.0
        y -= 0.25
    two = any("\n" in c[2] for _, c, _ in cols); h1 = 1.55 + (0.85 if two else 0.0); h2 = h1 + 1.25; top = h2 + 0.95
    fig, ax = plt.subplots(figsize=(width, (top - y) * 0.158 + 0.1))
    for r in rows:
        if r[0] == "head": ax.text(-labw, r[2], r[1], ha="left", va="center", fontsize=7, fontweight="bold"); continue
        ax.text(-labw + 0.25, r[2], r[3], ha="left", va="center", fontsize=7)
        for s, (k, c, _, _), xx in cols:
            w = s["w"]; dec = s["dec"]
            if s["kind"] == "avoid":
                q = R[(R.instrument == k) & np.isclose(R.rate, c) & (R.dimension == r[0]) & (R.group == r[1])]
                if not len(q): ax.text(xx, r[2], "–", ha="center", va="center", fontsize=fs, color=G2); continue
                q = q.iloc[0]; v = -q.change_pct; txt = f"{v:.{dec}f}"; txt = (txt[1:] if float(txt) == 0 and txt.startswith("-") else txt).replace("-", "−")
                star = r[0] != "All" and (q.minus_rest_lo > 0 or q.minus_rest_hi < 0)
            else:
                q = S[(S.block == k) & (S.column == c) & (S.dimension == r[0]) & (S.group == r[1])]
                if not len(q): ax.text(xx, r[2], "–", ha="center", va="center", fontsize=fs, color=G2); continue
                q = q.iloc[0]; v = q.value; star = False
                if not (q.lo > 0 or q.hi < 0): ax.text(xx, r[2], "·", ha="center", va="center", fontsize=7.5, color=G2); continue
                txt = ("−" if v < 0 else "+") + f"{abs(v):.{dec}f}"
            fg = "white" if abs(v) / vmax > 0.62 else K
            ax.add_patch(plt.Rectangle((xx - w / 2, r[2] - 0.5), w, 1, fc=str(1.0 - 0.70 * min(abs(v) / vmax, 1.0)), ec="white", lw=0.8))
            right = xx + (0.20 if s["kind"] == "avoid" else 0.36) + 0.12 * dec                                                    # numbers share a right edge
            ax.text(right, r[2], txt, ha="right", va="center", fontsize=fs, color=fg)
            if star: ax.text(right + 0.03, r[2] + 0.08, "*", ha="left", va="center", fontsize=fs, color=fg)
    for s, (k, c, lab, bold), xx in cols: ax.text(xx, 0.68, lab, ha="center", va="bottom", fontsize=fs, fontweight="bold" if bold else "normal", linespacing=0.95)
    for head, x0, x1 in heads:
        ax.plot([x0 + 0.06, x1 - 0.06], [h1, h1], color=G2, lw=0.5, clip_on=False); ax.text((x0 + x1) / 2, h1 + 0.13, head, ha="center", va="bottom", fontsize=fs)
    for title, x0, x1 in spans:
        ax.plot([x0 + 0.06, x1 - 0.06], [h2, h2], color=K, lw=0.7, clip_on=False); ax.text((x0 + x1) / 2, h2 + 0.13, title, ha="center", va="bottom", fontsize=7.6, fontweight="bold")
    ax.set_xlim(-labw, xmax); ax.set_ylim(y + 0.7, top); ax.axis("off"); fig.subplots_adjust(left=0.005, right=0.995, top=0.995, bottom=0.005)
    save(fig, name)

grid("fig_who_charging",
     [("Public surcharge", [avoid("Public charging avoided, %", "public", (10, 25, 50, 100, 200, 400), at=50), moves("At 50¢, moves to", "public", [("home", "Home"), ("gasoline", "Gas")])]),
      ("Residential surcharge", [avoid("Home charging avoided, %", "home", (3, 6, 10, 22), at=6, dec=1, w=1.2), moves("At 6¢, moves to", "home", [("public", "Public"), ("gasoline", "Gas")], dec=1)]),
      ("Combined", [dict(kind="avoid", head="Avoided, %", dec=0, w=1.2, cols=[("comb_public", 5, "Public", False), ("comb_home", 2, "Home", False)])])],
     vmax=75, width=DOUBLE, labw=6.6)
grid("fig_who_tolls",
     [("Corridor toll", [avoid("Tolled miles avoided, %", "corridor", (2.85, 5.7, 8.55), at=5.7, dec=1), moves("At 5.7¢, miles on", "corridor", [("untolled", "other\nroads"), ("all", "all\nroads")], dec=1, w=1.15)]),
      ("Freeway charge", [avoid("Tolled miles avoided, %", "interstate", (1.5, 3.0, 4.5), at=3.0, dec=1), moves("At 3¢, miles on", "interstate", [("untolled", "other\nroads"), ("all", "all\nroads")], dec=1, w=1.15)])],
     vmax=11, width=0.86 * DOUBLE, labw=4.7)

# the yardstick: the same comparison between two runs without an instrument, over the groups drawn
shown = [(d, g) for _, d, gg in ROWS for g, _ in gg if d != "All"]; N = R[R.instrument.str.startswith("none")]; N = N[[(d, g) in shown for d, g in zip(N.dimension, N.group)]]
flag = (N.minus_rest_lo > 0) | (N.minus_rest_hi < 0); print("no instrument: cells", len(N), "marked *", int(flag.sum()), "; largest group difference from the other owners, points:", N.groupby("instrument").minus_rest_pp.apply(lambda v: round(v.abs().max(), 1)).to_dict())
