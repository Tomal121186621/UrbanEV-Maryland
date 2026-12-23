#!/usr/bin/env python3
"""Where avoided charging goes: the change in energy by venue, by group of owner, under each charging instrument.

For every owner, energy on days 2-5 by venue in a scenario run minus the reference run (ms_ref_base): home, workplace,
planned public sessions, unplanned fast charging (battery-electric: energy bought when the battery ran short), gasoline
(plug-in hybrids: energy supplied by the engine, kWh at the wheels' electric equivalent). Summed by group, GWh a year.
Yardsticks: the reference run continued for 50 more iterations (ms_ref_base_b) and the reference run with route choice
(sw_base_r), both against ms_ref_base: what two runs without an instrument differ by.
For tolls: miles a day on tolled and untolled roads and in total, by group, against sw_base_r.
By group (the groups of response_groups.py), at one rate per instrument: the change by venue per 100 kWh of the group's
taxed base in the reference run (tolls: per 100 miles on the tolled roads), with a 95% bootstrap interval over owners.
For charging, each run is scaled to the energy the group takes on in the reference run, so the columns add up to zero.
Blocks none_* (reference run with route choice) and cont_* (reference run continued) repeat this without an instrument.
Outputs  week_out/shift_map.csv, shift_map_tolls.csv, shift_map_groups.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from extract import unmet
A = pd.read_parquet(OUT / "response_groups_agents.parquet"); D = pd.read_parquet(OUT / "diversion_groups_agents.parquet"); K = SAMPLE * 348 / 1e6   # kWh a day in the sample -> GWh a year
bev = (A.Powertrain == "Battery-electric").to_numpy(); hc = (A["Home charger"] == "Home charger").to_numpy()
GROUPS = [("All owners", np.ones(len(A), bool)), ("Battery-electric, home charger", bev & hc), ("Battery-electric, no home charger", bev & ~hc), ("Plug-in hybrid", ~bev)]
def venue(run):
    s = sessions(run, cols=["person_id", "time_start_s", "time_end_s", "energy_kwh", "charger_type"]); s["kwh"] = s.energy_kwh * frac(s, *WIN)
    f = lambda m: (s[m].groupby("person_id").kwh.sum() / NWIN).reindex(A.index).fillna(0.0).to_numpy()
    u = unmet(run); u = (u[(u.t >= WIN[0]) & (u.t < WIN[1])].groupby("person").kwh.sum() / NWIN).reindex(A.index).fillna(0.0).to_numpy()
    return dict(home=f(s.charger_type == "home"), work=f(s.charger_type == "work"), public=f(s.charger_type.isin(PUBX)), unplanned=np.where(bev, u, 0.0), gasoline=np.where(bev, 0.0, u))
RUNS_ = [("No instrument, continued", "ms_ref_base_b"), ("No instrument, route choice", BASE)] + [(f"Public +{c}c", f"sw_pub_{c}c") for c in PUB_C] + [(f"Residential +{c}c", f"sw_home_{c}c") for c in HOME_C] + [("Combined 5c + 2c", "sw_T4")]
V0 = venue(REF); rows = []
for lab, run in RUNS_:
    if not done(run): continue
    V = venue(run)
    for g, m in GROUPS:
        r = dict(scenario=lab, run=run, group=g, owners=int(m.sum()) * SAMPLE)
        for v in V0: r[f"ref_{v}"] = V0[v][m].sum() * K; r[v] = (V[v][m].sum() - V0[v][m].sum()) * K
        r["net"] = sum(r[v] for v in V0); rows.append(r)
R = pd.DataFrame(rows); R.round(3).to_csv(OUT / "shift_map.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
print(R[R.group == "All owners"][["scenario", "ref_home", "ref_work", "ref_public", "ref_unplanned", "ref_gasoline"]].head(1).round(1).to_string(index=False))
print(R[["scenario", "group", "home", "work", "public", "unplanned", "gasoline", "net"]].round(2).to_string(index=False))
# tolls: miles a day
T = []
for k, runs in TOLLS.items():
    for rate, run in sorted(runs.items()):
        for g, m in GROUPS:
            b, a, tb, ta = D[f"b_{k}"].to_numpy()[m].sum(), D[f"a_{run}"].to_numpy()[m].sum(), D.mi_day.to_numpy()[m].sum(), D[f"mi_{run}"].to_numpy()[m].sum()
            T.append(dict(instrument=k, rate=rate, run=run, group=g, tolled_ref=b * SAMPLE, tolled=(a - b) * SAMPLE, untolled=((ta - a) - (tb - b)) * SAMPLE, total=(ta - tb) * SAMPLE))
T = pd.DataFrame(T); T.round(1).to_csv(OUT / "shift_map_tolls.csv", index=False); print(T[T.group == "All owners"].round(0).to_string(index=False))

# ---- by group, per 100 units of the group's taxed base
import diversion_groups as dg
RNG = np.random.default_rng(4711); NB = 400; DIMS = ["Energy at the margin", "Dwelling", "Income", "Home", "Miles a day"]
BLOCKS = [("public", "sw_pub_50c", "public", ["public", "home", "work", "unplanned", "gasoline"]), ("home", "sw_home_6c", "home", ["home", "public", "work", "unplanned", "gasoline"])]
out = []
def cells(block, base_arr, deltas, m, dim, g):
    b = base_arr[m]
    if b.sum() < 0.005 * base_arr.sum(): return
    W = RNG.poisson(1.0, (NB, int(m.sum()))).astype(np.float32); den = W @ b
    for col, d in deltas.items():
        x = d[m]; r = 100 * (W @ x) / den; out.append(dict(block=block, column=col, dimension=dim, group=g, value=100 * x.sum() / b.sum(), lo=np.percentile(r, 2.5), hi=np.percentile(r, 97.5)))
# Charging: each run is first scaled so that the group takes on the same energy in the window as in the reference run
# (all venues plus the energy hybrids take from gasoline). Travel is the same in both runs, so the energy used is too; the
# energy charged inside days 2-5 still differs by 1-2% between any two runs, because charging is put off or brought
# forward across the ends of the window. Unscaled, that difference lands on the largest venue: per 100 kWh of public
# charging it is -23 to -64 for the home charging of battery-electric owners with a home charger between two runs with no
# instrument, against a shift of +71 at 50 cents. Scaled, the columns add up to zero and the same comparison gives +1.
def closed(block, run, base, cols, m, dim, g):
    V = VV[run]; b = V0[base][m]
    if b.sum() < 0.005 * V0[base].sum(): return
    t0 = sum(V0[v][m] for v in V0); t1 = sum(V[v][m] for v in V0); W = RNG.poisson(1.0, (NB, int(m.sum()))).astype(np.float32); den = W @ b; kb = (W @ t0) / (W @ t1); k = t0.sum() / t1.sum()
    for col in cols:
        x0, x1 = V0[col][m], V[col][m]; r = 100 * (kb * (W @ x1) - W @ x0) / den
        out.append(dict(block=block, column=col, dimension=dim, group=g, value=100 * (k * x1.sum() - x0.sum()) / b.sum(), lo=np.percentile(r, 2.5), hi=np.percentile(r, 97.5), unscaled=100 * (x1.sum() - x0.sum()) / b.sum(), window_total_pct=100 * (1 / k - 1)))
VV = {}
for block, run, base, cols in BLOCKS + [("none_public", BASE, "public", BLOCKS[0][3]), ("none_home", BASE, "home", BLOCKS[1][3]), ("cont_public", "ms_ref_base_b", "public", BLOCKS[0][3]), ("cont_home", "ms_ref_base_b", "home", BLOCKS[1][3])]:
    if run not in VV: VV[run] = venue(run)
    closed(block, run, base, cols, np.ones(len(A), bool), "All", "All owners")
    for dim in DIMS:
        for g in dg.ORDER[dim]: closed(block, run, base, cols, (A[dim] == g).to_numpy(), dim, g)
Dx = D.reindex(A.index)
for k, run in (("corridor", "sw_T5r"), ("interstate", "sw_T6r")):
    b = Dx[f"b_{k}"].to_numpy(); a = Dx[f"a_{run}"].to_numpy(); tb = Dx.mi_day.to_numpy(); ta = Dx[f"mi_{run}"].to_numpy()
    deltas = {"tolled": a - b, "untolled": (ta - a) - (tb - b), "all": ta - tb}
    cells(k, b, deltas, np.ones(len(A), bool), "All", "All owners")
    for dim in DIMS:
        for g in dg.ORDER[dim]: cells(k, b, deltas, (A[dim] == g).to_numpy(), dim, g)
G = pd.DataFrame(out); G.round(3).to_csv(OUT / "shift_map_groups.csv", index=False)
G["sig"] = (G.lo > 0) | (G.hi < 0); G["cell"] = G.value.round(0).astype(int).astype(str) + np.where(G.sig, "", "?"); G["col"] = G.block + ":" + G.column
print(G.pivot_table(index=["dimension", "group"], columns="col", values="cell", aggfunc="first", sort=False)[list(dict.fromkeys(G.col))].to_string())
