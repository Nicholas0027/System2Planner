# Shenzhen passenger transport and CO2 (Hou et al., 2023)

Hou, X., Lv, T., Xu, J., Deng, X., Liu, F., Lam, J.S.L. (2023). Electrification
transition and carbon emission reduction of urban passenger transportation systems: a
case study of Shenzhen, China. *Sustainable Cities and Society* 93, 104511.
doi:10.1016/j.scs.2023.104511

**Model.** An annual model of Shenzhen from 1995 to 2035. It covers population and GDP,
fleets of fuel and electric private cars, taxis, buses and rail transit, passenger volume
by mode, and CO2 emissions by mode. The model was transcribed from the equations and
tables in the paper's Appendix B (192 variables). Of these, 164 values are stated in the
paper, 16 are inferred and 12 are assumed; every assumption is listed in
`fidelity.json`.

**Policy inputs** (role `decision`) include:

* `fuel_tax`, `purchase_tax`
* `traffic_restriction_factor`, `travel_frequency`
* `support_for_electric_private_cars`, `subsidy_variation_coefficient`
* `service_level_improvement_factor`, `fare`
* `environmental_protection_investment`
* emission coefficients of fuel and electricity

**Outputs** include total and per-mode CO2, passenger volume and share by mode, and each
mode's CO2 contribution.

**Paper experiments.** The paper's five policy scenarios:

* PTPD: public transport priority;
* DD: demand-driven measures;
* AR: administrative regulation;
* TP: technological progress;
* IP: the integrated policy.

The paper's extreme-condition tests and its sensitivity runs are also included.

**Fidelity.** The model reproduces 97 of 172 reported results, 41 of the 68 that were
withheld from the Builder. These include:

* the 1995-2018 CO2 totals and the 2014 peak;
* the 2015 mode shares;
* the CO2 effects of the DD, TP, AR and IP scenarios.

Post-2020 total CO2 runs 3-6% below the paper. PTPD effects are much smaller than
reported. The auditor traced these gaps to inconsistencies inside the paper and to a
bus-trip table the paper does not print. Read `fidelity.json` before relying on those
outputs.

```bash
system2planner connect examples/hou2023-shenzhen-co2
claude "With the sd_hou2023 tools, compare the paper's DD and AR scenarios for 2035 CO2 \
and passenger volume. Which outputs does the fidelity report say to treat with care?"
```
