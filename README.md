# UrbanEV-Maryland

**An agent-based framework for electric-vehicle charging demand and road-funding policy in Maryland.**

Center for Multimodal Mobility (CMMM) · Department of Civil & Environmental Engineering · University of Maryland, College Park

---

## What this is

As cars electrify, the per-gallon fuel tax that pays for state roads shrinks. Whether a replacement (a per-kWh charging surcharge, a flat registration fee, a per-mile charge, a toll on main corridors) recovers that revenue, and who ends up paying it, depends on who owns electric vehicles, how far they drive, and where and when they charge.

This repository holds the modelling chain that answers those questions for Maryland:

```mermaid
flowchart LR
    A[Household travel surveys] --> B[Population model<br/>variational autoencoder]
    A --> C[Trip model<br/>conditional variational autoencoder]
    B --> D[Synthetic Maryland population]
    C --> D
    D --> E[EV ownership logit<br/>calibrated to county registrations]
    E --> F[Fleet, chargers, activity locations]
    F --> G[MATSim / UrbanEV simulation<br/>148,302 EV owners<br/>measured road speeds]
    G --> H[Fuel tax displaced, R*]
    G --> I[Instruments: surcharges,<br/>fees, per-mile charges, tolls]
    H --> J[Revenue, incidence,<br/>behavioural response]
    I --> J
```

A variational autoencoder generates the population and a conditional variational autoencoder its daily travel, both trained on survey microdata. A binomial logit calibrated to county registrations assigns electric-vehicle ownership. Vehicles, chargers and activity locations are attached, and MATSim with the UrbanEV extension simulates every owner's charging and route choices. The run without any instrument gives the fuel tax the fleet displaces (R\*), and every instrument is evaluated on the same simulated owners.

## Two papers, two sets of scripts

| Paper | Design | Scripts |
|---|---|---|
| **How should electric vehicles pay for roads? Revenue, incidence and adoption pressure of fuel-tax replacements in Maryland** (Tomal and Cirillo; manuscript prepared for *Energy Policy*) | Seven simulated days, days 2–5 measured, road speeds from the MDOT SHA travel time index | `analysis/energy_policy/`, `simulation/scenarios/week/` |
| **A Digital Twin for Electric Vehicle Adoption, Charging, and Transportation Finance** (Tomal and Cirillo; TRB Annual Meeting 2027, paper TRBAM-27-01771) | Three simulated days, count-based road speeds | `analysis/trb_2027/`, `simulation/scenarios/` |

The Energy Policy manuscript supersedes the TRB paper's results. Population synthesis, fleet assignment and the Java extension are shared.

## Repository layout

```
pipeline/                     Python synthesis pipeline (run stages in order)
├── src/                      autoencoder models, encoders, trip representation, metrics
└── scripts/
    ├── s0_clean/             survey cleaning
    ├── s1_population/        population model training and synthesis
    ├── s2_trips/             trip model training (02e is the production model)
    ├── s3_ownership/         ownership logit and county calibration
    ├── s4_validation/        marginals, joint associations, trips, fleet
    ├── s5_geolocation/       activity placement on OpenStreetMap points of interest
    └── s6_plans/             MATSim plans and fleet (06 is the build of record)

simulation/                   Java MATSim/UrbanEV extension (Maven, JDK 17)
├── pom.xml
├── src/                      extensions over upstream UrbanEV:
│                             · income-scaled marginal utility of money per agent
│                             · prices per charger type; per-kWh excise (policy lever)
│                             · plug-in hybrid gasoline fallback (electric share is an outcome)
│                             · time cost of dedicated fast-charging stops
│                             · road pricing for corridor and freeway charges
└── scenarios/                three-day run configurations (TRB paper)
    └── week/                 seven-day run configurations and launchers (Energy Policy)

analysis/
├── energy_policy/            every table, figure and number of the Energy Policy manuscript
│   ├── week/                 analysis chain on the seven-day runs
│   ├── figures/              figure scripts (monochrome journal style)
│   └── inputs/               measured-speed network events, per-owner toll payments
├── trb_2027/                 analysis and figures of the TRB paper
└── chargepoint_collector/    collector for the public-station occupancy panel

docs/                         sourcing notes and verification reports
reference/                    small lookup tables (EPA ratings, gasoline cost per model)
```

See [`analysis/energy_policy/README.md`](analysis/energy_policy/README.md) for which script produces which table and figure.

## Data (not included)

Input data are left out for size and licensing reasons.

| Data | Source | Role |
|---|---|---|
| Regional Travel Survey 2017–18 and Maryland Statewide Household Travel Survey 2018–19 | Metropolitan Washington Council of Governments; Baltimore Metropolitan Council (by request) | model training |
| EV registrations by county | [opendata.maryland.gov](https://opendata.maryland.gov) | ownership calibration |
| Travel time index network, 2019 | Maryland State Highway Administration | road speeds (seven-day runs) |
| AADT segments | Maryland State Highway Administration | road speeds (three-day runs) |
| INRIX probe speeds, selected freeways | RITIS (licensed) | check of the imposed speeds |
| Station registry | [afdc.energy.gov](https://afdc.energy.gov/stations) | charger network |
| Vehicle specifications | [fueleconomy.gov](https://www.fueleconomy.gov) | batteries, consumption, comparison vehicles |
| Fuel prices | [gasprices.aaa.com](https://gasprices.aaa.com/?state=MD) | hybrid gasoline cost |
| ChargePoint occupancy panel, May 2026 | collected by the authors (collector included) | charging validation |
| ACS 2020–24, TIGER tracts | census.gov | independent validation, geolocation |
| OpenStreetMap Maryland extract | geofabrik.de | points of interest, road network |

The travel surveys, the station panel and the INRIX speeds are subject to third-party agreements and cannot be redistributed.

## Reproduction

**1. Synthesis** (Python ≥ 3.11; PyTorch, pandas, numpy, scipy, geopandas, matplotlib, pyarrow). Place the raw data as described in `pipeline/README.md`, then:

```bash
python pipeline/scripts/s0_clean/00_clean_survey.py
python pipeline/scripts/s1_population/01_train_population_cvae.py
python pipeline/scripts/s2_trips/02e_train_trip_disc.py
python pipeline/scripts/s1_population/03_synthesize.py
python pipeline/scripts/s3_ownership/04_ev_ownership_cirillo.py
python pipeline/scripts/s6_plans/06_build_plans.py
python pipeline/scripts/s4_validation/07_validate.py
```

**2. Simulation** (JDK 17, Maven):

```bash
cd simulation
mvn package -DskipTests -Denforcer.skip=true
python scenarios/week/run_week_all.py        # seven-day runs
```

The seven-day runs use a 25% sample of owners, the same day of travel repeated seven times, and 50 iterations with no new plans in the last ten. `run_week_all.py` sets the options each run uses and starts a run when its inputs are finished; scenario runs start from the converged baseline plans. The main class is `se.umd.MdEVMain` and takes a configuration file.

**3. Analysis.** `analysis/energy_policy/week/` reads the finished runs and writes the paper's tables and numbers; `analysis/energy_policy/figures/` draws the figures.

The scripts were run from a project folder that also holds the inputs and run outputs. Set `URBANEV_ROOT` to that folder on another machine; the expected layout is described in `analysis/energy_policy/README.md`.

## Main results (Energy Policy manuscript, runs of December 2026)

The fleet displaces **$33.0 million a year** of fuel tax (R\*).

| Instrument | Rate | Revenue, % of R\* |
|---|---|---|
| Flat fee | $223 a year | 100 |
| Maryland's enacted fee | $125 / $100 | 53 |
| Per-mile charge, all roads | 1.65 ¢/mi | 100 |
| Per-mile charge, freeways | 3.0 ¢/mi | 89 |
| Per-mile charge, main corridors | 5.7 ¢/mi | 88 |
| Residential charging surcharge | 6 ¢/kWh | 97 |
| Public charging surcharge | 50 ¢/kWh | 82 |

A residential surcharge closes the gap at about 6 ¢/kWh because owners with a home charger have almost nowhere else to charge. A public surcharge loses 29% of planned public charging at 50 ¢/kWh, most of it to home charging and, for plug-in hybrids, to gasoline; the owners who keep paying are those without a home charger. These figures may change until the paper is published.

## Citation

> Tomal, R. S., and C. Cirillo. *How should electric vehicles pay for roads? Revenue, incidence and adoption pressure of fuel-tax replacements in Maryland.* Manuscript, University of Maryland, 2026.

> Tomal, R. S., and C. Cirillo. *A Digital Twin for Electric Vehicle Adoption, Charging, and Transportation Finance.* Transportation Research Board Annual Meeting, 2027, paper TRBAM-27-01771.

Upstream components: MATSim (Horni, Nagel and Axhausen 2016) · UrbanEV (Adenaw and Lienkamp 2021; Parishwad, Gao and Najafi 2026) · ownership model (Burra and Cirillo 2024, [doi:10.1016/j.tbs.2024.100834](https://doi.org/10.1016/j.tbs.2024.100834)).

## Acknowledgments

Supported by the Center for MultiModal Mobility (CMMM), a U.S. Department of Transportation Tier 1 University Transportation Center at the University of Maryland. MDOT and the Baltimore Metropolitan Council provided data access. Generative-AI tools assisted with code and editing; all results were verified by the authors.

## Contact

Raas Sarker Tomal — rtomal@umd.edu · ORCID 0009-0007-2607-8999
