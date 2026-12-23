"""Shared monochrome style for the Energy Policy manuscript figures.

Elsevier artwork: sized at final print width (single column 90 mm, 1.5 column 140 mm,
double column 190 mm), lettering 7-9 pt at that size, lines >= 0.5 pt, vector PDF.
Series are told apart by line style, marker shape and grey level, never by hue, so
every figure reads the same in print and on screen.
"""
import os
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

MM = 1 / 25.4
# DOUBLE is the width of the manuscript's text block (166 mm), not Elsevier's 190 mm double column: figures are included at
# \textwidth, so lettering prints at the size set here (7-8 pt). Drawn at 190 mm and shrunk to fit, it printed at 5-6 pt.
SINGLE, ONEHALF, DOUBLE = 90 * MM, 140 * MM, 166 * MM
# project root: set URBANEV_ROOT on another machine; figures are written to the manuscript folder (URBANEV_FIG_OUT)
ROOT = Path(os.environ.get("URBANEV_ROOT", "/home/tomal/Documents/UrbanEV_Final_TRB/UrbanEV_Final_TRB"))
OUT = Path(os.environ.get("URBANEV_FIG_OUT", ROOT / "paper/energy_policy_overleaf/figures"))

K = "black"
G1, G2, G3, G4 = "0.25", "0.45", "0.65", "0.85"     # dark to light grey
# (colour, linestyle, marker) cycle for up to five series
SERIES = [(K, "-", "o"), (G1, "--", "s"), (G2, "-.", "^"), (K, ":", "D"), (G2, (0, (5, 1, 1, 1, 1, 1)), "v")]
HATCH = ["", "////", "....", "xxxx", "\\\\\\\\"]
FILL = ["white", G4, G3, G2, K]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Liberation Sans", "Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
    "axes.linewidth": 0.6, "lines.linewidth": 1.0, "lines.markersize": 3.5,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    "xtick.direction": "out", "ytick.direction": "out",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": False, "axes.prop_cycle": matplotlib.cycler(color=[K]),
    "legend.frameon": False, "legend.handlelength": 2.4,
    "hatch.linewidth": 0.5, "hatch.color": K,
    "pdf.fonttype": 42, "ps.fonttype": 42,
    "savefig.dpi": 600, "figure.dpi": 150, "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})


def panel_label(ax, i, x=-0.02, y=1.02):
    ax.text(x, y, f"({'abcdefghijkl'[i]})", transform=ax.transAxes, ha="right", va="bottom",
            fontsize=8, fontweight="bold")


def save(fig, name):
    fig.savefig(OUT / f"{name}.pdf")
    fig.savefig(Path(__file__).resolve().parent / f"{name}.png", dpi=200)
    plt.close(fig)
    print("wrote", name)
