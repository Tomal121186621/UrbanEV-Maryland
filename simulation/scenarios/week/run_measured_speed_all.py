#!/usr/bin/env python3
"""Re-run of every scenario on the measured-speed network (MDOT SHA Travel Time Index 2019,
networkChangeEvents_mdot_tti2019.xml.gz). Each run is the existing configuration with only the change-event file
replaced; outputs go to runs_2026/m_<name>, and a run that starts from another run's plans starts from the m_ run.
Runs are scheduled as their inputs finish, seven at a time. The adoption-feedback fleets (ad_*) are built afterwards
from the finished runs. Per-iteration charger occupancy dumps are deleted except for iterations 25 and 50."""
import csv, gzip, re, subprocess, threading, time
from pathlib import Path
SC = Path(__file__).resolve().parent; MD = SC.parents[1]; REPO = MD.parent
JAVA = str(REPO / "tools/jdk-17.0.19+10/bin/java"); JAR = str(MD / "target/UrbanEV-Maryland-1.0-jar-with-dependencies.jar")
QUIET = str(SC / "log4j2_quiet.xml"); RUNS = SC / "output/runs_2026"; REV = REPO / "paper/revision_dec2026"
OPENS = ["--add-opens", "java.base/java.lang=ALL-UNNAMED", "--add-opens", "java.base/java.util=ALL-UNNAMED",
         "--add-opens", "java.base/java.lang.reflect=ALL-UNNAMED", "--add-opens", "java.base/java.nio=ALL-UNNAMED",
         "--add-opens", "java.base/sun.nio.ch=ALL-UNNAMED"]
EVENTS = "networkChangeEvents_mdot_tti2019.xml.gz"; WORKERS = 7
NAMES = (["gasfb4_baseline_25pct", "sw_base_r", "ms_ref_base", "sw_home_22c", "sw_pub_200c", "sw_T5r", "sw_T6r", "sw_T4"]
         + [f"sw_pub_{c}c" for c in (10, 25, 50, 100)] + ["sw_home_10c", "sw_home_40c", "sw_T5lo", "sw_T5hi", "sw_T6lo", "sw_T6hi"]
         + ["ss_base1", "ss_base2", "ss_base3", "ss_home_10c", "ss_home_22c", "ss_pub_50c", "ss_pub_200c", "ss_base3_s2", "ss_home_22c_s2"]
         + ["ms_lo_base", "ms_hi_base", "ms_lo_home_22c", "ms_lo_pub_50c", "ms_hi_home_22c", "ms_hi_pub_50c"]
         + [f"ha_{v}_{k}" for v in ("lo", "hi") for k in ("base", "home_22c", "pub_200c")])
SPEC = SC / "measured_speed_extra.txt"     # optional, re-read every cycle: "name base_config [key=value,...]" adds a run, "-name" drops one
deps = {}
def make(n, base=None, subs=()):
    c = (SC / f"config_{base or n}.xml").read_text()
    assert len(re.findall(r"networkChangeEvents_aadt\.xml\.gz", c)) == 1, n
    c = c.replace("networkChangeEvents_aadt.xml.gz", EVENTS)
    if base: c = c.replace(f'output/runs_2026/{base}"', f'output/runs_2026/{n}"')
    for k, v in subs:
        c, cnt = re.subn(rf'(name="{k}" value=")[^"]*"', rf'\g<1>{v}"', c); assert cnt == 1, (n, k)
    known = sorted(set(NAMES) | {n}, key=len, reverse=True)
    c = re.sub(r"output/runs_2026/(" + "|".join(map(re.escape, known)) + r')(?=["/])', r"output/runs_2026/m_\1", c)
    c = re.sub(r"sample_25pct/plans_ha_(lo|hi)\.xml\.gz", r"sample_25pct/plans_m_ha_\1.xml.gz", c)
    assert f'output/runs_2026/m_{n}"' in c, n
    deps[n] = sorted(set(re.findall(r"output/runs_2026/m_([A-Za-z0-9_]+)/", c)) - {n})
    if n.startswith("ha_") and n.endswith("_base"): deps[n] = ["gasfb4_baseline_25pct"]
    (SC / f"config_m_{n}.xml").write_text(c)
for n in list(NAMES): make(n)
def reload():
    if not SPEC.exists(): return
    for ln in SPEC.read_text().splitlines():
        t = ln.split("#")[0].split()
        if not t: continue
        if t[0].startswith("-"):
            n = t[0][1:]
            if n in NAMES and n not in state: NAMES.remove(n); print(f"[dropped] m_{n}", flush=True)
        elif t[0] not in NAMES:
            try:
                make(t[0], t[1], [kv.split("=") for kv in t[2].split(",")] if len(t) > 2 else ())
                NAMES.append(t[0]); print(f"[added] m_{t[0]} <- {deps[t[0]]}", flush=True)
                if done(t[0]): state[t[0]] = "done"
            except Exception as e: print(f"[spec error] {ln}: {e}", flush=True)
state = {}                                                     # name -> running | done | fail
def done(n): return (RUNS / f"m_{n}" / "output_plans.xml.gz").exists()
def prune():
    for f in RUNS.glob("m_*/ITERS/it.*/*.charger_occupancy_absolute.xy.gz"):
        it = int(f.parent.name[3:]); last = max(int(p.name[3:]) for p in f.parent.parent.iterdir())
        if it not in (25, 50) and it < last: f.unlink(missing_ok=True)
def access_plans(v):
    out = SC / f"sample_25pct/plans_m_ha_{v}.xml.gz"
    if out.exists(): return
    ids = {r[0] for r in csv.reader(open(REV / f"access_{v}_changed.csv"))} - {"person_id"}; val = {"lo": "0.0", "hi": "7.2"}[v]
    pat = re.compile(r'(<attribute name="homeChargerPower" class="java.lang.Double">)[^<]*(</attribute>)'); pid = None; ch = 0
    tmp = out.with_suffix(".tmp")
    with gzip.open(RUNS / "m_gasfb4_baseline_25pct/output_plans.xml.gz", "rt") as fi, gzip.open(tmp, "wt") as fo:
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
        print(f"[start] m_{n}", flush=True)
        with open(RUNS / f"m_{n}_launch.log", "w") as lf:
            subprocess.run([JAVA, f"-Dlog4j2.configurationFile={QUIET}", *OPENS, "-Xmx20g", "-cp", JAR, "se.umd.MdEVMain", f"config_m_{n}.xml"],
                           cwd=str(SC), stdout=lf, stderr=subprocess.STDOUT)
        state[n] = "done" if done(n) else "fail"
    except Exception as e:
        print(f"[error] m_{n}: {e}", flush=True); state[n] = "fail"
    print(f"[{state[n]}] m_{n}", flush=True)
for n in NAMES:
    if done(n): state[n] = "done"; print(f"[skip] m_{n}", flush=True)
while True:
    prune(); reload()
    running = [n for n in NAMES if state.get(n) == "running"]
    for n in NAMES:
        if n in state or len(running) >= WORKERS: continue
        if any(state.get(d) == "fail" for d in deps[n]): state[n] = "fail"; print(f"[blocked] m_{n}", flush=True); continue
        if all(state.get(d) == "done" for d in deps[n]):
            state[n] = "running"; running.append(n); threading.Thread(target=run, args=(n,), daemon=True).start()
    if all(state.get(n) in ("done", "fail") for n in NAMES): break
    time.sleep(120)
prune()
print("[measured speed] ALL COMPLETE; failed:", [n for n in NAMES if state[n] == "fail"], flush=True)
