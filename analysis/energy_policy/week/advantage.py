#!/usr/bin/env python3
"""Running-cost advantage of each simulated electric vehicle over a comparable gasoline car, and the share of it each
instrument removes. Nothing is borrowed: every term is a simulated quantity or a posted price.

  gasoline car   annual miles / class-matched mpg x the pump price (fuel tax included) of the grade of gasoline the EPA lists
                 for that car, regular or premium (research/comparison_car_fuel_grade.csv)
  electric car   the energy the owner's annual driving needs x the average price the owner paid per kWh in the run on
                 days 2-5 (venue prices, the run's surcharge, unplanned fast charging at the fast price, gasoline burnt
                 by a plug-in hybrid when its battery is empty); plus tolls
  advantage      gasoline car - electric car in the reference run (dollars a year)
  removed        (electric-car cost under the instrument, tax included - reference cost) / advantage
Fees and the universal per-mile charge change no behaviour in the simulation and are added to the reference cost;
surcharge and toll scenarios use their own converged run, so the owner's response is included.
 -> week_out/advantage_per_agent.csv, advantage_groups.csv, advantage_summary.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from extract import unmet
from usebasis import factor
GAS = 3.881; GAS_PREMIUM = 4.805; K = A / NWIN          # AAA Maryland pump prices, 16 July 2026, as in the hybrids' gasoline cost
per = pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person", "evType", "evModel", "income", "hh_income_detailed", "home_type", "home_county", "homeChargerPower", "home_ownership", "phevGasCostPerKwh"]).set_index("person")
b = pd.read_csv(OUT / "bench_per_agent.csv").set_index("vehicle_id").reindex(per.index); RS = pd.read_csv(OUT / "rstar.csv").iloc[0]
bev = per.evType == "BEV"
# Fuel grade (EPA fuelType1): of each comparison car, and of each plug-in hybrid's own engine. Two hybrid models (Lexus NX/RX,
# Mazda CX-90) were simulated with gasoline at the regular price although the EPA lists premium; their gasoline is costed at premium here.
FG = pd.read_csv(ROOT / "research/comparison_car_fuel_grade.csv").set_index("ev_type")
GASP = per.evModel.map(FG.grade_used).map({"regular": GAS, "premium": GAS_PREMIUM}); assert GASP.notna().all()
OWN = per.evModel.map(((FG.own_gasoline_epa == "premium") & (FG.own_gasoline_simulated == "regular")).map({True: GAS_PREMIUM / GAS, False: 1.0})).fillna(1.0)

miles = b.daily_base_vmt_mi * A
def window(run, pub_sur=0.0, home_sur=0.0):
    """Per owner on days 2-5: dollars paid for energy (grid, unplanned fast charging, hybrid gasoline) and the kWh they cover."""
    s = sessions(run, cols=["person_id", "time_start_s", "time_end_s", "energy_kwh", "charger_type"]); s["kwh"] = s.energy_kwh * frac(s, *WIN)
    price = s.charger_type.map(BASE_PRICE).fillna(0.0) + np.where(s.charger_type.isin(PUBX), pub_sur, 0.0) + np.where(s.charger_type == "home", home_sur, 0.0)
    c = (s.kwh * price).groupby(s.person_id).sum().reindex(per.index).fillna(0.0); e = s.groupby("person_id").kwh.sum().reindex(per.index).fillna(0.0)
    u = unmet(run); u = u[(u.t >= WIN[0]) & (u.t < WIN[1])].groupby("person").kwh.sum().reindex(per.index).fillna(0.0)
    return c + np.where(bev, u * (BASE_PRICE["DCFC"] + pub_sur), 0.0), pd.Series(np.where(bev, 0.0, u * per.phevGasCostPerKwh.fillna(0.0) * OWN), per.index), e + u

_c0, _g0, _e0 = window(REF)
E_MODEL = (_e0.groupby(per.evModel).sum() / (b.daily_base_vmt_mi * NWIN).groupby(per.evModel).sum())      # kWh per mile by model, reference run
NEED = per.evModel.map(E_MODEL) * miles                                                                    # kWh a year each owner's driving needs
CELL = [bev, per.homeChargerPower.fillna(0) > 0]

def ev_cost(run, pub_sur=0.0, home_sur=0.0, gas_scale=1.0):
    """Dollars a year each owner pays to run the electric vehicle in `run`: the energy the owner's driving needs (model
    consumption x miles) at the average price the owner paid per kWh on days 2-5, venue mix, unplanned fast charging,
    hybrid gasoline and surcharges included; plus tolls. Pricing the energy needed, not the energy charged in the
    window, keeps an owner who happened to charge more or less than they used in those four days from being mispriced.
    Owners with no energy in the window take the mean price of their powertrain and home-charger group."""
    c, g_, e = (_c0, _g0, _e0) if (run, pub_sur, home_sur) == (REF, 0.0, 0.0) else window(run, pub_sur, home_sur)
    c = c + gas_scale * g_; p = (c / e).where(e > 0.5)                      # gas_scale: gasoline price relative to the baseline price
    p = p.fillna(pd.Series(c.groupby(CELL).transform("sum") / e.groupby(CELL).transform("sum"), index=per.index))
    out = p * NEED
    f = OUT / "raw" / f"toll_{run}.csv"
    if f.exists():
        t = pd.read_csv(f, header=None, names=["t", "person", "usd"]); out = out + t[(t.t >= WIN[0]) & (t.t < WIN[1])].groupby("person").usd.sum().reindex(per.index).fillna(0.0) * K
    return out

gas = miles / b.mpg_counterfactual * GASP; ev0 = ev_cost(REF); adv = gas - ev0
d = pd.DataFrame(dict(ev_type=per.evType, miles=miles, gas_car_usd=gas, ev_usd=ev0, advantage_usd=adv, income_band=per.hh_income_detailed,
                      home_charger=per.homeChargerPower.fillna(0) > 0, multi_family=~per.home_type.isin([1, 2])))
INS = {"Flat fee": pd.Series(RS.flat_fee_usd, per.index), "Maryland fee (enacted)": pd.Series(np.where(bev, 125.0, 100.0), per.index), "Per-mile, all roads": RS.rate_c / 100 * miles}
def tax_paid(run, pub_sur=0.0, home_sur=0.0):
    """Dollars a year each owner pays the state in `run`: the surcharge on energy charged on days 2-5 (planned sessions) and,
    separately, on unplanned fast charging; plus tolls."""
    s = sessions(run, cols=["person_id", "time_start_s", "time_end_s", "energy_kwh", "charger_type"]); s["kwh"] = s.energy_kwh * frac(s, *WIN)
    if BASIS: s["kwh"] *= s.person_id.map(factor(run)).fillna(1.0).to_numpy()
    t = (s.kwh * (np.where(s.charger_type.isin(PUBX), pub_sur, 0.0) + np.where(s.charger_type == "home", home_sur, 0.0))).groupby(s.person_id).sum().reindex(per.index).fillna(0.0) * K
    u = unmet(run); u = u[(u.t >= WIN[0]) & (u.t < WIN[1])].groupby("person").kwh.sum().reindex(per.index).fillna(0.0)
    f = OUT / "raw" / f"toll_{run}.csv"
    if f.exists():
        q = pd.read_csv(f, header=None, names=["t", "person", "usd"]); t = t + q[(q.t >= WIN[0]) & (q.t < WIN[1])].groupby("person").usd.sum().reindex(per.index).fillna(0.0) * K
    return t, pd.Series(np.where(bev, u * pub_sur, 0.0), per.index) * K
TAX = {n: (pay, pay * 0.0) for n, pay in INS.items()}                      # a fee or the universal per-mile charge: the payment is the tax
SCEN = [(f"Public surcharge {c} c/kWh", f"sw_pub_{c}c", c / 100, 0.0, REF) for c in PUB_C] + [(f"Residential surcharge {c} c/kWh", f"sw_home_{c}c", 0.0, c / 100, REF) for c in HOME_C]
SCEN += [("Combined surcharge", "sw_T4", 0.05, 0.02, REF)] + [(f"Per-mile, {n} only {r:g} c", run, 0.0, 0.0, BASE) for n, rates in TOLLS.items() for r, run in rates.items()]
for name, run, ps, hs, ref in SCEN:
    if not TEST and done(run) and (OUT / "raw" / f"unmet_{run}.csv").exists() and done(ref) and (OUT / "raw" / f"unmet_{ref}.csv").exists():
        INS[name] = ev_cost(run, ps, hs) - (ev0 if ref == REF else ev_cost(ref)); TAX[name] = tax_paid(run, ps, hs)
for n, pay in INS.items(): d[f"pay_{n}"] = pay
d.round(2).to_csv(OUT / "advantage_per_agent.csv")
# tax actually paid to the state per owner (surcharge on energy charged on days 2-5 and on unplanned fast charging, tolls, fees), for incidence.py
T = pd.DataFrame(dict(ev_type=per.evType, miles=miles, displaced_tax=b.state_tax_gap_day_usd * A, income_usd=b.income_usd, home_type=per.home_type, home_county=per.home_county,
                      home_ownership=per.home_ownership, home_charger=d.home_charger))
for n, (pl, un) in TAX.items(): T[f"tax_{n}"] = pl + un
T.round(2).to_csv(OUT / "tax_per_agent.csv")
v = d[(d.miles > 0)].copy(); pos = v[v.advantage_usd > 0]
v["mi_bin"] = pd.cut(v.miles, [0, 5000, 7500, 10000, 15000, 20000, 30000, 1e6], labels=["<5", "5–7.5", "7.5–10", "10–15", "15–20", "20–30", ">30"])
GROUPS = {"all": pd.Series("all", v.index), "mileage": v.mi_bin.astype(str), "powertrain": v.ev_type, "home_charger": v.home_charger.map({True: "Home charger", False: "No home charger"}),
          "dwelling": v.multi_family.map({True: "Multi-family", False: "Single-family"}), "income": v.income_band.astype("Int64").astype(str)}
rows = []
for n in INS:
    pay = v[f"pay_{n}"]; share = pay / v.advantage_usd
    for g, key in GROUPS.items():
        for k, ix in v.groupby(key).groups.items():
            a, p_ = v.advantage_usd[ix], pay[ix]; sh = share[ix][a > 0]
            rows.append(dict(instrument=n, group=g, value=k, owners=len(ix) * SAMPLE, mean_miles=v.miles[ix].mean(), mean_advantage=a.mean(), mean_payment=p_.mean(),
                             removed_of_group_total=p_.sum() / a.sum(), median_removed=sh.median(), share_over_half=((p_ >= 0.5 * a) | (a <= 0)).mean(),
                             share_advantage_gone=((a - p_) <= 0).mean(), share_no_advantage_before=(a <= 0).mean()))
G = pd.DataFrame(rows); G.round(4).to_csv(OUT / "advantage_groups.csv", index=False)
# Owners left with no advantage against the revenue raised: the flat fee and the universal per-mile charge scaled from
# nothing to 150% of R*; every other instrument is one point at its own revenue (fees: payments; surcharges: energy.py)
CG = {"All owners": pd.Series(True, v.index), "Plug-in hybrids": v.ev_type == "PHEV", "No home charger": ~v.home_charger}
RSTAR = v["pay_Per-mile, all roads"].sum(); cur = []
def point(n, pay, x, kind):
    for g, m in CG.items():
        cur.append(dict(instrument=n, kind=kind, group=g, revenue_share=x, share_no_advantage=((v.advantage_usd - pay)[m] <= 0).mean(), removed=pay[m].sum() / v.advantage_usd[m].sum()))
for x in np.arange(0, 151, 5) / 100:
    for n in ("Flat fee", "Per-mile, all roads"): point(n, x * v[f"pay_{n}"], x, "line")
point("Maryland fee (enacted)", v["pay_Maryland fee (enacted)"], v["pay_Maryland fee (enacted)"].sum() / RSTAR, "point")
EF = OUT / "energy_by_run.csv"; E = energy_table() if EF.exists() else pd.DataFrame()
REV = E.rev_musd.dropna().to_dict() if "rev_musd" in E else {}                       # surcharges: energy.py; tolls: tolls.py
if (OUT / f"tolls{H72}.csv").exists(): REV.update(pd.read_csv(OUT / f"tolls{H72}.csv").set_index("run").revenue_musd.to_dict())
for name, run, ps, hs, ref in SCEN:
    if f"pay_{name}" in v and run in REV: point(name, v[f"pay_{name}"], REV[run] / RS.rstar_musd, "point")
pd.DataFrame(cur).round(4).to_csv(OUT / "advantage_curve.csv", index=False)
# Exit bound: revenue if every owner left with no running-cost advantage gave up the electric vehicle. Those owners stop
# paying the instrument and pay fuel tax again, so the gap shrinks by the fuel tax they displaced. No coefficient is involved:
# the simulation (everyone stays) is the upper bound on revenue and this is the lower bound.
gtax = (b.state_tax_gap_day_usd * A)[v.index]; eb = []
for n in INS:
    stay = (v.advantage_usd - v[f"pay_{n}"]) > 0; t, tu = TAX[n][0][v.index], TAX[n][1][v.index]
    eb.append(dict(instrument=n, owners_staying=stay.mean(), revenue_musd=(t + tu).sum() * SAMPLE / 1e6, revenue_unplanned_musd=tu.sum() * SAMPLE / 1e6, revenue_share_of_gap=(t + tu).sum() / gtax.sum(),
                   revenue_share_of_gap_planned_only=t.sum() / gtax.sum(), revenue_from_stayers=(t + tu)[stay].sum() / max((t + tu).sum(), 1e-9),
                   bound_revenue_share_of_gap=(t + tu)[stay].sum() / gtax.sum(), gap_remaining=gtax[stay].sum() / gtax.sum(), bound_cover_of_remaining_gap=(t + tu)[stay].sum() / gtax[stay].sum()))
EB = pd.DataFrame(eb); EB.round(4).to_csv(OUT / "advantage_exit_bound.csv", index=False)
# Gasoline price: the advantage and the owners left without one at other pump prices (rates held at their baseline values)
gp = []
for P in (3.0, 3.5, GAS, 4.5, 5.0):
    a_ = (miles / b.mpg_counterfactual * GASP * P / GAS - ev_cost(REF, gas_scale=P / GAS))[v.index]      # P: the regular price; premium moves in proportion
    gp.append(dict(gasoline_usd_gal=P, mean_advantage=a_.mean(), none_before=(a_ <= 0).mean(), **{f"none_{n}": ((a_ - v[f"pay_{n}"]) <= 0).mean() for n in ("Flat fee", "Per-mile, all roads", "Maryland fee (enacted)")},
                   **{f"removed_{n}": v[f"pay_{n}"].sum() / a_.sum() for n in ("Flat fee", "Per-mile, all roads")}))
GP = pd.DataFrame(gp); GP.round(4).to_csv(OUT / "advantage_gasprice.csv", index=False)
pd.set_option("display.width", 250)
print(f"owners with miles {len(v):,} of {len(d):,}; mean miles {v.miles.mean():,.0f}; gasoline car ${v.gas_car_usd.mean():,.0f}, electric ${v.ev_usd.mean():,.0f}, advantage ${v.advantage_usd.mean():,.0f} (median ${v.advantage_usd.median():,.0f}); no advantage in the reference: {100 * (v.advantage_usd <= 0).mean():.1f}%")
print(G[G.group.isin(["all", "powertrain", "home_charger", "dwelling"])].drop(columns=["owners"]).round(3).to_string(index=False))
print(G[G.group == "mileage"].pivot(index="value", columns="instrument", values="removed_of_group_total").reindex(["<5", "5–7.5", "7.5–10", "10–15", "15–20", "20–30", ">30"]).round(3).to_string())
print(G[G.group == "mileage"].pivot(index="value", columns="instrument", values="share_advantage_gone").reindex(["<5", "5–7.5", "7.5–10", "10–15", "15–20", "20–30", ">30"]).round(3).to_string())
C = pd.DataFrame(cur); print(C[(C.kind == "point") | C.revenue_share.isin([0.25, 0.5, 0.75, 1.0, 1.25, 1.5])].pivot_table(index=["instrument", "revenue_share"], columns="group", values="share_no_advantage").round(3).to_string())
print(GP.round(3).to_string(index=False))
print(EB.round(3).to_string(index=False))
