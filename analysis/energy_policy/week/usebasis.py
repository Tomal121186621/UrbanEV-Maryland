#!/usr/bin/env python3
"""Charging scaled to the energy the vehicles use.

Why. The simulated week is not a repeating week. (1) The session in progress when the simulation ends, the last night
at home, is never billed (the cost is booked when the charging activity ends, and the last activity of a plan has no
end; the same session sets the end-of-week battery term to zero), so owners with a home charger charge less from day
to day and refill on the last night. (2) Owners without a home charger run their batteries down from the initial
state of charge (67% of capacity) all week and charge about 55-60% of what they use. Energy charged in the window
of days 2-5 is therefore not the energy a repeating week would charge, and the gap changes with the instrument and
with the number of iterations.

What. Owners are put in four groups: powertrain x home charger. For each group
  used     energy drawn from the batteries between the evening of day 1 and the evening of day 5: charged in that span
           minus the change in stored energy, from every owner's state of charge at activity starts (extract.socobs).
           The boundary of an owner is the last activity start before midnight, so no session straddles it.
  charged  energy of the group's sessions in the window of days 2-5 (cfg.WIN), as every script measures it.
  factor   used / charged. Multiplying the window energy of each session by its owner's group factor gives charging
           by venue that adds up to the energy used, with the venue shares of the window.
Unplanned fast charging is not battery energy and is not scaled.
 -> week_out/raw/usefactor_<run>.csv (one row per group)      Usage: usebasis.py [run ...]"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from extract import socobs
RAW = OUT / "raw"; SPAN = (1, 5)                                  # evenings of day 1 and day 5
_V = []
def vehicles():
    if not _V:
        ev = (SC / "sample_25pct/electric_vehicles_25pct_phev.xml").read_text()
        _V.append(pd.DataFrame(re.findall(r'<vehicle id="([^"]+)" battery_capacity="([^"]+)" initial_soc="([^"]+)"', ev), columns=["person", "cap", "s0"]).astype({"cap": float, "s0": float}).set_index("person"))
    return _V[0]

def group(run):
    """Owner -> 'BEV home charger' | 'BEV none' | 'PHEV home charger' | 'PHEV none' (the home-access runs change who has a charger)."""
    p = pd.read_csv(RUNS / run / "output_persons.csv.gz", sep=";", usecols=["person", "homeChargerPower", "evType"]).set_index("person")
    return p.evType + np.where(p.homeChargerPower.fillna(0) > 0, " home charger", " none")

def table(run):
    f = RAW / f"usefactor_{run}.csv"
    if not f.exists():
        V = vehicles(); x = socobs(run).sort_values(["person", "t"]); obs = {}
        for b in SPAN:   # stock and time at the last activity start at or before midnight b
            y = x[x.t <= b * DAY].groupby("person").tail(1).set_index("person")
            obs[b] = pd.DataFrame(dict(t=y.t.reindex(V.index).fillna(0.0), kwh=(y.soc.reindex(V.index) * V.cap).fillna(V.s0)))
        s = sessions(run, cols=["person_id", "time_start_s", "time_end_s", "energy_kwh"])
        ta, tb = s.person_id.map(obs[SPAN[0]].t).to_numpy(), s.person_id.map(obs[SPAN[1]].t).to_numpy(); st, en = s.time_start_s.to_numpy(), s.time_end_s.to_numpy()
        s["span"] = s.energy_kwh * np.clip(np.minimum(en, tb) - np.maximum(st, ta), 0, None) / np.maximum(en - st, 1); s["win"] = s.energy_kwh * frac(s, *WIN)
        d = pd.DataFrame(dict(span=s.groupby("person_id").span.sum().reindex(V.index).fillna(0.0), win=s.groupby("person_id").win.sum().reindex(V.index).fillna(0.0),
                              dS=obs[SPAN[1]].kwh - obs[SPAN[0]].kwh, cap=V.cap, g=group(run).reindex(V.index)))
        k = SAMPLE * A / (SPAN[1] - SPAN[0]) / 1e6; g = d.groupby("g")
        T = pd.DataFrame(dict(owners=g.size(), used_gwh=(g.span.sum() - g.dS.sum()) * k, charged_span_gwh=g.span.sum() * k, charged_window_gwh=g.win.sum() * SAMPLE * A / NWIN / 1e6,
                              stock_start=(obs[SPAN[0]].kwh.groupby(d.g).sum() / g.cap.sum()), stock_end=(obs[SPAN[1]].kwh.groupby(d.g).sum() / g.cap.sum())))
        T["factor"] = T.used_gwh / T.charged_window_gwh; T.round(5).to_csv(f); print(f"[usebasis] {run}\n{T.round(3).to_string()}", flush=True)
    return pd.read_csv(f, index_col=0)

def factor(run):
    """Owner -> factor of the owner's group (1 in test mode)."""
    g = group(run)
    return pd.Series(1.0, g.index) if TEST else g.map(table(run).factor)

if __name__ == "__main__":
    for r in (sys.argv[1:] or [r for r in link_runs() if done(r)]): table(r)
