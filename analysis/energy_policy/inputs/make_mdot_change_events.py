#!/usr/bin/env python3
"""Network change events v6 (measured speeds): every network link matched to a segment of MDOT SHA's 2019 statewide
Travel Time Index network takes that segment's measured weekday speed for its direction and hour,
free-flow speed / travel time index. Links without a matched segment keep the count-based speed (v1).

Matching: mainline links of the classes motorway, trunk, primary, secondary and tertiary; the nearest segment
within 40 m whose direction of travel is within 30 degrees of the link's. The same 24-hour profile is repeated for
each of the three simulated days. Writes speeds_v5/mdot_link_match.parquet and the change-event file."""
import os
from pathlib import Path
import gzip, re
import numpy as np, pandas as pd, geopandas as gpd
from scipy.spatial import cKDTree
ROOT = Path(os.environ.get("URBANEV_ROOT", "/home/tomal/Documents/UrbanEV_Final_TRB/UrbanEV_Final_TRB"))
H = Path(__file__).resolve().parent; O = H / "speeds_v5"
SRC = ROOT / "Input/network/networkChangeEvents_aadt.xml.gz"
OUT = ROOT / "Input/network/networkChangeEvents_mdot_tti2019.xml.gz"
import sys
MPH, DMAX, AMAX = 0.44704, 40.0, 30.0
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 3          # simulated days; 7 writes ..._7d.xml.gz
if DAYS != 3: OUT = OUT.with_name(OUT.name.replace(".xml.gz", f"_{DAYS}d.xml.gz"))
HC = [f"HOUR{h}" for h in range(24)]

g = gpd.read_file(H / "mdot/tti_network_2019.geojson").set_crs(26985, allow_override=True)
g = g[g.FREE_FLOW_SPEED_MPH.gt(0) & g[HC].notna().all(axis=1) & g[HC].ge(0.5).all(axis=1)].reset_index(drop=True)
spd = g.FREE_FLOW_SPEED_MPH.to_numpy()[:, None] / g[HC].to_numpy() * MPH          # m/s, segment x hour
pts, si, sb = [], [], []
for i, geom in enumerate(g.geometry):
    for part in (geom.geoms if geom.geom_type == "MultiLineString" else [geom]):
        n = max(2, int(part.length // 25) + 1); d = np.linspace(0, part.length, n)
        p = np.array([part.interpolate(x).coords[0] for x in d])
        a, b = p[np.maximum(np.arange(n) - 1, 0)], p[np.minimum(np.arange(n) + 1, n - 1)]
        pts.append(p); si.append(np.full(n, i)); sb.append(np.degrees(np.arctan2(b[:, 0] - a[:, 0], b[:, 1] - a[:, 1])) % 360)
pts, si, sb = np.vstack(pts), np.concatenate(si), np.concatenate(sb)
L = pd.read_parquet(O / "network_links.parquet")
L = L[L.osm_highway.isin(["motorway", "trunk", "primary", "secondary", "tertiary"])].reset_index(drop=True)
mx, my = ((L.ax + L.bx) / 2).to_numpy(), ((L.ay + L.by) / 2).to_numpy()
brg = (np.degrees(np.arctan2(L.bx - L.ax, L.by - L.ay)) % 360).to_numpy()
dd, ii = cKDTree(pts).query(np.c_[mx, my], k=12, distance_upper_bound=DMAX)
seg = np.full(len(L), -1); dist = np.full(len(L), np.nan)
for k in range(12):                                            # nearest sample point whose direction agrees
    ok = np.isfinite(dd[:, k]) & (seg < 0)
    j = np.where(ok)[0]; q = ii[j, k]
    ang = np.abs((brg[j] - sb[q] + 180) % 360 - 180)
    hit = ang <= AMAX
    seg[j[hit]] = si[q[hit]]; dist[j[hit]] = dd[j[hit], k]
L["seg"], L["dist"] = seg, dist
M = L[L.seg >= 0].copy(); M["tmc"] = g.TMC.to_numpy()[M.seg]
M[["id", "tmc", "seg", "dist", "osm_highway", "length", "fs", "cap"]].to_parquet(O / "mdot_link_match.parquet")
print(f"[match] {len(M):,} links on {M.seg.nunique():,} of {len(g):,} segments; by class:")
print((M.groupby("osm_highway").length.sum() / L.groupby("osm_highway").length.sum()).round(3).to_string())
ids = M.id.to_numpy(); S = np.round(np.clip(spd[M.seg.to_numpy()], 1.5, 40.0), 1); over = set(ids)
fs = M.fs.to_numpy()
print(f"[speed] matched links, length-weighted km/h: free {np.average(S.max(1), weights=M.length) * 3.6:.0f} (network freespeed {np.average(fs, weights=M.length) * 3.6:.0f}), "
      f"8h {np.average(S[:, 8], weights=M.length) * 3.6:.0f}, 17h {np.average(S[:, 17], weights=M.length) * 3.6:.0f}")
txt = gzip.open(SRC, "rt").read(); events = []; dropped = 0
# count-based events of the first day, repeated for every simulated day (the source repeats one 24-hour profile)
for whole, st, inner in re.findall(r'(<networkChangeEvent startTime="([\d:]+)">(.*?)</networkChangeEvent>)', txt, re.S):
    h, m_, s_ = map(int, st.split(":"))
    if h >= 24: continue
    refs = re.findall(r'<link refId="([^"]+)"/>', inner); keep = [r for r in refs if r not in over]; dropped += len(refs) - len(keep)
    if not keep: continue
    fsv = re.search(r'<freespeed[^>]*/>', inner).group(0)
    for d in range(DAYS):
        events.append(((d * 24 + h) * 3600 + m_ * 60 + s_, f'  <networkChangeEvent startTime="{d * 24 + h:02d}:{m_:02d}:{s_:02d}">\n'
                       + "".join(f'    <link refId="{r}"/>\n' for r in keep) + f"    {fsv}\n  </networkChangeEvent>\n"))
for d in range(DAYS):
    for h in range(24):
        col = S[:, h]
        if d + h > 0: ch = col != S[:, h - 1]                   # only links whose speed changes this hour
        else: ch = np.ones(len(col), bool)
        for v in np.unique(col[ch]):
            events.append(((d * 24 + h) * 3600, f'  <networkChangeEvent startTime="{d * 24 + h:02d}:00:00">\n'
                           + "".join(f'    <link refId="{r}"/>\n' for r in ids[ch & (col == v)])
                           + f'    <freespeed type="absolute" value="{v:.2f}"/>\n  </networkChangeEvent>\n'))
events.sort(key=lambda e: e[0])
with gzip.open(OUT, "wt") as o:
    o.write(txt[:txt.index("<networkChangeEvent ")]); o.writelines(e[1] for e in events); o.write("</networkChangeEvents>\n")
print(f"[write] {OUT.name}: {len(events):,} events ({dropped:,} count-based link entries replaced)")
