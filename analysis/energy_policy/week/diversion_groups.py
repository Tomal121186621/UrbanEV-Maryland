#!/usr/bin/env python3
"""Who diverts under a road toll, by group of owner, for every toll run.

Six toll runs, each against the no-toll reference with route choice (sw_base_r): the corridor toll at 2.85, 5.7 and
8.55 c/mi (sw_T5lo, sw_T5r, sw_T5hi) and the freeway charge at 1.5, 3.0 and 4.5 c/mi (sw_T6lo, sw_T6r, sw_T6hi).
Days 2-5 of the final iteration, 25% sample. Per-owner miles on the tolled links come from diversion_detail.py
(week_out/raw/divagent_<run>.csv).

Measure. For a group of owners, the change in the miles they drive on the tolled links: sum over the group in the toll
run / sum over the group in the reference run - 1. Every owner is counted, also those who do not use the tolled roads in
the reference run, so the measure is not affected by selecting users on the outcome. Interval: 95% bootstrap over owners.
Noise benchmark: the first attempts of the central runs (sw_T5r_h72, sw_T6r_h72) charged no toll on days 4-5; days 4-5 of
those runs against days 4-5 of the reference run give the change a group shows between two runs without a toll.

Adjusted differences. One owner's tolled miles in the two runs, a (toll) and b (reference): the share a / (a + b) is
modelled by a logit with weight a + b (the conditional form of a Poisson model with an owner effect), so a coefficient is
the log of the ratio of a group's retained tolled mileage to the reference group's, the other attributes held equal.
Standard errors: sandwich, by owner.

Outputs  week_out/diversion_groups.csv            change by group and run, interval, placebo
         week_out/diversion_groups_adjusted.csv   adjusted differences by run and pooled over the three rates of an instrument
         week_out/diversion_groups_joint.csv      joint Wald test of each attribute in the pooled models
         week_out/diversion_groups_block.csv      per run and attribute: Wald test that its groups divert alike
         week_out/diversion_groups_mechanism.csv  executed against held plans, miles saved per tolled mile avoided, score per extra mile
         week_out/raw/divplans_<run>.csv          every plan held at the end of a run (cache)
         week_out/diversion_groups_agents.parquet per owner: attributes and tolled miles a day in every run"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from scipy.stats import norm, chi2
RAW = OUT / "raw"; MI = 1609.344; RNG = np.random.default_rng(4711); NB = 400
RUNS6 = [(k, rate, run) for k, d in TOLLS.items() for rate, run in sorted(d.items())]
COL = {"corridor": ("mi_cor", "n_cor"), "interstate": ("mi_int", "n_int")}
CORE = {24510, 24031, 24033}; SUB = {24003, 24005, 24027, 24021, 24025, 24013, 24017}

def agents():
    T = pd.read_csv(OUT / "tax_per_agent.csv").set_index("person")
    A = pd.DataFrame(index=T.index)
    A["Powertrain"] = T.ev_type.map({"BEV": "Battery-electric", "PHEV": "Plug-in hybrid"})
    A["Dwelling"] = T.home_type.map({1: "Detached house", 2: "Attached house", 3: "Apartment"}).fillna("Other")
    A["Home charger"] = np.where(T.home_charger, "Home charger", "No home charger")
    A["Income"] = np.where(T.income_usd < 50000, "Under $50,000", T.income_usd.map({62500.0: "$50-75,000", 87500.0: "$75-100,000", 125000.0: "$100-150,000", 200000.0: "$150,000 or more"}))
    A["Home"] = np.where(T.home_county.isin(CORE), "Metropolitan core", np.where(T.home_county.isin(SUB), "Suburban", "Rural, small-town"))
    A["home_county"] = T.home_county; A["income_usd"] = T.income_usd
    d = lambda r: pd.read_csv(RAW / f"divagent_{r}.csv")
    mean = lambda x, c, days=None: ((x if days is None else x[x.day.isin(days)]).groupby("person")[c].sum() / (NWIN if days is None else len(days))).reindex(A.index).fillna(0.0)
    ref = d(BASE); A["mi_day"] = mean(ref, "mi_all")
    for k, (c, n) in COL.items():
        A[f"b_{k}"] = mean(ref, c); A[f"stretch_{k}"] = (A[f"b_{k}"] / mean(ref, n).clip(lower=1e-9)).where(A[f"b_{k}"] > 0)
        A[f"b45_{k}"] = mean(ref, c, (3, 4))
    for k, rate, run in RUNS6:
        x = d(run); A[f"a_{run}"] = mean(x, COL[k][0]); A[f"mi_{run}"] = mean(x, "mi_all")
        p = RAW / f"divagent_{run}_h72.csv"
        if p.exists(): A[f"p45_{k}"] = mean(d(run + "_h72"), COL[k][0], (3, 4))
    # energy bought at the margin in the reference run: gasoline (hybrids whose battery ran out on days 2-5), unplanned fast charging (battery-electric)
    u = pd.read_csv(RAW / f"unmet_{BASE}.csv", header=None, names=["t", "person", "kwh"]); u = u[(u.t >= WIN[0]) & (u.t < WIN[1])].groupby("person").kwh.sum().reindex(A.index).fillna(0.0) / NWIN
    A["unmet_kwh_day"] = u; bev = A.Powertrain == "Battery-electric"; hc = A["Home charger"] == "Home charger"
    A["Energy at the margin"] = np.select([bev & hc, bev & ~hc, ~bev & (u < 0.05)], ["Battery-electric, home charger", "Battery-electric, no home charger", "Hybrid, electric only"], "Hybrid, uses gasoline")
    A["Miles a day"] = pd.cut(A.mi_day, [-1, 20, 40, 80, 1e9], labels=["Under 20 miles a day", "20-40", "40-80", "80 or more"]).astype(str)
    for k in COL: A[f"Stretch_{k}"] = pd.cut(A[f"stretch_{k}"], [0, 2, 5, 10, 1e9], labels=["Tolled stretch under 2 miles", "2-5 miles", "5-10 miles", "10 miles or more"]).astype(str)
    A.to_parquet(OUT / "diversion_groups_agents.parquet"); return A

DIMS = ["Powertrain", "Energy at the margin", "Home charger", "Dwelling", "Income", "Home", "Miles a day", "Stretch"]
ORDER = {"Powertrain": ["Battery-electric", "Plug-in hybrid"], "Energy at the margin": ["Battery-electric, home charger", "Battery-electric, no home charger", "Hybrid, electric only", "Hybrid, uses gasoline"],
         "Home charger": ["Home charger", "No home charger"], "Dwelling": ["Detached house", "Attached house", "Apartment"],
         "Income": ["Under $50,000", "$50-75,000", "$75-100,000", "$100-150,000", "$150,000 or more"], "Home": ["Metropolitan core", "Suburban", "Rural, small-town"],
         "Miles a day": ["Under 20 miles a day", "20-40", "40-80", "80 or more"], "Stretch": ["Tolled stretch under 2 miles", "2-5 miles", "5-10 miles", "10 miles or more"]}

def change(a, b, w=None):
    """Change in summed miles, with a bootstrap interval over owners (Poisson weights)."""
    est = a.sum() / b.sum() - 1; W = RNG.poisson(1.0, (NB, len(a))).astype(np.float32); r = (W @ a) / (W @ b) - 1
    return est, np.percentile(r, 2.5), np.percentile(r, 97.5), r

def table(A):
    rows = []
    for k, rate, run in RUNS6:
        b, a = A[f"b_{k}"].to_numpy(), A[f"a_{run}"].to_numpy(); allr = change(a, b)
        rows.append(dict(instrument=k, rate_c=rate, run=run, dimension="All", group="All owners", owners=len(A) * SAMPLE, users=(b >= 1).sum() * SAMPLE, tolled_mi_day_ref=b.sum() * SAMPLE,
                         change_pct=100 * allr[0], lo=100 * allr[1], hi=100 * allr[2]))
        for dim in DIMS:
            g = A[f"Stretch_{k}"] if dim == "Stretch" else A[dim]
            for v in ORDER[dim]:
                m = (g == v).to_numpy()
                if b[m].sum() <= 0: continue
                e, lo, hi, r = change(a[m], b[m]); o, olo, ohi, ro = change(a[~m], b[~m]) if (~m).any() else (np.nan,) * 4
                row = dict(instrument=k, rate_c=rate, run=run, dimension=dim, group=v, owners=m.sum() * SAMPLE, users=(b[m] >= 1).sum() * SAMPLE, tolled_mi_day_ref=b[m].sum() * SAMPLE, share_of_tolled_miles=b[m].sum() / b.sum(),
                           change_pct=100 * e, lo=100 * lo, hi=100 * hi, minus_rest_pp=100 * (e - o), minus_rest_lo=100 * np.percentile(r - ro, 2.5), minus_rest_hi=100 * np.percentile(r - ro, 97.5))
                if f"p45_{k}" in A and run in ("sw_T5r", "sw_T6r"):
                    pb, pa = A[f"b45_{k}"].to_numpy()[m], A[f"p45_{k}"].to_numpy()[m]; pe, plo, phi, _ = change(pa, pb); row.update(placebo_pct=100 * pe, placebo_lo=100 * plo, placebo_hi=100 * phi)
                rows.append(row)
    R = pd.DataFrame(rows).merge(steps(A), on=["run", "dimension", "group"], how="left"); R.round(4).to_csv(OUT / "diversion_groups.csv", index=False); blocktests(A); return R

def steps(A):
    """Rate against rate within a group: the change in tolled miles at one rate minus the change at the next lower rate of the
    same instrument (at the lowest rate, minus zero: the reference run), with a paired bootstrap interval (the same resampled
    owners in both runs)."""
    rows = []
    for k in TOLLS:
        runs = [r for _, r in sorted(TOLLS[k].items())]; b = A[f"b_{k}"].to_numpy()
        for dim in ["All"] + DIMS:
            g = None if dim == "All" else (A[f"Stretch_{k}"] if dim == "Stretch" else A[dim])
            for v in (["All owners"] if dim == "All" else ORDER[dim]):
                m = np.ones(len(A), bool) if g is None else (g == v).to_numpy()
                if b[m].sum() <= 0: continue
                W = RNG.poisson(1.0, (NB, int(m.sum()))).astype(np.float32); den = W @ b[m]; prev_e, prev_r = 0.0, 0.0
                for run in runs:
                    a = A[f"a_{run}"].to_numpy()[m]; e = a.sum() / b[m].sum() - 1; r = (W @ a) / den - 1; d = r - prev_r
                    rows.append(dict(run=run, dimension=dim, group=v, step_pp=100 * (e - prev_e), step_lo=100 * np.percentile(d, 2.5), step_hi=100 * np.percentile(d, 97.5))); prev_e, prev_r = e, r
    return pd.DataFrame(rows)

def blocktests(A):
    """Group against group within an attribute, per run: Wald test that every group of the attribute retains the same share of
    its tolled mileage (weighted logit with the attribute's groups only, sandwich covariance)."""
    rows = []
    for k, rate, run in RUNS6:
        b, a = A[f"b_{k}"], A[f"a_{run}"]; m = ((a + b) > 0).to_numpy(); y = (a[m] / (a[m] + b[m])).to_numpy(); w = (a[m] + b[m]).to_numpy()
        for dim in DIMS:
            g = (A[f"Stretch_{k}"] if dim == "Stretch" else A[dim])[m]; lv = [v for v in ORDER[dim] if (g == v).any()]
            X = np.column_stack([np.ones(m.sum())] + [(g == v).to_numpy(float) for v in lv[1:]]); beta, se, V = logit(X, y, w); ix = list(range(1, len(lv)))
            Wd = float(beta[ix] @ np.linalg.solve(V[np.ix_(ix, ix)], beta[ix])); rows.append(dict(instrument=k, rate_c=rate, run=run, dimension=dim, df=len(ix), wald=Wd, p=chi2.sf(Wd, len(ix))))
    R = pd.DataFrame(rows); R.round(6).to_csv(OUT / "diversion_groups_block.csv", index=False); return R

def logit(X, y, w, cl=None, it=50):
    """Weighted logit by Newton steps; sandwich standard errors, clustered on cl (one cluster per row if None)."""
    beta = np.zeros(X.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-X @ beta)); g = X.T @ (w * (y - p)); Hm = (X * (w * p * (1 - p))[:, None]).T @ X; step = np.linalg.solve(Hm, g); beta += step
        if np.abs(step).max() < 1e-10: break
    p = 1 / (1 + np.exp(-X @ beta)); Hi = np.linalg.inv((X * (w * p * (1 - p))[:, None]).T @ X); S = X * (w * (y - p))[:, None]
    if cl is not None: S = pd.DataFrame(S).groupby(np.asarray(cl)).sum().to_numpy()
    V = Hi @ (S.T @ S) @ Hi
    return beta, np.sqrt(np.diag(V)), V

REFCAT = {"Energy at the margin": "Battery-electric, home charger", "Dwelling": "Detached house", "Income": "$150,000 or more", "Home": "Suburban"}
def adjusted(A):
    """Differences between groups in retained tolled mileage, the other attributes held equal; then also the owner's mileage and
    the share of it on the tolled roads. One model per run, and one per instrument with its three rates pooled (run effects,
    standard errors clustered on the owner)."""
    rows, joint = [], []
    def design(D, sh, spec):
        cols, names = [], []
        for dim, rc in REFCAT.items():
            for v in ORDER[dim]:
                if v != rc: cols.append((D[dim] == v).to_numpy(float)); names.append((dim, v))
        if spec == "with travel controls":
            lm = np.log(D.mi_day.clip(lower=1)).to_numpy()
            for nm, v in (("log miles a day", lm), ("tolled share of miles", np.asarray(sh))): cols.append(v - v.mean()); names.append(("control", nm))
        return cols, names
    for spec in ("groups only", "with travel controls"):
        for k in TOLLS:
            parts = []
            for rate, run in sorted(TOLLS[k].items()):
                b, a = A[f"b_{k}"], A[f"a_{run}"]; m = ((a + b) > 0).to_numpy(); D = A[m]; sh = ((a[m] + b[m]) / 2 / D.mi_day.clip(lower=1)).clip(upper=1)
                cols, names = design(D, sh, spec); parts.append((run, rate, D.index.to_numpy(), (a[m] / (a[m] + b[m])).to_numpy(), (a[m] + b[m]).to_numpy(), cols))
                X = np.column_stack([np.ones(m.sum())] + cols); beta, se, _ = logit(X, parts[-1][3], parts[-1][4])
                for (dim, v), bb, s in zip(names, beta[1:], se[1:]):
                    rows.append(dict(spec=spec, instrument=k, rate_c=rate, run=run, dimension=dim, group=v, coef=bb, se=s, diff_pct=100 * (np.exp(bb) - 1), lo=100 * (np.exp(bb - 1.96 * s) - 1), hi=100 * (np.exp(bb + 1.96 * s) - 1), z=bb / s, n=int(m.sum())))
            n = [len(p[2]) for p in parts]; R_ = np.zeros((sum(n), 3)); o = 0
            for i, q in enumerate(n): R_[o:o + q, i] = 1; o += q
            X = np.column_stack([R_] + [np.concatenate([p[5][c] for p in parts]) for c in range(len(names))]); ids = np.concatenate([p[2] for p in parts]); beta, se, V = logit(X, np.concatenate([p[3] for p in parts]), np.concatenate([p[4] for p in parts]), cl=ids)
            for (dim, v), bb, s in zip(names, beta[3:], se[3:]):
                rows.append(dict(spec=spec, instrument=k, rate_c=np.nan, run="pooled", dimension=dim, group=v, coef=bb, se=s, diff_pct=100 * (np.exp(bb) - 1), lo=100 * (np.exp(bb - 1.96 * s) - 1), hi=100 * (np.exp(bb + 1.96 * s) - 1), z=bb / s, p=2 * norm.sf(abs(bb / s)), n=int(sum(n)), owners=len(set(ids))))
            for dim in REFCAT:                                                         # joint Wald test of an attribute's terms
                ix = [3 + i for i, (d_, _) in enumerate(names) if d_ == dim]; b_ = beta[ix]; W = float(b_ @ np.linalg.solve(V[np.ix_(ix, ix)], b_))
                joint.append(dict(spec=spec, instrument=k, dimension=dim, terms=len(ix), wald=W, p=chi2.sf(W, len(ix)), owners=len(set(ids))))
    R = pd.DataFrame(rows); R.round(5).to_csv(OUT / "diversion_groups_adjusted.csv", index=False); Jn = pd.DataFrame(joint); Jn.round(5).to_csv(OUT / "diversion_groups_joint.csv", index=False); return R, Jn

# ------------------------------------------------------------------ the plans each owner holds at the end of a run
PLAN_AWK = r"""BEGIN{while ((getline s < LF) > 0) {split(s,a,","); len[a[1]]=a[2]; f5[a[1]]=a[3]; f6[a[1]]=a[4]}}
/<person id=/ {split($0,q,"\""); pid=q[2]; np=0; sub_=""; next}
/name="subpopulation"/ {split($0,q,">"); split(q[2],r,"<"); sub_=r[1]; next}
/<plan / {np++; sc=""; sel="no"; n=split($0,q,"\""); for(i=1;i<n;i++){ if (q[i] ~ /score=$/) sc=q[i+1]; if (q[i] ~ /selected=$/) sel=q[i+1]} d=0; m5=0; m6=0; legs=0; next}
/<route / {legs++; i1=index($0,">"); s=substr($0,i1+1); i2=index(s,"<"); s=substr(s,1,i2-1); n=split(s,q," "); for(i=2;i<=n;i++){l=q[i]; x=len[l]; d+=x; if (f5[l]==1) m5+=x; if (f6[l]==1) m6+=x} next}
/<\/plan>/ {print pid","np","sc","sel","sub_","legs","d","m5","m6}"""
def plans(run):
    """Every plan in an owner's memory at the end of the run (output_plans.xml.gz, up to five): score, whether it is the plan
    executed, the owner's replanning class, and the miles of its routes over the seven days, in total and on each set of tolled links."""
    f = RAW / f"divplans_{run}.csv"
    if not f.exists():
        import subprocess, shutil, tempfile
        L = pd.read_parquet(OUT / "toll_links.parquet"); L.index = L.index.astype(str); L["mi"] = L.len_m / MI
        with tempfile.TemporaryDirectory() as td:
            L[["mi", "tolled_corridor", "tolled_interstate"]].astype({"tolled_corridor": int, "tolled_interstate": int}).to_csv(f"{td}/links.csv", header=False); Path(f"{td}/p.awk").write_text(PLAN_AWK)
            subprocess.run(f"{'pigz -dc' if shutil.which('pigz') else 'zcat'} '{RUNS / run}/output_plans.xml.gz' | awk -v LF={td}/links.csv -f {td}/p.awk > '{f}'", shell=True, check=True)
    return pd.read_csv(f, header=None, names=["person", "k", "score", "sel", "sub", "legs", "d", "m5", "m6"])

def mechanism(A):
    """Where a group's diversion arises. Route choice in these runs has two steps: the router proposes a route (travel time
    against the toll), and the owner keeps or drops plans by their score, which holds the charging terms only: the energy a
    route uses is in it, travel time and the toll are not. Per run and group: the change in tolled miles in the executed plans
    and in all the plans held (both against the reference run), miles of driving saved per tolled mile avoided (across an owner's
    plans), and the plan score lost per extra mile driven (median over owners of the slope across their plans)."""
    ref = plans(BASE); rs = ref[ref.sel == "yes"].set_index("person"); rm = ref.groupby("person")[["m5", "m6"]].mean(); crit = rs["sub"].reindex(A.index).eq("criticalSOC"); rows = []
    for k, rate, run in RUNS6:
        c = "m5" if k == "corridor" else "m6"; p = plans(run); g = p.groupby("person"); s = p[p.sel == "yes"].set_index("person")
        p["dm"] = p[c] - g[c].transform("mean"); p["dd"] = p.d - g.d.transform("mean"); p["ds"] = p.score - g.score.transform("mean"); p["vm"] = (g[c].transform("max") - g[c].transform("min")) > 7; p["vd"] = (g.d.transform("max") - g.d.transform("min")) > 1
        D = pd.DataFrame(dict(b=rs[c], bm=rm[c], mem=g[c].mean(), a=s[c])).reindex(A.index).fillna(0.0)
        for dim in ("All", "Powertrain", "Energy at the margin"):
            for v in (["All owners"] if dim == "All" else ORDER[dim]):
                m = pd.Series(True, index=A.index) if dim == "All" else (A[dim] == v); x = D[m]; q = p[p.person.isin(A.index[m])]; qm = q[q.vm]; qd = q[q.vd]
                sl = qd.groupby("person").apply(lambda z: np.polyfit(z.dd, z.ds, 1)[0] if z.dd.std() > 0 else np.nan, include_groups=False)
                rows.append(dict(instrument=k, rate_c=rate, run=run, dimension=dim, group=v, owners=int(m.sum()) * SAMPLE, share_always_replanning_ref=crit[m].mean(),
                                 executed_pct=100 * (x.a.sum() / x.b.sum() - 1), held_pct=100 * (x.mem.sum() / x.bm.sum() - 1), executed_vs_held_pct=100 * (x.a.sum() / x.mem.sum() - 1),
                                 miles_saved_per_tolled_mile_avoided=np.polyfit(qm.dm, qm.dd, 1)[0], score_per_extra_mile=sl.median(), score_per_extra_mile_q25=sl.quantile(0.25), score_per_extra_mile_q75=sl.quantile(0.75), owners_with_route_variants=int(sl.notna().sum()) * SAMPLE))
    R = pd.DataFrame(rows); R.round(5).to_csv(OUT / "diversion_groups_mechanism.csv", index=False); return R

if __name__ == "__main__":
    A = agents() if "--fresh" in sys.argv or not (OUT / "diversion_groups_agents.parquet").exists() else pd.read_parquet(OUT / "diversion_groups_agents.parquet")
    R = table(A); pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400)
    P = R.pivot_table(index=["dimension", "group"], columns="run", values="change_pct", sort=False)[[r for _, _, r in RUNS6]]
    print(P.round(1).to_string()); c = R[R.run.isin(["sw_T5r", "sw_T6r"])]
    print(c[["run", "dimension", "group", "owners", "share_of_tolled_miles", "change_pct", "lo", "hi", "minus_rest_pp", "minus_rest_lo", "minus_rest_hi", "placebo_pct", "placebo_lo", "placebo_hi"]].round(2).to_string(index=False))
    J, JN = adjusted(A); print(JN.round(4).to_string(index=False)); print(J.pivot_table(index=["spec", "dimension", "group"], columns="run", values="diff_pct", sort=False)[[r for _, _, r in RUNS6]].round(1).to_string())
    print(J[J.run == "pooled"][["spec", "instrument", "dimension", "group", "diff_pct", "lo", "hi", "z"]].round(2).to_string(index=False))
    M = mechanism(A); print(M[["run", "group", "share_always_replanning_ref", "executed_pct", "held_pct", "executed_vs_held_pct", "miles_saved_per_tolled_mile_avoided", "score_per_extra_mile", "owners_with_route_variants"]].round(4).to_string(index=False))
