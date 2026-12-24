#!/usr/bin/env python3
"""Who avoids each instrument, by vehicle model: the analysis of response_groups.py with the assigned make and model as
the grouping. Same bases, reference runs, rates and measure (sum of the base over the group in the scenario run / sum in
its reference run - 1, every owner counted), read from week_out/response_groups_agents.parquet.
Models: those assigned to at least 2% of owners (battery-electric) or 1.5% (plug-in hybrid), as in saving_groups.py; the
rest of each powertrain is one row. Vehicle model is assigned independently of the owner's attributes within a powertrain,
so differences between models come from the vehicle (battery, consumption, charging power, hybrid gasoline cost).
Test: 95% bootstrap interval over owners of the model against the other owners of the same powertrain, same run.
 -> week_out/response_models.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from response_groups import FAM
from archetype_names import NAMES
RNG = np.random.default_rng(4711); NB = 400; MIN_SHARE = {"BEV": 0.02, "PHEV": 0.015}
A = pd.read_parquet(OUT / "response_groups_agents.parquet")
per = pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person", "evType", "evModel"]).set_index("person").reindex(A.index)
drove = pd.read_csv(OUT / "advantage_per_agent.csv").set_index("person").miles.reindex(A.index) > 0; share = per.evModel[drove].value_counts(normalize=True)
rows = []
for pt, lab in (("BEV", "Battery-electric"), ("PHEV", "Plug-in hybrid")):
    P = (per.evType == pt).to_numpy(); mods = [m for m in share.index if share[m] >= MIN_SHARE[pt] and (per.evType[per.evModel == m] == pt).all()]
    groups = [(NAMES[m], (per.evModel == m).to_numpy()) for m in mods] + [(f"Other {lab.lower()} models", P & ~per.evModel.isin(mods).to_numpy())]
    for key, flab, base, ref, runs in FAM:
        b = A[f"b_{key}"].to_numpy()
        for g, m in groups:
            if b[m].sum() < 0.005 * b.sum(): continue                          # the group holds under 0.5% of the base: no estimate
            o = P & ~m; W = RNG.poisson(1.0, (NB, int(m.sum()))).astype(np.float32); Wo = RNG.poisson(1.0, (NB, int(o.sum()))).astype(np.float32)
            for rate, run in runs:
                a = A[f"a_{key}_{run}"].to_numpy(); e = a[m].sum() / b[m].sum() - 1; r = (W @ a[m]) / (W @ b[m]) - 1; eo = a[o].sum() / b[o].sum() - 1; ro = (Wo @ a[o]) / (Wo @ b[o]) - 1
                rows.append(dict(instrument=key, label=flab, base=base, rate=rate, run=run, dimension=f"Model, {lab}", group=g, owners=int(m.sum()) * SAMPLE, share_of_base=b[m].sum() / b.sum(),
                                 change_pct=100 * e, lo=100 * np.percentile(r, 2.5), hi=100 * np.percentile(r, 97.5), minus_rest_pp=100 * (e - eo), minus_rest_lo=100 * np.percentile(r - ro, 2.5), minus_rest_hi=100 * np.percentile(r - ro, 97.5)))
R = pd.DataFrame(rows); R.round(4).to_csv(OUT / "response_models.csv", index=False)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 400); R["col"] = R.instrument + " " + R.rate.astype(str); cols = list(dict.fromkeys(R.col))
print(R.pivot_table(index=["dimension", "group"], columns="col", values="change_pct", sort=False)[cols].round(1).to_string())
R["star"] = (R.minus_rest_lo > 0) | (R.minus_rest_hi < 0); print(R.groupby("instrument").agg(cells=("star", "size"), marked=("star", "sum"), largest_gap_pp=("minus_rest_pp", lambda x: x.abs().max())).round(1).to_string())
