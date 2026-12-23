"""Shared settings for the seven-day runs (prefix w_, measured MDOT speeds, flat home tariff).

Every run simulates seven repeated days. Results are measured on days 2-5 (hours 24-120): after the start-up
transient of the first 48-72 h and before the final day, whose last overnight session is cut off.
The analysis scripts keep their historical run names (sw_base_r, sw_home_22c, ...); RUNS is a folder of links
runs_week/<name> -> runs_2026/w_<name>, rebuilt by link_runs()."""
from pathlib import Path
import os, re
import numpy as np, pandas as pd
ROOT = Path(os.environ.get("URBANEV_ROOT", "/home/tomal/Documents/UrbanEV_Final_TRB/UrbanEV_Final_TRB"))
SC = ROOT / "UrbanEV-Maryland/scenarios/maryland"
SRC = SC / "output/runs_2026"; RUNS = SC / "output/runs_week"
H = ROOT / "paper/revision_dec2026"; OUT = H / "week_out"; OUT.mkdir(exist_ok=True)
IT = int(os.environ.get("WEEK_IT", 50))                 # iteration analysed (override only for dry runs)
DAYS = 7; DAY = 86400
WIN = (DAY, 5 * DAY); NWIN = 4                          # measurement window: days 2-5
A = 348                                                 # weekday-equivalent days per year
SAMPLE = 4.0                                            # 25% sample
PUB = ["L2", "DCFC", "DCFC_TESLA"]
# Sessions logged with charger type "public": the charging activity was tagged "charging-L2F", which is not tied to a
# charger type. The vehicle used the nearest public charger within the search radius (any type) and was billed at the
# untyped public price, 40 c/kWh (resolveUnitCost, case "public"). They are public charging: 3-4 GWh a year without a policy.
PUBX = PUB + ["public"]
HOME_PRICE = 0.213; BASE_PRICE = {"home": 0.213, "work": 0.0, "L2": 0.155, "DCFC": 0.43, "DCFC_TESLA": 0.40, "public": 0.40}
BASE = "sw_base_r"                                      # no-policy reference with re-routing (tolls compare to this)
REF = "ms_ref_base"                                     # no-policy reference without re-routing (charging runs compare to this)
REF = os.environ.get("WEEK_REF", REF)                   # interim results: WEEK_REF=gasfb4b_baseline_25pct (the baseline the scenarios start from)
PUB_C = [10, 25, 50, 100, 200, 400]; HOME_C = [3, 6, 10, 22]
TOLLS = {"corridor": {2.85: "sw_T5lo", 5.7: "sw_T5r", 8.55: "sw_T5hi"}, "interstate": {1.5: "sw_T6lo", 3.0: "sw_T6r", 4.5: "sw_T6hi"}}

# WEEK_H72=1: the first attempts of the two toll runs (kept as w_sw_T5r_h72, w_sw_T6r_h72). Their toll schemes ended at
# hour 72, so the toll was charged on days 1-3 only (see week_strategy.week_toll). They are measured on days 2-3 and
# written to tolls_h72.csv; days 4-5 of the same runs, without a toll, serve as a check. Not used in the paper's tables.
H72 = "_h72" if os.environ.get("WEEK_H72") else ""
if H72: WIN = (DAY, 3 * DAY); NWIN = 2; TOLLS = {"corridor": {5.7: "sw_T5r_h72"}, "interstate": {3.0: "sw_T6r_h72"}}
TEST = bool(os.environ.get("WEEK_TEST"))
# Energy basis. "" : session energy in the window as recorded. "_used" (WEEK_BASIS=used): each session scaled by the
# factor of its owner's group, so that charging adds up to the energy the group uses (usebasis.py explains why).
BASIS = "_used" if os.environ.get("WEEK_BASIS") == "used" else ""
if TEST:   # end-to-end check of the scripts on the old three-day runs (count-based speeds); outputs go to week_test_out
    RUNS = SRC; OUT = H / "week_test_out"; OUT.mkdir(exist_ok=True); DAYS = 3; WIN = (DAY, 2 * DAY); NWIN = 1
    PUB_C = [10, 25, 50, 100, 200]; HOME_C = [10, 22, 40]; HOME_PRICE = 0.139; BASE_PRICE["home"] = 0.139
    TOLLS = {"corridor": {5.7: "sw_T5r"}, "interstate": {3.0: "sw_T6r"}}

def link_runs():
    if TEST: return sorted(p.name for p in SRC.iterdir() if re.match(r"(sw|ms|ha)_", p.name) and p.is_dir())
    RUNS.mkdir(exist_ok=True)
    for d in sorted(SRC.glob("w_*")):
        if d.is_dir():
            l = RUNS / d.name[2:]
            if not l.exists(): l.symlink_to(d)
    return sorted(p.name for p in RUNS.iterdir() if not re.search(r"_(v1|p1|h72)$", p.name))   # _p1, _v1, _h72: earlier attempts kept for the record (see week_strategy.py)

def itdir(run, it=None):
    it = IT if it is None else it
    return RUNS / run / f"ITERS/it.{it}", it

def done(run): return (RUNS / run / "output_plans.xml.gz").exists()

def sessions(run, it=None, cols=None):
    d, it = itdir(run, it)
    return pd.read_csv(d / f"{it}.charging_sessions.csv", sep=";", usecols=cols)

def frac(s, lo, hi):
    """Share of each session's charging interval that falls in [lo, hi)."""
    a, b = s.time_start_s.to_numpy(), s.time_end_s.to_numpy()
    return np.clip(np.minimum(b, hi) - np.maximum(a, lo), 0, None) / np.maximum(b - a, 1)

def hms(t):
    p = t.split(":"); return int(p[0]) * 3600 + int(p[1]) * 60 + (int(p[2]) if len(p) > 2 else 0)

def fleet_counts():
    ev = (SC / "sample_25pct/electric_vehicles_25pct_phev.xml").read_text()
    return pd.Series(re.findall(r'vehicle_type="([^"]+)"', ev)).value_counts()


def energy_table():
    """energy_by_run.csv indexed by run. On the energy-used basis the scaled columns replace the recorded ones, so the
    scripts read the same column names on either basis."""
    e = pd.read_csv(OUT / "energy_by_run.csv").set_index("run")
    if BASIS:
        for c in [c for c in e.columns if c.endswith("_used")]: e[c[:-5]] = e[c]
        e["rev_musd"], e["rev_planned_musd"] = e["rev_used_musd"], e["rev_planned_used_musd"]
    return e

def beta_money(run=None):
    """Each simulated owner's marginal utility of money (utils per dollar, negative), as used in the run.
    Main runs: 6 utils/h divided by the value of time, 0.5 x household income / 2,080 h (model switch
    betaMoneyFromValueOfTime). Test mode and the mo_ sensitivity runs: the betaMoney attribute of the plans."""
    run = run or REF
    p = pd.read_csv(RUNS / run / "output_persons.csv.gz", sep=";", usecols=["person", "betaMoney", "income"]).set_index("person")
    if TEST or run.startswith("mo_"): return p.betaMoney
    return -6.0 / (0.5 * p.income / 2080.0)
