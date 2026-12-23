#!/usr/bin/env python3
"""Adoption response: who would not buy an electric vehicle under each instrument, and what it costs.

1. Each licensed adult's annual cost of owning an EV under each instrument: the flat fee; the per-mile rate x own
   miles; for a surcharge, the money-metric loss of simulated owners (welfare.py), imputed to every candidate as cell
   means (county x income x single-family x employment, coarser cells below 25 owners). Every scenario is covered:
   flat fees (closing, enacted), per-mile charges (all roads, interstate and
   corridor tolls at each rate), every home and public surcharge rate and the combined surcharge.
2. The ownership logit has no cost term and none is borrowed: the response is computed over a sweep of the cost
   coefficient, GRID = fall in the log-odds of ownership (%) per $1,000 of eight-year present value at 5%.
   logit(p1) = logit(p0) + beta_c x PV x cost, county constants fixed. Published values, for orientation only:
   2.6 (purchase incentives, Jenn et al. 2018), 3.8 (price elasticity -2.1 at $55,000, Muehlegger and Rapson 2022),
   18-33 (survey on a $100 annual fee) and 42 (state panel, short run; both Jenn 2018).
3. Direct evidence on annual fees (Jenn 2018, UC Davis): sales fell 0.24% per dollar of fee at enactment; in a survey
   11% of battery-electric and 19% of plug-in hybrid buyers would not have bought with a $100 fee. Applied to the
   flat fees only, compounding per $100 (extrapolation beyond the surveyed $100).
 -> week_out/adoption.csv, adoption_groups.csv (change by income band, dwelling, county type), adoption_fee_evidence.csv,
    adoption_cache.npz"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cfg import *
cu = __import__("coef_uncertainty"); own, INTERIM = cu.own, cu.INTERIM
GRID = [0.5, 1, 2, 3, 5, 7.5, 10, 15, 20, 30, 45]; COEFS = [(x, -x / 100 / 1000) for x in GRID]
TAX = 0.466; PV = sum(1 / 1.05 ** t for t in range(1, 9)); CO2_KG_GAL, SCC = 8.887, 190.0
RS = pd.read_csv(OUT / "rstar.csv").iloc[0]; RSTAR = RS.rstar_musd
CL = pd.read_csv(OUT / "closing_rates.csv").set_index("instrument")
HOME_CLOSE = float(CL.loc["Residential surcharge", "sim_close_c"])
PUB_BEST = int(CL.loc["Public surcharge", "max_at_c"])

def agent_costs():
    per = pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person", "home_county", "hh_income_detailed", "home_type", "employment_status"]).set_index("person")
    out = pd.DataFrame(index=per.index); L = lambda r: pd.read_csv(OUT / "raw" / f"loss_{r}.csv").set_index("person").reindex(per.index)
    hc = [c for c in HOME_C if (OUT / "raw" / f"loss_sw_home_{c}c.csv").exists()]
    pc = [c for c in PUB_C if (OUT / "raw" / f"loss_sw_pub_{c}c.csv").exists()]
    for c in hc: d = L(f"sw_home_{c}c"); out[f"loss_home_{c}"], out[f"tax_home_{c}"] = d.loss_usd_yr, d.tax_usd_yr
    for c in pc: d = L(f"sw_pub_{c}c"); out[f"loss_pub_{c}"], out[f"tax_pub_{c}"] = d.loss_usd_yr, d.tax_usd_yr
    if (OUT / "raw" / "loss_sw_T4.csv").exists(): d = L("sw_T4"); out["loss_comb"], out["tax_comb"] = d.loss_usd_yr, d.tax_usd_yr
    for name, rates in TOLLS.items():                         # tolls: the cost is the toll paid (re-routing time is not valued)
        for rate, run in rates.items():
            f = OUT / "raw" / f"tollpay_{run}.csv"
            if f.exists():
                t = pd.read_csv(f).set_index("person").toll_usd_yr.reindex(per.index).fillna(0.0); out[f"loss_toll_{run}"] = t; out[f"tax_toll_{run}"] = t
    if np.isfinite(HOME_CLOSE):                               # closing residential rate: linear between the bracketing runs
        lo = max([0] + [c for c in hc if c <= HOME_CLOSE]); hi = min([c for c in hc if c >= HOME_CLOSE] or [max(hc)])
        w = 0 if hi == lo else (HOME_CLOSE - lo) / (hi - lo)
        for k in ("loss", "tax"):
            a = 0 if lo == 0 else out[f"{k}_home_{lo}"]; out[f"{k}_home_close"] = a + w * (out[f"{k}_home_{hi}"] - a) if hi != lo else out[f"{k}_home_{hi}"]
    per["income"] = per.hh_income_detailed; per["single_family"] = per.home_type.isin([1, 2]).astype(float); per["home_county"] = per.home_county.astype(str)
    return per.join(out), hc, pc

def impute(cand, src, cols):
    levels = [["home_county", "income", "single_family", "employment_status"], ["home_county", "single_family", "employment_status"],
              ["income", "single_family", "employment_status"], ["single_family", "employment_status"], ["single_family"]]
    res = {}
    for col in cols:
        v = pd.Series(np.nan, index=cand.index)
        for keys in levels:
            g = src.groupby(keys)[col].agg(["mean", "size"]); g = g[g["size"] >= 25]["mean"].rename("m").reset_index()
            m = cand[keys].merge(g, on=keys, how="left")["m"]; m.index = cand.index; v = v.fillna(m)
        res[col] = v.fillna(src[col].mean()).to_numpy()
    return res

def main():
    cand = cu.candidates(); owners = pd.read_parquet(INTERIM / "ev_owners.parquet"); agents = pd.read_csv(OUT / "bench_per_agent.csv")
    mva_tot, mva_bev = own.load_mva(); cand["employment_status"] = pd.to_numeric(cand["employment_status"], errors="coerce")
    X = np.column_stack([cand[k].to_numpy(float) for k in cu.BETA]); z = X @ np.array([cu.BETA[k] for k in cu.BETA])
    county = cand.home_county.to_numpy(); p0 = np.empty_like(z)
    for c in np.unique(county):                                # calibrate county constants as the pipeline does
        ix = np.flatnonzero(county == c); zc = z[ix]; t = mva_tot.get(c, 0); d = np.log(t / len(ix)) - np.median(zc)
        for _ in range(50):
            pc_ = 1 / (1 + np.exp(-(zc + d))); f = pc_.sum() - t
            if abs(f) < 1e-6: break
            d -= f / max((pc_ * (1 - pc_)).sum(), 1e-9)
        p0[ix] = pc_
    vmt = cu.impute_vmt(cand, owners, agents)
    k = agents.assign(r=agents.uf / agents.mpg_counterfactual).groupby("ev_type").r.mean()
    bev = np.array([mva_bev.get(c, 0.738) for c in county])
    gal = vmt * (bev * k["BEV"] + (1 - bev) * k["PHEV"]) * A; g = gal * TAX
    scale = RSTAR / ((p0 * g).sum() / 1e6)
    ac, hc, pc = agent_costs()
    cand2 = cand[["home_county", "income", "single_family", "employment_status"]].copy(); cand2["home_county"] = cand2.home_county.astype(str)
    cols = [c for c in ac.columns if c.startswith(("loss_", "tax_"))]
    imp = impute(cand2, ac.dropna(subset=["employment_status"]), cols)
    fee = RS.flat_fee_usd; permile = RS.rate_c / 100 * vmt * A
    INSTR = [(f"Flat fee ${fee:.0f}/yr", np.full(len(cand), fee), np.full(len(cand), fee)), (f"Per-mile {RS.rate_c:.2f} c", permile, permile)]
    if "loss_home_close" in imp: INSTR.append((f"Home surcharge {HOME_CLOSE:.1f} c/kWh (closing)", imp["loss_home_close"], imp["tax_home_close"]))
    md = bev * 125.0 + (1 - bev) * 100.0; INSTR.append(("Maryland fee (enacted)", md, md))
    for name, rates in TOLLS.items():
        for rate, run in sorted(rates.items()):
            if f"loss_toll_{run}" in imp: INSTR.append((f"Per-mile, {name} only {rate:g} c", imp[f"loss_toll_{run}"], imp[f"tax_toll_{run}"]))
    if "loss_comb" in imp: INSTR.append(("Combined surcharge 5 c public, 2 c home", imp["loss_comb"], imp["tax_comb"]))
    INSTR += [(f"Home surcharge {c} c/kWh", imp[f"loss_home_{c}"], imp[f"tax_home_{c}"]) for c in hc]
    INSTR += [(f"Public surcharge {c} c/kWh", imp[f"loss_pub_{c}"], imp[f"tax_pub_{c}"]) for c in pc]
    income = cand.income.to_numpy(); mf = cand.single_family.to_numpy() == 0; l0 = np.log(p0 / (1 - p0))
    np.savez_compressed(OUT / "adoption_cache.npz", p0=p0, g=g, gal=gal, vmt=vmt, mf=mf, income=income, scale=scale, names=np.array([n for n, _, _ in INSTR]),
                        cost=np.vstack([np.maximum(c, 0) for _, c, _ in INSTR]), tax=np.vstack([t for _, _, t in INSTR]))
    rows = []
    for lab, bc in COEFS:
        for name, cost, tax in INSTR:
            cost = np.maximum(cost, 0); p1 = 1 / (1 + np.exp(-(l0 + bc * PV * cost))); dp = p0 - p1
            rev0 = (p0 * tax).sum() / 1e6 * scale; rev1 = (p1 * tax).sum() / 1e6 * scale
            rows.append(dict(cost_coef=lab, instrument=name, mean_annual_cost=(p0 * cost).sum() / p0.sum(), owners_change_pct=-100 * dp.sum() / p0.sum(),
                             rstar_after=(p1 * g).sum() / 1e6 * scale, revenue_before=rev0, revenue_after=rev1, gas_tax_recaptured=(dp * g).sum() / 1e6 * scale,
                             gallons_not_displaced_m=(dp * gal).sum() / 1e6 * scale, climate_cost_musd=(dp * gal).sum() * scale * CO2_KG_GAL / 1000 * SCC / 1e6,
                             climate_cost_per_rev_dollar=(dp * gal).sum() * scale * CO2_KG_GAL / 1000 * SCC / (rev1 * 1e6) if rev1 > 0 else np.nan,
                             deterred_vmt_vs_fleet=((dp * vmt).sum() / dp.sum()) / ((p0 * vmt).sum() / p0.sum()),
                             deterred_multifamily_share=dp[mf].sum() / dp.sum(), fleet_multifamily_share=p0[mf].sum() / p0.sum(),
                             deterred_low_income_share=dp[income <= 3].sum() / dp.sum(), fleet_low_income_share=p0[income <= 3].sum() / p0.sum()))
    t = pd.DataFrame(rows); t.round(4).to_csv(OUT / "adoption.csv", index=False)
    # who is deterred: change in expected owners within each group, every instrument and coefficient
    CORE = {"24510", "24031", "24033"}; SUB = {"24003", "24005", "24027", "24021", "24025", "24013", "24017"}
    cs = cand.home_county.astype(str).str.replace(r"\.0$", "", regex=True)
    region = np.where(cs.isin(CORE), "Metropolitan core", np.where(cs.isin(SUB), "Suburban", "Rural and small-town"))
    q5 = pd.qcut(pd.Series(vmt).rank(method="first"), 5, labels=["1 (lowest)", "2", "3", "4", "5 (highest)"]).astype(str).to_numpy()
    ten = pd.to_numeric(cand.get("home_ownership", pd.Series(np.nan, index=cand.index)), errors="coerce").map({1: "Owner", 2: "Renter"}).fillna("Other").to_numpy()
    G = {"income": income.astype(int), "dwelling": np.where(mf, "Multi-family", "Single-family"), "region": region,
         "mileage": q5, "tenure": ten, "county": cs.to_numpy()}
    grows = []
    for lab, bc in COEFS:
        for name, cost, tax in INSTR:
            p1 = 1 / (1 + np.exp(-(l0 + bc * PV * np.maximum(cost, 0)))); dp = p0 - p1
            for gname, gv in G.items():
                d = pd.DataFrame(dict(g=gv, p0=p0, dp=dp, cost=p0 * np.maximum(cost, 0))).groupby("g").sum()
                for k, r in d.iterrows():
                    grows.append(dict(cost_coef=lab, instrument=name, group=gname, value=k, owners_before=r.p0 * scale, change_pct=-100 * r.dp / r.p0,
                                      mean_annual_cost=r.cost / r.p0, owner_share=r.p0 / p0.sum(), deterred_share=r.dp / dp.sum() if dp.sum() > 0 else np.nan))
    pd.DataFrame(grows).round(4).to_csv(OUT / "adoption_groups.csv", index=False)
    # direct evidence on annual fees (Jenn 2018): applies to flat fees only
    bev_share = float((agents.ev_type == "BEV").mean()); ev = []
    for name, f_bev, f_phev in ((f"Flat fee ${fee:.0f}/yr", fee, fee), ("Maryland fee (enacted)", 125.0, 100.0)):
        surv = bev_share * (1 - 0.89 ** (f_bev / 100)) + (1 - bev_share) * (1 - 0.81 ** (f_phev / 100))
        reg = bev_share * (1 - np.exp(-0.0024 * f_bev)) + (1 - bev_share) * (1 - np.exp(-0.0024 * f_phev))
        cen = t[(t.cost_coef == 3) & (t.instrument.str.startswith("Flat fee $"))].owners_change_pct.iloc[0] * (bev_share * f_bev + (1 - bev_share) * f_phev) / fee
        ev.append(dict(instrument=name, sales_change_survey_pct=-100 * surv, sales_change_regression_pct=-100 * reg, sweep_at_3_pct=cen))
    pd.DataFrame(ev).round(3).to_csv(OUT / "adoption_fee_evidence.csv", index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(t[["cost_coef", "instrument", "mean_annual_cost", "owners_change_pct", "revenue_after", "climate_cost_per_rev_dollar", "deterred_multifamily_share"]].round(3).to_string(index=False)); print(pd.DataFrame(ev).round(2).to_string(index=False))
if __name__ == "__main__": main()
