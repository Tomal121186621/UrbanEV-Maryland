#!/usr/bin/env python3
"""One pass over each finished run's output plans and final-iteration events. Writes to week_out/raw/:
  scores_<run>.csv   person, score of the selected plan (the executed charging score over the seven days)
  unmet_<run>.csv    t, person, kWh the battery could not supply on a leg (plug-in hybrids: driven on gasoline;
                     battery-electric: driven at zero charge, see the empty-battery check)
  toll_<run>.csv     t, person, dollars of toll paid (toll runs only)
  linkdh_<run>.parquet  day, hour, link, vehicles entering the link (toll runs and their no-toll reference; written on
                     first use by linkdh(), which tolls.py calls). The linkstats file of MATSim covers the first
                     simulated day only (later hours fall outside its 24 bins), so the measurement window needs these.
Skips runs already extracted. Usage: extract.py [run ...]"""
import gzip, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
RAW = OUT / "raw"; RAW.mkdir(exist_ok=True)
PID = re.compile(r'<person id="([^"]+)"'); SC_ = re.compile(r'<plan score="([^"]+)" selected="yes"')
GF = re.compile(r'time="([^"]+)" type="scoring" person="([^"]+)".*activityType="gas_fallback".*energyChargedKWh="([^"]+)"')
TL = re.compile(r'time="([^"]+)" type="personMoney" person="([^"]+)" amount="([^"]+)" purpose="toll"')
def extract(run):
    if (RAW / f"unmet_{run}.csv").exists(): return
    with gzip.open(RUNS / run / "output_plans.xml.gz", "rt") as f, open(RAW / f"scores_{run}.csv", "w") as o:
        pid = None
        for ln in f:
            m = PID.search(ln)
            if m: pid = m.group(1); continue
            m = SC_.search(ln)
            if m and pid: o.write(f"{pid},{m.group(1)}\n")
    d, it = itdir(run); n = 0
    with gzip.open(d / f"{it}.events.xml.gz", "rt") as f, open(RAW / f"unmet_{run}.tmp", "w") as og, open(RAW / f"toll_{run}.csv", "w") as ot:
        for ln in f:
            if "gas_fallback" in ln:
                m = GF.search(ln)
                if m: og.write(f"{m.group(1)},{m.group(2)},{m.group(3)}\n")
            elif 'purpose="toll"' in ln:
                m = TL.search(ln)
                if m: ot.write(f"{m.group(1)},{m.group(2)},{-float(m.group(3)):.6f}\n"); n += 1
    (RAW / f"unmet_{run}.tmp").rename(RAW / f"unmet_{run}.csv")
    if n == 0: (RAW / f"toll_{run}.csv").unlink()
    print(f"[extract] {run}: tolls {n:,}", flush=True)
def scores(run): return pd.read_csv(RAW / f"scores_{run}.csv", header=None, names=["person", "s"]).set_index("person").s
def unmet(run): return pd.read_csv(RAW / f"unmet_{run}.csv", header=None, names=["t", "person", "kwh"])
def tolls(run): return pd.read_csv(RAW / f"toll_{run}.csv", header=None, names=["t", "person", "usd"])
def linkdh(run):
    """Vehicles entering each link in the final iteration, by simulated day (0 = day 1) and hour of day."""
    f = RAW / f"linkdh_{run}.parquet"
    if not f.exists():
        d, it = itdir(run); tmp = RAW / f"linkdh_{run}.tmp"                # events are in time order: one day in memory at a time
        awk = r"""awk -F'"' 'BEGIN{cur=-1} {d=int($2/86400); if (d!=cur) {for(k in c) print cur","k","c[k]; delete c; cur=d} c[int(($2-d*86400)/3600)","$6]++} END{for(k in c) print cur","k","c[k]}'"""
        subprocess.run(f"zcat '{d}/{it}.events.xml.gz' | grep -F 'type=\"entered link\"' | {awk} > '{tmp}'", shell=True, check=True)
        x = pd.read_csv(tmp, header=None, names=["day", "hour", "link", "n"], dtype={"link": str}); assert len(x) and x.day.max() >= DAYS - 1, (run, len(x))
        x.astype({"day": "int8", "hour": "int8", "n": "int32"}).to_parquet(f, index=False); tmp.unlink(); print(f"[extract] {run}: link entries {int(x.n.sum()):,}", flush=True)
    return pd.read_parquet(f)
def socobs(run):
    """State of charge (share of capacity) of every owner at each activity start of the final iteration: t, person, soc.
    From the scoring events that are not cost-only. Cached in raw/soc_<run>.parquet."""
    f = RAW / f"soc_{run}.parquet"
    if not f.exists():
        d, it = itdir(run); tmp = RAW / f"soc_{run}.tmp"
        awk = r"""awk -F'"' '{print $2","$6","$8}'"""
        subprocess.run(f"zcat '{d}/{it}.events.xml.gz' | grep -F 'type=\"scoring\"' | grep -F 'costOnly=\"false\"' | grep -vF 'gas_fallback' | {awk} > '{tmp}'", shell=True, check=True)
        x = pd.read_csv(tmp, header=None, names=["t", "person", "soc"]); assert len(x) and x.soc.between(-1e-6, 1 + 1e-6).all(), (run, len(x))
        x.astype({"t": "float32", "soc": "float32"}).to_parquet(f, index=False); tmp.unlink(); print(f"[extract] {run}: soc observations {len(x):,}", flush=True)
    return pd.read_parquet(f)
if __name__ == "__main__":
    for r in (sys.argv[1:] or [r for r in link_runs() if done(r)]): extract(r)
