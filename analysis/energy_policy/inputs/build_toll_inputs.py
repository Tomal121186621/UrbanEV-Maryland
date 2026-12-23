#!/usr/bin/env python3
"""Per-agent daily toll from the final-iteration personMoney(purpose=toll) events:
toll_day_usd = -sum(amount) / 3 days (25% sample, unscaled). Writes analysis_incidence/toll_per_agent_<run>.csv.
Usage: build_toll_inputs.py run [run ...]"""
import os
import gzip, re, sys
from pathlib import Path
import pandas as pd
R = Path(os.environ.get("URBANEV_ROOT", "/home/tomal/Documents/UrbanEV_Final_TRB/UrbanEV_Final_TRB")) / "UrbanEV-Maryland/scenarios/maryland/output/runs_2026"
rx = re.compile(r'person="([^"]+)" amount="([^"]+)" purpose="toll"')
for run in sys.argv[1:]:
    acc = {}
    with gzip.open(R / run / "ITERS/it.50/50.events.xml.gz", "rt") as f:
        for ln in f:
            if 'purpose="toll"' in ln:
                m = rx.search(ln)
                if m: acc[m.group(1)] = acc.get(m.group(1), 0.0) - float(m.group(2))
    s = pd.Series(acc, name="toll_day_usd") / 3
    out = R / "analysis_incidence" / f"toll_per_agent_{run}.csv"
    if run.startswith("sw_"): out = out.with_name(out.stem + "_check.csv")
    s.rename_axis("person_id").to_csv(out, float_format="%.6f")
    print(run, len(s), f"total/day ${s.sum():,.0f}", out.name, flush=True)
