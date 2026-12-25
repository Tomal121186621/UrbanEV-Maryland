#!/usr/bin/env python3
"""Public-charging validation against the Maryland ChargePoint occupancy panel (May 2026), monochrome.

Observed: 1,755,160 port-status polls at 455 ChargePoint stations (~12-min cadence), 2026-05-02..05-26.
  * Plug-in events: per-station increases in in-use ports between consecutive polls no more than 30 min
    apart (a longer gap could hide several events or a status reset).
  * Weekdays only (the simulation is a weekday): Mon-Fri with complete coverage, excluding Memorial Day
    (25 May). Hours in America/New_York.
Simulated: the no-instrument reference run ms_ref_base (reference of every surcharge run in the paper), final iteration, 25% sample.
  Public = charger types L2, DCFC, DCFC_TESLA. The simulated weekday is the interior day (day 2,
  86,400-172,800 s); day 1 opens on the initial state of charge and day 3 is truncated.
  The 25% scenario keeps every public station and scales plug counts, so stations match one to one.

Panels
  (a) session-start timing: observed median and 15-85th percentile band across weekdays of the hourly
      share of plug-ins; simulated share. Pearson r and TVD, with 95% bootstrap intervals (days resampled
      for the observed profile, sessions resampled for the simulated one).
  (b) occupancy: observed share of ports connected, all stations and excluding the decile of stations
      with the highest overnight (01-05 h) occupancy; simulated share of public plugs with a vehicle
      connected. Connected time includes idle time after charging ends (Wolbertus and Gerzon, 2018).
  (c) county: plug-ins per port per weekday, observed (ChargePoint stations) vs simulated (the same
      stations, matched within 100 m; full-fleet sessions = 4 x sample over full AFDC port counts).
  (d) station level, same quantity, log-log, Spearman rho.
  (e) connection duration: single-port stations, observed 0->1->0 sequences (interval-censored by the poll
      gap) vs simulated public L2 plug-in durations; ECDFs.
"""
import os
import sqlite3, sys, re
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import spearmanr, pearsonr
from pyproj import Transformer
import geopandas as gpd
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *

ROOT = Path(os.environ.get("URBANEV_ROOT", "/home/tomal/Documents/UrbanEV_Final_TRB/UrbanEV_Final_TRB"))
DB = ROOT / "UrbanEV-Maryland/data_ext/ChargePoint Data Collection/chargepoint_md.db"
RUNS = ROOT / "UrbanEV-Maryland/scenarios/maryland/output/runs_2026"
RUN = "w_ms_ref_base"            # the no-instrument reference run, the paper's baseline (until 21 Dec 2026: w_gasfb4b_baseline_25pct)
FULL_CHARGERS = ROOT / "Input/chargers/chargers.xml"
HERE = Path(__file__).resolve().parent
PUB = ["L2", "DCFC", "DCFC_TESLA"]
SAMPLE = 4.0
D2 = (86400, 5 * 86400); ND = 4   # measurement window, days 2-5 of the seven-day run
rng = np.random.default_rng(4711)
B = 2000

# ------------------------------------------------------------------ observed polls
con = sqlite3.connect(DB)
p = pd.read_sql("SELECT station_id, accessed_time_utc, in_use_ports, available_ports, other_ports FROM charging_session_v2", con)
st = pd.read_sql("SELECT id AS station_id, num_ports, latitude, longitude FROM charging_station_v2", con)
p["t"] = pd.to_datetime(p.accessed_time_utc, utc=True, format="mixed").dt.tz_convert("America/New_York")
p = p.sort_values(["station_id", "t"]).reset_index(drop=True)
p["date"] = p.t.dt.date.astype(str); p["hour"] = p.t.dt.hour
p["gap_min"] = p.groupby("station_id").t.diff().dt.total_seconds() / 60
p["d_in"] = p.groupby("station_id").in_use_ports.diff()
p["ports"] = p.in_use_ports + p.available_ports + p.other_ports
n_polls, n_st = len(p), p.station_id.nunique()

dates = pd.to_datetime(sorted(p.date.unique()))
cov = p.groupby("date").station_id.nunique()
full_days = [d.strftime("%Y-%m-%d") for d in dates if d.strftime("%Y-%m-%d") not in (p.date.min(), p.date.max())]
WEEKDAYS = [d for d in full_days if pd.Timestamp(d).dayofweek < 5 and d != "2026-05-25"]

ok = (p.d_in > 0) & (p.gap_min <= 30)
ev = p[ok]
n_events_all = int(p.loc[p.d_in > 0, "d_in"].sum())
n_events_ok = int(ev.d_in.sum())
evw = ev[ev.date.isin(WEEKDAYS)]
n_events_wd = int(evw.d_in.sum())
day_hour = evw.groupby(["date", "hour"]).d_in.sum().unstack().reindex(index=WEEKDAYS, columns=range(24)).fillna(0)
day_share = day_hour.div(day_hour.sum(axis=1), axis=0)
obs_start = day_hour.sum() / day_hour.values.sum()

# ------------------------------------------------------------------ simulated sessions
s = pd.read_csv(RUNS / RUN / "ITERS/it.50/50.charging_sessions.csv", sep=";",
                usecols=["person_id", "time_start_s", "time_end_s", "duration_s", "charger_type", "energy_kwh"])
s = s[s.charger_type.isin(PUB)].copy()
s2 = s[(s.time_start_s >= D2[0]) & (s.time_start_s < D2[1])].copy()
s2["hour"] = ((s2.time_start_s - D2[0]) // 3600 % 24).astype(int)
sim_start = s2.groupby("hour").size().reindex(range(24), fill_value=0); sim_start = sim_start / sim_start.sum()
s_all = s.assign(hour=(s.time_start_s % 86400 // 3600).astype(int))
sim_start_3d = s_all.groupby("hour").size().reindex(range(24), fill_value=0); sim_start_3d /= sim_start_3d.sum()

def r_tvd(a, b):
    return pearsonr(a, b)[0], 0.5 * np.abs(np.asarray(a) - np.asarray(b)).sum()

r_s, tvd_s = r_tvd(obs_start, sim_start)
# Two-sample Kolmogorov-Smirnov test on the time of day of plug-ins: observed weekday events (time of the poll that first
# showed the port in use, about 12-minute resolution) against simulated session starts on days 2-5.
from scipy.stats import ks_2samp
_ot = np.repeat((evw.t.dt.hour + evw.t.dt.minute / 60 + evw.t.dt.second / 3600).to_numpy(), evw.d_in.astype(int).to_numpy()); _st = ((s2.time_start_s - D2[0]) % 86400 / 3600).to_numpy()
_ks = ks_2samp(_ot, _st); KS_START = dict(n_observed=len(_ot), n_simulated=len(_st), D=float(_ks.statistic), p=float(_ks.pvalue))
pd.DataFrame([KS_START]).to_csv(HERE / "validation_ks_charging_starts.csv", index=False); print("KS charging starts:", KS_START)
np.savez(HERE / "valsum" / "starts_raw.npz", observed_h=_ot, simulated_h=_st)
bs = []
for _ in range(B):
    dd = rng.integers(0, len(WEEKDAYS), len(WEEKDAYS))
    o = day_hour.iloc[dd].sum(); o = o / o.sum()
    sm = np.bincount(rng.choice(s2.hour.to_numpy(), len(s2)), minlength=24); sm = sm / sm.sum()
    bs.append(r_tvd(o, sm))
bs = np.array(bs)
ci = lambda a: (np.percentile(a, 2.5), np.percentile(a, 97.5))
r_s_ci, tvd_s_ci = ci(bs[:, 0]), ci(bs[:, 1])
r_s3, tvd_s3 = r_tvd(obs_start, sim_start_3d)
daytime = list(range(6, 22))
r_s_day = pearsonr(obs_start[daytime], sim_start[daytime])[0]

# ------------------------------------------------------------------ occupancy
pw = p[p.date.isin(WEEKDAYS) & (p.ports > 0)].copy()
pw["occ"] = pw.in_use_ports / pw.ports
night = pw[pw.hour.between(1, 4)].groupby("station_id").occ.mean()
overnight_top = set(night[night >= night.quantile(0.9)].index)
obs_occ = pw.groupby("hour").in_use_ports.sum() / pw.groupby("hour").ports.sum()
pw2 = pw[~pw.station_id.isin(overnight_top)]
obs_occ_x = pw2.groupby("hour").in_use_ports.sum() / pw2.groupby("hour").ports.sum()
top_share_night = pw[pw.hour.between(1, 4) & pw.station_id.isin(overnight_top)].in_use_ports.sum() / pw[pw.hour.between(1, 4)].in_use_ports.sum()

plugs25 = 0
for ln in open(RUNS / RUN / "chargers_complete.xml"):
    m = re.search(r'type="(L2|DCFC|DCFC_TESLA)" plug_power="[\d.]+" plug_count="(\d+)"', ln)
    if m: plugs25 += int(m.group(2))
grid = np.arange(D2[0], D2[1], 300)
a0, a1 = s.time_start_s.to_numpy(), s.time_end_s.to_numpy()
conn = np.array([((a0 <= t) & (a1 > t)).sum() for t in grid])
plugs_full = sum(int(m.group(1)) for m in re.finditer(r'type="(?:L2|DCFC|DCFC_TESLA)" plug_count="(\d+)"', open(FULL_CHARGERS).read()))
sim_occ = pd.Series(conn * SAMPLE / plugs_full, index=((grid - D2[0]) // 3600 % 24).astype(int)).groupby(level=0).mean()
r_o, tvd_o = r_tvd(obs_occ / obs_occ.sum(), sim_occ / sim_occ.sum())
r_ox, tvd_ox = r_tvd(obs_occ_x / obs_occ_x.sum(), sim_occ / sim_occ.sum())
r_o_day = pearsonr(obs_occ[daytime], sim_occ[daytime])[0]

# ------------------------------------------------------------------ station matching and county
tf = Transformer.from_crs(4326, 26985, always_xy=True)
st["x"], st["y"] = tf.transform(st.longitude.values, st.latitude.values)
ch = []
for ln in open(FULL_CHARGERS):
    m = re.search(r'id="([^"]+)" type="(L2|DCFC|DCFC_TESLA)" plug_count="(\d+)" plug_power="[\d.]+" x="([\d.]+)" y="([\d.]+)"', ln)
    if m: ch.append((m.group(1), m.group(2), int(m.group(3)), float(m.group(4)), float(m.group(5))))
ch = pd.DataFrame(ch, columns=["charger", "type", "plugs", "x", "y"])
# simulated session starts per charger on day 2 need charger ids: take them from the events
evf = HERE.parent / "week_out/raw" / f"chargestart_{RUN[2:]}.txt"        # charging_start events of the final iteration
if not evf.exists():
    import gzip
    with gzip.open(RUNS / RUN / "ITERS/it.50/50.events.xml.gz", "rt") as fi, open(evf, "w") as fo:
        for ln in fi:
            if 'type="charging_start"' in ln: fo.write(ln)
rx = re.compile(r'time="([\d.]+)" type="charging_start" charger="([^"]+)"')
starts = [(float(m.group(1)), m.group(2)) for m in (rx.search(l) for l in open(evf)) if m]
starts = pd.DataFrame(starts, columns=["t", "charger"])
starts = starts[starts.charger.isin(set(ch.charger)) & (starts.t >= D2[0]) & (starts.t < D2[1])]
sim_per_ch = starts.groupby("charger").size() * SAMPLE / ND    # full-fleet starts per simulated day, mean of days 2-5
ch["sim_starts"] = ch.charger.map(sim_per_ch).fillna(0)
# match each ChargePoint station to all simulated chargers within 100 m (same AFDC site)
from scipy.spatial import cKDTree
tree = cKDTree(ch[["x", "y"]].to_numpy())
st["sim_starts"] = 0.0; st["sim_plugs"] = 0; st["matched"] = False; st["dc"] = False
for i, r in st.iterrows():
    idx = tree.query_ball_point([r.x, r.y], 100)
    if idx:
        st.at[i, "sim_starts"] = ch.sim_starts.iloc[idx].sum(); st.at[i, "sim_plugs"] = ch.plugs.iloc[idx].sum()
        st.at[i, "matched"] = True; st.at[i, "dc"] = ch.type.iloc[idx].isin(["DCFC", "DCFC_TESLA"]).any()
obs_per_st = evw.groupby("station_id").d_in.sum() / len(WEEKDAYS)
st["obs_starts"] = st.station_id.map(obs_per_st).fillna(0)
active = set(p.station_id.unique())
m = st[st.matched & st.station_id.isin(active) & (st.num_ports > 0)].copy()
m["obs_ppd"] = m.obs_starts / m.num_ports
m["sim_ppd"] = m.sim_starts / m.sim_plugs.clip(lower=1)
# occupancy on the same station set: simulated plugs within 100 m of an active ChargePoint station (day 2,
# start/end events paired per vehicle) against the occupancy of those ChargePoint stations
mch = sorted({k for _, r in m.iterrows() for k in tree.query_ball_point([r.x, r.y], 100)})
mids = set(ch.charger.iloc[mch]); mplugs = int(ch.plugs.iloc[mch].sum())
# connected time (plug-in to plug-out) comes from the session file; the charging_end event marks the end of energy
# transfer, not of the connection, so pairing start/end events would count charging time only. The charger of each
# session is taken from its charging_start event (same vehicle, same second).
rxv = re.compile(r'time="([\d.]+)" type="charging_start" charger="([^"]+)" vehicle="([^"]+)"')
evs = pd.DataFrame([(float(q.group(1)), q.group(2), q.group(3)) for q in (rxv.search(l) for l in open(evf)) if q], columns=["time_start_s", "charger", "person_id"])
sc = s.merge(evs.drop_duplicates(["person_id", "time_start_s"]), on=["person_id", "time_start_s"], how="left")
assert sc.charger.notna().mean() > 0.999
iv = sc.loc[sc.charger.isin(mids), ["time_start_s", "time_end_s"]].to_numpy().tolist()
iv = np.array(iv); grid_m = np.arange(D2[0], D2[1], 300)
conn_m = np.array([((iv[:, 0] <= t) & (iv[:, 1] > t)).sum() for t in grid_m])
sim_occ_m = pd.Series(conn_m * SAMPLE / mplugs, index=((grid_m - D2[0]) // 3600 % 24).astype(int)).groupby(level=0).mean()
pwm = pw[pw.station_id.isin(set(m.station_id))]
obs_occ_m = pwm.groupby("hour").in_use_ports.sum() / pwm.groupby("hour").ports.sum()
r_om, tvd_om = r_tvd(obs_occ_m / obs_occ_m.sum(), sim_occ_m / sim_occ_m.sum())
pd.DataFrame(dict(obs=obs_occ_m, sim=sim_occ_m, sim_all=sim_occ)).round(3).to_csv(HERE / "occupancy_matched.csv")
# Kolmogorov-Smirnov statistic on when ports are occupied: the distribution of connected port-time over the day in 15-minute
# bins (observed: share of ports in use in each bin, which allows for uneven polling; simulated: connected sessions on the
# 5-minute grid). Polls within one session are not independent, so p uses the numbers of sessions as the sample sizes.
from scipy.stats import kstwobign
_qo = (pwm.t.dt.hour * 4 + pwm.t.dt.minute // 15); _oo = (pwm.groupby(_qo).in_use_ports.sum() / pwm.groupby(_qo).ports.sum()).reindex(range(96)).fillna(0).to_numpy()
_qs = ((grid_m - D2[0]) % 86400 // 900).astype(int); _so = pd.Series(conn_m).groupby(_qs).mean().reindex(range(96)).fillna(0).to_numpy()
_co, _cs = np.cumsum(_oo / _oo.sum()), np.cumsum(_so / _so.sum()); _k = int(np.abs(_co - _cs).argmax()); _D = float(np.abs(_co - _cs).max())
_no = int(evw[evw.station_id.isin(set(m.station_id))].d_in.sum()); _ns = int(len(iv)); _p = float(kstwobign.sf(_D * np.sqrt(_no * _ns / (_no + _ns))))
KS_OCC = dict(D=_D, p=_p, n_observed_sessions=_no, n_simulated_sessions=_ns, gap_at_hour=(_k + 1) / 4, cum_obs_at_gap=float(_co[_k]), cum_sim_at_gap=float(_cs[_k]))
pd.DataFrame([KS_OCC]).to_csv(HERE / "validation_ks_occupancy.csv", index=False); print("KS occupancy:", KS_OCC)
print("occupancy by block (obs, sim share of connected port-time): night 22-6", round(float(_oo[np.r_[88:96, 0:24]].sum() / _oo.sum()), 3), round(float(_so[np.r_[88:96, 0:24]].sum() / _so.sum()), 3), "| 9-15", round(float(_oo[36:60].sum() / _oo.sum()), 3), round(float(_so[36:60].sum() / _so.sum()), 3), "| 16-22", round(float(_oo[64:88].sum() / _oo.sum()), 3), round(float(_so[64:88].sum() / _so.sum()), 3))
print(f"matched-set occupancy: plugs {mplugs} (full fleet), obs mean {obs_occ_m.mean():.3f}, sim mean {sim_occ_m.mean():.3f}, r {r_om:.3f}, TVD {tvd_om:.3f}")
tr = gpd.read_file(ROOT / "pipeline/data/geo/tl_2020_24_tract.shp")[["COUNTYFP", "geometry"]].to_crs(26985)
cty = tr.dissolve("COUNTYFP").reset_index()
g = gpd.GeoDataFrame(m, geometry=gpd.points_from_xy(m.x, m.y), crs=26985)
m["county"] = gpd.sjoin(g, cty, how="left", predicate="within").COUNTYFP.to_numpy()
c = m.groupby("county").agg(obs=("obs_starts", "sum"), sim=("sim_starts", "sum"), ports=("num_ports", "sum"),
                            plugs=("sim_plugs", "sum"), n=("station_id", "size"))
c["obs_ppd"] = c.obs / c.ports; c["sim_ppd"] = c.sim / c.plugs
c = c[c.n >= 3]
rho_c, p_c = spearmanr(c.obs, c.sim)
rho_c_pp, _ = spearmanr(c.obs_ppd, c.sim_ppd)
r_c_share = pearsonr(np.log(c.obs.clip(lower=0.1)), np.log(c.sim.clip(lower=0.1)))[0]
m["gx"], m["gy"] = (m.x // 10000).astype(int), (m.y // 10000).astype(int)
gc = m.groupby(["gx", "gy"]).agg(obs=("obs_starts", "sum"), sim=("sim_starts", "sum"), n=("station_id", "size"))
gc = gc[gc.n >= 2]
rho_g, p_g = spearmanr(gc.obs, gc.sim)
rho_st, p_st = spearmanr(m.obs_starts, m.sim_starts)
lvl_obs = m.obs_starts.sum() / m.num_ports.sum(); lvl_sim = m.sim_starts.sum() / m.sim_plugs.sum()

# ------------------------------------------------------------------ connection durations (single-port stations)
one = p[p.station_id.isin(st.loc[st.num_ports == 1, "station_id"]) & p.date.isin(WEEKDAYS)].copy()
dur = []
for sid, q in one.groupby("station_id"):
    u, t, gap = q.in_use_ports.to_numpy(), q.t.to_numpy(), q.gap_min.fillna(0).to_numpy()
    on = None
    for k in range(1, len(u)):
        if gap[k] > 30: on = None; continue
        if u[k - 1] == 0 and u[k] >= 1: on = k
        elif on is not None and u[k - 1] >= 1 and u[k] == 0:
            lo = (t[k - 1] - t[on]) / np.timedelta64(1, "m"); hi = (t[k] - t[on - 1]) / np.timedelta64(1, "m")
            dur.append(((lo + hi) / 2, lo, hi)); on = None
dur = pd.DataFrame(dur, columns=["mid", "lo", "hi"])
sim_l2 = s2[s2.charger_type == "L2"].duration_s / 60
med_obs, med_sim = dur.mid.median(), sim_l2.median()

# ------------------------------------------------------------------ figure
# Three panels carry the argument of the text: when sessions start, how long ports stay occupied, and where charging
# happens. The 10-km cells and the connection-duration distribution (earlier panels d and e) are reported in the text
# and in validation_charging.csv.
NPAN = 2      # panel (c), county totals, dropped from the paper at the author's request (set 3 to draw it again)
fig, ax = plt.subplots(1, NPAN, figsize=(DOUBLE, (0.36 if NPAN == 3 else 0.40) * DOUBLE))
hrs = np.arange(24) + 0.5
a = ax[0]
a.fill_between(hrs, 100 * day_share.quantile(0.15), 100 * day_share.quantile(0.85), color=G4, lw=0, label="Observed, 15th–85th percentile of days")
a.plot(hrs, 100 * obs_start, color=K, lw=1.2, label="Observed")
a.plot(hrs, 100 * sim_start, color=BLUE, lw=1.0, ls=(0, (4, 2)), marker="o", ms=2.5, mfc="white", label="Simulated")
a.set_xlim(0, 24); a.set_xticks(range(0, 25, 6)); a.set_xlabel("Hour of weekday"); a.set_ylabel("Share of daily plug-ins (%)")
a.set_ylim(0, 1.25 * max(100 * day_share.quantile(0.85).max(), 100 * sim_start.max()))
pfmt = lambda p: "p < 0.001" if p < 0.001 else f"p = {p:.3f}"
a.text(0.04, 0.96, f"KS D = {KS_START['D']:.3f}\n{pfmt(KS_START['p'])}", transform=a.transAxes, va="top", fontsize=7)
a = ax[1]
a.plot(hrs, 100 * obs_occ_m, color=K, lw=1.2); a.plot(hrs, 100 * sim_occ_m, color=BLUE, lw=1.0, ls=(0, (4, 2)), marker="o", ms=2.5, mfc="white")
a.set_xlim(0, 24); a.set_xticks(range(0, 25, 6)); a.set_xlabel("Hour of weekday"); a.set_ylabel("Ports with a vehicle connected (%)")
a.set_ylim(0, 1.25 * max(100 * obs_occ_m.max(), 100 * sim_occ_m.max()))
a.text(0.04, 0.96, f"KS D = {KS_OCC['D']:.3f}\n{pfmt(KS_OCC['p'])}", transform=a.transAxes, va="top", fontsize=7)
if NPAN == 3:
    a = ax[2]; x_, y_ = c.obs, c.sim
    lo = min(x_[x_ > 0].min(), y_[y_ > 0].min()) / 1.6; hi = max(x_.max(), y_.max()) * 1.6
    a.plot([lo, hi], [lo, hi], color=G2, lw=0.6, ls=":")
    KSZ = 0.25                                               # circle area in points^2 per port of the panel in the county
    a.scatter(x_.clip(lower=lo), y_.clip(lower=lo), s=np.maximum(KSZ * c.ports, 2.5), facecolors="white", edgecolors=K, linewidths=0.6)
    print("county ports:", sorted(c.ports.astype(int).tolist()))
    from matplotlib.lines import Line2D
    a.legend(handles=[Line2D([], [], ls="", marker="o", mfc="white", mec=K, mew=0.6, ms=np.sqrt(KSZ * n_), label=f"{n_:,}") for n_ in (10, 100, 300)], title="Ports in panel", title_fontsize=6.5, fontsize=6.5,
             loc="lower right", frameon=False, labelspacing=0.55, handletextpad=0.3, borderaxespad=0.2)
    a.set_xscale("log"); a.set_yscale("log"); a.set_xlim(lo, hi); a.set_ylim(lo, hi)
    a.set_xlabel("Observed plug-ins per weekday"); a.set_ylabel("Simulated sessions per day")
    a.text(0.04, 0.96, f"Counties (n = {len(c)})\nSpearman ρ = {rho_c:.2f}", transform=a.transAxes, va="top", fontsize=7)
for i, a in enumerate(ax): panel_label(a, i, x=-0.22 if NPAN == 3 else -0.13, y=1.03)
h_, l_ = ax[0].get_legend_handles_labels(); fig.legend(h_, l_, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.07), fontsize=7)
fig.tight_layout(w_pad=1.0)
save(fig, "fig_val_charging")

np.savez(Path(__file__).resolve().parent / "valsum" / 'starts.npz', hrs=hrs, obs=np.asarray(obs_start), sim=np.asarray(sim_start), q15=np.asarray(day_share.quantile(0.15)), q85=np.asarray(day_share.quantile(0.85)))
# session-start only figure (monochrome), for the case the single panel is kept
fig, a = plt.subplots(figsize=(ONEHALF, 0.5 * ONEHALF))
a.fill_between(hrs, 100 * day_share.quantile(0.15), 100 * day_share.quantile(0.85), color=G4, lw=0, label="Observed, p15–p85")
a.plot(hrs, 100 * obs_start, color=K, lw=1.2, label="Observed")
a.plot(hrs, 100 * sim_start, color=BLUE, lw=1.0, ls=(0, (4, 2)), marker="o", ms=2.5, mfc="white", label="Simulated")
a.set_xlim(0, 24); a.set_xticks(range(0, 25, 3)); a.set_xlabel("Hour of weekday"); a.set_ylabel("Share of daily plug-ins (%)")
a.legend(loc="upper right", fontsize=6.5); a.set_ylim(0, 1.3 * 100 * day_share.quantile(0.85).max())
save(fig, "fig_val_session_starts")

# ------------------------------------------------------------------ metrics
rows = [
    ("polls", n_polls, "port-status polls, all days"), ("stations_polled", n_st, "stations with >=1 poll"),
    ("weekdays_used", len(WEEKDAYS), "complete Mon-Fri, Memorial Day excluded"),
    ("events_all_raw", n_events_all, "sum of positive in-use increments, all days, any gap"),
    ("events_all_gap30", n_events_ok, "as above, consecutive polls <=30 min apart"),
    ("events_weekday_gap30", n_events_wd, "weekday events used in (a)"),
    ("sim_public_sessions_day2", len(s2), "25% sample, days 2-5"),
    ("start_r", r_s, "Pearson r, hourly share of plug-ins, obs pooled weekdays vs sim days 2-5"),
    ("start_r_ci_lo", r_s_ci[0], "bootstrap 2.5%"), ("start_r_ci_hi", r_s_ci[1], "bootstrap 97.5%"),
    ("start_tvd", tvd_s, "total-variation distance"), ("start_tvd_ci_lo", tvd_s_ci[0], ""), ("start_tvd_ci_hi", tvd_s_ci[1], ""),
    ("start_r_daytime_06_22", r_s_day, "r over hours 06-21 only"),
    ("start_r_sim3days", r_s3, "sim all seven days pooled mod 24h"), ("start_tvd_sim3days", tvd_s3, ""),
    ("occ_r_matched", r_om, "Pearson r, occupancy profile, same matched station set"), ("occ_mean_obs_matched", obs_occ_m.mean(), ""), ("occ_mean_sim_matched", sim_occ_m.mean(), ""),
    ("occ_r_shape_all", r_o, "Pearson r, normalised occupancy profile, all stations"), ("occ_tvd_shape_all", tvd_o, ""),
    ("occ_r_shape_excl_overnight_decile", r_ox, "excluding top-decile overnight-occupancy stations"), ("occ_tvd_shape_excl", tvd_ox, ""),
    ("occ_r_daytime_06_22", r_o_day, "r over hours 06-21, all stations"),
    ("occ_mean_obs", obs_occ.mean(), "mean share of ports connected, weekdays"), ("occ_mean_obs_excl", obs_occ_x.mean(), ""),
    ("occ_mean_sim", sim_occ.mean(), "mean share of public plugs connected, days 2-5, full-fleet basis (4 x sample / full AFDC plugs)"),
    ("overnight_top_decile_share", top_share_night, "share of 01-05h connected ports at top-decile stations"),
    ("stations_matched", len(m), "ChargePoint stations with a simulated charger within 100 m"),
    ("counties", len(c), "counties with >=3 matched stations"),
    ("county_spearman", rho_c, "county totals: obs plug-ins/weekday vs sim full-fleet sessions/day (3-day mean), matched stations"),
    ("county_spearman_p", p_c, ""), ("county_log_pearson", r_c_share, "Pearson r of log county totals"),
    ("county_spearman_per_port", rho_c_pp, "same, divided by ports (CP) and full AFDC plugs (sim)"),
    ("grid10km_cells", len(gc), "10-km cells with >=2 matched stations"), ("grid10km_spearman", rho_g, ""), ("grid10km_spearman_p", p_g, ""),
    ("station_spearman", rho_st, "station totals"), ("station_spearman_p", p_st, ""),
    ("level_obs_ppd", lvl_obs, "plug-ins per port per weekday, matched stations"),
    ("level_sim_ppd", lvl_sim, "full-fleet sim starts per full AFDC plug, same stations"),
    ("dur_n_obs", len(dur), "0->1->0 sequences at 1-port stations"), ("dur_median_obs_min", med_obs, "interval midpoint"),
    ("dur_median_obs_lo_min", dur.lo.median(), "lower bound"), ("dur_median_obs_hi_min", dur.hi.median(), "upper bound"),
    ("dur_median_sim_l2_min", med_sim, "public L2 plug-in duration, day 2"),
    ("dur_share_obs_over_4h", (dur.mid > 240).mean(), ""), ("dur_share_sim_over_4h", (sim_l2 > 240).mean(), ""),
]
out = pd.DataFrame(rows, columns=["metric", "value", "definition"])
out["value"] = out.value.astype(float).round(4)
out.to_csv(HERE / "validation_charging.csv", index=False)
print(out.to_string(index=False))
print("weekdays:", WEEKDAYS)
print("peak hours obs/sim:", obs_start.idxmax(), sim_start.idxmax())
print(c.round(3).to_string())
