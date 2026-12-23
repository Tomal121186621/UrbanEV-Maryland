#!/usr/bin/env python3
"""Appendix figure: network response to the corridor toll (monochrome).

(a) Electric vehicles a day on each major road in the reference run, statewide (link vehicle-miles divided by
    link length, full fleet), line width proportional to the flow; the tolled corridors in orange, same widths.
(b) Change under the corridor toll, zoomed to the Baltimore-Washington area where it happens:
    vehicle-miles lost in black, gained in grey, width proportional to the change.

Link vehicle-miles come from week/tolls.py (week_out/toll_links.parquet): mean daily electric vehicle-miles on each
link on days 2-5 of the seven-day runs, for the no-toll reference with route choice (sw_base_r) and the corridor
toll (sw_T5r), 25% sample. The three-day version of this script is kept as fig_diversion_3day_old.py.
"""
import os
import gzip, re, sys
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
import xml.etree.ElementTree as ET
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
# colour, at the author's request for this map only: colour-blind-safe red (lost), blue (gained), orange (tolled)
C_LOST, C_GAIN, C_TOLL = "#B2182B", "#2166AC", "#E08214"
from matplotlib.patches import Rectangle
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *

RUNS = ("sw_base_r", "sw_T5r")             # no-toll reference with route choice, corridor toll

ROOT = Path(os.environ.get("URBANEV_ROOT", "/home/tomal/Documents/UrbanEV_Final_TRB/UrbanEV_Final_TRB"))
TOLL = ROOT / "UrbanEV-Maryland/scenarios/maryland/sample_25pct/toll_T5_corridors.xml"
GEO = ROOT / "thesis_work/link_geom.parquet"            # major links (motorway..secondary + ramps), EPSG:26985
LM = pd.read_parquet(Path(__file__).resolve().parents[1] / "week_out/toll_links.parquet")
SCALE = 4                                               # 25% sample -> full fleet; the link miles are already per day

base, toll = LM["base"], LM[RUNS[1]]
g = pd.read_parquet(GEO)
m = g.join(pd.DataFrame({"base": base, "toll": toll, "len_m": LM["len_m"]}).fillna(0.0), how="left").fillna(0.0)
tolled_ids = {mm.group(1) for mm in (re.search(r'<link id="([^"]+)"', ln) for ln in open(TOLL)) if mm}
m["tolled"] = m.index.isin(tolled_ids)
km = 1.609344 * SCALE                                   # link-miles a day (25% sample) -> full-fleet vehicle-km per day
m["base_vkm"] = m.base * km; m["dv"] = (m.toll - m.base) * km
m["flow"] = m.base * 1609.344 / m.len_m.clip(lower=50.0) * SCALE     # electric vehicles a day on the link, full fleet
segs = np.stack([m[["x0", "y0"]].to_numpy(), m[["x1", "y1"]].to_numpy()], axis=1)

tr = gpd.read_file(ROOT / "pipeline/data/geo/tl_2010_24_tract10.shp")[["GEOID10", "geometry"]]
tr["fips"] = tr.GEOID10.str[:5]
cty = tr.dissolve("fips").to_crs(26985); state = cty.dissolve()
xmin, ymin, xmax, ymax = state.total_bounds

fig, axs = plt.subplots(1, 2, figsize=(DOUBLE, 0.50 * DOUBLE), gridspec_kw=dict(width_ratios=[1.25, 1]))

# (a) baseline flow
a = axs[0]
cty.boundary.plot(ax=a, color=G4, linewidth=0.3, zorder=1)
b = m.base_vkm.to_numpy(); show = b > np.percentile(b[b > 0], 40)        # (b) draws the same links as background
f = m.flow.to_numpy(); FMAX = 3000.0; WMAX = 2.4                         # vehicles a day drawn at the widest line
wid = np.clip(f / FMAX * WMAX, 0.12, WMAX); tl = m.tolled.to_numpy()
a.add_collection(LineCollection(segs[show & ~tl], colors=G2, linewidths=wid[show & ~tl], capstyle="round", zorder=2, rasterized=True))
a.add_collection(LineCollection(segs[tl], colors=C_TOLL, linewidths=np.clip(wid[tl], 0.45, WMAX), capstyle="round", zorder=3, rasterized=True))
a.legend(handles=[Line2D([0], [0], color=G2, lw=1000 / FMAX * WMAX, label="1,000 electric vehicles a day"),
                  Line2D([0], [0], color=G2, lw=WMAX, label="3,000 or more"),
                  Line2D([0], [0], color=C_TOLL, lw=1.6, label="Tolled corridor")],
         loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=1)
a.set_xlim(xmin - 3000, xmax + 3000); a.set_ylim(ymin - 3000, ymax + 3000)

# zoom window for (b): Baltimore-Washington (EPSG:26985 metres); changes outside it are small and scattered
ZOOM = (383000, 128000, 463000, 208000)                  # x0, y0, x1, y1 -> 80 km x 80 km
zx0, zy0, zx1, zy1 = ZOOM
t = m.tolled.to_numpy()
dv = m.dv.to_numpy(); mag = np.abs(dv)
TH = 50.0                                              # vehicle-km per day; smaller changes not drawn
big = mag > TH
a.add_patch(Rectangle((zx0, zy0), zx1 - zx0, zy1 - zy0, fill=False, ec=K, lw=0.6, ls="--", zorder=5))
a.text(zx0 + 1500, zy1 - 1500, "(b)", ha="left", va="top", fontsize=7)

# (b) change, zoomed
a = axs[1]
cty.boundary.plot(ax=a, color=G4, linewidth=0.4, zorder=1)
a.add_collection(LineCollection(segs[show], colors="0.9", linewidths=0.2, zorder=2, rasterized=True))
sc = np.percentile(mag[big], 98)
for sel, col, z, lo in [(big & (dv > 0), C_GAIN, 3, 0.9), (big & (dv < 0), C_LOST, 4, 0.6)]:
    a.add_collection(LineCollection(segs[sel], colors=col, linewidths=np.clip(mag[sel] / sc * 2.2, lo, 2.2),
                                    capstyle="round", zorder=z, rasterized=True))
a.legend(handles=[Line2D([0], [0], color=C_LOST, lw=2, label="Vehicle-km lost (width: size of the change)"),
                  Line2D([0], [0], color=C_GAIN, lw=2, label="Vehicle-km gained")],
         loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=1)
a.set_xlim(zx0, zx1); a.set_ylim(zy0, zy1)

def scalebar(ax, km_len, frac_x=0.05, frac_y=0.06):
    x0_, x1_ = ax.get_xlim(); y0_, y1_ = ax.get_ylim()
    x = x0_ + frac_x * (x1_ - x0_); y = y0_ + frac_y * (y1_ - y0_)
    ax.plot([x, x + km_len * 1000], [y, y], color=K, lw=1.2, solid_capstyle="butt", zorder=7)
    for xx in (x, x + km_len * 1000): ax.plot([xx, xx], [y - 0.006 * (y1_ - y0_), y + 0.006 * (y1_ - y0_)], color=K, lw=0.8, zorder=7)
    ax.text(x + km_len * 500, y + 0.015 * (y1_ - y0_), f"{km_len} km", ha="center", va="bottom", fontsize=7)

# a few place names, each on a white box (as on the charging maps); offsets in points
from pyproj import Transformer
_tr = Transformer.from_crs(4326, 26985, always_xy=True)
PLACES = [{"Baltimore": (-76.61, 39.29, 12, 10), "Washington, DC": (-77.03, 38.90, -8, -12), "Frederick": (-77.41, 39.41, -6, 6), "Salisbury": (-75.60, 38.36, -6, 8)},
          {"Baltimore": (-76.61, 39.29, 10, 10), "Washington, DC": (-77.03, 38.90, 8, 7), "Columbia": (-76.86, 39.20, -8, 8), "Annapolis": (-76.49, 38.98, 6, -10), "Rockville": (-77.15, 39.08, 8, 7)}]
for a, places in zip(axs, PLACES):
    x0_, x1_ = a.get_xlim(); y0_, y1_ = a.get_ylim()
    for n, (lo, la, dx, dy) in places.items():
        px, py = _tr.transform(lo, la)
        if not (x0_ < px < x1_ and y0_ < py < y1_): continue
        a.plot(px, py, marker="s", ms=2.2, mfc="white", mec=K, mew=0.5, zorder=8)
        a.annotate(n, (px, py), xytext=(dx, dy), textcoords="offset points", fontsize=7, ha="left" if dx >= 0 else "right", va="bottom" if dy >= 0 else "top", zorder=9,
                   bbox=dict(boxstyle="square,pad=0.15", fc="white", ec="none", alpha=0.85))
for i, a in enumerate(axs):
    state.boundary.plot(ax=a, color=K, linewidth=0.5, zorder=6)
    a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
    for s in a.spines.values(): s.set_visible(i == 1); s.set_linewidth(0.6)
    panel_label(a, i, x=0.0, y=1.0); a.texts[-1].set_ha("left")
scalebar(axs[0], 50, frac_x=0.05, frac_y=0.10)
scalebar(axs[1], 10, frac_x=0.05, frac_y=0.05)
fig.tight_layout(w_pad=1.0)
save(fig, "fig_diversion")

lost = -m.dv[(m.dv < 0)].sum(); gained = m.dv[m.dv > 0].sum()
tb, ta = m.base_vkm[m.tolled].sum(), (m.toll[m.tolled] * km).sum()
print(f"runs {RUNS}: tolled-link vkm/day {tb:,.0f} -> {ta:,.0f} ({(ta / tb - 1) * 100:+.1f}%); "
      f"major-road vkm lost {lost:,.0f}, gained {gained:,.0f}; drawn threshold {TH:,.0f} vkm/day")
