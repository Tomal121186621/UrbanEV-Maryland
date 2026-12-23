#!/usr/bin/env python3
"""Toll rate sweep on the count-based network used by every other run: corridor toll (T5) and interstate charge (T6)
at 0.5x and 1.5x the reference rate, configured as sw_T5r / sw_T6r (50 iterations from the baseline plans)."""
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
SC = Path(__file__).resolve().parent; MD = SC.parents[1]; REPO = MD.parent
JAVA = str(REPO/"tools/jdk-17.0.19+10/bin/java")
JAR = str(MD/"target/UrbanEV-Maryland-1.0-jar-with-dependencies.jar")
QUIET = str(SC/"log4j2_quiet.xml"); RUNS = SC/"output/runs_2026"
OPENS = ["--add-opens","java.base/java.lang=ALL-UNNAMED","--add-opens","java.base/java.util=ALL-UNNAMED",
         "--add-opens","java.base/java.lang.reflect=ALL-UNNAMED","--add-opens","java.base/java.nio=ALL-UNNAMED",
         "--add-opens","java.base/sun.nio.ch=ALL-UNNAMED"]
def run(name):
    od = RUNS/name
    if (od/"output_plans.xml.gz").exists(): print(f"[skip] {name}", flush=True); return True
    print(f"[start] {name}", flush=True)
    with open(RUNS/f"{name}_launch.log", "w") as lf:
        subprocess.run([JAVA, f"-Dlog4j2.configurationFile={QUIET}", *OPENS, "-Xmx20g", "-cp", JAR,
                        "se.umd.MdEVMain", f"config_{name}.xml"], cwd=str(SC), stdout=lf, stderr=subprocess.STDOUT)
    ok = (od/"output_plans.xml.gz").exists(); print(f"[{'done' if ok else 'FAIL'}] {name}", flush=True); return ok
with ThreadPoolExecutor(max_workers=4) as ex:
    list(ex.map(run, ["sw_T5lo", "sw_T5hi", "sw_T6lo", "sw_T6hi"]))
print("[toll rates] ALL COMPLETE", flush=True)
