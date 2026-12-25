#!/usr/bin/env python3
"""Trip-generation validation on HELD-OUT persons, monochrome (val2_trips).

The production trip model (fully categorical discretised-magnitude CVAE, trip_disc_cvae.pt) is conditioned
on the recorded attributes of every travelling person in the survey TEST split, which the model never saw,
and K day-plans are drawn per person. The generated days are compared with those persons' own recorded
days. Both sides carry the person weight (wtperfin; generated days 1/K each), so the comparison isolates
the conditional generator: same people, same attributes, recorded vs generated travel.

Persons with no trips (12% of test persons) are excluded on both sides: the chain-length head generates
1-12 trips, and non-travel is not used downstream (every simulated EV owner has a plan).

Also recomputes, for the record, the three TVDs quoted earlier (0.046 / 0.036 / 0.063), which compare
simulated EV plans (15% of agents, straight-line x 1.25 detour) with all weighted survey auto-driver trips
(make_trip_panel.py). Those are not held-out tests; the held-out values replace them.
"""
import os
import sys, gzip, re, json
from pathlib import Path
import numpy as np, pandas as pd
import torch, torch.nn.functional as F
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ep_style import *

REPO = Path(os.environ.get("URBANEV_ROOT", "/home/tomal/Documents/UrbanEV_Final_TRB/UrbanEV_Final_TRB"))
sys.path.insert(0, str(REPO / "pipeline"))
from src.encoders import DataCodec
from src.cvae import MixedCVAE
from src.trips import COND_CAT, COND_NUM
from src import tripdisc

H = Path(__file__).resolve().parent
INT = REPO / "pipeline/data/interim"; CK = REPO / "pipeline/checkpoints"
DEV = "cuda" if torch.cuda.is_available() else "cpu"
NDRAW = 10; MI_KM = 1.609344
torch.manual_seed(4711); rng = np.random.default_rng(4711)

sp = pd.read_parquet(INT / "survey_person.parquet"); sh = pd.read_parquet(INT / "survey_hh.parquet")
st = pd.read_parquet(INT / "survey_trip.parquet")
P = sp.merge(sh.drop(columns=["split"]), on="household_id", how="left")
P = P[(P.split == "test") & (P.n_trips > 0)].copy()
T = st[st.person_id.isin(P.person_id)].sort_values(["person_id", "tripno"]).copy()
P = P[P.person_id.isin(T.person_id)].reset_index(drop=True)
print(f"held-out travelling persons {len(P):,}, recorded trips {len(T):,}")

# ---------------------------------------------------------------- generate
ck = torch.load(CK / "trip_disc_cvae.pt", map_location=DEV, weights_only=False)
model = MixedCVAE(ck["cat_cards"], ck["num_fields"], ck["latent"], ck["hidden"], ck["cond_dim"], dropout=ck.get("dropout", 0.0))
model.load_state_dict(ck["state_dict"]); model.to(DEV).eval()
tcodec = DataCodec.load(CK / "trip_disc_codec.json"); ccodec = DataCodec.load(CK / "cond_codec.json")
edges = json.load(open(CK / "mag_edges.json"))
C = P.copy()
for c in COND_CAT:
    n = pd.to_numeric(C[c], errors="coerce")
    C[c] = n.round().astype("Int64").astype(str) if n.notna().mean() > 0.9 else C[c].astype(str)
C["age"] = pd.to_numeric(C.age, errors="coerce").fillna(0)
C = C.loc[C.index.repeat(NDRAW)].reset_index(drop=True)
idx = ccodec.encode(C, device=DEV)
cond = torch.cat([F.one_hot(idx[f], ccodec.cardinalities()[f]).float() for f in COND_CAT] + [idx[f].unsqueeze(-1) for f in COND_NUM], dim=-1)
def pad_idx(field, v):
    c = tcodec.cats.get(field, []); return [c.index(v)] if v in c else []
forbid = {}
for j in range(tripdisc.K_MAX):
    forbid[f"mode_{j}"] = pad_idx(f"mode_{j}", "0"); forbid[f"act_{j}"] = pad_idx(f"act_{j}", "0")
    forbid[f"depb_{j}"] = pad_idx(f"depb_{j}", "-1")
    for mg in ("logdistb", "travelb"): forbid[f"{mg}_{j}"] = pad_idx(f"{mg}_{j}", "-1")
with torch.no_grad():
    s = model.sample(len(C), cond=cond, device=DEV, forbid=forbid)
dec = {f: tcodec.decode_cat(f, s[f]) for f in tripdisc.SLOT_CAT}
G = []
for i in range(len(C)):
    for j, c in enumerate(tripdisc.repair_disc(dec, i, edges, rng)):
        G.append((C.person_id.iat[i], i, j, int(c["activity"]), int(c["mode"]), c["distance"], c["dep_min"]))
G = pd.DataFrame(G, columns=["person_id", "draw", "tripno", "d_activity", "travel_mode", "distance", "dep_min"])
W = P.set_index("person_id").wtperfin
G["w"] = G.person_id.map(W) / NDRAW
T["w"] = T.person_id.map(W)

# ---------------------------------------------------------------- helpers
def hist(v, w, e):
    h, _ = np.histogram(np.clip(v, e[0], e[-1] - 1e-9), e, weights=w); return h / h.sum()
def tvd(p, q): return 0.5 * np.abs(p - q).sum()
def share(cat, w, order):
    s = pd.Series(w).groupby(pd.Series(cat).values).sum(); s = s / s.sum(); return s.reindex(order, fill_value=0).to_numpy()
ACT = {1: "Home", 2: "Work", 4: "School", 5: "Shop", 6: "Meal", 7: "Meal", 16: "Escort", 8: "Errand", 9: "Errand", 10: "Errand",
       11: "Social/rec.", 12: "Social/rec.", 13: "Social/rec.", 14: "Social/rec.", 15: "Social/rec."}
ACT_ORD = ["Home", "Work", "School", "Shop", "Meal", "Escort", "Errand", "Social/rec.", "Other"]
ABBR = {"Home": "H", "Work": "W", "School": "S", "Shop": "Sh", "Meal": "M", "Escort": "E", "Errand": "R", "Social/rec.": "L", "Other": "O"}
MODE = {4: "Car driver", 5: "Car passenger", 1: "Walk/bike", 2: "Walk/bike", 7: "Transit", 8: "Transit", 6: "School bus"}
MODE_ORD = ["Car driver", "Car passenger", "Walk/bike", "Transit", "School bus", "Other"]
for d in (T, G):
    d["act"] = d.d_activity.map(ACT).fillna("Other"); d["mode"] = d.travel_mode.map(MODE).fillna("Other")
    d["km"] = d.distance * MI_KM; d["hr"] = (d.dep_min // 60).clip(0, 23)
key_T, key_G = "person_id", ["person_id", "draw"]
dayT = T.groupby(key_T).agg(km=("km", "sum"), n=("km", "size"), w=("w", "first"),
                             pat=("act", lambda a: "H-" + "-".join(ABBR[x] for x in a)))
dayG = G.groupby(key_G).agg(km=("km", "sum"), n=("km", "size"), w=("w", "first"),
                             pat=("act", lambda a: "H-" + "-".join(ABBR[x] for x in a)))
rows = []
# Two-sample Kolmogorov-Smirnov test on daily distance per person: the recorded days of the held-out persons against the
# generated days of the same persons (all draws; and one draw per person, equal sample sizes). Unweighted, as the test assumes;
# the weighted D (largest gap between the survey-weighted cumulative distributions) is saved beside it.
from scipy.stats import ks_2samp
def wks(a, wa, b, wb):
    x = np.sort(np.unique(np.r_[a, b])); Fa = np.searchsorted(np.sort(a), x, side="right"); ia, ib = np.argsort(a), np.argsort(b)
    ca = np.cumsum(np.asarray(wa)[ia]) / np.sum(wa); cb = np.cumsum(np.asarray(wb)[ib]) / np.sum(wb)
    Fa = np.r_[0, ca][np.searchsorted(np.asarray(a)[ia], x, side="right")]; Fb = np.r_[0, cb][np.searchsorted(np.asarray(b)[ib], x, side="right")]; return float(np.abs(Fa - Fb).max())
_g1 = dayG[dayG.index.get_level_values("draw") % NDRAW == 0]
_ka, _k1 = ks_2samp(dayT.km.to_numpy(), dayG.km.to_numpy()), ks_2samp(dayT.km.to_numpy(), _g1.km.to_numpy())
KS = dict(n_recorded=len(dayT), n_generated=len(dayG), D_all=_ka.statistic, p_all=_ka.pvalue, n_generated_one=len(_g1), D_one=_k1.statistic, p_one=_k1.pvalue,
          D_weighted=wks(dayT.km.to_numpy(), dayT.w.to_numpy(), dayG.km.to_numpy(), dayG.w.to_numpy()), mean_recorded_km=float(np.average(dayT.km, weights=dayT.w)), mean_generated_km=float(np.average(dayG.km, weights=dayG.w)))
pd.DataFrame([KS]).to_csv(Path(__file__).resolve().parent / "validation_ks_daily_distance.csv", index=False); print("KS daily distance:", {k: (round(v, 5) if isinstance(v, float) else v) for k, v in KS.items()})
np.savez(Path(__file__).resolve().parent / "valsum" / "daily_distance_raw.npz", km_recorded=dayT.km.to_numpy(), w_recorded=dayT.w.to_numpy(), km_generated=dayG.km.to_numpy(), w_generated=dayG.w.to_numpy())
# Figure: (a) daily vehicle distance per driver, the vehicle-miles (VMT) test, (b) daily distance per person, all modes,
# (c) departure hour, (d) trips per day, (e) purpose, (f) mode. Trip distance and the activity-pattern panel are no longer
# drawn (author's request); their statistics are still written to the csv.
# Ordered quantities are compared by the two-sample Kolmogorov-Smirnov test (unweighted samples, as the test assumes); the
# same test between recorded travel of training and of test persons is the benchmark. Departure time in 15-minute bands,
# the resolution of the generator. Counts and categorical quantities (trips per day, purpose, mode) keep the total-variation distance.
def ks2(a, b): r_ = ks_2samp(np.asarray(a, float), np.asarray(b, float)); return float(r_.statistic), float(r_.pvalue)
Tv, Gv = T[T["mode"] == "Car driver"], G[G["mode"] == "Car driver"]                      # vehicle travel: trips driven by the person
dayTv = Tv.groupby(key_T).agg(km=("km", "sum"), w=("w", "first")); dayGv = Gv.groupby(key_G).agg(km=("km", "sum"), w=("w", "first"))
KSQ = {"daily vehicle distance": ks2(dayTv.km, dayGv.km), "daily distance": ks2(dayT.km, dayG.km), "departure time": ks2(T.dep_min // 15, G.dep_min // 15), "trip distance": ks2(T.km, G.km), "trips per day": ks2(dayT.n, dayG.n)}
KSN = {"daily vehicle distance": (len(dayTv), len(dayGv)), "daily distance": (len(dayT), len(dayG)), "departure time": (len(T), len(G)), "trip distance": (len(T), len(G)), "trips per day": (len(dayT), len(dayG))}
kslab = lambda k: f"KS D = {KSQ[k][0]:.3f}, " + ("p < 0.001" if KSQ[k][1] < 0.001 else f"p = {KSQ[k][1]:.2f}")
VMT = dict(share_days_driving_recorded=float(dayTv.w.sum() / dayT.w.sum()), share_days_driving_generated=float(dayGv.w.sum() / dayG.w.sum()),
           mean_km_recorded=float(np.average(dayTv.km, weights=dayTv.w)), mean_km_generated=float(np.average(dayGv.km, weights=dayGv.w)),
           median_km_recorded=float(dayTv.km.median()), median_km_generated=float(dayGv.km.median()),
           under_13km_recorded=float((dayTv.km < 12.7).mean()), under_13km_generated=float((dayGv.km < 12.7).mean()), over_161km_recorded=float((dayTv.km > 160.9).mean()), over_161km_generated=float((dayGv.km > 160.9).mean()))
wsh = lambda d, m: float(d.w[m].sum() / d.w.sum())
VMT.update(w_under_13km_recorded=wsh(dayTv, dayTv.km < 12.7), w_under_13km_generated=wsh(dayGv, dayGv.km < 12.7), w_over_161km_recorded=wsh(dayTv, dayTv.km > 160.9), w_over_161km_generated=wsh(dayGv, dayGv.km > 160.9),
           w_over_80km_recorded=wsh(dayTv, dayTv.km > 80.5), w_over_80km_generated=wsh(dayGv, dayGv.km > 80.5), unweighted_share_days_driving_recorded=len(dayTv) / len(dayT), unweighted_share_days_driving_generated=len(dayGv) / len(dayG),
           unweighted_mean_km_recorded=float(dayTv.km.mean()), unweighted_mean_km_generated=float(dayGv.km.mean()))
pd.DataFrame([VMT]).to_csv(Path(__file__).resolve().parent / "validation_vmt.csv", index=False)
print("VMTSTATS", {k: round(v, 4) for k, v in VMT.items()})

fig = plt.figure(figsize=(DOUBLE, 0.90 * DOUBLE)); gs = fig.add_gridspec(3, 2, height_ratios=[1.2, 1.0, 1.0])
axs = [fig.add_subplot(gs[i, j]) for i in range(3) for j in range(2)]
_f0, _a0 = plt.subplots()

def hpanel(ax, e, vT, wT, vG, wG, xl, name, pct=False):
    hT, hG = hist(vT, wT, e), hist(vG, wG, e)
    width = np.diff(e); sc = 100.0 if pct else 1.0 / width
    ax.bar(e[:-1], hT * sc, width, align="edge", color=G4, edgecolor=G3, lw=0.2, label="Recorded (held-out persons)")
    ax.step(e, np.r_[hG * sc, (hG * sc)[-1]], where="post", color=BLUE, lw=1.0, label="Generated (same persons)")
    t = tvd(hT, hG); ax.set_title(f"TVD {t:.3f}", loc="right", fontsize=7, pad=2)
    np.savez(Path(__file__).resolve().parent / "valsum" / f"trip_{name.split(' (')[0].replace(' ', '_')}.npz", e=e, hT=hT, hG=hG, tvd=t)
    ax.set_xlabel(xl); ax.set_xlim(e[0], e[-1]); rows.append(dict(panel=name, tvd=t, basis="held-out test persons"))
    if not pct: ax.set_yticks([]); ax.spines["left"].set_visible(False)

hpanel(_a0, np.linspace(0, 80, 41), T.km, T.w, G.km, G.w, "Trip distance (km)", "trip distance (km, 0-80)"); plt.close(_f0)
E200 = np.linspace(0, 200, 41)                                                     # 5-km bins; the last bin holds everything beyond the axis
hpanel(axs[0], E200, dayTv.km, dayTv.w, dayGv.km, dayGv.w, "Daily vehicle distance per driver (km)", "daily vehicle distance (km, 0-200)", pct=True)
hpanel(axs[1], E200, dayT.km, dayT.w, dayG.km, dayG.w, "Daily distance per person, all modes (km)", "daily distance (km, 0-200)", pct=True)
for a_, key_ in ((axs[0], "daily vehicle distance"), (axs[1], "daily distance")):
    a_.set_title("", loc="right"); a_.set_xticks(range(0, 201, 25)); a_.set_xticklabels([str(t) for t in range(0, 200, 25)] + ["200+"]); a_.set_ylabel("Share of days (%)")
    a_.set_title(kslab(key_), loc="right", fontsize=7, pad=2)
hpanel(axs[2], np.arange(0, 25), T.hr, T.w, G.hr, G.w, "Departure hour", "departure hour", pct=True); axs[2].set_xticks(range(0, 25, 3)); axs[2].set_ylabel("Share of trips (%)")
axs[2].set_title(kslab("departure time"), loc="right", fontsize=7, pad=2); axs[2].yaxis.set_major_locator(plt.MaxNLocator(integer=True))

# (d) trips per person
e = np.arange(1, 14)
hT, hG = hist(dayT.n, dayT.w, e), hist(dayG.n, dayG.w, e)
x = np.arange(1, 13); a = axs[3]
a.bar(x - 0.2, 100 * hT, 0.4, color=G4, edgecolor=G3, lw=0.3); a.bar(x + 0.2, 100 * hG, 0.4, color=BLUE)
a.set_xticks(range(1, 13)); a.set_xlabel("Trips per day"); a.set_ylabel("Share of days (%)")
t = tvd(hT, hG); a.set_title(f"TVD {t:.3f}", loc="right", fontsize=7, pad=2); rows.append(dict(panel="trips per person", tvd=t, basis="held-out test persons"))      # a count: total-variation distance, no Kolmogorov-Smirnov test (author's request)
rows.append(dict(panel="mean trips per person", recorded=np.average(dayT.n, weights=dayT.w), generated=np.average(dayG.n, weights=dayG.w)))
rows.append(dict(panel="mean daily km", recorded=np.average(dayT.km, weights=dayT.w), generated=np.average(dayG.km, weights=dayG.w)))
rows.append(dict(panel="mean daily vehicle km per driver", recorded=VMT["mean_km_recorded"], generated=VMT["mean_km_generated"]))

def catpanel(ax, order, cT, wT, cG, wG, name, xl):
    pT, pG = share(cT, wT, order), share(cG, wG, order)
    y = np.arange(len(order))
    ax.barh(y + 0.2, 100 * pT, 0.4, color=G4, edgecolor=G3, lw=0.3); ax.barh(y - 0.2, 100 * pG, 0.4, color=BLUE)
    ax.set_yticks(y); ax.set_yticklabels(order, fontsize=7); ax.invert_yaxis(); ax.set_xlabel(xl)
    t = tvd(pT, pG); ax.set_title(f"TVD {t:.3f}", loc="right", fontsize=7, pad=2); rows.append(dict(panel=name, tvd=t, basis="held-out test persons"))
catpanel(axs[4], ACT_ORD, T.act, T.w, G.act, G.w, "trip purpose (destination activity)", "Share of trips by purpose (%)")
catpanel(axs[5], MODE_ORD, T["mode"], T.w, G["mode"], G.w, "travel mode", "Share of trips by mode (%)")

# daily activity patterns: kept in the csv; panel not drawn
pT = dayT.groupby("pat").w.sum() / dayT.w.sum(); pG = dayG.groupby("pat").w.sum() / dayG.w.sum()
top = pT.sort_values(ascending=False).index[:10]
allp = pT.index.union(pG.index); t = tvd(pT.reindex(allp, fill_value=0).to_numpy(), pG.reindex(allp, fill_value=0).to_numpy())
rows.append(dict(panel="daily activity pattern (all patterns)", tvd=t, basis="held-out test persons",
                 top10_recorded=pT[top].sum(), top10_generated=pG.reindex(top, fill_value=0).sum()))

for i, a in enumerate(axs): panel_label(a, i, x=-0.13 if i < 4 else -0.22, y=1.02)
# one key for the whole figure, above the panels
hh = [plt.Rectangle((0, 0), 1, 1, fc=G4, ec=G3, lw=0.3), plt.Rectangle((0, 0), 1, 1, fc=BLUE, ec=BLUE, lw=0.3)]
fig.tight_layout(h_pad=1.3, w_pad=1.6, rect=(0, 0, 1, 0.965))
fig.legend(hh, ["Survey (held-out persons)", "Generated travel (same persons)"], loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.0), fontsize=7, frameon=False, handlelength=1.6, columnspacing=2.0)
save(fig, "val2_trips")

# ---------------------------------------------------------------- sampling-noise benchmark
# the same statistics for RECORDED travel of training-split persons vs recorded travel of test persons:
# what a perfect generator could at best achieve given the size of the test sample
Ptr = sp.merge(sh.drop(columns=["split"]), on="household_id", how="left")
Ptr = Ptr[(Ptr.split == "train") & (Ptr.n_trips > 0)]
B = st[st.person_id.isin(Ptr.person_id)].copy(); B["w"] = B.person_id.map(Ptr.set_index("person_id").wtperfin)
B["act"] = B.d_activity.map(ACT).fillna("Other"); B["mode"] = B.travel_mode.map(MODE).fillna("Other")
B["km"] = B.distance * MI_KM; B["hr"] = (B.dep_min // 60).clip(0, 23)
dayB = B.groupby("person_id").agg(km=("km", "sum"), n=("km", "size"), w=("w", "first"), pat=("act", lambda a: "H-" + "-".join(ABBR[x] for x in a)))
pB = dayB.groupby("pat").w.sum() / dayB.w.sum(); allb = pT.index.union(pB.index)
bm = {"trip distance (km, 0-80)": tvd(hist(T.km, T.w, np.linspace(0, 80, 41)), hist(B.km, B.w, np.linspace(0, 80, 41))),
      "departure hour": tvd(hist(T.hr, T.w, np.arange(0, 25)), hist(B.hr, B.w, np.arange(0, 25))),
      "daily distance (km, 0-200)": tvd(hist(dayT.km, dayT.w, np.linspace(0, 200, 41)), hist(dayB.km, dayB.w, np.linspace(0, 200, 41))),
      "trips per person": tvd(hist(dayT.n, dayT.w, np.arange(1, 14)), hist(dayB.n, dayB.w, np.arange(1, 14))),
      "trip purpose (destination activity)": tvd(share(T.act, T.w, ACT_ORD), share(B.act, B.w, ACT_ORD)),
      "travel mode": tvd(share(T["mode"], T.w, MODE_ORD), share(B["mode"], B.w, MODE_ORD)),
      "daily activity pattern (all patterns)": tvd(pT.reindex(allb, fill_value=0).to_numpy(), pB.reindex(allb, fill_value=0).to_numpy())}
for r in rows:
    if r.get("panel") in bm: r["tvd_benchmark_train_vs_test"] = bm[r["panel"]]
dayBv = B[B["mode"] == "Car driver"].groupby("person_id").agg(km=("km", "sum"))
KSB = {"daily vehicle distance": ks2(dayTv.km, dayBv.km), "trip distance": ks2(T.km, B.km), "departure time": ks2(T.dep_min // 15, B.dep_min // 15), "daily distance": ks2(dayT.km, dayB.km), "trips per day": ks2(dayT.n, dayB.n)}
ksout = pd.DataFrame([dict(quantity=k, D=KSQ[k][0], p=KSQ[k][1], n_recorded=KSN[k][0], n_generated=KSN[k][1], D_train_vs_test=KSB[k][0], p_train_vs_test=KSB[k][1], n_train=(len(B) if k in ("trip distance", "departure time") else len(dayBv) if k == "daily vehicle distance" else len(dayB))) for k in KSQ])
ksout.to_csv(Path(__file__).resolve().parent / "validation_ks_travel.csv", index=False); print("KSTRAVEL\n" + ksout.round(4).to_string(index=False))

# ---------------------------------------------------------------- published-basis reproduction
def published_basis():
    PLANS = REPO / "Input/population/plans_maryland_ev_2026.xml.gz"; DET = 1.25
    sv = st[(st.travel_mode == 4) & (st.distance > 0) & (st.distance < 200)].copy(); sv["dep_h"] = (sv.dep_min // 60).clip(0, 23)
    sv_day = sv.groupby("person_id").agg(vmt=("distance", "sum"), w=("wttrdfin", "first"))
    r = np.random.default_rng(11); pr = re.compile(r'<person id="([^"]+)"')
    ar = re.compile(r'<activity type="[^"]*" x="([-\d.]+)" y="([-\d.]+)"(?:[^>]*end_time="(\d+):(\d+):\d+")?')
    dists, deps, dv = [], [], {}; cur = None; pts = []; keep = False
    def flush():
        if keep and len(pts) > 1:
            xs = np.array([(p[0], p[1]) for p in pts]); d = np.sqrt(((xs[1:] - xs[:-1]) ** 2).sum(1)) / 1609.34 * DET
            m = (d > 0.05) & (d < 200); dists.extend(d[m]); dv[cur] = d[m].sum() / 3; deps.extend([p[2] for p in pts[:-1] if p[2] is not None])
    with gzip.open(PLANS, "rt") as fh:
        for ln in fh:
            mp = pr.search(ln)
            if mp:
                flush(); cur = mp.group(1); keep = r.random() < 0.15; pts = []
            elif keep:
                ma = ar.search(ln)
                if ma: pts.append((float(ma.group(1)), float(ma.group(2)), int(ma.group(3)) % 24 if ma.group(3) else None))
    flush()
    def tb(a, wa, b, e):
        ha, _ = np.histogram(a, e, weights=wa); hb, _ = np.histogram(b, e); return 0.5 * np.abs(ha / ha.sum() - hb / hb.sum()).sum()
    return (tb(sv.distance.clip(0, 60), sv.wttrdfin, np.clip(dists, 0, 60), np.linspace(0, 60, 41)),
            tb(sv.dep_h, sv.wttrdfin, np.array(deps), np.arange(0, 25)),
            tb(sv_day.vmt.clip(0, 120), sv_day.w, np.clip(list(dv.values()), 0, 120), np.linspace(0, 120, 41)))
pb = published_basis()
for nm, v in zip(["trip distance (published basis)", "departure hour (published basis)", "daily VMT (published basis)"], pb):
    rows.append(dict(panel=nm, tvd=v, basis="EV plans vs all survey auto-driver trips (make_trip_panel.py)"))

out = pd.DataFrame(rows).assign(block="trips")
prev = H / "validation_pop_trips.csv"
if prev.exists():
    old = pd.read_csv(prev); out = pd.concat([old[old.block != "trips"], out])
out.to_csv(prev, index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 20); pd.set_option("display.max_colwidth", 60)
print(pd.DataFrame(rows).round(3).to_string(index=False))
