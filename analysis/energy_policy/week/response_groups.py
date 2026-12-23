#!/usr/bin/env python3
"""Who avoids each instrument: the change in the taxed base of every group of owners, for every simulated rate.

Base and reference run by instrument (days 2-5, 25% sample):
  public surcharge       energy charged in planned public sessions      against ms_ref_base   10, 25, 50, 100, 200, 400 c/kWh
  residential surcharge  energy charged at home                         against ms_ref_base   3, 6, 10, 22 c/kWh
  combined surcharge     both bases, 5 c/kWh public + 2 c/kWh home      against ms_ref_base   (sw_T4)
  corridor toll          miles on the tolled corridors                  against sw_base_r     2.85, 5.7, 8.55 c/mi
  freeway charge         miles on freeways and expressways              against sw_base_r     1.5, 3.0, 4.5 c/mi
  no instrument          charging: the two reference runs against each other (ms_ref_base, sw_base_r). Tolls: days 4-5 of the
                         first attempts of the two central toll runs, when no toll was charged, against the same days of
                         sw_base_r. What two runs without an instrument differ by: the yardstick for every other column
Measure: sum of the base over the group in the scenario run / sum in its reference run - 1, every owner counted.
Tests (as in diversion_groups.py): 95% bootstrap interval over owners; the group against all other owners in the same run;
the rate against the next lower rate of the same instrument, same resampled owners (the lowest against zero); per run and
attribute a Wald test that all its groups keep the same share of their base (weighted logit, sandwich covariance).
Outputs  week_out/response_groups.csv, response_groups_block.csv, response_groups_agents.parquet"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from scipy.stats import chi2
import diversion_groups as dg
RNG = np.random.default_rng(4711); NB = 400
DIMS = ["Powertrain", "Energy at the margin", "Home charger", "Dwelling", "Income", "Home", "Miles a day"]
FAM = [("none_public", "No instrument", "public", REF, [(0, BASE)]), ("none_home", "No instrument", "home", REF, [(0, BASE)]),
       ("public", "Public surcharge", "public", REF, [(c, f"sw_pub_{c}c") for c in PUB_C]), ("home", "Residential surcharge", "home", REF, [(c, f"sw_home_{c}c") for c in HOME_C]),
       ("comb_public", "Combined surcharge", "public", REF, [(5, "sw_T4")]), ("comb_home", "Combined surcharge", "home", REF, [(2, "sw_T4")]),
       ("none_corridor", "No instrument", "corridor", BASE, [(0, "sw_T5r_h72")]), ("none_interstate", "No instrument", "interstate", BASE, [(0, "sw_T6r_h72")]),
       ("corridor", "Corridor toll", "corridor", BASE, sorted(TOLLS["corridor"].items())), ("interstate", "Freeway charge", "interstate", BASE, sorted(TOLLS["interstate"].items()))]

def agents():
    A = pd.read_parquet(OUT / "diversion_groups_agents.parquet"); cache = {}
    def venue(run):
        if run not in cache:
            s = sessions(run, cols=["person_id", "time_start_s", "time_end_s", "energy_kwh", "charger_type"]); s["kwh"] = s.energy_kwh * frac(s, *WIN)
            f = lambda m: (s[m].groupby("person_id").kwh.sum() / NWIN).reindex(A.index).fillna(0.0)
            cache[run] = dict(public=f(s.charger_type.isin(PUBX)), home=f(s.charger_type == "home"))
        return cache[run]
    X = {}
    for key, lab, base, ref, runs in FAM:
        if key.startswith("none_") and base in ("corridor", "interstate"):          # toll placebo: days 4-5 of the first attempts of the toll runs, when no toll was charged
            X[f"b_{key}"] = A[f"b45_{base}"]; X[f"a_{key}_{runs[0][1]}"] = A[f"p45_{base}"]; continue
        X[f"b_{key}"] = venue(ref)[base] if base in ("public", "home") else A[f"b_{base}"]
        for rate, run in runs: X[f"a_{key}_{run}"] = venue(run)[base] if base in ("public", "home") else A[f"a_{run}"]
    A = pd.concat([A[DIMS + ["mi_day", "home_county", "income_usd", "unmet_kwh_day"]], pd.DataFrame(X)], axis=1); A.to_parquet(OUT / "response_groups_agents.parquet"); return A

def main():
    A = agents(); rows, blocks = [], []
    for key, lab, base, ref, runs in FAM:
        b = A[f"b_{key}"].to_numpy()
        for dim in ["All"] + DIMS:
            for v in (["All owners"] if dim == "All" else dg.ORDER[dim]):
                m = np.ones(len(A), bool) if dim == "All" else (A[dim] == v).to_numpy()
                if b[m].sum() < 0.005 * b.sum(): continue                      # the group holds under 0.5% of the base: no estimate
                W = RNG.poisson(1.0, (NB, int(m.sum()))).astype(np.float32); den = W @ b[m]; Wo = RNG.poisson(1.0, (NB, int((~m).sum()))).astype(np.float32) if (~m).any() else None; pe, pr = 0.0, 0.0
                for rate, run in runs:
                    a = A[f"a_{key}_{run}"].to_numpy(); e = a[m].sum() / b[m].sum() - 1; r = (W @ a[m]) / den - 1; d = r - pr
                    row = dict(instrument=key, label=lab, base=base, rate=rate, run=run, dimension=dim, group=v, owners=int(m.sum()) * SAMPLE, share_of_base=b[m].sum() / b.sum(), change_pct=100 * e, lo=100 * np.percentile(r, 2.5), hi=100 * np.percentile(r, 97.5),
                               step_pp=100 * (e - pe), step_lo=100 * np.percentile(d, 2.5), step_hi=100 * np.percentile(d, 97.5))
                    if Wo is not None:
                        o = a[~m].sum() / b[~m].sum() - 1; ro = (Wo @ a[~m]) / (Wo @ b[~m]) - 1; row.update(minus_rest_pp=100 * (e - o), minus_rest_lo=100 * np.percentile(r - ro, 2.5), minus_rest_hi=100 * np.percentile(r - ro, 97.5))
                    rows.append(row); pe, pr = e, r
        for rate, run in runs:                                                 # group against group within an attribute
            a = A[f"a_{key}_{run}"]; bb = A[f"b_{key}"]; m = ((a + bb) > 0).to_numpy(); y = (a[m] / (a[m] + bb[m])).to_numpy(); w = (a[m] + bb[m]).to_numpy()
            for dim in DIMS:
                g = A[dim][m]; lv = [v for v in dg.ORDER[dim] if w[(g == v).to_numpy()].sum() >= 0.005 * w.sum()]
                if len(lv) < 2: continue
                k = np.isin(g.to_numpy(), lv); X = np.column_stack([np.ones(k.sum())] + [(g[k] == v).to_numpy(float) for v in lv[1:]]); beta, se, V = dg.logit(X, y[k], w[k]); ix = list(range(1, len(lv)))
                Wd = float(beta[ix] @ np.linalg.solve(V[np.ix_(ix, ix)], beta[ix])); blocks.append(dict(instrument=key, rate=rate, run=run, dimension=dim, df=len(ix), wald=Wd, p=chi2.sf(Wd, len(ix))))
    R = pd.DataFrame(rows); R.round(4).to_csv(OUT / "response_groups.csv", index=False); B = pd.DataFrame(blocks); B.round(6).to_csv(OUT / "response_groups_block.csv", index=False); return R, B

if __name__ == "__main__":
    R, B = main(); pd.set_option("display.width", 260); pd.set_option("display.max_rows", 400); R["col"] = R.instrument + " " + R.rate.astype(str)
    cols = list(dict.fromkeys(R.col)); print(R.pivot_table(index=["dimension", "group"], columns="col", values="change_pct", sort=False)[cols].round(1).to_string())
    B["col"] = B.instrument + " " + B.rate.astype(str); print(B.pivot_table(index="dimension", columns="col", values="p", sort=False)[cols].round(3).to_string())
