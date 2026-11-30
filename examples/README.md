# Example models

Two models that System2Planner converted from published papers and that its audit
accepted. Each folder is a complete model server bundle:

* `spec.json`: the model;
* `experiments.json`: the paper's experiments;
* `fidelity.json`: what was reproduced and what was not;
* `notes.md`: the agents' notes on the paper.

| Folder | Paper | Source of the equations | Reported results reproduced |
|---|---|---|---|
| [`hou2023-shenzhen-co2`](hou2023-shenzhen-co2) | Hou et al. (2023), *Sustainable Cities and Society* 93, 104511 | printed in the paper | 97 of 172 (41 of 68 withheld) |
| [`keith2020-afv-diffusion`](keith2020-afv-diffusion) | Keith, Struben & Naumov (2020), *Journal of Simulation* 14(4), 260-277 | the authors' Vensim file | 64 of 65 (24 of 24 withheld) |

The two conversions show the two ends of what System2Planner meets:

* **Keith et al.** The authors published their model file, and the conversion reproduces
  the paper almost completely.
* **Hou et al.** The model exists only as printed equations and tables. The paper omits
  some tables and contradicts itself in places. The audit traced each unreproduced
  group of results to its cause and recorded it in `fidelity.json`. A planning agent is
  told where the model can and cannot be trusted.

Connect a model and ask questions:

```bash
system2planner connect examples/hou2023-shenzhen-co2
```

The paper PDFs are not included. Please obtain them from the publishers.
