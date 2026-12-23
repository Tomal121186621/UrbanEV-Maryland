#!/usr/bin/env python3
"""Distance charges on tolled roads: revenue, diversion and the congestion check, for every simulated rate.

Per run (three rates each for the corridor toll and the interstate charge) against the no-toll reference with
re-routing (sw_base_r):
  revenue        toll paid on days 2-5, annualised                               (toll_<run>.csv from extract.py)
  diversion      change in electric vehicle-miles on the tolled links on days 2-5, from the link entries of the
                 final iteration (extract.linkdh; a distance toll is charged on entering a link)
  static error   revenue a no-response forecast would predict / simulated revenue - 1
  congestion     speed change if the diverted vehicles were added to the background traffic of the links they move
                 to, through the volume-delay function, on links whose imposed speed implies a volume/capacity ratio
 -> week_out/tolls.csv, week_out/toll_links.parquet (per-link miles, for the diversion map),
    week_out/raw/tollpay_<run>.csv (annual payment per sampled agent)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cfg import *
from extract import tolls as toll_events, linkdh
RSTAR = float(pd.read_csv(OUT / "rstar.csv").rstar_musd.iloc[0])
D0, D1 = WIN[0] // DAY, WIN[1] // DAY                                # days of the measurement window (0 = day 1)
def attrs(run):                                                    # link length, free speed and capacity (the network; any run)
    d, it = itdir(run)
    return pd.read_csv(d / f"{it}.linkstats.txt.gz", sep="\t", usecols=["LINK", "LENGTH", "FREESPEED", "CAPACITY"], dtype={"LINK": str}).set_index("LINK")
def vol(run):                                                      # mean daily vehicles entering each link, by hour of day, days 2-5 (25% sample)
    x = linkdh(run); x = x[(x.day >= D0) & (x.day < D1)]
    return x.groupby(["link", "hour"]).n.sum().unstack(fill_value=0).reindex(index=base.index, columns=range(24), fill_value=0) / NWIN
def toll_links(name):
    f = SC / ("sample_25pct/toll_T5_corridors.xml" if name == "corridor" else "sample_25pct/toll_T6_interstates.xml")
    return set(re.findall(r'<link id="([^"]+)"', f.read_text()))
base = attrs(BASE); mi = base.LENGTH / 1609.344
bv = vol(BASE); bvol = bv.sum(axis=1)                               # mean daily EV vehicles per link (25% sample)
cls = pd.read_parquet(ROOT / "Input/network/link_road_class.parquet")["osm_highway"].reindex(base.index)
beta = np.where(cls.isin(["motorway", "trunk"]), 8.0, 4.0)[:, None]
# background volume/capacity of each link-hour, recovered by inverting the volume-delay function at the imposed speed
# (imposed speed / free speed, first simulated day); links never slowed below 0.97 get the ratio that gives 0.97
import gzip
EVF = ROOT / "Input/network" / ("networkChangeEvents_aadt.xml.gz" if TEST else "networkChangeEvents_mdot_tti2019_7d.xml.gz")
F = pd.DataFrame(np.nan, index=base.index, columns=range(24)); txt = gzip.open(EVF, "rt").read()
for m in re.finditer(r'startTime="(\d\d):00:00">(.*?)<freespeed type="absolute" value="([\d.]+)"', txt, re.S):
    h = int(m.group(1))
    if h >= 24: break
    ids = [i for i in re.findall(r'refId="([^"]+)"', m.group(2)) if i in F.index]
    F.loc[ids, h] = float(m.group(3)) / base.loc[ids, "FREESPEED"].to_numpy()
F = F.ffill(axis=1).fillna(0.97).clip(lower=0.25, upper=0.97).to_numpy(); del txt
vc0 = ((1 / F - 1) / 0.15) ** (1 / beta)
rows = []; L = pd.DataFrame({"len_m": base.LENGTH, "base": bvol * mi})
for name, rates in TOLLS.items():
    tl = base.index.isin(toll_links(name)); L[f"tolled_{name}"] = tl
    for rate, run in sorted(rates.items()):
        if not done(run): continue
        t = vol(run); tvol = t.sum(axis=1); L[run] = tvol * mi
        b_mi, t_mi = (bvol * mi)[tl].sum(), (tvol * mi)[tl].sum(); diverted = 1 - t_mi / b_mi
        ev = toll_events(run); ev = ev[(ev.t >= WIN[0]) & (ev.t < WIN[1])]
        pay = ev.groupby("person").usd.sum() * A / NWIN; pay.rename("toll_usd_yr").round(3).to_csv(OUT / "raw" / f"tollpay_{run}.csv")
        rev = pay.sum() * SAMPLE / 1e6
        static = rate / 100 * b_mi * SAMPLE * A / 1e6               # same rate on the reference mileage
        gain = (L[run] - L["base"])[~tl]; regain = gain[gain > 0].sum() / max(b_mi - t_mi, 1e-9)
        # congestion check: diverted EV flow added to the background implied by the imposed speed
        dv = (t.to_numpy() - bv.to_numpy()) * SAMPLE; cap = base.CAPACITY.to_numpy()[:, None]
        vc1 = np.clip(vc0 + dv / cap, 0, None); f0 = F
        ds = np.clip(1 / (1 + 0.15 * vc1 ** beta), 0.25, 1) / f0 - 1; sel = dv >= SAMPLE
        w = (bv.to_numpy() * SAMPLE + np.maximum(dv, 0)) * base.LENGTH.to_numpy()[:, None]
        rows.append(dict(instrument=name, run=run, rate_c_mi=rate, revenue_musd=rev, pct_rstar=100 * rev / RSTAR, static_musd=static,
                         static_error_pct=100 * (static / rev - 1), tolled_miles_base_m=b_mi * SAMPLE * A / 1e6, diverted_pct=100 * diverted,
                         reappears_on_untolled_share=regain, payers=int((pay > 0).sum() * SAMPLE),
                         links_gaining_share=float((gain > 0).mean()),
                         speed_change_mean_pct=100 * float(np.average(ds[sel], weights=w[sel])) if sel.any() else 0.0,
                         speed_drop_max_pct=100 * float(-ds[sel].min()) if sel.any() else 0.0))
T = pd.DataFrame(rows); T.round(4).to_csv(OUT / f"tolls{H72}.csv", index=False); L.to_parquet(OUT / f"toll_links{H72}.parquet")
pd.set_option("display.width", 250); print(T.round(3).to_string(index=False))
