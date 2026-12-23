#!/usr/bin/env python3
"""Replanning weights for the runs with route choice (ReRoute), written so that switching innovation off is exact.

MATSim sets the weight of every innovative strategy to zero after 80% of the iterations and keeps a running total of
the weights of each subpopulation. With weights 0.10 (ReRoute), 0 (SelectExpBeta) and 1 (ChangeChargingBehaviour) for
the agents whose battery ran critically low, that total is (1.1 - 1) - 0.1 = 8e-17 or (1.1 - 0.1) - 1 = 0, depending
on the order in which MATSim removes the two weights (a HashMap keyed by object identity, so it differs from one JVM
to the next). A total of 8e-17 with all weights zero leaves no strategy to choose and stops the run at iteration 41
("No strategy found ... criticalSOC": w_sw_T6r, 2026-12-15). A total of exactly zero selects the first strategy
listed, which was ReRoute, so these agents were re-routed in every one of the last ten iterations.

The weights below keep the same choice probabilities (non-critical 7/11 select, 3/11 change charging, 1/11 re-route;
critical 10/11 change charging, 1/11 re-route), are exact in binary, so the total is exactly zero in either order,
and list SelectExpBeta first, so that after iteration 40 every agent selects among its existing plans, as in the runs
without route choice. Configurations without ReRoute are returned unchanged (0.7 + 0.3 and 0 + 1 are already exact).
Also here: lump() (public surcharge on the untyped public price) and week_toll() (toll charged on all seven days).
Usage: week_strategy.py config.xml ...        rewrites the files in place
       week_strategy.py --resume name ...     writes config_w_<name>_resume.xml: restart from the iteration-25 plans
                                              of output/runs_2026/w_<name>_p1, innovation off after iteration 40"""
import re, sys
from pathlib import Path
W = {("SelectExpBeta", "nonCriticalSOC"): "0.875", ("ChangeChargingBehaviour", "nonCriticalSOC"): "0.375", ("ReRoute", "nonCriticalSOC"): "0.125",
     ("SelectExpBeta", "criticalSOC"): "0", ("ChangeChargingBehaviour", "criticalSOC"): "1.25", ("ReRoute", "criticalSOC"): "0.125"}
def exact(c):
    m = re.search(r'(<module name="strategy">)(.*?)(</module>)', c, re.S); body = m.group(2)
    if "ReRoute" not in body: return c
    sets = re.findall(r'[ \t]*<parameterset type="strategysettings">.*?</parameterset>\n', body, re.S); assert len(sets) == 6, len(sets)
    head = body[:body.index(sets[0])]; tail = body[body.rindex(sets[-1]) + len(sets[-1]):]; out = []
    for (s, p), w in W.items():
        x = [t for t in sets if f'value="{s}"' in t and f'value="{p}"' in t]; assert len(x) == 1, (s, p)
        t, k = re.subn(r'(name="weight" value=")[^"]*"', rf'\g<1>{w}"', x[0]); assert k == 1; out.append(t)
    return c[:m.start(2)] + head + "".join(out) + tail + c[m.end(2):]
def lump(c):
    """A public surcharge is written into the three typed public prices (publicL2Cost, publicDcfcCost,
    publicDcfcTeslaCost). A charging activity tagged "charging-L2F" is not tied to a charger type: the vehicle uses the
    nearest public charger within the search radius and the session is billed at the untyped price publicChargingCost
    (40 c/kWh; ChargingBehaviourScoringParameters.resolveUnitCost, case "public"). With the surcharge only in the typed
    prices these sessions paid none of it: in w_sw_pub_200c (first attempt, kept as w_sw_pub_200c_v1) they grew from
    3.1 to 6.8 GWh a year while typed public charging fell from 26.7 to 13.3. The surcharge is therefore added to
    publicChargingCost as well, so that every public kWh carries it."""
    v = {k: float(re.search(rf'name="{k}" value="([0-9.]+)"', c).group(1)) for k in ("publicL2Cost", "publicDcfcCost", "publicDcfcTeslaCost", "publicChargingCost")}
    s_ = v["publicL2Cost"] - 0.155; assert abs(v["publicDcfcCost"] - 0.43 - s_) < 1e-9 and abs(v["publicDcfcTeslaCost"] - 0.40 - s_) < 1e-9, v
    c, k = re.subn(r'(name="publicChargingCost" value=")[0-9.]+"', rf'\g<1>{0.40 + s_:.3f}"', c); assert k == 1
    return c
def week_toll(c, sc=Path(__file__).resolve().parent):
    """The toll schemes were written for the three-day runs: their one cost element ends at 72:00:00, so in a seven-day
    run the toll was charged on days 1-3 only (w_sw_T5r and w_sw_T6r of 2026-12-16, kept as w_<name>_h72: toll events
    on days 1-3, none after). The schemes are copied to <name>_7d.xml with the cost element running to the end of the
    simulation (192:00:00) and the configuration is pointed at the copy. Configurations without a toll are unchanged."""
    m = re.search(r'name="tollLinksFile" value="(sample_25pct/toll_[A-Za-z0-9_]+?)(_7d)?\.xml"', c)
    if not m: return c
    src, dst = sc / f"{m.group(1)}.xml", sc / f"{m.group(1)}_7d.xml"
    if not dst.exists():
        t = src.read_text(); assert t.count("<cost ") == 1 and t.count('end_time="72:00:00"') == 1, src
        dst.write_text(t.replace('end_time="72:00:00"', 'end_time="192:00:00"'))
    assert dst.read_text().count('end_time="192:00:00"') == 1, dst
    return c.replace(m.group(0), f'name="tollLinksFile" value="{m.group(1)}_7d.xml"')
def resume(n, sc=Path(__file__).resolve().parent):
    c = week_toll(lump(exact((sc / f"config_w_{n}.xml").read_text())))
    for a, b in ((r'(name="inputPlansFile" value=")[^"]*"', rf'\g<1>output/runs_2026/w_{n}_p1/ITERS/it.25/25.plans.xml.gz"'), (r'(name="firstIteration" value=")0"', r'\g<1>25"'),
                 (r'(name="fractionOfIterationsToDisableInnovation" value=")0\.8"', r'\g<1>0.6"')):   # 25 + 0.6 x (50 - 25) = 40, as before
        c, k = re.subn(a, b, c); assert k == 1, (n, a)
    assert f'name="outputDirectory" value="output/runs_2026/w_{n}"' in c and 'name="lastIteration" value="50"' in c
    (sc / f"config_w_{n}_resume.xml").write_text(c)
if __name__ == "__main__":
    if sys.argv[1] == "--resume":
        for n in sys.argv[2:]: resume(n); print("wrote", f"config_w_{n}_resume.xml")
    else:
        for f in sys.argv[1:]:
            c = Path(f).read_text(); d = week_toll(lump(exact(c)))
            if d != c: Path(f).write_text(d); print("rewrote", f)
            else: print("unchanged", f)
