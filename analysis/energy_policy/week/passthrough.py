#!/usr/bin/env python3
"""Operator pass-through bounds on the public surcharge. A surcharge t is levied per public kWh; operators pass a
share theta to drivers. Drivers respond to theta x t, so the state collects t x Q(theta x t), with Q the simulated
public energy at each rate (log-linear interpolation). Operators absorb (1 - theta) x t x Q. -> week_out/pass_through*.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
e = energy_table()
RSTAR = float(pd.read_csv(OUT / "rstar.csv").rstar_musd.iloc[0]) if (OUT / "rstar.csv").exists() else 33.27
cs = [c for c in PUB_C if f"sw_pub_{c}c" in e.index]
rate = np.r_[0.0, cs]; Q = np.r_[e.loc[REF, "public_gwh"], [e.loc[f"sw_pub_{c}c", "public_gwh"] for c in cs]]; q0 = Q[0]
qi = lambda p: np.exp(np.interp(p, rate, np.log(Q)))
# Operators' sales in the reference run at the posted prices: planned sessions by charger type, and unplanned fast
# charging at the fast-charging price (the planned-session average price is not the price of an unplanned stop).
_s = sessions(REF, cols=["charger_type", "energy_kwh", "time_start_s", "time_end_s"]); _k = _s.energy_kwh * frac(_s, *WIN) * SAMPLE * A / NWIN / 1e6
sales_planned = float(sum(_k[_s.charger_type == t].sum() * BASE_PRICE[t] for t in PUBX)); sales_unplanned = float(e.loc[REF, "emergency_dcfc_gwh"] * BASE_PRICE["DCFC"])
sales = sales_planned + sales_unplanned; p0 = sales / q0; rows = []
for th in (1.0, .75, .5, .25):
    for t in cs:
        q = qi(th * t); rev = t / 100 * q
        rows.append(dict(pass_through=th, surcharge_c=t, driver_price_rise_c=th * t, revenue_musd=rev, share_rstar=rev / RSTAR,
                         operator_absorbs_musd=(1 - th) * rev, public_kwh_change=q / q0 - 1, operator_sales_musd=sales, financeable=(1 - th) * rev <= sales))
t = pd.DataFrame(rows); t.round(3).to_csv(OUT / "pass_through.csv", index=False)
g = [(th, tc, tc / 100 * qi(th * tc)) for th in np.linspace(0.25, 1, 301) for tc in np.linspace(10, max(cs), 196)]
g = pd.DataFrame(g, columns=["theta", "cents", "rev"]); g = g[(1 - g.theta) * g.rev <= sales]; b = g.sort_values("rev").iloc[-1]
pd.DataFrame([dict(operator_sales_musd=sales, sales_planned_musd=sales_planned, sales_unplanned_musd=sales_unplanned, sales_share_rstar=sales / RSTAR, base_price=p0, cap_musd=b.rev, cap_share_rstar=b.rev / RSTAR, at_theta=b.theta, at_cents=b.cents)]).round(3).to_csv(OUT / "pass_through_cap.csv", index=False)
print(t.pivot(index="surcharge_c", columns="pass_through", values="revenue_musd").round(2)); print(f"public sales ${sales:.2f}M at {100 * p0:.1f} c/kWh; cap ${b.rev:.2f}M at theta {b.theta:.2f}, {b.cents:.0f}c")
