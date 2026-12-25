"""Shared style for the Energy Policy manuscript figures.

Elsevier artwork: sized at final print width (single column 90 mm, 1.5 column 140 mm,
double column 190 mm), lettering 7-9 pt at that size, lines >= 0.5 pt, vector PDF.
Colour (from 25 December 2026): hue tells series apart, and line style, marker shape or hatching repeats the
distinction, so every figure still reads in greyscale and for colour-blind readers. Model output (simulated,
synthetic, generated) is blue and data (observed, survey, recorded) is grey or black in every figure. Shaded value
grids run from white to dark blue, one hue.
"""
import os
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, to_rgb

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
# Categorical colours in a fixed order. The order was checked for colour-blind separation of neighbours
# (deuteranopia, protanopia, tritanopia); use the colours in this order and do not skip.
BLUE, ORANGE, AQUA, YELLOW, RED = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e34948"
LIGHTBLUE = "#9ec5f4"                                  # a lighter step of BLUE, for a sub-group of a blue series
LIGHTAQUA = "#a8e0cb"                                  # a lighter step of AQUA, likewise
DARKRED = "#b2182b"                                    # with ORANGE and BLUE on the map: RED is too close to ORANGE
# Checked with every pair compared (not only neighbours): BLUE, ORANGE, AQUA pass; DARKRED, ORANGE, BLUE pass; AQUA and
# YELLOW pass. ORANGE with YELLOW, and ORANGE with RED, do not, so they never share a figure. A fourth series in one
# figure takes dark grey (G1), not a fourth hue.
CAT = [BLUE, ORANGE, AQUA, YELLOW]
# Sequential scale for shaded value grids and heat maps: white to dark blue
SEQ = LinearSegmentedColormap.from_list("ep_blue", ["#ffffff", "#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])

def shade(frac, top=0.9):
    """Fill of a grid cell for a value between 0 and 1."""
    return SEQ(top * min(max(float(frac), 0.0), 1.0))

def ink(fill):
    """Black or white lettering, whichever contrasts more with the fill."""
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in to_rgb(fill)]
    return "white" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.18 else K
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
