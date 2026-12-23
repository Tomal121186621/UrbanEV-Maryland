#!/usr/bin/env python3
"""Arc price elasticity of public charging energy, ln(Q1/Q0) / ln(P1/P0), for each public-surcharge run. P is the
energy-weighted reference public price plus the surcharge; Q is public energy on days 2-5. -> week_out/elasticity.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
P0 = {k: BASE_PRICE[k] for k in PUBX}
s = sessions(REF, cols=["time_start_s", "time_end_s", "charger_type", "energy_kwh"]); s["kwh"] = s.energy_kwh * frac(s, *WIN)
q = s[s.charger_type.isin(P0)]; p0 = (q.kwh * q.charger_type.map(P0)).sum() / q.kwh.sum()
e = energy_table(); rows = []; prev = (0, REF)
for c in PUB_C:
    run = f"sw_pub_{c}c"
    if run not in e.index: continue
    pr = (p0 + c / 100) / p0
    rows.append(dict(surcharge_c=c, base_price=p0, price_ratio=pr, public_gwh=e.loc[run, "public_gwh"],
                     elasticity_from_base=np.log(e.loc[run, "public_gwh"] / e.loc[REF, "public_gwh"]) / np.log(pr),
                     elasticity_from_previous=np.log(e.loc[run, "public_gwh"] / e.loc[prev[1], "public_gwh"]) / np.log((p0 + c / 100) / (p0 + prev[0] / 100))))
    prev = (c, run)
t = pd.DataFrame(rows); t.round(4).to_csv(OUT / "elasticity.csv", index=False); print(t.round(3).to_string(index=False))
