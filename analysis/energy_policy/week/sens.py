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
    per = persons(b); sb, sp, sh = win(b), win(p), win(h)
    pb, pp = sb[sb.charger_type.isin(PUBX)].kwh.sum() * K, sp[sp.charger_type.isin(PUBX)].kwh.sum() * K
    hb, hh = sb[sb.charger_type == "home"].kwh.sum() * K, sh[sh.charger_type == "home"].kwh.sum() * K
    pay = sp[sp.charger_type.isin(PUBX)].groupby("person_id").kwh.sum() * pc / 100 * A / NWIN
    return dict(access_share=per.has.mean(), n_nohome=int((~per.has).sum() * SAMPLE), public_rate_c=pc, home_rate_c=hc,
                base_public_gwh=pb, base_home_gwh=hb, base_public_share=pb / (sb.kwh.sum() * K),
                pub_public_change=pp / pb - 1, pub_elasticity=np.log(pp / pb) / np.log(pub_price(sb, pc / 100) / pub_price(sb, 0)),
                pub_revenue_musd=pp * pc / 100, pub_pct_rstar=100 * pp * pc / 100 / RSTAR, pub_static_overstates=pb / pp - 1,
                captive_share_base=captive(sb, per), captive_share_pub=captive(sp, per),
                pay_nohome_pub=pay.reindex(per.index[~per.has]).fillna(0).mean(), pay_home_pub=pay.reindex(per.index[per.has]).fillna(0).mean(),
                home_home_change=hh / hb - 1, home_revenue_musd=hh * hc / 100, home_static_overstates=hb / hh - 1,
                home_phev_elec_change=sh[sh.ev_type == "PHEV"].kwh.sum() / sb[sb.ev_type == "PHEV"].kwh.sum() - 1,
                home_close_c_linear=100 * RSTAR / hh)
pd.set_option("display.width", 220)
# ---- price sensitivity
rows = []
for a, pre in ((0.5, "ms_lo"), (1.0, None), (1.5, "ms_hi")):
    b, p, h = (REF, f"sw_pub_{PC}c", f"sw_home_{HC}c") if pre is None else (f"{pre}_base", f"{pre}_pub_{PC}c", f"{pre}_home_{HC}c")
    if all(done(r) for r in (b, p, h)): rows.append(dict(alpha=a, **block(b, p, h, PC, HC)))
pd.DataFrame(rows).round(4).to_csv(OUT / "sens_money.csv", index=False); print(pd.DataFrame(rows).round(3).T.to_string())
# ---- home-charging access
rows = []
for lev, pre in (("80%", "ha_lo"), ("reference", None), ("96%", "ha_hi")):
    b, p, h = (REF, f"sw_pub_{PCA}c", f"sw_home_{HC}c") if pre is None else (f"{pre}_base", f"{pre}_pub_{PCA}c", f"{pre}_home_{HC}c")
    if all(done(r) for r in (b, p, h)): rows.append(dict(access=lev, **block(b, p, h, PCA, HC)))
pd.DataFrame(rows).round(4).to_csv(OUT / "sens_access.csv", index=False); print(pd.DataFrame(rows).round(3).T.to_string())
# ---- random seed: the same comparison with a second seed
rows = []; S2 = (REF + "_s2", f"sw_pub_{PC}c_s2", f"sw_home_{HC}c_s2")
if all(done(r) for r in S2):
    a, b = block(REF, f"sw_pub_{PC}c", f"sw_home_{HC}c", PC, HC), block(*S2, PC, HC)
    for k in ("base_public_gwh", "base_home_gwh", "pub_revenue_musd", "pub_pct_rstar", "pub_public_change", "home_revenue_musd", "home_home_change", "home_close_c_linear"):
        rows.append(dict(quantity=k, seed1=a[k], seed2=b[k], diff_pct=100 * (b[k] / a[k] - 1)))
pd.DataFrame(rows).round(4).to_csv(OUT / "sens_seed.csv", index=False); print(pd.DataFrame(rows).round(3).to_string(index=False))
