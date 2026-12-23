#!/usr/bin/env python3
"""Seven-day runs of every scenario on the measured-speed network (MDOT SHA Travel Time Index 2019).

Each run is an existing configuration with three changes: the seven-day measured-speed change events, the seven-day
plans (the same daily travel repeated seven times, as in Adenaw and Lienkamp 2021 and Parishwad et al. 2026), and a
simulation end at 192 h. The home tariff is flat (no time-of-use multiplier, no smart-charging delay) and the last
activity of each plan is marked " end" so that the charge-balance penalty applies. Outputs go to runs_2026/w_<name>; a run that starts from another run's plans starts from
the w_ run. There is no battery-balancing chain and no rescaling: results are measured on the interior days.
Runs are scheduled as their inputs finish; the number run at once is read from week_workers.txt (default 5).
Runs can be added or dropped while this is running through week_extra.txt. The adoption-feedback fleets (ad_*) are
built afterwards from the finished runs. Per-iteration charger occupancy dumps are deleted except iterations 25, 50."""
import csv, gzip, re, subprocess, threading, time
from pathlib import Path
from week_strategy import exact, lump, week_toll   # exact replanning weights for the runs with ReRoute; public surcharge on the untyped public price too (see week_strategy.py)
SC = Path(__file__).resolve().parent; MD = SC.parents[1]; REPO = MD.parent
JAVA = str(REPO / "tools/jdk-17.0.19+10/bin/java"); JAR = str(MD / "target/UrbanEV-Maryland-1.0-md4.jar")   # 2026-12-13 build: -DhomeTouPricing, -DdwellAtValueOfTime, -DbevEmergencyFastCharge, -DbetaMoneyFromValueOfTime
QUIET = str(SC / "log4j2_quiet.xml"); RUNS = SC / "output/runs_2026"; REV = REPO / "paper/revision_dec2026"
OPENS = ["--add-opens", "java.base/java.lang=ALL-UNNAMED", "--add-opens", "java.base/java.util=ALL-UNNAMED",
         "--add-opens", "java.base/java.lang.reflect=ALL-UNNAMED", "--add-opens", "java.base/java.nio=ALL-UNNAMED",
         "--add-opens", "java.base/sun.nio.ch=ALL-UNNAMED"]
EVENTS = "networkChangeEvents_mdot_tti2019_7d.xml.gz"; P = "w_"
def xmx():
    try: return (SC / "week_xmx.txt").read_text().split()[0]
    except Exception: return "28g"
def workers():
    try: return int((SC / "week_workers.txt").read_text().split()[0])
    except Exception: return 5
PUB200 = [("publicL2Cost", "2.155"), ("publicDcfcCost", "2.43"), ("publicDcfcTeslaCost", "2.4")]
PUB400 = [("publicL2Cost", "4.155"), ("publicDcfcCost", "4.43"), ("publicDcfcTeslaCost", "4.4")]
# The converged baseline runs in two stages of 50 iterations: gasfb4 from the initial plans, then gasfb4b from its plans.
# Seven-day plans have more than twice as many charging decisions as three-day plans, so from the second stage on an
# agent may change five charging decisions per replanning instead of two. Scenario runs start from gasfb4b.
B1, B2 = "gasfb4_baseline_25pct", "gasfb4b_baseline_25pct"
SPECS = ([(B1, None, ()), (B2, B1, (), [("sample_25pct/plans_25pct_phev.xml.gz", "output/runs_2026/gasfb4_baseline_25pct/output_plans.xml.gz")]), ("sw_base_r", None, ()), ("ms_ref_base", None, ()),
          ("sw_home_22c", None, ()), ("sw_pub_200c", None, ()), ("sw_T5r", None, ()), ("sw_T6r", None, ()), ("sw_T4", None, ()),
          ("sw_home_6c", "sw_home_10c", [("homeChargingCost", "0.199")]), ("sw_home_3c", "sw_T3", ()), ("sw_home_10c", None, ())]
         + [(f"sw_pub_{c}c", None, ()) for c in (10, 25, 50, 100)] + [("sw_pub_400c", "sw_pub_200c", PUB400)]
         + [(n, None, ()) for n in ("sw_T5lo", "sw_T5hi", "sw_T6lo", "sw_T6hi", "ms_lo_base", "ms_hi_base")]
         + [("ms_ref_base_s2", "ms_ref_base", [("randomSeed", "2002")]), ("sw_home_22c_s2", "sw_home_22c", [("randomSeed", "2002")])]
         + [(f"ms_{v}_{k}", None, ()) for v in ("lo", "hi") for k in ("home_22c", "pub_50c")]
         + [(f"ha_{v}_{k}", None, ()) for v in ("lo", "hi") for k in ("base", "home_22c", "pub_200c")])
A1 = [("alphaScaleCost", "1.0")]; MO = [("runs_2026/ms_lo_base/", "runs_2026/mo_base/")]
SPECS += [("mo_base", "ms_ref_base", ()), ("mo_pub_200c", "ms_lo_pub_50c", A1 + PUB200, MO), ("mo_home_10c", "ms_lo_home_22c", A1 + [("homeChargingCost", "0.239")], MO)]
NAMES = [x[0] for x in SPECS]
SPEC = SC / "week_extra.txt"     # optional, re-read every cycle: "name base_config [key=value,...]" adds a run, "-name" drops one
deps = {}
# model switches: flat home tariff; time at a fast-charging stop valued at 50% of hourly household income (U.S. DOT);
# a battery-electric vehicle that runs out of charge makes an unplanned fast-charging stop (energy at the fast price, 75 kW)
# each driver's marginal utility of money = 6 utils/h / value of time (MATSim convention), not the betaMoney plan attribute
FLAGS = ["-DhomeTouPricing=false", "-DdwellAtValueOfTime=true", "-DbevEmergencyFastCharge=true", "-DemergencyDcKw=75",
         "-DbetaMoneyFromValueOfTime=true"]
def flags(n):   # mo_ runs: sensitivity with the earlier money coefficient, -(125000/income)^0.5, read from the plans
    return [f for f in FLAGS if not (n.startswith("mo_") and f.startswith("-DbetaMoneyFromValueOfTime"))]
HOME_PRICE = 0.213
THREADS = {"gasfb4_baseline_25pct": 16, "gasfb4b_baseline_25pct": 16}   # the converged baseline runs alone; everything else starts from it
def make(n, base=None, subs=(), rep=()):
    c = (SC / f"config_{base or n}.xml").read_text()
    for a_, b_ in rep: assert a_ in c, (n, a_); c = c.replace(a_, b_)
    assert len(re.findall(r"networkChangeEvents_aadt\.xml\.gz", c)) == 1, n
    c = c.replace("networkChangeEvents_aadt.xml.gz", EVENTS)
    c, k = re.subn(r'(name="endTime" value=")168:00:00"', r'\g<1>192:00:00"', c); assert k == 1, n
    c = c.replace("sample_25pct/plans_25pct_phev.xml.gz", "sample_25pct/plans_25pct_phev_7d.xml.gz")
    # flat home tariff (the Maryland default): no time-of-use price (JVM flag) and no delay of home charging to cheap hours
    c, k = re.subn(r'(name="enableSmartCharging" value=")true"', r'\g<1>false"', c); assert k == 1, n
    if base: c = c.replace(f'output/runs_2026/{base}"', f'output/runs_2026/{n}"')
    for key, v in subs:
        c, cnt = re.subn(rf'(name="{key}" value=")[^"]*"', rf'\g<1>{v}"', c); assert cnt == 1, (n, key)
    # home electricity price: 13.9 c/kWh in the source configs -> 21.3 c/kWh (EIA Electric Power Monthly, Table 5.6.B,
    # Maryland residential, January-September 2026: 21.34 c/kWh). Surcharges in the source configs are kept on top.
    m = re.search(r'name="homeChargingCost" value="([0-9.]+)"', c); assert m, n
    c = c.replace(m.group(0), f'name="homeChargingCost" value="{float(m.group(1)) - 0.139 + HOME_PRICE:.3f}"')
    if n != "gasfb4_baseline_25pct":
        c, k = re.subn(r'(name="maxNumberSimultaneousPlanChanges" value=")2"', r'\g<1>5"', c); assert k == 1, n
    known = sorted(set(NAMES) | {n}, key=len, reverse=True)
    c = re.sub(r"output/runs_2026/(" + "|".join(map(re.escape, known)) + r')(?=["/])', rf"output/runs_2026/{P}\1", c)
    c = re.sub(r"sample_25pct/plans_ha_(lo|hi)\.xml\.gz", rf"sample_25pct/plans_{P}ha_\1.xml.gz", c)
    assert f'output/runs_2026/{P}{n}"' in c, n
    if n not in ("gasfb4_baseline_25pct", "gasfb4b_baseline_25pct"):      # scenarios start from the second-stage baseline
        c = c.replace(f"output/runs_2026/{P}gasfb4_baseline_25pct/output_plans", f"output/runs_2026/{P}gasfb4b_baseline_25pct/output_plans")
    assert "plans_25pct_phev_7d" in c or re.search(rf"inputPlansFile\" value=\"(output/runs_2026/{P}|sample_25pct/plans_{P}ha_)", c), n
    deps[n] = sorted(set(re.findall(rf"output/runs_2026/{P}([A-Za-z0-9_]+)/", c)) - {n})
    if n.startswith("ha_") and n.endswith("_base"): deps[n] = ["gasfb4b_baseline_25pct"]
    t = THREADS.get(n)                                          # more simulation threads for a run that runs alone
    if t: c, k = re.subn(r'(name="numberOfThreads" value=")4"', rf'\g<1>{t}"', c); assert k == 2, n
    (SC / f"config_{P}{n}.xml").write_text(week_toll(lump(exact(c))))
for spec in SPECS: make(*spec)
def reload():
    if not SPEC.exists(): return
    for ln in SPEC.read_text().splitlines():
        t = ln.split("#")[0].split()
        if not t: continue
        if t[0].startswith("-"):
            n = t[0][1:]
            if n in NAMES and n not in state: NAMES.remove(n); print(f"[dropped] w_{n}", flush=True)
        elif t[0] not in NAMES:
            try:
                make(t[0], t[1], [kv.split("=") for kv in t[2].split(",")] if len(t) > 2 else ())
                NAMES.append(t[0]); print(f"[added] w_{t[0]} <- {deps[t[0]]}", flush=True)
                if done(t[0]): state[t[0]] = "done"
            except Exception as e: print(f"[spec error] {ln}: {e}", flush=True)
state = {}                                                     # name -> running | done | fail
def done(n): return (RUNS / f"{P}{n}" / "output_plans.xml.gz").exists()
def prune():
    for f in RUNS.glob("w_*/ITERS/it.*/*.charger_occupancy_absolute.xy.gz"):
        it = int(f.parent.name[3:]); last = max(int(p.name[3:]) for p in f.parent.parent.iterdir())
        if it not in (25, 50) and it < last: f.unlink(missing_ok=True)
def access_plans(v):
    out = SC / f"sample_25pct/plans_w_ha_{v}.xml.gz"
    if out.exists(): return
    ids = {r[0] for r in csv.reader(open(REV / f"access_{v}_changed.csv"))} - {"person_id"}; val = {"lo": "0.0", "hi": "7.2"}[v]
    pat = re.compile(r'(<attribute name="homeChargerPower" class="java.lang.Double">)[^<]*(</attribute>)'); pid = None; ch = 0
    tmp = out.with_suffix(".tmp")
    with gzip.open(RUNS / "w_gasfb4b_baseline_25pct/output_plans.xml.gz", "rt") as fi, gzip.open(tmp, "wt") as fo:
        for line in fi:
            m = re.match(r'\s*<person id="([^"]+)"', line)
            if m: pid = m.group(1)
            if pid in ids and "homeChargerPower" in line: line = pat.sub(rf"\g<1>{val}\g<2>", line); ch += 1
            if line.strip() == "</person>": pid = None
            fo.write(line)
    tmp.rename(out); print(f"[plans] access {v}: {ch:,} agents changed", flush=True)
def run(n):
    try:
        if n in ("ha_lo_base", "ha_hi_base"): access_plans(n[3:5])
        print(f"[start] w_{n}", flush=True)
        with open(RUNS / f"{P}{n}_launch.log", "w") as lf:
            subprocess.run([JAVA, *flags(n), f"-Dlog4j2.configurationFile={QUIET}", *OPENS, f"-Xmx{xmx()}", "-cp", JAR, "se.umd.MdEVMain", f"config_{P}{n}.xml"],
                           cwd=str(SC), stdout=lf, stderr=subprocess.STDOUT)
        state[n] = "done" if done(n) else "fail"
    except Exception as e:
        print(f"[error] w_{n}: {e}", flush=True); state[n] = "fail"
    print(f"[{state[n]}] w_{n}", flush=True)
for n in NAMES:
    if done(n): state[n] = "done"; print(f"[skip] w_{n}", flush=True)
def adopt(n):                                                  # a run already in progress from an earlier scheduler
    while subprocess.run(["pgrep", "-f", f"se.umd.MdEVMain config_{P}{n}[.]xml"], capture_output=True).returncode == 0: time.sleep(60)
    state[n] = "done" if done(n) else "fail"; print(f"[{state[n]}] w_{n}", flush=True)
for n in NAMES:
    if n not in state and subprocess.run(["pgrep", "-f", f"se.umd.MdEVMain config_{P}{n}[.]xml"], capture_output=True).returncode == 0:
        state[n] = "running"; print(f"[adopted] w_{n}", flush=True); threading.Thread(target=adopt, args=(n,), daemon=True).start()
while True:
    prune(); reload()
    running = [n for n in NAMES if state.get(n) == "running"]
    for n in NAMES:
        if n in state or len(running) >= workers(): continue
        if n not in ("gasfb4_baseline_25pct", "gasfb4b_baseline_25pct") and not (SC / "week_go.txt").exists(): continue   # hold until the baseline is checked
        if any(state.get(d) == "fail" for d in deps[n]): state[n] = "fail"; print(f"[blocked] w_{n}", flush=True); continue
        if all(state.get(d) == "done" for d in deps[n]):
            state[n] = "running"; running.append(n); threading.Thread(target=run, args=(n,), daemon=True).start()
    if all(state.get(n) in ("done", "fail") for n in NAMES): break
    time.sleep(120)
prune()
print("[week] ALL COMPLETE; failed:", [n for n in NAMES if state[n] == "fail"], flush=True)
