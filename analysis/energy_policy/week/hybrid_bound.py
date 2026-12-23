#!/usr/bin/env python3
"""End point of the plug-in hybrids' move to gasoline under a residential surcharge.

A hybrid owner's best plan is to stop charging at home once home electricity with the surcharge costs more per
kilowatt-hour than gasoline for the owner's model (phevGasCostPerKwh). Fifty iterations reach that plan only in part
(the 22 c run continued for 50 more iterations: home charging 9% -> 17% below the reference). For each residential rate:
the hybrid models with cheaper gasoline, their share of hybrid owners, their home charging in the reference run and in
the run, and the surcharge revenue if they did no home charging at all, everything else as simulated.
-> week_out/hybrid_bound.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
per = pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person", "evType", "evModel", "phevGasCostPerKwh"]).set_index("person")
ph = per[per.evType == "PHEV"]; g = ph.groupby("evModel").phevGasCostPerKwh.first(); n = ph.groupby("evModel").size()
K = A / NWIN * SAMPLE / 1e6; R = float(pd.read_csv(OUT / "rstar.csv").rstar_musd.iloc[0])
def home(run):
    s = sessions(run, cols=["person_id", "time_start_s", "time_end_s", "energy_kwh", "charger_type"]); s = s[s.charger_type == "home"]
    return (s.energy_kwh * frac(s, *WIN)).groupby(s.person_id).sum()
by_model = lambda h: h.reindex(ph.index).fillna(0).groupby(ph.evModel).sum() * K
h0 = by_model(home(REF)); rows = []
for c in HOME_C:
    run = f"sw_home_{c}c"
    if not done(run): continue
    sw = g[g < HOME_PRICE + c / 100].index; h = home(run); tot = h.sum() * K; hp = by_model(h); lim = tot - hp.reindex(sw).fillna(0).sum()
    rows.append(dict(cents=c, home_price_c=100 * HOME_PRICE + c, models_cheaper_gasoline=len(sw), models=len(g), share_of_hybrid_owners=n.reindex(sw).sum() / n.sum(),
                     their_home_gwh_ref=h0.reindex(sw).sum(), their_home_gwh_run=hp.reindex(sw).fillna(0).sum(), rev_musd=c / 100 * tot, pct_rstar=c * tot / R,
                     rev_end_musd=c / 100 * lim, pct_rstar_end=c * lim / R))
B = pd.DataFrame(rows); B.round(3).to_csv(OUT / "hybrid_bound.csv", index=False); pd.set_option("display.width", 250); print(B.round(2).to_string(index=False))
print(f"closing rate: simulated {np.interp(R, [0] + B.rev_musd.tolist(), [0] + B.cents.tolist()):.2f} c, at the end point {np.interp(R, [0] + B.rev_end_musd.tolist(), [0] + B.cents.tolist()):.2f} c")
