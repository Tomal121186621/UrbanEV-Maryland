#!/usr/bin/env python3
"""Fig. (population pairs): (a) total-variation distance between synthetic and held-out survey joint tables for
each attribute pair (person-weighted); (b) Cramér's V, survey below / synthetic above the diagonal.
Single attributes are in fig_val_population_marginals. Data: valsum/pop_heat.npz (fig_val_population.py)."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *

V = Path(__file__).resolve().parent / "valsum"
P = np.load(V / "pop_heat.npz", allow_pickle=True); names = list(P["names"]); n = len(names)
TV = P["tv"].copy(); TV[np.diag_indices(n)] = np.nan
VV = np.where(np.isnan(P["vs"]), P["vy"].T, P["vs"])          # lower: survey; upper: synthetic
fig, axs = plt.subplots(1, 2, figsize=(DOUBLE, 0.44 * DOUBLE))

def heat(ax, M, vmax, title, cbl):
    im = ax.imshow(np.ma.masked_invalid(M), cmap=SEQ, vmin=0, vmax=vmax)
    for i in range(n):
        for j in range(n):
            if not np.isnan(M[i, j]):
                ax.text(j, i, f"{M[i, j]:.2f}".lstrip("0"), ha="center", va="center", fontsize=7,
                        color=ink(SEQ(min(M[i, j] / vmax, 1.0))))
    ax.set_xticks(range(n)); ax.set_yticks(range(n))
    ax.set_xticklabels(names, rotation=45, ha="right", fontsize=7); ax.set_yticklabels(names, fontsize=7)
    ax.tick_params(length=0); [s.set_visible(False) for s in ax.spines.values()]
    ax.set_title(title, loc="left", fontsize=7.5, pad=3)
    cb = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03); cb.ax.tick_params(labelsize=6.5); cb.set_label(cbl, fontsize=7)

heat(axs[0], TV, 0.2, "TVD of attribute pairs, synthetic against survey", "TVD"); panel_label(axs[0], 0, x=-0.32, y=1.02)
heat(axs[1], VV, 0.8, "Cramér's V: survey below the diagonal, synthetic above", "Cramér's V"); panel_label(axs[1], 1, x=-0.32, y=1.02)
fig.tight_layout(w_pad=2.0)
save(fig, "fig_val_summary")
