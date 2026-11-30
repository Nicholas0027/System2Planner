# Source Reader notes

# Source Reader notes: Hou et al. (2023), UPT-SD model (Shenzhen)

Hou, X., Lv, T., Xu, J., Deng, X., Liu, F., Lam, J.S.L. (2023). Electrification transition and carbon emission
reduction of urban passenger transportation systems - A case study of Shenzhen, China. *Sustainable Cities and
Society* 93, 104511. doi:10.1016/j.scs.2023.104511. No author model file was supplied; the source is Appendix B
(pp. 16-19), with Fig. 5 (causal-loop diagram, p. 6), Fig. 6 (stock-flow diagram, p. 7), Table 3 (scenarios, p. 9)
and Sections 3.3 / Appendix A (tests). `out/build_spec.py` regenerates `spec.json` and `experiments.json`.

## What the model represents and its boundary

The UPT-SD model is an annual-step Vensim model of Shenzhen's urban passenger transport from 1995 to 2035. It has three
subsystems. (1) Population and economy: population with births, deaths and net migration, GDP with exogenous growth
rates, and household disposable income from GDP per capita. (2) Urban transportation: fleets of fuel and electric
private cars, driven by exogenous "conventional growth" tables scaled by income, fuel tax, purchase tax and road
congestion factors; taxis (an exogenous fleet); annual passenger volumes of buses and rail transit; a bus fleet with
purchases limited by a bus operator's profit stock after 2020; and a "bus attraction" (bus service-level improvement
plus green-travel awareness from environmental-protection investment) that moves passengers from cars and taxis to
buses, while rail takes part of the bus volume. (3) Carbon emissions: emission-coefficient accounting by mode, with
time tables for historical bus and taxi emissions before electrification (buses fully electric after 2017, taxis after
2018) and declining fuel and grid CO2 coefficients. Total CO2 feeds back to environmental-protection investment.
Non-motorised modes, the vehicle life cycle, personal heterogeneity and the economic-benefit calculation (Sec. 5.2)
are outside the model. The policy scenarios (Table 3) change constants or scale auxiliaries over the whole run.

Appendix B prints 8 level variables (the text on p. 7 says 7), 13 rate variables and 116 "A" entries. The spec has
8 stocks, 13 flows and 116 transcribed auxiliaries/constants. Each Vensim WITH LOOKUP becomes a declared `*_lookup`
table plus an aux that reads it (28 tables). The spec also has 8 `initial_*` constants (missing), 3 referenced but
undefined inputs (missing) and 13 inferred reporting indicators. Totals: stock 8, flow 13, aux 104, lookup 28, constant 35.

## Software, time step, integration

- Software: Vensim PLE (Sec. 3.2, p. 6).
- Run range 1995-2035, "time step of one year" (Sec. 3.2.2, p. 7). Calibration against 1995-2020 data.
- Integration method not stated. Euler is used as the Vensim default (assumption A_time).
- `step_is_structural = true`. The model is written as annual difference equations: DELAY FIXED with delay 1
  represents "previous year", flows are printed in stock units (vehicle, person, Yuan per year), and
  `purchase_demand` adds a stock gap to a per-year flow. A step other than 1 year changes the model's meaning.
- Policy start times are not stated. The Table 3 overrides apply over the whole run (1995-2035).

## Ambiguities, inconsistencies and gaps

| # | Location | What the paper prints | Alternatives | What I transcribed |
|---|---|---|---|---|
| 1 | App. B p.16, all eight L equations | `INTEG(...) + initial X` for Total population, GDP, electric and fuel private cars, bus and rail passenger volumes, number of buses, total profits; **no initial value is printed anywhere** | Historical 1995 Shenzhen statistics (not in paper) | Separate `initial_*` constants, status `missing`, placeholder 0. Note: placeholder 0 for population makes `gdp_per_capita` divide by zero, so level 2 cannot run until the values are resolved |
| 2 | App. B p.16 R "Increment caused by routine bus travel" | Uses "Annual number of bus travel per person", which is **never defined**. Fig. 6 draws it as a function of `<Time>` (a time table) | A time lookup like the rail one | `annual_number_of_bus_travel_per_person` aux, status `missing`, placeholder 0 |
| 3 | App. B p.18 "Fuel private car CO2 emissions" | Uses "Fuel private cars annual mileage"; **no value given** (Fig. 6 shows it as a constant) | - | constant, `missing`, placeholder 0 |
| 4 | App. B p.18 "Taxi CO2 emissions after transition" | Uses "Taxis electricity consumption per kilometer"; **no value given** (Fig. 6 constant) | - | constant, `missing`, placeholder 0 |
| 5 | App. B p.16 (R) vs p.17 (A) | "Rail transits passenger increment caused by substitution" is defined twice: R = Annual passenger volume of **buses** × Substitution rate of rail transit; A = Annual passenger volume of **rail transits** × Substitution rate | The Fig. 6 control arrow comes from the bus stock (supports R). The Fig. 5 link "Annual passenger volume of rail transits → Increment caused by substitution (−)" supports A | R version in the model. The A version is kept as the unconnected aux `rail_transits_passenger_increment_caused_by_substitution_alt_a` (the "unused" warning is expected) |
| 6 | App. B p.18 "Earnings variation" | `Fare*Increment caused by routine travel + Fare*Increment caused by substitution`; neither name exists | Bus flows (from Fig. 6 shadow variables) | `increment_caused_by_routine_bus_travel` and `bus_passenger_increment_caused_by_substitution` (status `inferred`, assumption A_earnings_variation) |
| 7 | p.7 text vs App. B | "7 level variables"; App. B lists 8 L equations | - | 8 stocks as printed |
| 8 | App. B p.16 "GDP growth rate" | Table has no 2019 point (…2018, 2020…) | Missing point or deliberate | As printed; 2019 interpolated |
| 9 | App. B p.16/17 lookups "Conventional growth of electric private cars", "Punctuality rate" | Axis range starts at 2011 but the first point is 1995 | - | Points as printed; axis range ignored (it has no effect) |
| 10 | App. B p.17 "Conventional growth of fuel private cars" | 2003: 84,672; 2004: 68,138; 2005: 183,800; 2013: 523,309; 2014: 42,222; 2015: 5257 | Large swings, possibly intended (2014 purchase restriction) | As printed. All comma groups resolved unambiguously as thousands separators because each point has exactly one x (the first number) |
| 11 | App. B p.19 "Bus CO2 emissions before transition", 1996 point | Printed across a line break as `1.17491e+0` / `8` | - | 1.17491e+08 (the only reading consistent with neighbours) |
| 12 | Comma resolution generally | e.g. `(2015,20,574)`, `(2005,12,326.6)`, `(2016,17,842)`, `24,000`, `980,000`, `76,650`, `90,000`, `178.15/10,000` | - | 20574; 12326.6; 17842; 24000; 980000; 76650; 90000; 178.15/10000. No point was ambiguous |
| 13 | App. B p.17 "Awareness of green travel" | `(EXP(0.326*LN(Environmental protection investment)−0.575))/400`; EPI in Yuan (= proportion × 0.08 × GDP) | The survey fit may have been made with EPI in another unit (e.g. 10^4 yuan; Table A.1 headers say "ten thousand yuan" while printing yuan-level values). With yuan, awareness reaches about 1 by the late 2010s, which makes Bus attraction ≥ 1 | As printed (yuan). Flagged for the Builder |
| 14 | App. B p.17 "Bus attraction" × volumes | Substitution volume = Bus attraction × annual volume, with no upper bound | - | As printed |
| 15 | App. B p.18 "Subsidy variation" | `(24,000-RAMP(1,2015, 2035))` | RAMP(slope 1, 2015→2035) removes at most 20 yuan from 24,000 | `ramp(1, 2015, 2035)` as printed |
| 16 | App. B units | Rates printed in stock units ("vehicle", "person", "Yuan") without /year, except the population flows | - | Flows declared as stock-unit/year (required by the stock-flow check). Auxiliaries use the paper's units where they make sense. Each variable's note lists the paper's printed unit where it differs |
| 17 | Table 3 PTPD | "Service level improvement factor increases by 20%" (an endogenous auxiliary) | ×1.2 on the auxiliary, or +20% on Bus attraction factor | Override: `service_level_improvement_factor = 1.2 * (original equation)` |
| 18 | Table 3 DD | "Environmental protection investment increases by 20%" (an auxiliary); "Travel frequency of private cars reduces by 20%" | EPI ×1.2; travel frequency ×0.8 (applies to both fuel and electric cars, because one shared "Average annual passenger capacity per private car" is printed) | As stated: EPI equation ×1.2; travel_frequency = 12×23×2×0.8 |
| 19 | Table 3 TP | "Electricity / Fuel CO2 emission coefficient reduces by 5%" (time tables) | Scale the whole table, or only the future part | Whole table ×0.95 |
| 20 | Table 3 | No start year for any policy | From 2020/2022, or the whole run | Whole run (the reported IP 2014 value of 7.8 Mt differs from BP 12.44 Mt, which suggests the settings act before 2014) |
| 21 | Sec. 4.2.1 "substitution quantity of vehicle" (Fig. 10/11) | "the sum of the substitution of electric buses and taxis" | No equation; could be electric buses + electric taxis in service, or yearly replacements | **Not added** (no definable formula). Gap for the Results Reader/Builder |
| 22 | Sec. 4.1, 4.2.1, 4.3.1 reported indicators | Share rates, "substitution rate of travel mode" (public/private), CO2 contribution rates | Denominator for share rates (all 5 modes vs motorised only) | Added as `inferred` performance auxes using Total passenger volume (5 modes) and Total CO2 as denominators (assumptions A_share_*, A_public_transport_share_rate, A_substitution_rate_of_travel_mode, A_co2_contribution_*) |
| 23 | App. B p.18 "Rail/Electric private car unit passenger CO2" | `IF THEN ELSE(Time>2004, X/Y, 0)` | - | Written `if_then_else(..., zidz(X, Y), 0)` so the branch that is not selected cannot divide by zero; the selected value is identical |
| 24 | App. B p.17 "Maximum waiting time" | `MAX(Departure interval/Departure frequency, 0)`, unit min; frequency in vehicle/line/min | - | As printed (unit warning expected) |
| 25 | Sec. 3.3.2 / Fig. 7 | Extreme-condition test with private car scrapping rate 0 and 1. Note that the scrapping rate also applies to electric cars after 2020 | - | Experiments `extreme_scrap_0`, `extreme_scrap_1` |
| 26 | Sec. 3.3.3 / Table A.2 | ±10/20/30% on Urban road bearing capacity, Bus attraction factor, Support for electric private cars and Rail transit per capita mileage annual average | - | 24 `sens_*` experiments |

### Causal-loop diagram (Fig. 5) transcription

Fig. 5 is a low-resolution raster image. I transcribed 55 signed links. Fig. 5 nodes that are not model variables were
mapped to the nearest model variable, and each mapping is recorded in the link's `where` field:
"Private car purchasing ability" → `economic_impact_factor` (its fuel-tax input → `petrol_price_influencing_factor`);
"Urban road bearing capacity" (as a constraint on car numbers) → `ground_carrying_factor_of_urban_traffic`;
"Traffic restriction policy" → `traffic_restriction_factor`; "Increment caused by substitution" →
`bus_passenger_increment_caused_by_substitution`; "Actual bus purchases" → `variation_of_buses_in_the_future`;
"Operating profits" → `variation_of_operating_profits`; "Operating costs" → `variation_of_operating_costs`;
"Government subsidies" → `subsidy_variation`. Three arrows were drawn without a readable polarity and are omitted:
GDP → GDP per capita, Urban road → Urban road bearing capacity, and Fare → Bus service level. At the head of
"Increment caused by substitution" there are four incoming arrows from awareness and the car/taxi volumes, but only
three "+" marks are legible. All four links are recorded as "+".

Fig. 5 draws one loop marker (reinforcing, "+"), placed between Bus attraction and Increment caused by substitution
without naming the loop. I recorded it as R1: bus passengers → bus demand → purchase demand → bus purchases →
number of buses → maximum waiting time → bus service level → bus attraction → bus substitution increment. The checker
reported no loop finding for it on that copy. Its polarity follows from the equations (buses↓waiting time↓, waiting time↓service
level), but the printed sign on maximum waiting time → bus service level is "+" (see below).

Causal-link findings, from `./sd check` on the throw-away copy described at the end (the checker evaluates link signs only when the model runs). These are differences between the paper's diagram and its equations, and they
were left as printed:

| Link (Fig. 5) | Printed | Equations | Comment |
|---|---|---|---|
| gdp → urban_road | + | absent | Urban road is a time table in App. B |
| traffic_restriction_factor → APV fuel cars | − | + | Diagram node is the "policy" (a stricter policy means a lower factor) |
| APV taxis → taxi CO2 | + | absent | Taxi CO2 is computed from the fleet and the emission tables, not from passengers |
| APV rail → bus substitution increment | − | + | Consistent only with the duplicate A definition (#5) |
| APV buses → operating profits | + | − | Earnings come from bus volume increments, not the volume |
| fare → operating profits | + | − | Through the fare service level |
| number_of_buses → operating costs | + | − | Costs come from changes in the fleet; the fleet acts through purchase demand |
| maximum_waiting_time → bus_service_level | + | − | The service-level table falls with waiting time; the printed "+" is likely a drawing slip |

The CLD also draws APV electric/fuel cars → their CO2 and APV buses → bus CO2. In the equations these emissions depend
on fleet numbers rather than passenger volumes, but the checker found no sign mismatch for them, because indirect paths exist.

## Result of `./sd check out/spec.json`

Level 1 FAIL. The 11 `missing` values (8 initial values plus items 2-4) need recorded assumptions. The unit errors are
the paper's annual-step convention: stock-unit terms added to per-year terms in `bus_passenger_increment_caused_by_substitution`,
`purchase_demand` and `variation_of_buses_in_the_future`. Level 2 FAIL only because the missing initial population of 0 divides by zero in `gdp_per_capita`. With temporary test
placeholders in a throw-away copy (deleted, not part of the output), level 2 passed, all 32 experiments ran, and level 1 also reported the eight causal-link findings tabled above. These
findings do not appear in the real check until the missing values are resolved.


# Builder notes

# Builder notes: Hou et al. (2023), UPT-SD model (Shenzhen), round 2

## Status

`./sd verify out/spec.json out/experiments.json in/targets_dev.json --split dev` (report: `out/report_dev.json`)

| Level | Result |
|---|---|
| 1 Structure | PASS. The same 4 expected warnings as round 1: the unused duplicate `rail_transits_passenger_increment_caused_by_substitution_alt_a` (Reader ambiguity #5), the trip/person units of the two routine-travel increments, and the unit of `maximum_waiting_time` |
| 2 Numerical | PASS. `step_is_structural = true` |
| 3 Base run | 21 of 34 dev targets (round 1: 22) |
| 4 Scenarios | 35 of 70 dev targets (round 1: 37) |

Total: 56 of 104 dev targets (round 1: 59). The drop is the cost of fix 1 (the plausibility constraint on the bus-trips table). It is deliberate and explained below. All 32 experiments run.

## What this round did (Auditor fixes)

Everything is reproducible:
- `out/scripts/build_r2.py` builds `out/spec.json` and `out/experiments.json` from `in/` with `out/work/params_r2.json`.
- `out/scripts/make_changes.py` writes `out/changes.jsonl`.
- `out/scripts/fit_r2.py` and `out/scripts/run_fits.py` hold the estimation. Fit logs and results are `out/work/fit_*.json` and `.log`.
- `out/scripts/fig3a_bars.py` reads the Fig. 3a population bars.

1. **Bus-trips table re-estimated under a stated constraint** (`A_bus_trips_rd2`).
   - **Constraint, fixed before fitting:** the table is constant after 2020. Sec. 3.2.2 (p.7) says the parameters were calibrated against 1995-2020, so the paper carries no information on later bus-trip behaviour. Holding the last calibrated level is the neutral extrapolation.
   - **Fit:** knots 1995/2005/2015/2020 re-estimated (range 50-1500) by random local search over 5 seeds. Every other estimate was held fixed.
   - **New table:** 299.3 (1995), 498.1 (2005), 683.7 (2015), 430.2 (2020 onward). All knots lie within the round-1 pre-2025 range.
   - **Alternatives**, each re-fitted with knots only (dev passes):

     | Alternative | Dev passes |
     |---|---|
     | flat after 2025 | 56-57 |
     | five knots, each ≥ the pre-2025 minimum | 57 |
     | round-1 table (2035 knot = 1) | 59 |

     The ≥-minimum option is not used: its 2035 knot rises to about 700, which inflates post-2025 bus volume and bus CO2 and so offsets the fuel-car CO2 deficit (finding 1) for the wrong reason.
   - **Dev targets that now fail because of the constraint** (they passed in round 1):
     - `txt411_base_bus_2035` and `fig9_base_2035_share_bus`: BP bus share 2035 is 0.085 against 0.0707.
     - `fig9_dd_2035_share_bus` and `fig9_dd_2035_share_rail`.
     - `txt411_base_rail_of_public_2035`: 0.843 against 0.86.
   - **Gained:** `fig9_base_2035_share_rail` and `txt411_base_rail_2035` (0.6196 against 0.6239).
   - **Post-2020 bus share is now too high** throughout: 0.187 against 0.163 in 2019, 0.122 against 0.089 in 2025. The paper's falling post-2020 bus share needs routine bus increments that shrink after 2020. The paper gives no basis for that, so I did not fit it.
   - **Side effect on the early period:** the lower 1995 knot improves the series (Fig. 8 bus normalized error 2.16 → 1.59, Fig. 15 BP unit CO2 3.33 → 2.74), but they still fail.

2. **Initial population anchored to Fig. 3a** (`A_init_pop_rd2`; GDP and rail initial values follow).
   - **Fig. 3a readings** (p.5, year-end permanent population): 6.97e6 (2000), 8.20e6 (2005), 10.31e6 (2010), 14.03e6 (2015), 17.62e6 (2020).
   - **Anchor:** the 1995 value 6,508,760 reproduces 6.97e6 in 2000, the Fig. 3a year nearest the model start, under the printed rate tables. This is a closed-form solve, because growth is linear in P0.
   - **Finding (paper inconsistency):** with the printed birth, death and net-migration tables (App. B p.16, checked against the page image by the Auditor), the model reaches only 7.50e6 (2005), 8.19e6 (2010), 8.97e6 (2015) and 10.15e6 (2020). That is 58% of Fig. 3a by 2020. The printed rates give about 1.5-2.5%/yr net growth, while Fig. 3a implies 3-6%/yr. No initial value fits Fig. 3a in more than one year.
   - **Consequence:** the routine bus and rail increments (trips × population increment) are much smaller than the paper's population implies. This is why the estimated trips per new resident (299-684) are several times the model's average bus trips per resident (54-143).
   - **Sensitivity** (knots re-fitted each time):

     | Anchor year | P0 | Dev passes |
     |---|---|---|
     | 2000 (chosen) | 6.51e6 | 56 |
     | 2010 | 8.19e6 | 56-57 |
     | 2020 | 11.30e6 | 54-55 |

   - **GDP:** GDP0 = 9705 yuan/person × P0. The ratio is unchanged, so GDP per capita and income are unchanged. The 2011 GDP per capita (107k yuan) is of the order of the Fig. 3a value (about 17,000 USD). The paper states no exchange rate, so Fig. 3a GDP is not used as an anchor.

3. **DD/IP overrides track the estimated mileage** (`C_travel_frequency_multiplier_rd2` and related entries).
   - A neutral decision constant, `private_car_travel_frequency_multiplier` (1 in base), multiplies Travel frequency (12×23×2), fuel-car mileage (in fuel-car CO2) and EV annual electricity (in EV CO2).
   - DD and IP set it to 0.8 instead of the three hard-coded overrides, including `0.8 * 24240.6`.
   - With the round-1 values it gives exactly the round-1 result (59/104), so it is purely a representation change.
   - It is also a single policy handle for planners: "private car travel frequency".

4. **Correction of round-1 notes item 3.** `service_level_improvement_factor` is not zero in most years. In the base run it is 0.0425 (1995), 0.0231 (2000), 0.0104 (2005), −0.0036 (2010), 0.0086 (2014), 0.0243 (2018) and 0.0166 (2020), so it is small and sometimes negative. Awareness of green travel (0.011-0.065) dominates bus attraction. See failure group 3 below.

5. **Superseded entries marked.** In `out/changes.jsonl`, the 13 round-1 entries with empty evidence carry `"status": "superseded"` and `"superseded_by": "<id>_r2"`. The six `_r2` entries revised this round point to their `_rd2` successors.

6. **Fuel-car CO2 finding extended** with the p.12 statement and the Auditor's bound. Evidence only; no value was changed. See failure group 1.

Values carried over unchanged from round 1 (the Auditor accepted them):
- taxi kWh/km 0.15;
- fuel mileage 24,240.6 km;
- initial fuel cars 55,440 and bus volume 3.54e8 (closed form from the 1995 shares);
- initial EVs 0;
- initial buses 375;
- initial profits 4.165e8.

Freeing initial buses and initial profits in the round-2 search drives them to their search bounds (100 and 5e8) for at most one extra dev pass. They are weakly identified, so I did not re-estimate them (see the assumptions).

## Targets that pass (56)

- **1995/2005 anchors:** bus 1995, fuel 1995 and rail 2005 shares; fuel 2014 (51.89%); the CO2 contributions of fuel cars and taxis in 1995 and 2018.
- **Fig. 9 2015 bars:** all five BP and all five DD. Also PTPD EV, IP EV, BP 2035 rail and taxi, DD 2035 taxi, IP 2035 fuel and taxi.
- **Rail share:** `txt411_base_rail_2035`.
- **Series:** Fig. 8 rail share; Fig. 12 bus and taxi contribution; Fig. 14 TP total CO2.
- **CO2 levels:** the 2014 CO2 peak (1247.8 against 1243.87) and all 2014 scenario values in Fig. 14; Fig. 15 IP 2010.
- **Ordinal statements:** 17 of 18 difference statements (Sec. 4.1.2, 4.2.1); 2 of 3 orderings (`fig7_extreme_order_2035` and `txt433_unit_co2_order_2035`).

## Targets that fail, and my best explanation

1. **Total CO2 after 2020 is 3-6% low** (`fig13_base_total_co2` after 2020, `fig14_*_2035`, `fig14_dd_total_co2`, `fig12_base_contribution_fuel` after 2021, `fig7_scrap0_total_co2`).
   - **Cause:** the shortfall is fuel-car CO2: 741 against about 817 (10^4 t) in 2035.
   - **Why:** the printed conventional growth of fuel cars is 30,000 (2016), 40,000 (2017), falling to 0 by 2030. It is then scaled by the economic, petrol, purchase-limit and road factors (about 0.7). With 1.8%/yr scrapping, the fleet falls from 2.51 M (2014) to 1.97 M (2034).
   - **Auditor's bound:** even with every post-2017 factor at 1, fuel CO2 in 2035 is 761 against about 817 implied.
   - **Text evidence (p.12):** "due to the purchase restriction policy since the end of 2014, new fuel private cars in Shenzhen were limited to 80,000 vehicles per year". p.13 says the same ("fewer than 80,000 fuel vehicles … each year"). That quota is 2-3 times the 30-40k → 0 table. A fleet growing at about 80k/yr minus scrapping is what the reported curves imply.
   - **Finding:** the printed table contradicts the paper's own text and cannot reproduce the post-2020 CO2. I did not change the table, because it is stated unambiguously.
   - **Shared cause:** the BP/DD 2035 fuel and EV bar misses and `txt411_base_fuel_2035` (0.163 against 0.1802) come from the same fleet shortfall.

2. **Early period: unit CO2 2000-2010 low and bus share 2003-2009 high** (`fig15_base/ptpd/ar_unit_co2`, `fig15_dd_2010`, `fig15_tp_2010`, `fig8_base_share_bus/fuel`).
   - Total CO2 matches, so total passenger volume is too high around 2005. All of the excess is bus volume: the bus share is 0.538 against 0.498 in 2005.
   - The estimated early bus trips, together with the population shortfall (fix 2), are the likely cause. The model cannot follow the paper's population growth, so the early routine increments are carried by the per-person table alone.
   - Lowering the 2005 knot fixes the early series. It breaks the 1%-tolerance 2015 share points.
   - For Fig. 8 bus, the post-2020 points now also fail because of the flat-after-2020 constraint (fix 1).

3. **Fig. 9 scenario shares (PTPD and IP 2015, most 2035 bars) and `txt412_dd_private_2035` (0.248 against 0.256).**
   - In App. B, PTPD acts only through 1.2 × `service_level_improvement_factor`. That factor is the relative year-on-year change in bus service level, × 1/0.767: 0.004-0.04 and sometimes negative (fix 4). So PTPD adds only 0.001-0.008 to a bus attraction of about 0.04-0.06.
   - The subsidy coefficient acts only after 2015 (profits), and on buses only after 2020 (purchases).
   - Result: PTPD raises the 2015 bus share from 0.1707 to 0.1728. The paper has 0.169 → 0.180.
   - IP 2015 fuel share is 0.403 against 0.373.
   - These targets have a 1% relative tolerance. The paper's scenario effects are larger than its printed equations produce.
   - The 2035 bus bars of all scenarios also fail because of fix 1.

4. **`txt433_total_co2_order_2035`: BP > PTPD fails.** With App. B, PTPD cannot lower total CO2, because car CO2 is computed from fleet numbers, not passenger volumes. The model gives PTPD − BP = +0.4 (2014) and +1.6 (2035) in 10^4 t. The paper gives −7 and −9. I did not add a passenger-based emission formula, because App. B states the fleet-based one.

5. **`tabA1_household_disposable_income` (passes 2 of 10 points).** The printed GDP-growth and population tables cannot reproduce the paper's 2014-2015 income dip for any initial GDP/population ratio.

6. **`txt412_ar_lowest_fuel_share_2035_vs_dd`.** AR and DD fuel shares in 2035 differ by 0.0005 (0.1430 against 0.1425). The paper's gap is at label resolution, so this is not resolvable by structure.

7. **`fig15_dd_2035`, `fig15_tp_2035`, `fig15_ip_2035`, `fig14_ip_2035`.** These are 2035 levels with 1% tolerance. They inherit failure groups 1 and 3.

## Assumptions still open

- **Bus-trips table** (A_bus_trips_table).
  - It is the most consequential estimate. Its absolute level partly compensates for the population inconsistency, so it is not a behavioural value.
  - The post-2020 flat segment is an extrapolation rule, not a fit. Any planning question about bus volume after 2020 depends on it. The paper's own post-2020 bus shares are lower than the model's.
  - The 1995 and 2005 knots trade off against each other: seeds found (299, 498) and (442, 416) with equal passes.
- **Initial population** (anchored to Fig. 3a 2000), and the inconsistency between the printed rate tables and Fig. 3a.
- **Initial profits (4.165e8 yuan).** Weakly identified, and acts only after 2020 through Maximum purchase quantity. Post-2020 bus-fleet answers depend on it.
- **Initial buses (375).** Weakly identified. The 2017 fleet comes out at 16,337.
- **Fuel-car mileage (24,241 km).** Pinned by the 1995-2018 CO2 statements. It is high but implied by the paper.
- **DD/IP mileage reading** (`private_car_travel_frequency_multiplier`). The cut applies to travel frequency, fuel mileage and EV electricity. The alternative, frequency only, cannot reproduce the 2014/2015 DD and IP CO2.
- **Policy timing.** Policies act over the whole run (Reader). The TP ×0.95 is applied to the whole coefficient tables (Reader).
- **Awareness EPI unit.** EPI is read in 10^4 yuan (inferred, upheld by the Auditor).
- **Rail substitution and Fig. 5 links.** The Reader's R definition of the rail substitution is kept. Fig. 5 link edits are unchanged from round 1.
- **Integration.** Euler, dt = 1 year, structural step.
- **Not used.** Sec. 4.2.1's "substitution quantity of vehicle ≈ 32,500" (2016-2025) has no definable formula (Reader item 21). Model buses + taxis is about 39,000 in 2018-2025, so the paper's indicator must count something narrower.


# Auditor findings

# Audit, round 2: Hou et al. (2023), UPT-SD model (Shenzhen)

**Verdict: accept.** Nothing must be fixed before publishing. Three changes are recommended but optional (see the end).

This run resumes an interrupted one. The earlier diagnostics in `out/work/` (Builder runs, sensitivity runs, 31 knot probes, bound experiments) were reused. One new diagnostic was added: the rail-substitution alternative, in `out/work/runs_alt` and `out/scripts/rail_alt.py`. The Auditor does not edit the spec. No `out/changes.jsonl` existed in this directory, and none was created, because there were no spec changes to record.

## 1. Transcription

No errors found. Everything below was checked against the page images of App. B (pp.16-19), not the text dump:

- **Population and economy:** the birth, death, net-migration and GDP-growth tables, value by value (including 2012 net migration −0.002 and the missing 2019 GDP point, which the paper also omits); the income regression; EPI = proportion × 0.08 × GDP; the EPI-proportion lookup.
- **Private cars:** fuel-car growth with the 2017 switch, and its full conventional-growth table; scrap rate 0.018; EV growth and its table; the ground-bearing, purchase-limitation and petrol-price lookups.
- **Buses and rail:** the bus and rail stocks and their increments; bus attraction; awareness; the service-level weights (0.268/0.2053/0.187/0.266); bus attraction factor = 1/0.767; the waiting-time lookup; purchase demand; maximum purchase quantity; subsidy variation; the historical bus and profit tables.
- **Taxis:** the taxi count, taxi capacity and taxi pre-transition CO2 tables.
- **Emissions and other constants:** the bus pre-transition CO2 table; fuel CO2 coefficient 2.466 → 1.9728; fuel use 0.08 l/km; rail 178.15/10,000 and 13.15; EV 185 × 12; total CO2; the urban road table; road bearing capacity 270.

One minor provenance point: `travel_frequency` is still marked `stated`, but its equation now includes the inferred multiplier. This is a recommendation, not an error.

## 2. Changes

All 61 entries are upheld. Superseded entries are kept as history only. The main points:

- **Awareness unit (EPI in 10^4 yuan): correct.** With EPI in yuan, awareness starts at 0.2 and passes 1. The Table A.1 gap between the paper's simulated taxi volume and the gross taxi volume implies a bus attraction of a few percent, which fits only the 10^4-yuan reading.
- **Travel-frequency multiplier (DD/IP): upheld.** It equals 1 in the base run, so no stated value is altered. The paper's own figures support it:
  - Fig. 15 DD unit CO2 in 1995 is 1.23; the model gives 1.231.
  - Fig. 14 DD 2014 total is 1021; the model gives 1030.
  - The frequency-only reading cannot move DD CO2 before 2017.
- **Bus-trips table (rd2): upheld.** The paper prints no points. The constraint was set before fitting, and the Builder accepted 56 instead of 59 dev passes to keep it, which is the opposite of overfitting. The earlier Auditor probes tried 31 knot sets, including a 2010 knot, and none beats it on dev or holdout.
- **Population anchor to Fig. 3a: upheld.** The inconsistency is real. The printed rates (verified on p.16) give 1.5-2.5%/yr growth, while Fig. 3a implies 3-6%/yr.
- **Link edits: correct.** Each one matches the App. B equations and changes no value. In particular, the waiting-time lookup on p.17 really is decreasing.
- **Rail substitution, p.16 R definition: correct.** In the new diagnostic, the p.17 A definition gives a rail share of 6.8% in 2015 (paper: 27.5%), and bus volume turns negative by 2035.

No stated value was changed to fit a result.

## 3. Assumptions

- **Registered:** every missing value is registered (initial stocks, mileage, taxi kWh/km, the bus-trips table, GDP ratio) with its basis.
- **Plausible:** all are plausible. The weakest are initial buses and initial profits, which are weakly identified and matter only after 2020. Both weaknesses are disclosed.
- **Policy timing:** the whole-run reading is confirmed by the paper. In Fig. 15 the DD, TP and IP curves already differ from BP in 1995, and the model matches those values (TP 1.144 vs 1.14; IP 1.124 vs 1.11).
- **Not registered:** the rail-substitution R/A choice is recorded only in a provenance note. It should also be an assumption entry (recommended).

## 4. Reproduction

| Split | Level 3 | Level 4 | Total |
|---|---|---|---|
| Dev | 21/34 | 35/70 | 56/104 (54%) |
| Holdout | 4/9 | 37/59 | 41/68 (60%) |

Levels 1 and 2 pass. Holdout does better than dev overall, so there is **no overfitting**. The holdout failures have the same causes as the dev failures.

Independent check against Table A.2, the paper's sensitivities (not a target): the model's sensitivities have the same order of magnitude. Rail mileage gives 0.080 against 0.077, EV support 0.10 against 0.087, road capacity 0.05-0.08 against 0.07-0.10, and bus attraction factor 0.011 against 0.0035.

The failures fall into four groups:

- **Paper: post-2020 fuel-car CO2.** Total CO2 after 2020 is 3-6% low. The Auditor bound shows that even with every post-2017 growth factor set to 1, the printed growth table (30k/40k falling to 0 by 2030) gives 761 against about 817 (10^4 t) needed in 2035. This group covers the fig13/fig7/fig14 series after 2020, the 2035 labels, the fig12 fuel contribution, and the fuel and EV 2035 bars.
- **Paper: PTPD.** In App. B, PTPD scales only a small service-level factor. It cannot lower car CO2, which is computed from the fleet. This group covers the PTPD and IP 2015 bars and the BP > PTPD CO2 orderings.
- **Paper: Table A.1.** Two values cannot be produced by the App. B equations: simulated taxi volumes above the gross volume (2018, 2020), and an income dip despite GDP growing faster than population.
- **Model, assumption-dependent: bus share.** Bus share is too high in 2003-2009 and after 2020. It is carried by the unprinted bus-trips table and the population inconsistency. No specific fix is known: the probes found no knot set that repairs the early period without breaking the 2015 shares.

## 5. Targets

Spot-checks against the page images all read correctly, so **no extraction problems** go back to the Results Reader:

- Fig. 9: BP 2035 bus 7.1% and fuel 18.0%; PTPD 2015 bus 18.0% and fuel 46.2%; IP 2015 fuel 37.3%.
- Fig. 14: 2035 labels 1032 / 1023 / 1008, and the 2014 ordering.
- Fig. 15: 2010 and 2035 labels, and points on the BP curve.
- Table A.1: taxi and income simulation columns.
- Fig. 13: blue curve.

The cause of each failed target is listed in `audit.json`. One is a **tolerance** problem: `txt412_ar_lowest_fuel_share_2035_vs_dd`, where AR 15.6% and DD 15.7% differ only at the label's resolution.

## Recommended (optional)

1. Mention the multiplier in the provenance of `travel_frequency`.
2. Register the rail-substitution R/A choice as an assumption, with the diagnostic above.
3. Flag low-fidelity outputs for planners:
   - post-2020 bus volume and fleet;
   - the PTPD handle;
   - post-2020 total CO2, which is 3-6% below the paper.
