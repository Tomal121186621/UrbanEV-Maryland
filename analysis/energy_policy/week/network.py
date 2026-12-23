#!/usr/bin/env python3
"""Public charging network: where each instrument moves public charging, which ports lose their sales, and who lives
near them.

  sales        energy sold at every public charger on days 2-5 (annualised, full fleet). The charger of a session is read
               from the charging_start events of the final iteration (raw/pubstart_<run>.csv). Unplanned fast charging
               has no station and is left out.
  cells        10-km grid cells (the scale at which simulated use matches the ChargePoint panel); a station-level
               comparison is also written but rests on a few sessions per station in a 25% sample.
  noise        the same comparison between two no-policy runs, where every difference is noise.
  exposure     share of public ports in cells that lose more than 25 / 50 / 75% of their sales; share of the owners
               without a home charger who live in those cells.
  availability the ownership model counts fast-charging ports within 5 miles and Level 2 ports within 1 km of the home
               tract (Burra and Cirillo Model 2: 0.032 and 0.011 per port). If ports are withdrawn in proportion to the
               sales a cell loses, each owner's ownership odds change by 0.032 x dDCFC + 0.011 x dL2. This applies a
               cross-sectional coefficient estimated at 2019 port counts to 2026 counts and is an illustration only.
 -> week_out/network_stations.csv, network_cells.csv, network_summary.csv
Usage: network.py [scenario run ...]   (default: every finished public / residential surcharge run and sw_T4)"""
import subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from usebasis import factor
from scipy.spatial import cKDTree
RAW = OUT / "raw"; CELL = 10000.0; B_DC, B_L2 = 0.032, 0.011; R_DC, R_L2 = 8046.7, 1000.0
RX = re.compile(r'time="([\d.]+)" type="charging_start" charger="([^"]+)" vehicle="([^"]+)"')

def pubstarts(run):
    """Charger of every public charging start in the final iteration (one pass over the events, cached)."""
    f = RAW / f"pubstart_{run}.csv"
    if not f.exists():
        d, it = itdir(run); tmp = f.with_suffix(".tmp")
        cmd = f"zcat '{d}/{it}.events.xml.gz' | grep -F 'type=\"charging_start\"' | grep -E 'chargerType=\"(L2|DCFC|DCFC_TESLA)\"'"
        with subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, text=True) as p, open(tmp, "w") as o:
            for ln in p.stdout:
                m = RX.search(ln)
                if m: o.write(f"{m.group(1)},{m.group(2)},{m.group(3)}\n")
        tmp.rename(f)
    return pd.read_csv(f, header=None, names=["time_start_s", "charger", "person_id"])

def chargers():
    rx = re.compile(r'<charger id="([^"]+)" type="([^"]+)" plug_count="(\d+)" plug_power="[^"]*" x="([^"]+)" y="([^"]+)"')
    c = pd.DataFrame([m.groups() for m in map(rx.search, open(ROOT / "Input/chargers/chargers.xml")) if m], columns=["charger", "type", "ports", "x", "y"])
    c = c[c.type.isin(PUB)].astype({"ports": int, "x": float, "y": float}).set_index("charger")
    c["fast"] = c.type != "L2"; c["cell"] = (c.x // CELL).astype(int).astype(str) + "_" + (c.y // CELL).astype(int).astype(str)
    return c

def sales(run, C):
    s = sessions(run, cols=["person_id", "time_start_s", "time_end_s", "energy_kwh", "charger_type"]); s = s[s.charger_type.isin(PUBX)].copy()
    s["kwh"] = s.energy_kwh * frac(s, *WIN); s = s[s.kwh > 0]
    if BASIS: s["kwh"] *= s.person_id.map(factor(run)).fillna(1.0).to_numpy()
    s = s.merge(pubstarts(run).drop_duplicates(["person_id", "time_start_s"]), on=["person_id", "time_start_s"], how="left")
    # Sessions without a charger type use the nearest charger within the search radius; for a few that is the owner's own
    # home or workplace charger (0.4% of public energy in the reference). They have no public station and are left out.
    typed = s.charger_type.isin(PUB); assert s.charger[typed].notna().mean() > 0.999, (run, s.charger[typed].notna().mean())
    lost = s.kwh[s.charger.isna()].sum() / s.kwh.sum(); assert lost < 0.02, (run, lost)
    print(f"[sales] {run}: {int(s.charger.isna().sum())} untyped sessions at the owner's own charger left out ({100 * lost:.2f}% of public energy)")
    s = s[s.charger.notna()]
    g = s.groupby("charger").agg(kwh=("kwh", "sum"), n=("kwh", "size")).reindex(C.index).fillna(0.0)
    return g.kwh * SAMPLE * A / NWIN / 1e6, g.n                       # GWh a year at full fleet; sessions in the sample window

def owners():
    o = pd.read_parquet(ROOT / "pipeline/data/interim/ev_owners.parquet", columns=["person_id", "home_tract", "home_x", "home_y", "single_family", "p"])
    o["cell"] = (o.home_x // CELL).astype(int).astype(str) + "_" + (o.home_y // CELL).astype(int).astype(str)
    return o

def compare(run, ref, C, S, O, HC):
    """One scenario against the reference: sales by cell, exposure of ports and owners, and the availability illustration."""
    d = pd.DataFrame(dict(cell=C.cell, fast=C.fast, ports=C.ports, b=S[ref][0], s=S[run][0], nb=S[ref][1]))
    cl = d.groupby("cell").agg(ports=("ports", "sum"), b=("b", "sum"), s=("s", "sum"), nb=("nb", "sum")); cl["chg"] = cl.s / cl.b.where(cl.b > 0) - 1
    ct = d.groupby(["cell", "fast"]).agg(b=("b", "sum"), s=("s", "sum")); keep = (ct.s / ct.b.where(ct.b > 0)).clip(upper=1).fillna(1.0)   # share of ports kept, by cell and type
    r = dict(run=run, ref=ref, public_gwh_ref=d.b.sum(), public_gwh=d.s.sum(), change_pct=100 * (d.s.sum() / d.b.sum() - 1),
             fast_change_pct=100 * (d.s[d.fast].sum() / d.b[d.fast].sum() - 1), l2_change_pct=100 * (d.s[~d.fast].sum() / d.b[~d.fast].sum() - 1))
    nohome = O[~O.person_id.isin(HC)]
    for x in (25, 50, 75):
        hit = cl.index[cl.chg <= -x / 100]
        r[f"ports_in_cells_losing_{x}"] = cl.ports[hit].sum() / cl.ports.sum(); r[f"cells_losing_{x}"] = len(hit) / (cl.b > 0).sum()
        r[f"owners_in_cells_losing_{x}"] = O.cell.isin(hit).mean(); r[f"nohome_owners_in_cells_losing_{x}"] = nohome.cell.isin(hit).mean()
        st = d[(d.nb >= 4)]; r[f"stations_losing_{x}"] = ((st.s / st.b - 1) <= -x / 100).mean()          # stations with at least four sampled sessions in the reference
    # ports withdrawn in proportion to the sales their cell lost (never added), then the ownership model's own availability terms
    k = pd.Series(keep.reindex(pd.MultiIndex.from_arrays([d.cell, d.fast])).to_numpy(), d.index); lost = d.ports * (1 - k)
    tr = O.drop_duplicates("home_tract").set_index("home_tract")[["home_x", "home_y"]]   # tract position: the home point of one owner (homes are jittered 400 m around the centroid)
    cen = O.groupby("home_tract")[["home_x", "home_y"]].mean()
    fx, lx = C[C.fast], C[~C.fast]; ft, lt = cKDTree(fx[["x", "y"]].to_numpy()), cKDTree(lx[["x", "y"]].to_numpy())
    dDC = pd.Series([lost[fx.index[i]].sum() for i in ft.query_ball_point(cen.to_numpy(), R_DC)], cen.index)
    dL2 = pd.Series([lost[lx.index[i]].sum() for i in lt.query_ball_point(cen.to_numpy(), R_L2)], cen.index)
    dz = -(B_DC * O.home_tract.map(dDC) + B_L2 * O.home_tract.map(dL2)).to_numpy(); p = O.p.to_numpy()
    ratio = np.exp(dz) / (1 - p + p * np.exp(dz))                      # p1 / p0 for each owner; owners are a draw with probability p0
    sf = O.single_family.to_numpy() == 1
    r.update(ports_withdrawn_share=lost.sum() / d.ports.sum(), fast_ports_withdrawn_share=lost[d.fast].sum() / d.ports[d.fast].sum(), mean_fast_ports_lost_5mi=float(O.home_tract.map(dDC).mean()),
             fleet_change_pct=100 * (ratio.mean() - 1), fleet_change_multifamily_pct=100 * (ratio[~sf].mean() - 1), fleet_change_singlefamily_pct=100 * (ratio[sf].mean() - 1))
    return r, cl.assign(run=run, ref=ref).reset_index()

if __name__ == "__main__":
    C = chargers(); O = owners()
    per = pd.read_csv(RUNS / REF / "output_persons.csv.gz", sep=";", usecols=["person", "homeChargerPower"]); HC = set(per.person[per.homeChargerPower.fillna(0) > 0])
    O = O[O.person_id.isin(set(per.person))] if False else O             # exposure uses all 148,302 owners; home-charger status is known for the simulated 25%
    Osim = O[O.person_id.isin(set(per.person))]
    want = sys.argv[1:] or [r for r in [f"sw_pub_{c}c" for c in PUB_C] + [f"sw_home_{c}c" for c in HOME_C] + ["sw_T4"] if done(r)]
    placebo = [r for r in ("sw_base_r", "ms_ref_base", "gasfb4b_baseline_25pct") if r != REF and done(r)][:1]
    S = {r: sales(r, C) for r in [REF] + placebo + want}
    rows, cells = [], []
    for r in placebo + want:
        a, b = compare(r, REF, C, S, Osim, HC); a["kind"] = "no policy (noise)" if r in placebo else "scenario"; rows.append(a); cells.append(b)
    T = pd.DataFrame(rows); T.round(4).to_csv(OUT / "network_summary.csv", index=False); pd.concat(cells).round(5).to_csv(OUT / "network_cells.csv", index=False)
    st = C.assign(**{f"gwh_{r}": S[r][0] for r in S}, **{f"n_{r}": S[r][1] for r in S}); st.round(5).to_csv(OUT / "network_stations.csv")
    pd.set_option("display.width", 250); print(T.set_index("run").T.round(3).to_string())
    print(f"stations {len(C):,} ({int(C.fast.sum())} fast), ports {C.ports.sum():,} ({C.ports[C.fast].sum():,} fast); reference sessions per station in the window: median {S[REF][1].median():.0f}, share with fewer than four {100 * (S[REF][1] < 4).mean():.0f}%")
