#!/usr/bin/env python3
"""Surcharge figures from the seven-day runs.

  fig_frontiers        (a) public and (b) residential surcharge: simulated revenue against the static forecast
                       (rate x reference base) and R*. Public revenue is drawn on all public charging and on planned
                       sessions alone (unplanned fast charging left out).
  fig_public_captive   public charging with no instrument, at +50c and at +$2: planned sessions by home-charger access,
                       and unplanned fast charging.
  fig_phev_switching   (a) share of plug-in hybrids' miles driven on electricity, (b) change in their gasoline use,
                       against the residential rate.
Only finished runs are drawn. Data: week_out/energy_by_run.csv (week/energy.py), gas.csv (week/gas.py), rstar.csv
(week/bench.py). WEEK_BASIS=used draws energy scaled to the energy used in the window (energy.py, columns *_used).
The three-day version is fig_policy_3day_old.py."""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "week"))
from ep_style import *
from cfg import OUT as D, REF, PUB_C, HOME_C, BASIS
B = BASIS
E = pd.read_csv(D / "energy_by_run.csv").set_index("run"); RSTAR = float(pd.read_csv(D / "rstar.csv").rstar_musd.iloc[0])
pct = lambda v: f"{v:+.0f}%".replace("-", "−")

# ---------------------------------------------------------------- frontiers
def series(prefix, col, cents):
    cs = [c for c in cents if f"sw_{prefix}_{c}c" in E.index]; q = np.array([E.loc[REF, col]] + [E.loc[f"sw_{prefix}_{c}c", col] for c in cs])
    return np.array([0] + cs), q
fig, axs = plt.subplots(1, 2, figsize=(DOUBLE, 0.36 * DOUBLE)); out = []
for i, (ax, pre, col, cents, xl) in enumerate(zip(axs, ("pub", "home"), (f"public_gwh{B}", f"home_gwh{B}"), (PUB_C, HOME_C),
                                                 ("Public-charging surcharge (¢/kWh)", "Residential surcharge (¢/kWh)"))):
    # Revenue as a share of R*, drawn up to XMAX: the rates around the one that closes the gap. Higher simulated rates
    # (public $2.00 and $4.00, residential 22 c) lie off the scale; the lines run on to them and are clipped at the frame.
    x, q = series(pre, col, cents); r = x / 100.0; sim = r * q; st = r * q[0]; P = 100.0 / RSTAR; XMAX = 100 if pre == "pub" else 10; top = 200
    ax.plot(x, P * st, color=ORANGE, ls="--", marker="o", mfc="white", mec=ORANGE, label="Static forecast")
    ax.plot(x, P * sim, color=BLUE, ls="-", marker="o", mfc=BLUE, label="Simulated" + (", all public" if pre == "pub" else ""))
    if pre == "pub":
        _, qp = series(pre, f"planned_public_gwh{B}", cents); ax.plot(x, P * r * qp, color=AQUA, ls="-.", marker="s", mfc="white", mec=AQUA, label="Simulated, planned only")
        out.append(pd.DataFrame(dict(instrument="public, planned sessions", cents=x, sim_musd=r * qp, static_musd=r * qp[0], base_change_pct=100 * (qp / qp[0] - 1))))
    ax.axhline(100, color=K, lw=0.6, ls=":"); ax.text(XMAX * 1.05, 100, f"$R^*$ = \\${RSTAR:.1f} million", ha="right", va="bottom", fontsize=7)
    for xx, s, qq in zip(x[1:], P * sim[1:], q[1:]):
        if xx <= XMAX and s < top:
            first = pre == "pub" and xx == x[1]                    # the lowest public rate sits among three lines: its label goes above them
            ax.annotate(pct(100 * (qq / q[0] - 1)), (xx, s), textcoords="offset points", xytext=(-3, 6) if first else (4, -9), ha="right" if first else "left", fontsize=7, color=G1)
    ax.set_xlabel(xl); ax.set_xlim(0, XMAX * 1.06); ax.set_ylim(0, top); panel_label(ax, i)
    out.append(pd.DataFrame(dict(instrument="public" if pre == "pub" else "home", cents=x, sim_musd=sim, static_musd=st, base_change_pct=100 * (q / q[0] - 1))))
axs[0].set_ylabel("Revenue (% of $R^*$)"); axs[0].legend(loc="upper left"); axs[1].legend(loc="upper left")
fig.tight_layout(w_pad=2.0); save(fig, "fig_frontiers")
pd.concat(out).round(2).to_csv(Path(__file__).resolve().parent / "fig_frontiers_data.csv", index=False); print(pd.concat(out).round(1).to_string(index=False))

# ------------------------------------------------------- captive public base
runs = [(REF, "No instrument")] + [(r, l) for r, l in (("sw_pub_50c", "+\\$0.50/kWh"), ("sw_pub_200c", "+\\$2.00/kWh")) if r in E.index]
nh = np.array([E.loc[r, f"planned_public_nohome_gwh{B}"] for r, _ in runs]); pl = np.array([E.loc[r, f"planned_public_gwh{B}"] for r, _ in runs]); un = np.array([E.loc[r, "emergency_dcfc_gwh"] for r, _ in runs])
fig, ax = plt.subplots(figsize=(SINGLE, 0.8 * SINGLE)); xx = np.arange(len(runs))
ax.bar(xx, nh, 0.55, color=AQUA, edgecolor=K, lw=0.5, label="Planned, no home charger")
ax.bar(xx, pl - nh, 0.55, bottom=nh, color=LIGHTAQUA, edgecolor=K, lw=0.5, hatch="////", label="Planned, home charger")
ax.bar(xx, un, 0.55, bottom=pl, color=YELLOW, edgecolor=K, lw=0.5, label="Unplanned fast charging")
for j in range(len(runs)): ax.text(j, pl[j] + un[j] + 0.8, f"{pl[j] + un[j]:.0f}", ha="center", fontsize=7)
ax.set_xticks(xx); ax.set_xticklabels([l for _, l in runs]); ax.set_xlim(-0.5, len(runs) - 0.5)
ax.set_ylabel("Public charging (GWh per year)"); ax.set_ylim(0, 1.45 * (pl + un).max()); ax.legend(loc="upper right")
fig.tight_layout(); save(fig, "fig_public_captive")
print("public charging:", {l: dict(planned_nohome=round(a, 1), planned_home=round(b - a, 1), unplanned=round(c, 1)) for (_, l), a, b, c in zip(runs, nh, pl, un)})

# ----------------------------------------------------------- PHEV switching
if (D / "gas.csv").exists():
    g = pd.read_csv(D / "gas.csv").set_index("run"); cs = [0] + [c for c in HOME_C if f"sw_home_{c}c" in g.index]; rr = [REF] + [f"sw_home_{c}c" for c in cs[1:]]
    fig, axs = plt.subplots(1, 2, figsize=(DOUBLE, 0.33 * DOUBLE)); w = 0.08 * max(cs[-1], 10)
    a = axs[0]; a.axhline(0.61, color=G2, lw=0.6, ls="--"); a.text(max(cs[-1], 10), 0.615, "EPA label, sales-weighted (0.61)", ha="right", va="bottom", fontsize=6.5, color=G1)
    a.plot(cs, g.phev_electric_share[rr], "-o", color=K); a.set_ylim(0.2, 0.68); a.set_ylabel("Electric share of\nplug-in hybrids' miles")
    a = axs[1]; v = g.extra_gallons_pct[rr].to_numpy(); a.bar(cs, v, width=w, color=G3, edgecolor=K, lw=0.5)
    for c, y in zip(cs, v): a.text(c, y + 0.02 * max(v.max(), 1), pct(y) if c else "0", ha="center", va="bottom", fontsize=7)
    a.set_ylim(0, 1.2 * max(v.max(), 1)); a.set_ylabel("Change in plug-in hybrids'\ngasoline use (%)")
    for j, a in enumerate(axs): a.set_xlabel("Residential surcharge (¢/kWh)"); a.set_xticks(cs); a.set_xlim(-w, max(cs[-1], 10) + w); panel_label(a, j)
    fig.tight_layout(w_pad=2.5); save(fig, "fig_phev_switching")
