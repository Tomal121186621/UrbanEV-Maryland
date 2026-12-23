#!/usr/bin/env python3
"""What the simulation adds over a static forecast. A static forecast multiplies the reference taxable energy by the
rate and holds behaviour fixed; the simulated column is the separately converged run. Also the rate that raises R*
on each basis (linear interpolation between simulated rates). -> week_out/static.csv, week_out/closing_rates.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
e = energy_table()
RSTAR = float(pd.read_csv(OUT / "rstar.csv").rstar_musd.iloc[0]) if (OUT / "rstar.csv").exists() else 33.27
bp, bh = e.loc[REF, "public_gwh"], e.loc[REF, "home_gwh"]; rows = []
for kind, cs, b, col in (("Public surcharge", PUB_C, bp, "public_gwh"), ("Residential surcharge", HOME_C, bh, "home_gwh")):
    for c in cs:
        run = f"sw_{'pub' if kind.startswith('Public') else 'home'}_{c}c"
        if run not in e.index: continue
        q = e.loc[run, col]
        rows.append(dict(instrument=kind, cents=c, static_musd=b * c / 100, sim_musd=q * c / 100, base_change_pct=100 * (q / b - 1),
                         static_overstates_pct=100 * (b / q - 1), static_pct_rstar=100 * b * c / 100 / RSTAR, sim_pct_rstar=100 * q * c / 100 / RSTAR))
t = pd.DataFrame(rows)
# Cost of avoidance, bounded from the quantities. Energy that leaves the taxed venue between two simulated rates does so at a
# cost per kWh between those rates (an owner gives up a kWh at the taxed venue only when doing without it costs less than the
# surcharge). Summing rate x energy lost over the steps bounds the avoidance cost from above (upper rate of each step) and
# gives a central value (mid-point of each step); both as a share of the revenue raised at that rate.
for kind, b in (("Public surcharge", bp), ("Residential surcharge", bh)):
    k = t[t.instrument == kind]; c = np.r_[0, k.cents] / 100; q = np.r_[b, k.sim_musd / (k.cents / 100)]
    lost = np.maximum(q[:-1] - q[1:], 0); up = np.cumsum(c[1:] * lost); mid = np.cumsum(0.5 * (c[1:] + c[:-1]) * lost)
    t.loc[k.index, "avoidance_upper_pct_of_revenue"] = 100 * up / k.sim_musd.to_numpy(); t.loc[k.index, "avoidance_mid_pct_of_revenue"] = 100 * mid / k.sim_musd.to_numpy()
t.round(3).to_csv(OUT / "static.csv", index=False)
cl = []
for kind, b in (("Public surcharge", bp), ("Residential surcharge", bh)):
    k = t[t.instrument == kind]; c = np.r_[0, k.cents]; r = np.r_[0, k.sim_musd]
    peak_c, peak = (c[np.argmax(r)], r.max()) if len(k) else (np.nan, np.nan)
    sim = float(np.interp(RSTAR, r, c)) if len(k) and r.max() >= RSTAR and np.all(np.diff(r) > 0) else np.nan
    cl.append(dict(instrument=kind, static_close_c=100 * RSTAR / b, sim_close_c=sim, max_sim_musd=peak, max_at_c=peak_c, max_pct_rstar=100 * peak / RSTAR))
c = pd.DataFrame(cl); c.round(3).to_csv(OUT / "closing_rates.csv", index=False)
print(t.round(2).to_string(index=False)); print(c.round(2).to_string(index=False))
