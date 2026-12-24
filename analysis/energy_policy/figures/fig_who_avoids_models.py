#!/usr/bin/env python3
"""Who avoids each instrument, by vehicle model (week/response_models.py -> week_out/response_models.csv): the grids of
fig_who_avoids.py with the assigned make and model as rows. One mark:
  *   the model differs from the other owners of the same powertrain in that run (95% bootstrap interval excludes zero)
Not in the manuscript: apart from the residential surcharge among plug-in hybrids, the differences between models are of
the size found between two runs without an instrument (printed below). Set URBANEV_FIG_OUT to choose where the PDFs go."""
import sys
from pathlib import Path
import pandas as pd, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *
W = Path(__file__).resolve().parents[1] / "week_out"; R = pd.read_csv(W / "response_models.csv")
order = lambda d: list(dict.fromkeys(R.group[R.dimension == d])); other_last = lambda v: [g for g in v if not g.startswith("Other")] + [g for g in v if g.startswith("Other")]
ROWS = [(lab, f"Model, {lab}", [(g, g) for g in other_last(order(f"Model, {lab}"))]) for lab in ("Battery-electric", "Plug-in hybrid")]
money = lambda c: f"\\${c / 100:g}" if c >= 100 else f"{c:g}¢"

def grid(name, blocks, vmax, dec, width, labw=3.9, gap=0.35):
    cols, x, spans = [], 0.0, []
    for title, cc in blocks:
        x0 = x
        for c in cc: cols.append((c, x)); x += 1.0
        spans.append((title, x0 - 0.5, x - 0.5)); x += gap
    rows, y = [], 0.0
    for title, dim, groups in ROWS:
        rows.append(("head", title, y)); y -= 0.9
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
            ax.text(xx + 0.18, r[2], txt.replace("-", "−"), ha="right", va="center", fontsize=6.8, color=fg)
            if q.minus_rest_lo > 0 or q.minus_rest_hi < 0: ax.text(xx + 0.21, r[2] + 0.08, "*", ha="left", va="center", fontsize=6.8, color=fg)
    for (k, rate, lab), xx in cols: ax.text(xx, 0.68, lab, ha="center", va="bottom", fontsize=6.8)
    for title, x0, x1 in spans:
        ax.plot([x0 + 0.06, x1 - 0.06], [1.55, 1.55], color=K, lw=0.6, clip_on=False); ax.text((x0 + x1) / 2, 1.68, title, ha="center", va="bottom", fontsize=7.4)
    ax.set_xlim(-0.5 - labw, xmax); ax.set_ylim(y + 0.7, 2.5); ax.axis("off"); fig.subplots_adjust(left=0.005, right=0.995, top=0.995, bottom=0.005)
    save(fig, name)

grid("fig_who_charging_models", [("Public surcharge", [("public", c, money(c)) for c in (10, 25, 50, 100, 200, 400)]),
                                 ("Residential surcharge", [("home", c, money(c)) for c in (3, 6, 10, 22)]),
                                 ("Combined", [("comb_public", 5, "public"), ("comb_home", 2, "home")])], vmax=75, dec=0, width=DOUBLE, labw=5.6)
grid("fig_who_tolls_models", [("Corridor toll", [("corridor", c, money(c)) for c in (2.85, 5.7, 8.55)]),
                              ("Freeway charge", [("interstate", c, money(c)) for c in (1.5, 3.0, 4.5)])], vmax=11, dec=1, width=0.84 * ONEHALF, labw=4.4)
N = R[R.instrument.str.startswith("none")]; flag = (N.minus_rest_lo > 0) | (N.minus_rest_hi < 0)
print("no instrument: cells", len(N), "marked *", int(flag.sum()), "; largest difference of a model from its powertrain, points:", N.groupby("instrument").minus_rest_pp.apply(lambda v: round(v.abs().max(), 1)).to_dict())
