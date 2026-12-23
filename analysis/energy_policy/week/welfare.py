#!/usr/bin/env python3
"""Money-metric welfare cost and excess burden of each charging surcharge.

The charging score of each agent's executed plan is in utils; the cost term is beta_i x dollars with the agent's own
income-scaled beta_i. The change in score between the reference run and a surcharge run, divided by |beta_i|, is the
agent's money-metric loss, including the non-monetary costs of adjusting (walking, low battery, gasoline).
Excess burden = drivers' loss - tax paid. The score covers the whole seven-day plan, so loss and tax paid are both
taken over the seven days and annualised x A / 7 (x 4 for the sample); the annual revenue reported elsewhere uses
days 2-5. Tax paid includes the public surcharge on unplanned fast charging: the score prices that energy at the
fast-charging price of the run (ChargingBehaviourScoring, bevEmergencyFastCharge), so it is in the loss as well.
The session in progress when the week ends is neither billed nor scored, so both sides leave it out.
Noise floor: the reference run against its second-seed replicate if there is one, otherwise against the no-policy
run with route choice (sw_base_r); a second stage of the reference is listed for comparison (its score is higher
only because 50 more iterations were run).  -> week_out/welfare.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from extract import scores, unmet
K = SAMPLE * A / DAYS / 1e6
beta = pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person", "hh_income_detailed"]).set_index("person")
beta["betaMoney"] = beta_money(REF)        # the coefficient the run used (cfg.beta_money), not the plan attribute
base = scores(REF)
bev = pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person", "evType"]).set_index("person").evType.reindex(beta.index) == "BEV"
def money(run): return -((scores(run) - base).reindex(beta.index) / beta.betaMoney.abs())   # $ per agent per seven days, + = worse off
noise = np.nan
for r in (REF + "_s2", "sw_base_r"):
    if r != REF and done(r) and (OUT / "raw" / f"scores_{r}.csv").exists(): noise = money(r).sum() * K; print(f"noise floor from {r}: {noise:+.2f} M$/yr"); break
if done(REF + "_b") and (OUT / "raw" / f"scores_{REF}_b.csv").exists(): print(f"second stage of the reference: {money(REF + '_b').sum() * K:+.2f} M$/yr")
POL = [(f"Public +{c}c", f"sw_pub_{c}c", "pub", c / 100) for c in PUB_C] + [(f"Home +{c}c", f"sw_home_{c}c", "home", c / 100) for c in HOME_C] + [("Combined +5c public, +2c home", "sw_T4", "comb", np.nan)]
rows = []
for lab, run, kind, c in POL:
    if not done(run): continue
    loss = money(run)
    u = unmet(run).groupby("person").kwh.sum().reindex(beta.index).fillna(0.0).where(bev, 0.0)   # unplanned fast charging, kWh over the seven days
    s = sessions(run, cols=["person_id", "charger_type", "energy_kwh"])
    if kind == "comb":
        paid = s[s.charger_type.isin(PUBX)].groupby("person_id").energy_kwh.sum().mul(0.05).add(s[s.charger_type == "home"].groupby("person_id").energy_kwh.sum().mul(0.02), fill_value=0)
        up = u * 0.05
    else:
        q = s[s.charger_type.isin(PUBX)] if kind == "pub" else s[s.charger_type == "home"]
        paid = q.groupby("person_id").energy_kwh.sum() * c; up = u * (c if kind == "pub" else 0.0)
    paid = paid.reindex(beta.index).fillna(0.0) + up
    T = paid.sum() * K; L = loss.sum() * K
    low = loss[beta.hh_income_detailed <= 3].mean(); high = loss[beta.hh_income_detailed >= 8].mean()
    rows.append(dict(instrument=lab, run=run, kind=kind, rate=c, tax_paid_musd=T, tax_unplanned_musd=up.sum() * K, driver_loss_musd=L, excess_burden_musd=L - T,
                     eb_per_dollar=(L - T) / T, loss_low_vs_high_income=low / high, noise_floor_musd=abs(noise)))
    pd.DataFrame({"loss_usd_yr": loss * A / DAYS, "tax_usd_yr": paid.reindex(beta.index).fillna(0) * A / DAYS}).round(3).to_csv(OUT / "raw" / f"loss_{run}.csv")
t = pd.DataFrame(rows); t.round(4).to_csv(OUT / "welfare.csv", index=False)
pd.set_option("display.width", 250); print(t.round(3).to_string(index=False))
