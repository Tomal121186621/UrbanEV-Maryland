#!/usr/bin/env python3
"""Route diversion in detail: which roads gain the traffic that leaves a tolled road, where they are, and which owners divert.

Runs: corridor toll (sw_T5r, 5.7 c/mi on six corridors) and freeway charge (sw_T6r, 3.0 c/mi on every freeway and
expressway) against the no-toll reference with route choice (sw_base_r); the half and one-and-a-half rates of each are
used as a dose-response check. Days 2-5 of the final iteration, 25% sample, scaled by 4 to the full fleet.

Inputs  week_out/toll_links.parquet (tolls.py: link-miles a day per run), week_out/raw/linkdh_sw_base_r.parquet (link
        entries by day, for the day-to-day variation within the reference run), the network (road class, road name,
        coordinates), final-iteration events (link entries per vehicle: miles on tolled links per owner),
        output_trips.csv.gz (travel time and distance per owner), week_out/tax_per_agent.csv (owner attributes).
Outputs week_out/diversion_summary.csv    headline numbers per run
        week_out/diversion_class.csv      change in vehicle-miles a day by road class, tolled and untolled
        week_out/diversion_roads.csv      named roads: change at the three rates, day-to-day variation in the reference run
        week_out/diversion_proximity.csv  untolled roads by distance from the nearest tolled link
        week_out/diversion_county.csv     change by county
        week_out/diversion_who.csv        owners who use the tolled roads, by group: share who divert, miles avoided, placebo
        week_out/diversion_who_profile.csv  diverters against other users: income, mileage, stretch length, extra time, toll saved
        week_out/diversion_agents.csv     per sampled owner: miles on the tolled links in each run, travel time, distance
        week_out/raw/divagent_<run>.csv   per owner and day: miles in total and on each set of tolled links (cache; made with
                                          "diversion_detail.py extract <run>" for sw_base_r, sw_T5r, sw_T6r, sw_T5r_h72, sw_T6r_h72)

Route choice in these runs is MATSim's road-pricing router and score: the toll is valued at marginalUtilityOfMoney = 1 util
per dollar for every owner against 12 utils per hour of travel (performing 6 + travelling 6), about $12 an hour, randomised
in routing (routingRandomness 3). It is not the income-based value of time used for charging, so who diverts cannot vary
with income here.

No second no-toll run with route choice exists, so run-to-run noise cannot be measured. Two substitutes are reported:
the difference between days 2-3 and days 4-5 of the reference run (same plans, the route of each leg chosen separately),
roads more than 20 km from any tolled link, where a toll should change nothing, and a placebo: the first attempts of the
two toll runs (sw_T5r_h72, sw_T6r_h72) charged the toll on days 1-3 only, so their days 4-5 are days without a toll in a
separately simulated run; days 4-5 of those runs minus days 4-5 of the reference run is the change a toll-free run shows."""
import sys, gzip, subprocess, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from scipy.spatial import cKDTree
RAW = OUT / "raw"; MI = 1609.344
RUNS_T = {"corridor": ("sw_T5r", 5.7, ("sw_T5lo", "sw_T5hi")), "interstate": ("sw_T6r", 3.0, ("sw_T6lo", "sw_T6hi"))}
L = pd.read_parquet(OUT / "toll_links.parquet"); L.index = L.index.astype(str); L["mi"] = L.len_m / MI

# ------------------------------------------------------------------ per-owner link miles from the final events
def agent_days(run):
    """Miles per owner and day (days 2-5) in total, on the corridor links and on the freeway-charge links, and the number
    of separate stretches driven on each set (a stretch: consecutive tolled links within one leg)."""
    f = RAW / f"divagent_{run}.csv"
    if not f.exists():
        tmp = Path(os.environ.get("DIV_TMP", "/tmp")) / f"divlinks_{os.getpid()}.csv"
        L[["mi", "tolled_corridor", "tolled_interstate"]].astype({"tolled_corridor": int, "tolled_interstate": int}).to_csv(tmp, header=False)
        d, it = itdir(run); z = "pigz -dc" if shutil.which("pigz") else "zcat"
        awk = r"""awk -F'"' -v LF='%s' 'BEGIN{while ((getline s < LF) > 0) {split(s,a,","); len[a[1]]=a[2]; f5[a[1]]=a[3]; f6[a[1]]=a[4]}}
          {d=int($2/86400); if (d<1) next; if (d>4) exit;
           if ($4=="vehicle enters traffic") {p5[$10]=0; p6[$10]=0; next}
           l=$6; v=$8; k=v","d; x=len[l]; tot[k]+=x;
           if (f5[l]==1) {m5[k]+=x; if (p5[v]!=1) s5[k]++; p5[v]=1} else p5[v]=0;
           if (f6[l]==1) {m6[k]+=x; if (p6[v]!=1) s6[k]++; p6[v]=1} else p6[v]=0}
          END{for (k in tot) print k","tot[k]","m5[k]+0","s5[k]+0","m6[k]+0","s6[k]+0}'""" % tmp
        subprocess.run(f"{z} '{d}/{it}.events.xml.gz' | grep -E 'type=\"(entered link|vehicle enters traffic)\"' | {awk} > '{f}.tmp'", shell=True)   # awk exits after day 5: the pipe then closes early
        x = pd.read_csv(f"{f}.tmp", header=None, names=["person", "day", "mi_all", "mi_cor", "n_cor", "mi_int", "n_int"]); assert len(x) > 1000 and set(x.day) == {1, 2, 3, 4}, (run, len(x))
        x.round(4).to_csv(f, index=False); Path(f"{f}.tmp").unlink(); tmp.unlink(); print(f"[extract] {run}: owner-days {len(x):,}, miles {x.mi_all.sum():,.0f}", flush=True)
    return pd.read_csv(f)

if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "extract": agent_days(sys.argv[2]); raise SystemExit

# ------------------------------------------------------------------ network: road class, name, mid-point, county
CLS = {"motorway": "motorway", "motorway_link": "motorway", "trunk": "trunk", "trunk_link": "trunk", "primary": "primary", "primary_link": "primary",
       "secondary": "secondary", "secondary_link": "secondary", "tertiary": "tertiary", "tertiary_link": "tertiary"}
ORDER = ["motorway", "trunk", "primary", "secondary", "tertiary", "local"]
COUNTY = {"24001": "Allegany", "24003": "Anne Arundel", "24005": "Baltimore County", "24009": "Calvert", "24011": "Caroline", "24013": "Carroll", "24015": "Cecil",
          "24017": "Charles", "24019": "Dorchester", "24021": "Frederick", "24023": "Garrett", "24025": "Harford", "24027": "Howard", "24029": "Kent",
          "24031": "Montgomery", "24033": "Prince George's", "24035": "Queen Anne's", "24037": "St. Mary's", "24039": "Somerset", "24041": "Talbot",
          "24043": "Washington", "24045": "Wicomico", "24047": "Worcester", "24510": "Baltimore City"}
def network():
    import geopandas as gpd
    txt = gzip.open(ROOT / "Input/network/maryland-network-pt2matsim.xml.gz", "rt").read()
    nodes = {m.group(1): (float(m.group(2)), float(m.group(3))) for m in re.finditer(r'<node id="([^"]+)" x="([^"]+)" y="([^"]+)"', txt)}
    rows = []
    for m in re.finditer(r'<link id="([^"]+)" from="([^"]+)" to="([^"]+)"[^>]*>(.*?)</link>', txt, re.S):
        a = m.group(4); hw = re.search(r'osm:way:highway" class="java.lang.String">([^<]*)<', a); nm = re.search(r'osm:way:name" class="java.lang.String">([^<]*)<', a)
        (x0, y0), (x1, y1) = nodes[m.group(2)], nodes[m.group(3)]
        rows.append((m.group(1), hw.group(1) if hw else "", nm.group(1).replace("&apos;", "'").replace("&amp;", "&") if nm else "", (x0 + x1) / 2, (y0 + y1) / 2))
    N = pd.DataFrame(rows, columns=["link", "highway", "name", "x", "y"]).set_index("link"); N["cls"] = N.highway.map(CLS).fillna("local")
    # route labels of the main corridors (earlier corridor analysis; the network itself carries road names but no route numbers)
    cor = pd.read_parquet(SC / "output/runs_2026/baseline/route_analysis/link_corridor.parquet").corridor; cor.index = cor.index.astype(str)
    N["route"] = cor.reindex(N.index)
    N["road"] = N.route.where(N.route.notna(), N.name.where(N.name != "", "(unnamed " + N.cls + ")"))
    tr = gpd.read_file(ROOT / "pipeline/data/geo/tl_2010_24_tract10.shp")[["GEOID10", "geometry"]]; tr["fips"] = tr.GEOID10.str[:5]; cty = tr.dissolve("fips").to_crs(26985).reset_index()[["fips", "geometry"]]
    g = gpd.GeoDataFrame(N[[]], geometry=gpd.points_from_xy(N.x, N.y), crs=26985)
    j = gpd.sjoin(g, cty, how="left", predicate="within"); N["county"] = j.fips[~j.index.duplicated()].map(COUNTY).reindex(N.index).fillna("Outside Maryland")
    return N

def main():
    pd.set_option("display.width", 260); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 400)
    N = network().join(L, how="right"); S = SAMPLE
    # day-to-day variation within the reference run: link-miles a day on days 2-3 against days 4-5
    x = pd.read_parquet(RAW / f"linkdh_{BASE}.parquet"); x = x[(x.day >= 1) & (x.day <= 4)]
    h = x.groupby(["link", x.day <= 2]).n.sum().unstack(fill_value=0) / 2; h.index = h.index.astype(str)
    N["half_a"] = h[True].reindex(N.index).fillna(0) * N.mi; N["half_b"] = h[False].reindex(N.index).fillna(0) * N.mi; del x, h
    def late(run):                                                  # link-miles a day on days 4-5 (25% sample)
        f = RAW / f"linkdh_{run}.parquet"
        if not f.exists(): return None
        y = pd.read_parquet(f); y = y[(y.day >= 3) & (y.day <= 4)].groupby("link").n.sum() / 2; y.index = y.index.astype(str); return y.reindex(N.index).fillna(0) * N.mi
    late_base = late(BASE)
    summ, cls_rows, road_rows, prox_rows, cty_rows = [], [], [], [], []
    for name, (run, rate, (lo, hi)) in RUNS_T.items():
        t = N[f"tolled_{name}"].to_numpy(); d = {r: (N[r] - N.base) * S for r in (lo, run, hi)}; dv = d[run]; base = N.base * S; noise = (N.half_a - N.half_b) * S
        pl = late(run + "_h72"); plc = (pl - late_base) * S if pl is not None else pd.Series(np.nan, index=N.index)      # placebo change, vehicle-miles a day
        lost = -dv[t].sum(); tree = cKDTree(N.loc[t, ["x", "y"]].to_numpy()); dist = tree.query(N[["x", "y"]].to_numpy())[0] / 1000.0; dist[t] = 0.0
        un = ~t; net_un = dv[un].sum()
        summ.append(dict(instrument=name, run=run, rate_c_mi=rate, tolled_links=int(t.sum()), tolled_base_vmi_day=base[t].sum(), tolled_change_vmi_day=-lost, tolled_change_pct=-100 * lost / base[t].sum(),
                         untolled_base_vmi_day=base[un].sum(), untolled_net_change_vmi_day=net_un, untolled_net_as_share_of_tolled_loss=net_un / lost, total_change_vmi_day=dv.sum(), total_change_pct=100 * dv.sum() / base.sum(),
                         untolled_gross_gain_vmi_day=dv[un].clip(lower=0).sum(), untolled_gross_loss_vmi_day=-dv[un].clip(upper=0).sum(),
                         reference_halves_gross_difference_untolled_vmi_day=noise[un].abs().sum() / 2,       # comparable to a gross gain: half of the summed absolute difference
                         reference_halves_tolled_difference_pct=100 * noise[t].sum() / base[t].sum(), placebo_tolled_change_pct=100 * plc[t].sum() / (late_base[t].sum() * S),
                         placebo_untolled_net_change_vmi_day=plc[un].sum(), placebo_untolled_gross_gain_vmi_day=plc[un].clip(lower=0).sum(), placebo_total_change_pct=100 * plc.sum() / (late_base.sum() * S)))
        # by road class
        for tl, lab in ((True, "tolled"), (False, "untolled")):
            for c in ORDER:
                k = (t == tl) & (N.cls == c).to_numpy()
                if not k.any() or base[k].sum() == 0: continue
                cls_rows.append(dict(instrument=name, links=lab, road_class=c, base_vmi_day=base[k].sum(), change_lo=d[lo][k].sum(), change=dv[k].sum(), change_hi=d[hi][k].sum(), change_pct=100 * dv[k].sum() / base[k].sum(),
                                     share_of_tolled_loss=dv[k].sum() / lost, gross_gain=dv[k].clip(lower=0).sum(), gross_loss=-dv[k].clip(upper=0).sum(), reference_halves_difference=noise[k].sum(), placebo_change=plc[k].sum(), placebo_gross_gain=plc[k].clip(lower=0).sum()))
        # by distance from the nearest tolled link (untolled links)
        for a, b in ((0, 1), (1, 2), (2, 5), (5, 10), (10, 20), (20, 1e9)):
            k = un & (dist >= a) & (dist < b)
            prox_rows.append(dict(instrument=name, km_from_tolled=f"{a}-{b if b < 1e8 else 'more'}", base_vmi_day=base[k].sum(), net_change=dv[k].sum(), net_change_pct=100 * dv[k].sum() / max(base[k].sum(), 1e-9), net_as_share_of_tolled_loss=dv[k].sum() / lost,
                                  gross_gain=dv[k].clip(lower=0).sum(), gross_loss=-dv[k].clip(upper=0).sum(), reference_halves_difference=noise[k].sum(), reference_halves_gross=noise[k].abs().sum() / 2, placebo_change=plc[k].sum(), placebo_gross_gain=plc[k].clip(lower=0).sum()))
        # by county
        for c, k in N.groupby("county").indices.items():
            m_ = np.zeros(len(N), bool); m_[k] = True
            cty_rows.append(dict(instrument=name, county=c, tolled_base=base[m_ & t].sum(), tolled_change=dv[m_ & t].sum(), untolled_base=base[m_ & un].sum(), untolled_net_change=dv[m_ & un].sum(),
                                 untolled_net_pct=100 * dv[m_ & un].sum() / max(base[m_ & un].sum(), 1e-9), untolled_gross_gain=dv[m_ & un].clip(lower=0).sum(), share_of_untolled_net_gain=np.nan, reference_halves_untolled=noise[m_ & un].sum(), placebo_untolled_change=plc[m_ & un].sum(), placebo_tolled_change=plc[m_ & t].sum()))
        # named roads
        g = pd.DataFrame(dict(road=N.road, cls=N.cls, tolled=t, county=N.county, base=base, lo=d[lo], r=dv, hi=d[hi], noise=noise, mi=N.mi, plc=plc))
        r_ = g.groupby(["road", "tolled"]).agg(road_class=("cls", lambda s: s.value_counts().index[0]), main_county=("county", lambda s: s.value_counts().index[0]), road_miles=("mi", "sum"), base_vmi_day=("base", "sum"),
                                               change_lo=("lo", "sum"), change=("r", "sum"), change_hi=("hi", "sum"), reference_halves_difference=("noise", "sum"), placebo_change=("plc", "sum")).reset_index()
        r_["change_pct"] = 100 * r_.change / r_.base_vmi_day.clip(lower=1e-9); r_["monotone_in_rate"] = (np.sign(r_.change_lo) == np.sign(r_.change)) & (np.sign(r_.change) == np.sign(r_.change_hi)) & (r_.change_hi.abs() >= r_.change_lo.abs())
        r_["exceeds_placebo"] = r_.change.abs() > 2 * r_.placebo_change.abs(); r_.insert(0, "instrument", name)
        road_rows.append(r_[(r_.change.abs() >= 200) | (r_.base_vmi_day >= 20000)])
        print(f"\n===== {name} ({run}, {rate} c/mi): tolled links lose {lost:,.0f} vehicle-miles a day ({100 * lost / base[t].sum():.1f}% of {base[t].sum():,.0f}); untolled links gain {net_un:,.0f} net ({100 * net_un / lost:.0f}% of the loss); all roads {dv.sum():+,.0f} ({100 * dv.sum() / base.sum():+.2f}%)")
        show = r_.sort_values("change")
        print("tolled roads losing most:\n", show[show.tolled].head(14)[["road", "road_class", "main_county", "base_vmi_day", "change_lo", "change", "change_hi", "change_pct", "placebo_change"]].round(0).to_string(index=False))
        print("untolled roads gaining most:\n", show[~show.tolled].tail(25).iloc[::-1][["road", "road_class", "main_county", "base_vmi_day", "change_lo", "change", "change_hi", "change_pct", "placebo_change", "monotone_in_rate"]].round(0).to_string(index=False))
        print("untolled roads losing most:\n", show[~show.tolled].head(8)[["road", "road_class", "main_county", "base_vmi_day", "change_lo", "change", "change_hi", "change_pct", "placebo_change"]].round(0).to_string(index=False))
    Sm = pd.DataFrame(summ); C = pd.DataFrame(cls_rows); P = pd.DataFrame(prox_rows); Cy = pd.DataFrame(cty_rows); Rd = pd.concat(road_rows)
    for nme in RUNS_T: k = Cy.instrument == nme; Cy.loc[k, "share_of_untolled_net_gain"] = Cy.untolled_net_change[k] / Cy.untolled_net_change[k].sum()
    Sm.round(3).to_csv(OUT / "diversion_summary.csv", index=False); C.round(2).to_csv(OUT / "diversion_class.csv", index=False); P.round(2).to_csv(OUT / "diversion_proximity.csv", index=False)
    Cy.round(3).to_csv(OUT / "diversion_county.csv", index=False); Rd.round(2).to_csv(OUT / "diversion_roads.csv", index=False)
    print("\n", Sm.round(2).T.to_string()); print("\n", C.round(1).to_string(index=False)); print("\n", P.round(1).to_string(index=False))
    print("\n", Cy.sort_values(["instrument", "untolled_net_change"], ascending=[True, False]).round(1).to_string(index=False))
    who()

# ------------------------------------------------------------------ who diverts
CORE = {24510, 24031, 24033}; SUB = {24003, 24005, 24027, 24021, 24025, 24013, 24017}      # as in incidence.py
MIN_MI, MIN_CUT = 1.0, 0.20            # a user of the tolled roads drives at least 1 mile a day on them in the reference run; a diverter cuts that by at least 20% and 1 mile a day
def trips(run):
    """Car travel time (minutes a day) and distance (miles a day) per owner, trips departing on days 2-5."""
    t = pd.read_csv(RUNS / run / "output_trips.csv.gz", sep=";", usecols=["person", "dep_time", "trav_time", "traveled_distance"])
    sec = lambda s: (lambda p: p[0].astype(int) * 3600 + p[1].astype(int) * 60 + p[2].astype(int))(s.str.split(":", expand=True))
    dep = sec(t.dep_time); k = (dep >= WIN[0]) & (dep < WIN[1]); t = t[k].assign(tt=sec(t.trav_time[k]))
    return (t.groupby("person").tt.sum() / 60 / NWIN).rename("min_day"), (t.groupby("person").traveled_distance.sum() / MI / NWIN).rename("mi_day")
def cut(v, bins, labels): return pd.cut(v, bins=bins, labels=labels, right=False)

def who():
    T = pd.read_csv(OUT / "tax_per_agent.csv").set_index("person")
    T["vot"] = 0.5 * T.income_usd / 2080.0; T["income_band"] = np.where(T.income_usd < 50000, "under $50,000", T.income_usd.map({62500.0: "$50-75,000", 87500.0: "$75-100,000", 125000.0: "$100-150,000", 200000.0: "$150,000 or more"}))
    T["region"] = np.where(T.home_county.isin(CORE), "Core (Baltimore City, Montgomery, Prince George's)", np.where(T.home_county.isin(SUB), "Suburban", "Rural, small-town"))
    T["dwelling"] = T.home_type.map({1: "Detached house", 2: "Attached house", 3: "Apartment"}).fillna("Other"); T["home_county_name"] = T.home_county.astype(str).map(COUNTY)
    A = {r: agent_days(r) for r in (BASE, "sw_T5r", "sw_T6r")}
    mean = lambda x, c: (x.groupby("person")[c].sum() / NWIN).reindex(T.index).fillna(0.0)
    b_tt, b_mi = trips(BASE); rows, out, AG = [], [], T[["ev_type", "income_usd", "home_county_name", "region", "dwelling", "home_charger"]].copy()
    AG["mi_day_reference"] = mean(A[BASE], "mi_all"); AG["min_day_reference"] = b_tt.reindex(T.index).fillna(0)
    for name, (run, rate, _) in RUNS_T.items():
        c, n = ("mi_cor", "n_cor") if name == "corridor" else ("mi_int", "n_int")
        b, a = mean(A[BASE], c), mean(A[run], c); nb = mean(A[BASE], n); x = A[BASE]; h1, h2 = (x[x.day <= 2].groupby("person")[c].sum() / 2).reindex(T.index).fillna(0), (x[x.day >= 3].groupby("person")[c].sum() / 2).reindex(T.index).fillna(0)
        tt, mi = trips(run); dmin = (tt.reindex(T.index).fillna(0) - b_tt.reindex(T.index).fillna(0)); dmi = mean(A[run], "mi_all") - mean(A[BASE], "mi_all")
        AG[f"tolled_mi_day_reference_{name}"] = b; AG[f"tolled_mi_day_{name}"] = a; AG[f"minutes_day_change_{name}"] = dmin; AG[f"miles_day_change_{name}"] = dmi
        u = b >= MIN_MI; red = b - a; div = u & (red >= MIN_CUT * b) & (red >= MIN_MI); rise = u & (-red >= MIN_CUT * b) & (-red >= MIN_MI)
        ya, yb = u & (h1 - h2 >= MIN_CUT * b) & (h1 - h2 >= MIN_MI), u & (h2 - h1 >= MIN_CUT * b) & (h2 - h1 >= MIN_MI)        # yardstick: the same change between two halves of the reference run
        new = (~u) & (a >= MIN_MI); tot_red = red[u].sum()
        # placebo at owner level: days 4-5 of the first attempt of this toll run (no toll charged on those days) against days 4-5 of the reference run
        pf = RAW / f"divagent_{run}_h72.csv"
        if pf.exists():
            z = pd.read_csv(pf); l1 = (x[x.day >= 3].groupby("person")[c].sum() / 2).reindex(T.index).fillna(0); l2 = (z[z.day >= 3].groupby("person")[c].sum() / 2).reindex(T.index).fillna(0)
            pu = l1 >= MIN_MI; pdn, pup = pu & (l1 - l2 >= MIN_CUT * l1) & (l1 - l2 >= MIN_MI), pu & (l2 - l1 >= MIN_CUT * l1) & (l2 - l1 >= MIN_MI); pred = l1 - l2
            print(f"placebo (untolled days 4-5 of {run}_h72 against the same days of the reference run): {100 * pdn.sum() / pu.sum():.1f}% of users down by the threshold, {100 * pup.sum() / pu.sum():.1f}% up; tolled miles {100 * (l2[pu].sum() / l1[pu].sum() - 1):+.2f}%")
        else: pu = u; pdn = pup = pd.Series(False, index=T.index); pred = red * np.nan
        D = pd.DataFrame(dict(b=b, a=a, red=red, is_div=div, is_rise=rise, ya=ya, yb=yb, dmin=dmin, dmi=dmi, miles=AG.mi_day_reference, stretch=b / (nb.clip(lower=1e-9)), share=b / AG.mi_day_reference.clip(lower=1e-9), vot=T.vot, income=T.income_usd))[u]
        ctl = D.dmin[~D.is_div & ~D.is_rise].mean(); ctl_mi = D.dmi[~D.is_div & ~D.is_rise].mean()
        def prof(k, lab):
            d = D[k]; extra = d.dmin.mean() - ctl; return dict(instrument=name, group=lab, owners=len(d) * SAMPLE, median_income=d.income.median(), mean_income=d.income.mean(), mean_value_of_time_usd_h=d.vot.mean(), miles_day=d.miles.mean(),
                        tolled_miles_day_reference=d.b.mean(), tolled_miles_day_toll=d.a.mean(), tolled_share_of_miles=d.b.sum() / d.miles.sum(), median_stretch_miles=d.stretch.median(), bev_share=(T.ev_type[d.index] == "BEV").mean(),
                        core_share=T.region[d.index].str.startswith("Core").mean(), suburban_share=(T.region[d.index] == "Suburban").mean(), rural_share=T.region[d.index].str.startswith("Rural").mean(),
                        minutes_day_change=d.dmin.mean(), minutes_day_change_net_of_unchanged_users=extra, miles_day_change=d.dmi.mean(), miles_day_change_net=d.dmi.mean() - ctl_mi, toll_saved_usd_day=d.red.mean() * rate / 100, toll_paid_usd_day=d.a.mean() * rate / 100,
                        extra_minutes_per_tolled_mile_avoided=extra / d.red.mean() if d.red.mean() > 0 else np.nan, toll_saved_per_extra_hour_usd=(d.red.mean() * rate / 100) / (extra / 60) if extra > 0 else np.nan)
        out += [prof(D.is_div, "diverters"), prof(D.is_rise, "users whose tolled miles rose as much"), prof(~D.is_div & ~D.is_rise, "other users"), prof(D.b > -1, "all users")]
        print(f"\n===== who, {name} ({run}): users of the tolled roads (at least {MIN_MI:g} mile a day in the reference run) {u.sum() * SAMPLE:,.0f} owners ({100 * u.mean():.1f}% of owners), {b[u].sum() / b.sum():.3f} of tolled miles")
        print(f"cut tolled miles by {100 * MIN_CUT:.0f}% and {MIN_MI:g} mile a day or more: {100 * div.sum() / u.sum():.1f}% of users; raised them as much: {100 * rise.sum() / u.sum():.1f}%; "
              f"the same change between days 2-3 and days 4-5 of the reference run: {100 * ya.sum() / u.sum():.1f}% down, {100 * yb.sum() / u.sum():.1f}% up; new users {new.sum() * SAMPLE:,.0f}")
        print(f"net tolled miles avoided by users {tot_red * SAMPLE:,.0f} a day; by diverters {red[div].sum() * SAMPLE:,.0f} ({100 * red[div].sum() / tot_red:.0f}% of the net); added by those whose miles rose {-red[rise].sum() * SAMPLE:,.0f}; "
              f"left the tolled roads altogether (under {MIN_MI:g} mile a day): {100 * (u & (a < MIN_MI)).sum() / u.sum():.1f}% of users")
        G = dict(income=T.income_band, powertrain=T.ev_type, region=T.region, dwelling=T.dwelling, home_county=T.home_county_name,
                 daily_miles=cut(AG.mi_day_reference, [0, 20, 40, 60, 100, 1e9], ["under 20", "20-40", "40-60", "60-100", "100 or more"]),
                 tolled_miles_day=cut(b, [0, 5, 15, 40, 1e9], ["1-5", "5-15", "15-40", "40 or more"]),
                 stretch_miles=cut(b / nb.clip(lower=1e-9), [0, 2, 5, 10, 20, 1e9], ["under 2", "2-5", "5-10", "10-20", "20 or more"]),
                 tolled_share_of_miles=cut(b / AG.mi_day_reference.clip(lower=1e-9), [0, 0.1, 0.25, 0.5, 1e9], ["under 10%", "10-25%", "25-50%", "50% or more"]))
        for gname, gv in G.items():
            for v, idx in gv[u].groupby(gv[u], observed=True).groups.items():
                k = T.index.isin(idx)
                if k.sum() < 50: continue
                rows.append(dict(instrument=name, grouping=gname, value=v, users=k.sum() * SAMPLE, share_of_users=k.sum() / u.sum(), tolled_miles_day_reference=b[k].sum() * SAMPLE, share_of_tolled_miles=b[k].sum() / b[u].sum(),
                                 change_pct=-100 * red[k].sum() / b[k].sum(), share_diverting=div[k].mean(), share_rising=rise[k].mean(), net_share_diverting=div[k].mean() - rise[k].mean(), reference_halves_share_down=ya[k].mean(), reference_halves_share_up=yb[k].mean(),
                                 share_of_miles_avoided=red[k].sum() / tot_red, minutes_day_change=dmin[k].mean(), mean_value_of_time_usd_h=T.vot[k].mean(),
                                 placebo_share_down=pdn[k & pu].sum() / max((k & pu).sum(), 1), placebo_share_up=pup[k & pu].sum() / max((k & pu).sum(), 1), placebo_change_pct=-100 * pred[k & pu].sum() / max(l1[k & pu].sum(), 1e-9) if pf.exists() else np.nan))
    W = pd.DataFrame(rows); W.round(4).to_csv(OUT / "diversion_who.csv", index=False); P = pd.DataFrame(out); P.round(3).to_csv(OUT / "diversion_who_profile.csv", index=False); AG.round(3).to_csv(OUT / "diversion_agents.csv")
    print("\n", P.round(2).T.to_string())
    print("\n", W[["instrument", "grouping", "value", "users", "share_of_users", "share_of_tolled_miles", "change_pct", "placebo_change_pct", "share_diverting", "share_rising", "placebo_share_down", "placebo_share_up", "share_of_miles_avoided", "minutes_day_change"]].round(3).to_string(index=False))

if __name__ == "__main__": main()
