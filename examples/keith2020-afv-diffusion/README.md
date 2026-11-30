# Alternative fuel vehicle diffusion (Keith, Struben & Naumov, 2020)

Keith, D.R., Struben, J.J.R., Naumov, S. (2020). The diffusion of alternative fuel
vehicles: a generalised model and future research agenda. *Journal of Simulation*
14(4), 260-277. doi:10.1080/17477778.2019.1708219

**Model.** A generalized behavioural model of how conventional, hybrid and battery
electric vehicles compete. It covers consumer familiarity through word of mouth and
marketing, the build-out of refuelling and charging infrastructure, learning, and
vehicle attributes. The model runs from the **authors' own Vensim file**, unedited,
through PySD. `spec.json` maps 106 of the authors' variables onto planner-facing names,
roles and units. The six scenario files the authors published are encoded in
`experiments.json`.

## You need the authors' model file

The authors' file is not redistributed here. The paper says that the model and all
supplementary files needed to replicate its analysis can be downloaded. Get `AFV
Model.mdl` from the paper's supplementary material and save it in this folder under
exactly that name:

```
examples/keith2020-afv-diffusion/AFV Model.mdl
```

The `.cin` scenario files are not needed; their settings are already in
`experiments.json`.

**Policy inputs** (role `decision`) are:

* for each vehicle type, a purchase subsidy and marketing spending, each with its start
  year and duration;
* for charging, government-built public stations and station operating incentives, each
  with its start year and duration;
* the home charging potential.

**Exogenous inputs** include technology introduction dates, fuel and electricity prices,
the carbon price, the electricity emission factor and market growth.

**Outputs** include sales and fleet shares by vehicle type, stations, fleet fuel economy
and greenhouse gas emissions.

**Experiments.** The paper's Scenarios 1-4 are included. Scenario 1 is the base, in
which battery electric vehicles are never introduced. Pass `base: "scenario3"` to start
a run from a scenario with them. The renewable-electricity variants and the
home-charging by station grid of Fig. 9 are also included.

**Fidelity.** The model reproduces 64 of 65 reported results, including all 24 withheld
from the Builder. These cover every time series in Figs. 5-8, 10 and 11, the paper's
directional and ranking claims, and the Fig. 9 tipping points. The audit also found two
problems in the paper:

* a sign misprint in Table 1;
* at exactly full home charging, the authors' equations make public charging
  irrelevant, contrary to the paper's figure.

Treat home-charging shares above about 0.9 as outside the validated range.

```bash
system2planner connect examples/keith2020-afv-diffusion
claude "With the sd_keith2020 tools, starting from scenario3: how does the 30-year \
electric fleet share change if the purchase subsidy lasts 2 years instead of 5?"
```
