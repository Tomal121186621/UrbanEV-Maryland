#!/usr/bin/env python3
"""Who pays. Each instrument's tax payments per owner (advantage.py -> tax_per_agent.csv: fees, the surcharge on energy
charged on days 2-5 including unplanned fast charging, tolls) against the fuel tax the owner displaced.

Instruments are compared at equal yield: each payment is set against the displaced fuel tax scaled to the instrument's
own revenue, so the measures show who pays and not how much is raised. Surcharges and tolls are taken at the simulated
rate nearest the one that raises R*: residential 6 c/kWh, public 50 c/kWh, interstate 3 c/mi, corridor 5.7 c/mi.
  incidence_summary.csv  Suits index, lowest and highest income band (payment / fuel tax), apartment / detached-house
                         payment, mean payment minus fuel tax of plug-in hybrids and of battery-electric vehicles
  incidence_bands.csv    mean payment per owner by income band, scaled to R*, and the fuel tax displaced
  incidence_groups.csv   payment minus fuel tax at equal yield by dwelling, powertrain and county type (mean, quartiles)
  portfolio_bands.csv, portfolios.csv   Maryland's enacted fee topped up to R* by each instrument: payment / fuel tax by band
  energy_policy_overleaf/tables/scorecard_tab.tex   comparison table (with static.csv, tolls.csv, welfare.csv, advantage_groups.csv)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
T = pd.read_csv(OUT / "tax_per_agent.csv").set_index("person"); RS = pd.read_csv(OUT / "rstar.csv").iloc[0]
fuel = T.displaced_tax; R = fuel.sum(); N = len(T)
# Income bands. The four survey bands under $50,000 hold 134, 179, 424 and 880 simulated owners (4.4% of the fleet together);
# they are pooled into one band, labelled 25000, so that no reported ratio rests on a few dozen payers.
T["band"] = np.where(T.income_usd < 50000, 25000.0, T.income_usd); BANDS = sorted(T.band.unique())
CORE = {24510, 24031, 24033}; SUB = {24003, 24005, 24027, 24021, 24025, 24013, 24017}      # Baltimore City, Montgomery, Prince George's; the seven suburban counties
T["region"] = np.where(T.home_county.isin(CORE), "Metropolitan core", np.where(T.home_county.isin(SUB), "Suburban", "Rural, small-town"))
T["dwelling"] = T.home_type.map({1: "Detached house", 2: "Attached house", 3: "Apartment"}).fillna("Other")
T["powertrain"] = T.ev_type.map({"BEV": "Battery-electric", "PHEV": "Plug-in hybrid"})
INS = [("Flat fee", "Flat fee", f"\\$\\feeClose/yr"), ("Maryland fee (enacted)", "Maryland fee (enacted)", "\\$125 / \\$100"),
       ("Per-mile, all roads", "Per-mile, all roads", "\\rucRate\\,\\textcent/mi"), ("Per-mile, freeways", "Per-mile, interstate only 3 c", "3.0\\,\\textcent/mi"),
       ("Per-mile, corridors", "Per-mile, corridor only 5.7 c", "5.7\\,\\textcent/mi"), ("Residential surcharge", "Residential surcharge 6 c/kWh", "6\\,\\textcent/kWh"),
       ("Public surcharge", "Public surcharge 50 c/kWh", "50\\,\\textcent/kWh")]
INS = [x for x in INS if f"tax_{x[1]}" in T]

def suits(pay):
    """Suits (1977) index over owners: 1 - 2 x area under the concentration curve of payments against cumulative income."""
    d = pd.DataFrame(dict(p=pay, y=T.income_usd)).groupby(T.income_usd).sum().sort_index()
    X = np.r_[0, d.y.cumsum() / d.y.sum()]; Y = np.r_[0, d.p.cumsum() / d.p.sum()]
    return float(1 - 2 * np.trapezoid(Y, X))

rows, bands, groups = [dict(instrument="Fuel tax displaced", pct_rstar=100.0, suits=suits(fuel))], {"owners": T.groupby("band").size() * SAMPLE, "fuel_tax": fuel.groupby(T.band).mean()}, []
for lab, col, _ in INS:
    pay = T[f"tax_{col}"]; k = pay.sum() / R; ref = fuel * k; b = pd.DataFrame(dict(pay=pay, ref=ref)).groupby(T.band).sum(); diff = pay - ref
    rows.append(dict(instrument=lab, source=col, pct_rstar=100 * k, suits=suits(pay), low_band_ratio=b.pay.iloc[0] / b.ref.iloc[0], high_band_ratio=b.pay.iloc[-1] / b.ref.iloc[-1],
                     apt_vs_detached=pay[T.home_type == 3].mean() / pay[T.home_type == 1].mean(), nohome_vs_home=pay[~T.home_charger].mean() / pay[T.home_charger].mean(),
                     phev_minus_fuel=diff[T.ev_type == "PHEV"].mean(), bev_minus_fuel=diff[T.ev_type == "BEV"].mean(), share_paying_nothing=float((pay <= 0.005).mean())))
    bands[lab] = (pay / k).groupby(T.band).mean()                                                       # scaled to R*
    for g in ("dwelling", "powertrain", "region"):
        q = (diff / k).groupby(T[g]).describe(percentiles=[0.25, 0.5, 0.75])
        for v, r in q.iterrows(): groups.append(dict(instrument=lab, group=g, value=v, owners=r["count"] * SAMPLE, mean=r["mean"], p25=r["25%"], median=r["50%"], p75=r["75%"]))
S = pd.DataFrame(rows); S.round(4).to_csv(OUT / "incidence_summary.csv", index=False); B = pd.DataFrame(bands).reindex(BANDS); B.index.name = "income_usd"
for lab, _, _ in INS: B[f"ratio_{lab}"] = B[lab] / B.fuel_tax
B.round(3).to_csv(OUT / "incidence_bands.csv"); pd.DataFrame(groups).round(2).to_csv(OUT / "incidence_groups.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); print(S.round(3).to_string(index=False)); print(B.round(2).to_string())
e_miles = (T.miles * np.where(T.ev_type == "BEV", 1.0, pd.read_csv(OUT / "bench_per_agent.csv").set_index("vehicle_id").uf.reindex(T.index))).sum()
print(f"R* in the sample ${R * SAMPLE / 1e6:.2f}M; rate on electric miles only {100 * R / e_miles:.2f} c/mi; flat fee lowest band overcharge {100 * (B['ratio_Flat fee'].iloc[0] - 1):.0f}%")

# ---- portfolio: the enacted fee topped up to R*. The top-up is the simulated run nearest the residual, scaled to it.
fee = T["tax_Maryland fee (enacted)"]; gap = R - fee.sum()
TOP = [("Enacted fee alone", None, None), ("Enacted fee + per-mile", "Per-mile, all roads", "c/mi"), ("Enacted fee + freeway per-mile", "Per-mile, interstate only 1.5 c", "c/mi"),
       ("Enacted fee + residential surcharge", "Residential surcharge 3 c/kWh", "c/kWh"), ("Enacted fee + public surcharge", "Public surcharge 25 c/kWh", "c/kWh")]
pb, pf = [], []
for lab, col, unit in TOP:
    if col and f"tax_{col}" not in T: continue
    top = 0.0 if col is None else T[f"tax_{col}"] * gap / T[f"tax_{col}"].sum(); pay = fee + top
    base = None if col is None else (float(RS.rate_c) if col == "Per-mile, all roads" else float(col.split()[-2])); rate = None if col is None else base * (gap / T[f"tax_{col}"].sum())
    ratio = pay.groupby(T.band).sum() / (fuel * pay.sum() / R).groupby(T.band).sum()
    for inc, v in ratio.items(): pb.append(dict(portfolio=lab, income_usd=inc, ratio=v))
    pf.append(dict(portfolio=lab, residual_rate=None if rate is None else (f"{rate:.2f} {unit}" if unit == "c/mi" else f"{rate:.1f} {unit}" if rate < 10 else f"{rate:.0f} {unit}"), pct_rstar=100 * pay.sum() / R, low_band_ratio=ratio.iloc[0], high_band_ratio=ratio.iloc[-1],
                   apt_vs_detached=pay[T.home_type == 3].mean() / pay[T.home_type == 1].mean()))
pd.DataFrame(pb).round(4).to_csv(OUT / "portfolio_bands.csv", index=False); PF = pd.DataFrame(pf); PF.round(4).to_csv(OUT / "portfolios.csv", index=False)
print("residual rates:", {l: round(float(c.split()[-2]) * gap / T[f"tax_{c}"].sum(), 3) for l, c, _ in TOP[2:] if f"tax_{c}" in T})
print(f"residual after the enacted fee ${gap * SAMPLE / 1e6:.2f}M ({100 * gap / R:.0f}% of R*)"); print(PF.round(3).to_string(index=False))

# ---- comparison table
st = pd.read_csv(OUT / "static.csv"); tl = pd.read_csv(OUT / "tolls.csv").set_index("run"); w = pd.read_csv(OUT / "welfare.csv").set_index("run") if (OUT / "welfare.csv").exists() else None
G = pd.read_csv(OUT / "advantage_groups.csv"); G = G[G.group == "all"].set_index("instrument").share_advantage_gone
static = {"Per-mile, freeways": tl.static_error_pct.get("sw_T6r"), "Per-mile, corridors": tl.static_error_pct.get("sw_T5r"),
          "Residential surcharge": st[(st.instrument == "Residential surcharge") & (st.cents == 6)].static_overstates_pct.iloc[0],
          "Public surcharge": st[(st.instrument == "Public surcharge") & (st.cents == 50)].static_overstates_pct.iloc[0]}
# share of the remaining gap the instrument covers if every owner left with no running-cost advantage gives up the vehicle (advantage.py)
XB = pd.read_csv(OUT / "advantage_exit_bound.csv").set_index("instrument").bound_cover_of_remaining_gap
num = lambda v, f: f.format(v).replace("-", "$-$")
NAME = {"Per-mile, all roads": "Per-mile charge", "Per-mile, freeways": "Freeway charge", "Per-mile, corridors": "Corridor toll"}   # the names used in the text
out = []
for (lab, col, rate), (_, r) in zip(INS, S.iloc[1:].iterrows()):
    pct = 100 * T[f"tax_{col}"].sum() * SAMPLE / 1e6 / float(RS.rstar_musd)                                   # of the full-fleet R*, as everywhere else in the paper
    out.append(f"{NAME.get(lab, lab)} & {rate} & {pct:.0f} & $+${static.get(lab, 0.0):.0f} & {num(r.suits, '{:.2f}')} & {r.low_band_ratio:.2f} & {r.apt_vs_detached:.2f} & {100 * G[col]:.0f} & {100 * XB[col]:.0f} \\\\")
(H.parent / "energy_policy_overleaf/tables/scorecard_tab.tex").write_text("\n".join(out) + "\n"); print("\n".join(out))
