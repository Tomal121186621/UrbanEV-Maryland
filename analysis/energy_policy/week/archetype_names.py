"""Display names for the archetype catalogue.

The pipeline identifiers are terse (``2_3_4``, ``rz``, ``air_gravity``) and
carry no make, which is unreadable in a printed table. This maps each to the
make and nameplates it stands for.
"""
NAMES = {
    # battery-electric
    "model_y": "Tesla Model Y", "model_3": "Tesla Model 3",
    "model_s": "Tesla Model S", "model_x": "Tesla Model X",
    "cybertruck": "Tesla Cybertruck",
    "ix_i4_i5_i7": "BMW iX / i4 / i5 / i7",
    "eqs_eqe_eqb": "Mercedes EQS / EQE / EQB",
    "e_tron_q4_q6_q8": "Audi e-tron / Q4 / Q6 / Q8",
    "2_3_4": "Polestar 2 / 3 / 4",
    "ex30_ex90_xc40": "Volvo EX30 / EX90 / XC40",
    "taycan_macan": "Porsche Taycan / Macan",
    "air_gravity": "Lucid Air / Gravity",
    "r1s": "Rivian R1S", "r1t": "Rivian R1T",
    "mustang_mach_e": "Ford Mustang Mach-E",
    "f_150_lightning": "Ford F-150 Lightning",
    "lyriq": "Cadillac Lyriq", "blazer_ev": "Chevrolet Blazer EV",
    "equinox_ev": "Chevrolet Equinox EV", "prologue": "Honda Prologue",
    "ariya": "Nissan Ariya", "leaf": "Nissan Leaf",
    "solterra": "Subaru Solterra", "bz4x": "Toyota bZ4X",
    "ioniq_5": "Hyundai Ioniq 5", "ioniq_6": "Hyundai Ioniq 6",
    "ev6": "Kia EV6", "ev9": "Kia EV9",
    "id_4": "Volkswagen ID.4", "i_pace": "Jaguar I-Pace",
    "gv60_electrified": "Genesis GV60 / Electrified",
    "rz": "Lexus RZ", "cooper_se": "MINI Cooper SE",
    "hummer_ev": "GMC Hummer EV", "sierra_ev": "GMC Sierra EV",
    "other_bev_mainstream": "Other mainstream (BEV)",
    # plug-in hybrid
    "rav4_prime": "Toyota RAV4 Prime", "prius_prime": "Toyota Prius Prime",
    "x5_x3_330e_530e": "BMW X5 / X3 / 330e / 530e",
    "wrangler_4xe": "Jeep Wrangler 4xe",
    "grand_cherokee_4xe": "Jeep Grand Cherokee 4xe",
    "nx_rx_phev": "Lexus NX / RX PHEV",
    "xc60_s60_s90_phev": "Volvo XC60 / S60 / S90 PHEV",
    "gle_glc_s_class_phev": "Mercedes GLE / GLC / S-Class PHEV",
    "cayenne_panamera_phev": "Porsche Cayenne / Panamera PHEV",
    "aviator_corsair_phev": "Lincoln Aviator / Corsair PHEV",
    "range_rover_phev": "Land Rover Range Rover PHEV",
    "santa_fe_phev": "Hyundai Santa Fe PHEV",
    "tucson_phev": "Hyundai Tucson PHEV",
    "cx_90_phev": "Mazda CX-90 PHEV", "escape_phev": "Ford Escape PHEV",
    "pacifica_hybrid": "Chrysler Pacifica Hybrid",
    "outlander_phev": "Mitsubishi Outlander PHEV",
    "sorento_phev": "Kia Sorento PHEV", "sportage_phev": "Kia Sportage PHEV",
    "niro_phev": "Kia Niro PHEV", "crosstrek_phev": "Subaru Crosstrek PHEV",
    "q5_e": "Audi Q5 e", "other_phev_mainstream": "Other mainstream (PHEV)",
}
