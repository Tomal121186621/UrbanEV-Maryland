#!/usr/bin/env python3
"""Energy accounting for the seven-day runs.

(1) balance_by_day.csv and the paper's tables/balance_tab.tex: for each simulated day of the baseline, energy
    charged (sessions apportioned to days by their charging interval), change in stored battery energy (mean stored
    energy per model x vehicles) and battery energy used = charged - change in storage; also by powertrain, and the
    days 2-5 ratio for every finished run.
(2) energy_by_run.csv: annual charging energy by venue and surcharge revenue for every finished run, measured on
    days 2-5 and annualised (x A / 4 days, x 4 for the 25% sample). No balancing chain and no rescaling.
    Run extract.py first: unplanned fast-charging energy comes from its unmet_<run>.csv files.
Usage: energy.py [run ...]   (default: every finished run)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from usebasis import factor

def stored(run, it=None):
    d, it = itdir(run, it)
    soc = pd.read_csv(d / f"{it}.average_soc_time_profiles.txt", sep="\t"); t = soc.time.map(hms).to_numpy()
    cnt = fleet_counts(); types = [c for c in soc.columns if c in cnt.index]
    return t, soc[types], cnt[types]

def balance(run, it=None):
    s = sessions(run, it, ["time_start_s", "time_end_s", "energy_kwh", "charger_type", "ev_type", "ev_model"])
    t, soc, cnt = stored(run, it); m2t = s.drop_duplicates("ev_model").set_index("ev_model").ev_type
    rows = []
    for pt in ("all", "BEV", "PHEV"):
        types = [c for c in soc.columns if pt == "all" or m2t.get(c) == pt]
        E = (soc[types] * cnt[types]).sum(axis=1).to_numpy() * SAMPLE / 1e6          # GWh stored, full fleet
        at = lambda x: E[np.argmin(np.abs(t - x))]
        ss = s if pt == "all" else s[s.ev_type == pt]
        for d in range(DAYS):
            lo, hi = d * DAY, (d + 1) * DAY
            ch = (ss.energy_kwh * frac(ss, lo, hi)).sum() * SAMPLE / 1e6
            dE = at(hi) - at(lo)
            rows.append(dict(run=run, powertrain=pt, day=d + 1, charged_gwh=ch, storage_change_gwh=dE, used_gwh=ch - dE, charged_over_used=ch / (ch - dE)))
        ch = (ss.energy_kwh * frac(ss, *WIN)).sum() * SAMPLE / 1e6; dE = at(WIN[1]) - at(WIN[0])
        rows.append(dict(run=run, powertrain=pt, day="2-5", charged_gwh=ch, storage_change_gwh=dE, used_gwh=ch - dE, charged_over_used=ch / (ch - dE)))
    return pd.DataFrame(rows)

_BEV = []
def bev_ids():
    if not _BEV:
        p = pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person", "evType"]); _BEV.append(set(p.person[p.evType == "BEV"]))
    return _BEV[0]

_NH = {}
def nohome(run):
    """Owners without a home charger in this run (the home-access runs change who has one)."""
    if run not in _NH:
        p = pd.read_csv(RUNS / run / "output_persons.csv.gz", sep=";", usecols=["person", "homeChargerPower"]); _NH[run] = set(p.person[p.homeChargerPower.fillna(0) <= 0])
    return _NH[run]

def energy(run, it=None):
    s = sessions(run, it, ["person_id", "time_start_s", "time_end_s", "energy_kwh", "charger_type", "ev_type"])
    s["kwh"] = s.energy_kwh * frac(s, *WIN)
    g = s.groupby("charger_type").kwh.sum() * SAMPLE * A / NWIN / 1e6                 # GWh a year
    # unplanned fast charging: energy a battery-electric vehicle's battery could not supply is bought at the fast price
    # (model switch bevEmergencyFastCharge); it is public fast-charging energy and pays any public surcharge
    em = em_nh = 0.0; uf = OUT / "raw" / f"unmet_{run}.csv"; nh = nohome(run)
    if not TEST and uf.exists():
        u = pd.read_csv(uf, header=None, names=["t", "person", "kwh"]); u = u[(u.t >= WIN[0]) & (u.t < WIN[1]) & u.person.isin(bev_ids())]
        em = float(u.kwh.sum() * SAMPLE * A / NWIN / 1e6); em_nh = float(u.kwh[u.person.isin(nh)].sum() * SAMPLE * A / NWIN / 1e6)
        g = g.copy(); g["DCFC"] = g.get("DCFC", 0.0) + em
    pp = s[s.charger_type.isin(PUBX)]; planned_nh = float(pp.kwh[pp.person_id.isin(nh)].sum() * SAMPLE * A / NWIN / 1e6)
    r = dict(run=run, emergency_dcfc_gwh=em, home_gwh=g.get("home", 0.0), work_gwh=g.get("work", 0.0), public_gwh=float(g.reindex(PUBX).fillna(0).sum()),
             l2_gwh=g.get("L2", 0.0), dcfc_gwh=g.get("DCFC", 0.0) + g.get("DCFC_TESLA", 0.0), untyped_gwh=g.get("public", 0.0), total_gwh=float(g.sum()),
             phev_gwh=float(s[s.ev_type == "PHEV"].kwh.sum() * SAMPLE * A / NWIN / 1e6))
    # planned public sessions and unplanned fast charging, and the part of each bought by owners without a home charger
    r.update(planned_public_gwh=r["public_gwh"] - em, planned_public_nohome_gwh=planned_nh, unplanned_nohome_gwh=em_nh)
    # Scaled to energy used (columns *_used): each session's window energy x the factor of its owner's group (usebasis.py).
    # The window records about the energy used by owners with a home charger, less under a surcharge and with more
    # iterations, and little more than half of that used by owners without one.
    fac = factor(run); ku = s.kwh * s.person_id.map(fac).fillna(1.0)
    gu = ku.groupby(s.charger_type).sum() * SAMPLE * A / NWIN / 1e6; pu = float(gu.reindex(PUBX).fillna(0).sum()); isp = s.charger_type.isin(PUBX)
    r.update(home_gwh_used=gu.get("home", 0.0), work_gwh_used=gu.get("work", 0.0), planned_public_gwh_used=pu, public_gwh_used=pu + em, total_gwh_used=float(gu.sum()) + em,
             planned_public_nohome_gwh_used=float(ku[isp & s.person_id.isin(nh)].sum() * SAMPLE * A / NWIN / 1e6), phev_gwh_used=float(ku[s.ev_type == "PHEV"].sum() * SAMPLE * A / NWIN / 1e6),
             bev_home_gwh_used=float(ku[(s.ev_type == "BEV") & (s.charger_type == "home")].sum() * SAMPLE * A / NWIN / 1e6))
    m = re.fullmatch(r"(?:sw|ms_(?:lo|hi)|ha_(?:lo|hi))_(pub|home)_(\d+)c(?:_s2)?", run)
    if m:
        c = int(m.group(2)) / 100; pub = m.group(1) == "pub"   # rev_planned_musd: the public surcharge on planned sessions only
        r.update(kind=m.group(1), rate=c, rev_musd=c * (r["public_gwh"] if pub else r["home_gwh"]), rev_planned_musd=c * (r["planned_public_gwh"] if pub else r["home_gwh"]),
                 rev_used_musd=c * (r["public_gwh_used"] if pub else r["home_gwh_used"]), rev_planned_used_musd=c * (r["planned_public_gwh_used"] if pub else r["home_gwh_used"]))
    elif run == "sw_T4": r.update(kind="comb", rate=np.nan, rev_musd=0.05 * r["public_gwh"] + 0.02 * r["home_gwh"], rev_planned_musd=0.05 * r["planned_public_gwh"] + 0.02 * r["home_gwh"],
                                  rev_used_musd=0.05 * r["public_gwh_used"] + 0.02 * r["home_gwh_used"], rev_planned_used_musd=0.05 * r["planned_public_gwh_used"] + 0.02 * r["home_gwh_used"])
    return r

if __name__ == "__main__":
    runs = sys.argv[1:] or [r for r in link_runs() if done(r)]
    pd.set_option("display.width", 220)
    if runs:
        B = pd.concat([balance(r) for r in runs]); B.round(4).to_csv(OUT / "balance_by_day.csv", index=False)
        E = pd.DataFrame([energy(r) for r in runs]); E.round(4).to_csv(OUT / "energy_by_run.csv", index=False)
        print(B[(B.powertrain == "all") & (B.day == "2-5")][["run", "charged_gwh", "used_gwh", "charged_over_used"]].round(3).to_string(index=False))
        print(E.round(2).to_string(index=False))
        base = next((r for r in (REF, "ms_ref_base", "sw_base_r") if r in runs), None)
        if base and not TEST and not os.environ.get("WEEK_IT"):
            b = B[(B.run == base) & (B.powertrain == "all") & ~B.day.isin(["2-5", DAYS])]   # last day omitted: sessions open at the end are not recorded
            f = lambda x: f"{x:.2f}".replace("-", "$-$")
            (ROOT / "paper/energy_policy_overleaf/tables/balance_tab.tex").write_text(
                "".join(f"{r.day} & {f(r.charged_gwh)} & {f(r.storage_change_gwh)} & {f(r.used_gwh)} & {f(r.charged_over_used)} \\\\\n" for r in b.itertuples()))
            print(f"[table] balance_tab.tex from {base}")
