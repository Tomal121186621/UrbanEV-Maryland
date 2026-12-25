#!/usr/bin/env python3
"""Sensitivity runs, each policy run compared with the baseline converged under the same variation:
  price sensitivity   money weight x0.5 / x1.0 (reference) / x1.5
  home-charging access 80% / reference / 96% of owners
  random seed          second seed
Every test uses the same two policy runs, +$2.00 public (PC) and +10 c home (HC), each compared with the baseline
converged under the same variation.
All energies on days 2-5. -> week_out/sens_money.csv, sens_access.csv, sens_seed.csv"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from energy import energy
PC, HC, PCA = (200, 10, 200) if not TEST else (50, 22, 200)   # public and home rates (c); the old three-day runs used others
RSTAR = float(pd.read_csv(OUT / "rstar.csv").rstar_musd.iloc[0]); P0 = {k: BASE_PRICE[k] for k in PUBX}
def win(run, cols=("person_id", "charger_type", "energy_kwh", "ev_type")):
    s = sessions(run, cols=list(cols) + ["time_start_s", "time_end_s"]); s["kwh"] = s.energy_kwh * frac(s, *WIN); return s
def persons(run):
    p = pd.read_csv(RUNS / run / "output_persons.csv.gz", sep=";", usecols=["person", "homeChargerPower"]).set_index("person")
    p["has"] = p.homeChargerPower.fillna(0) > 0; return p
def captive(s, per):
    q = s[s.charger_type.isin(PUBX)]; return q[~q.person_id.map(per.has).fillna(False).astype(bool)].kwh.sum() / q.kwh.sum()
def pub_price(s, add):
    q = s[s.charger_type.isin(PUBX)]; return (q.kwh * (q.charger_type.map(P0) + add)).sum() / q.kwh.sum()
K = SAMPLE * A / NWIN / 1e6
def block(b, p, h, pc, hc):
    """h may be None while the home-surcharge run of a variation is still simulating: its columns are then left empty."""
    per = persons(b); sb, sp = win(b), win(p)
    pb, pp = sb[sb.charger_type.isin(PUBX)].kwh.sum() * K, sp[sp.charger_type.isin(PUBX)].kwh.sum() * K
    hb = sb[sb.charger_type == "home"].kwh.sum() * K
    pay = sp[sp.charger_type.isin(PUBX)].groupby("person_id").kwh.sum() * pc / 100 * A / NWIN
    r = dict(access_share=per.has.mean(), n_nohome=int((~per.has).sum() * SAMPLE), public_rate_c=pc, home_rate_c=hc,
             base_public_gwh=pb, base_home_gwh=hb, base_public_share=pb / (sb.kwh.sum() * K),
             pub_public_change=pp / pb - 1, pub_elasticity=np.log(pp / pb) / np.log(pub_price(sb, pc / 100) / pub_price(sb, 0)),
             pub_revenue_musd=pp * pc / 100, pub_pct_rstar=100 * pp * pc / 100 / RSTAR, pub_static_overstates=pb / pp - 1,
             captive_share_base=captive(sb, per), captive_share_pub=captive(sp, per),
             pay_nohome_pub=pay.reindex(per.index[~per.has]).fillna(0).mean(), pay_home_pub=pay.reindex(per.index[per.has]).fillna(0).mean())
    if h is None: return r
    sh = win(h); hh = sh[sh.charger_type == "home"].kwh.sum() * K
    return dict(r, home_home_change=hh / hb - 1, home_revenue_musd=hh * hc / 100, home_static_overstates=hb / hh - 1,
                home_phev_elec_change=sh[sh.ev_type == "PHEV"].kwh.sum() / sb[sb.ev_type == "PHEV"].kwh.sum() - 1,
                home_close_c_linear=100 * RSTAR / hh)
pd.set_option("display.width", 220)
# ---- price sensitivity
rows = []
for a, pre in ((0.5, "ms_lo"), (1.0, None), (1.5, "ms_hi")):
    b, p, h = (REF, f"sw_pub_{PC}c", f"sw_home_{HC}c") if pre is None else (f"{pre}_base", f"{pre}_pub_{PC}c", f"{pre}_home_{HC}c")
    if done(b) and done(p): rows.append(dict(alpha=a, **block(b, p, h if done(h) else None, PC, HC)))
pd.DataFrame(rows).round(4).to_csv(OUT / "sens_money.csv", index=False); print(pd.DataFrame(rows).round(3).T.to_string())
# ---- home-charging access
rows = []
for lev, pre in (("80%", "ha_lo"), ("reference", None), ("96%", "ha_hi")):
    b, p, h = (REF, f"sw_pub_{PCA}c", f"sw_home_{HC}c") if pre is None else (f"{pre}_base", f"{pre}_pub_{PCA}c", f"{pre}_home_{HC}c")
    if done(b) and done(p): rows.append(dict(access=lev, **block(b, p, h if done(h) else None, PCA, HC)))
pd.DataFrame(rows).round(4).to_csv(OUT / "sens_access.csv", index=False); print(pd.DataFrame(rows).round(3).T.to_string())
# ---- random seed: the same comparison with a second seed
rows = []; S2 = (REF + "_s2", f"sw_pub_{PC}c_s2", f"sw_home_{HC}c_s2")
if all(done(r) for r in S2):
    a, b = block(REF, f"sw_pub_{PC}c", f"sw_home_{HC}c", PC, HC), block(*S2, PC, HC)
    for k in ("base_public_gwh", "base_home_gwh", "pub_revenue_musd", "pub_pct_rstar", "pub_public_change", "home_revenue_musd", "home_home_change", "home_close_c_linear"):
        rows.append(dict(quantity=k, seed1=a[k], seed2=b[k], diff_pct=100 * (b[k] / a[k] - 1)))
pd.DataFrame(rows).round(4).to_csv(OUT / "sens_seed.csv", index=False); print(pd.DataFrame(rows).round(3).to_string(index=False))

# ---- the same runs on the basis the paper reports (energy as recorded, unplanned fast charging included), from
# energy_by_run.csv. For each variation: public energy with no instrument, the change under +$2.00, revenue against the main
# run, the share of the remaining public energy that is unplanned or bought by owners without a home charger, and the
# closing rate if the main revenue curve is scaled to the run, by its public energy with no instrument (no extra
# response) and by its revenue at $2.00 (the response at $2.00). The closing rate lies between the two.
# Home surcharge: change in home energy and revenue against the main run. mo_: the earlier money coefficient,
# -(125000 / income)^0.5, read from the plans. -> week_out/sens_summary.csv
e = pd.read_csv(OUT / "energy_by_run.csv").set_index("run"); main = [f"sw_pub_{c}c" for c in PUB_C]
cx, cy = np.r_[0, e.rate[main].to_numpy() * 100], np.r_[0, e.rev_musd[main].to_numpy()]
close = lambda scale: float(np.interp(RSTAR / scale, cy, cx))
VAR = [("main", REF, f"sw_pub_{PC}c", f"sw_home_{HC}c")] + [(lab, f"{pre}_base", f"{pre}_pub_{PC}c", f"{pre}_home_{HC}c") for lab, pre in
       (("money scale 0.5", "ms_lo"), ("money scale 1.5", "ms_hi"), ("earlier money coefficient", "mo"), ("home charger 80%", "ha_lo"), ("home charger 96%", "ha_hi"))]
rows = []
for lab, b, p, h in VAR:
    if not (b in e.index and p in e.index): continue
    rev = e.public_gwh[p] * PC / 100; r0, r2 = e.public_gwh[b] / e.public_gwh[REF], rev / e.rev_musd[f"sw_pub_{PC}c"]
    r = dict(variation=lab, public_gwh=e.public_gwh[b], public_share_pct=100 * e.public_gwh[b] / e.total_gwh[b], close_c_no_response=100 * RSTAR / e.public_gwh[b],
             public_change_pct=100 * (e.public_gwh[p] / e.public_gwh[b] - 1), planned_public_change_pct=100 * (e.planned_public_gwh[p] / e.planned_public_gwh[b] - 1),
             pub_rev_musd=rev, pub_rev_vs_main_pct=100 * (r2 - 1), no_substitute_share_pct=100 * (e.emergency_dcfc_gwh[p] + e.planned_public_nohome_gwh[p]) / e.public_gwh[p],
             close_c_scaled_base=close(r0), close_c_scaled_rate=close(r2))
    if h in e.index: r.update(home_change_pct=100 * (e.home_gwh[h] / e.home_gwh[b] - 1), home_rev_musd=e.home_gwh[h] * HC / 100, home_rev_vs_main_pct=100 * (e.home_gwh[h] / e.home_gwh[f"sw_home_{HC}c"] - 1))
    rows.append(r)
S = pd.DataFrame(rows); S.round(2).to_csv(OUT / "sens_summary.csv", index=False); print(S.round(1).T.to_string())

# ---- the paper's sensitivity table (tables/sens_tab.tex), from the summary above, in the terms of the main results:
# public stations' share of charging, the public surcharge that closes the gap with no response (both from each
# variation's own reference run), and the closing rates with the response. Each variation was simulated at one rate of
# each surcharge, so its closing rate is the main closing rate scaled by the ratio of revenue at that rate (and, for the
# public surcharge, also by the ratio of public charging with no surcharge, which gives a range).
T = S.set_index("variation")
hr = [c for c in HOME_C if f"sw_home_{c}c" in e.index]
hx, hy = np.r_[0, hr], np.r_[0, [e.home_gwh[f"sw_home_{c}c"] * c / 100 for c in hr]]              # main residential revenue curve
hclose = lambda scale: float(np.interp(RSTAR / scale, hy, hx))                                    # as close() for the public curve
def rng(a, b, f="{:.0f}"):
    lo, hi = sorted((a, b)); lo, hi = f.format(lo), f.format(hi); return lo if lo == hi else f"{lo}--{hi}"
def trow(key, label):
    r = T.loc[key]; hc = hclose(1 + r.home_rev_vs_main_pct / 100)
    return f"{label} & {r.public_share_pct:.1f} & {r.close_c_no_response:.0f} & {rng(r.close_c_scaled_base, r.close_c_scaled_rate)} & {hc:.1f} \\\\"
head = lambda t: f"\\addlinespace\n\\multicolumn{{5}}{{@{{}}l}}{{\\textit{{{t}}}}} \\\\"
L = [trow("main", "Main runs"),
     head("Weight that owners put on money, relative to the main runs"),
     trow("money scale 0.5", "\\quad Half"), trow("money scale 1.5", "\\quad One and a half times"),
     trow("earlier money coefficient", "\\quad About five times$^{a}$"),
     head("Owners with a home charger (\\homeAccess\\% in the main runs)"),
     trow("home charger 80%", "\\quad 80\\% of owners"), trow("home charger 96%", "\\quad 96\\% of owners")]
(ROOT / "paper/energy_policy_overleaf/tables/sens_tab.tex").write_text("\n".join(L) + "\n"); print("[table] sens_tab.tex"); print("\n".join(L))
