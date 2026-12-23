#!/usr/bin/env python3
"""Checks on a finished baseline run before the scenario runs are released: day-by-day energy balance, charging by
venue, unplanned fast charging by mileage group, the hybrids' electric share, failed charging attempts.
Usage: baseline_check.py run   -> week_out/check_<run>.txt"""
import sys, gzip
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from energy import balance
from extract import unmet
run = sys.argv[1]; out = []
def P(*a): s = " ".join(str(x) for x in a); print(s); out.append(s)
b = balance(run); a = b[(b.powertrain == "all") & (b.day != "2-5")]
P(a[["day", "charged_gwh", "used_gwh", "charged_over_used"]].round(3).to_string(index=False))
for pt in ("BEV", "PHEV"):
    x = b[(b.powertrain == pt) & (b.day != "2-5")]; P(pt, "charged/used by day:", [round(v, 2) for v in x.charged_over_used])
for lab, win in (("days 2-5", (DAY, 5 * DAY)), ("days 4-6", (3 * DAY, 6 * DAY))):
    n = (win[1] - win[0]) / DAY; K = SAMPLE * A / n / 1e6
    s = sessions(run, cols=["person_id", "time_start_s", "time_end_s", "energy_kwh", "charger_type", "ev_type"]); s["kwh"] = s.energy_kwh * frac(s, *win)
    g = s.groupby("charger_type").kwh.sum() * K
    per = pd.read_csv(RUNS / run / "output_persons.csv.gz", sep=";", usecols=["person", "evType", "homeChargerPower"]).set_index("person")
    bev = set(per.index[per.evType == "BEV"]); u = unmet(run); u = u[(u.t >= win[0]) & (u.t < win[1])]
    ub, up = u[u.person.isin(bev)], u[~u.person.isin(bev)]; em = ub.kwh.sum() * K; tot = g.sum() + em
    P(f"\n[{lab}] annual GWh: home {g.get('home', 0):.0f}, work {g.get('work', 0):.0f}, public L2 {g.get('L2', 0):.1f}, planned fast {g.get('DCFC', 0) + g.get('DCFC_TESLA', 0):.1f}, "
      f"unplanned fast {em:.1f}, other {g.sum() - g.reindex(['home', 'work', 'L2', 'DCFC', 'DCFC_TESLA']).fillna(0).sum():.1f}; total {tot:.0f}")
    P(f"  shares: home {100 * g.get('home', 0) / tot:.1f}%, unplanned fast {100 * em / tot:.1f}%; BEV owners with an unplanned stop: {100 * ub.person.nunique() / len(bev):.1f}%")
    ph = s[s.ev_type == "PHEV"].kwh.sum(); P(f"  hybrid electric share (charged / (charged + unmet)): {100 * ph / (ph + up.kwh.sum()):.0f}%")
    if lab == "days 2-5":
        ag = pd.read_csv(SRC / "baseline/shadow_tax_gap_per_agent.csv").set_index("vehicle_id").daily_base_vmt_mi
        B = per[per.evType == "BEV"].copy(); B["vmt"] = ag.reindex(B.index); B["em"] = ub.groupby("person").kwh.sum().reindex(B.index).fillna(0) / n
        B["hs"] = s[(s.charger_type == "home") & (s.kwh > 0)].groupby("person_id").size().reindex(B.index).fillna(0) / n
        B["mi"] = pd.cut(B.vmt, [-1, 20, 40, 60, 100, 150, 1e4], labels=["<20", "20-40", "40-60", "60-100", "100-150", ">150"])
        t = B.groupby("mi", observed=True).agg(owners=("em", "size"), share_with_stop=("em", lambda x: (x > 0).mean()), home_sessions_day=("hs", "mean"))
        t["share_of_unplanned_energy"] = B.groupby("mi", observed=True).em.sum() / B.em.sum(); P(t.round(2).to_string())
        P(f"  unplanned fast charging excluding owners over 100 miles/day: {100 * B[B.vmt <= 100].em.sum() * n * K / tot:.1f}% of all charging energy")
types = {}
with gzip.open(RUNS / run / "output_plans.xml.gz", "rt") as f:
    sel = False
    for ln in f:
        if "<plan " in ln: sel = 'selected="yes"' in ln
        elif sel and "<activity" in ln and "charging" in ln:
            k = "failed" if "failed" in ln else "ok"; types[k] = types.get(k, 0) + 1
P(f"\ncharging activities in selected plans: {types.get('ok', 0):,} planned, {types.get('failed', 0):,} marked failed ({100 * types.get('failed', 0) / max(sum(types.values()), 1):.0f}%)")
(OUT / f"check_{run}.txt").write_text("\n".join(out) + "\n")
