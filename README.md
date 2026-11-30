# System2Planner

**Turn a system dynamics paper into a verified model that planning agents can use.**

Give System2Planner a PDF of a paper that describes a system dynamics (stock-and-flow)
model, and, if the authors published one, their Vensim model file. A team of agents
transcribes the model, extracts the results the paper reports and rebuilds the model
until it reproduces them. An independent auditor reviews the work. Only an accepted
model is released. It is released as an [MCP](https://modelcontextprotocol.io) server
that Claude Code, Claude Desktop or any MCP client can call to test policies. Every
server ships with a fidelity report that states which of the paper's results it
reproduces and which it does not.

```bash
pip install "git+https://github.com/Nicholas0027/System2Planner.git"
system2planner convert my-paper.pdf          # about 1-2 hours of agent work
system2planner connect my-paper              # add the model to Claude Code
claude "Use the sd_my-paper tools: which policy meets the 2035 target at least cost?"
```

## What you get

A conversion produces a folder `conversions/<name>/server/` with:

| File | Content |
|---|---|
| `spec.json` | the model: every stock, flow, auxiliary, parameter and lookup, with units and the page, table or equation it comes from |
| `experiments.json` | the paper's own simulation experiments (base run, policy tests, sensitivity runs) |
| `fidelity.json` | the reproduction record: reported results reproduced or missed, assumptions, the auditor's verdict and statement |
| `notes.md` | the readers', builder's and auditor's notes on the paper and its gaps |

The server exposes the model to an agent through these tools:

| Tool | What it does |
|---|---|
| `describe_model` | source paper, time horizon, the decision and exogenous inputs a planner may change (with base values), the outcomes it reports, and the fidelity summary |
| `list_variables` | equations, units and source location of any variable |
| `run_scenario` | simulate with changed inputs, starting from the paper's base run |
| `compare_scenarios` | a policy run and a reference run under the same future, with their difference |
| `reproduce_experiment` | re-run one of the paper's own experiments exactly |
| `fidelity_report` | what was verified and what was not; agents are told to read it before relying on an output |

It also has a `plan_investigation` prompt that walks an agent through a planning
question: objective, inputs, futures, matched comparisons, one-at-a-time attribution and
a recommendation that holds across the futures tested. Planning agents can change only
inputs the conversion classified as decisions or exogenous conditions. The model's
equations stay as the paper states them.

## How a paper becomes a model

```mermaid
flowchart LR
    P[Paper PDF<br/>+ author model file] --> SR[Source Reader<br/>transcribes the model]
    P --> RR[Results Reader<br/>extracts reported results<br/>never sees equations]
    SR --> B[Builder<br/>makes it run and reproduce<br/>the development targets]
    RR -->|development targets| B
    B --> V[Verifier<br/>deterministic, four levels]
    RR -->|withheld targets| V
    V --> A[Auditor<br/>independent review<br/>against the paper]
    A -->|revise| B
    A -->|accept| S[Model server<br/>+ fidelity report]
    A -->|not reproducible| X[No release<br/>with the reasons]
```

Each agent works in its own sandbox folder that holds only what its role may see.

1. **Source Reader.** It reads every page of the paper as text and as an image and
   transcribes the model into `spec.json`. Each variable records where it comes from
   (page, table or equation) and whether it is *stated*, *read from a figure*,
   *inferred* or *assumed*. A missing value is recorded as missing, not invented. When the authors supplied a Vensim file, the
   model runs from that file through PySD, and the specification maps names, roles and
   units onto it. Nothing is re-transcribed in that case.
2. **Results Reader.** It extracts the results the paper reports: curves read from
   figures (vector paths when the PDF has them, otherwise raster reading), table values
   and statements in the text such as "emissions peak in 2014". It sees only variable
   names, never equations. It assigns about a third of the results, whole curves or
   tables at a time, to a holdout set that the Builder never sees.
3. **Builder.** It makes the model run and reproduce the development results. It may
   resolve a transcription error, an ambiguity, a missing value or a numerical
   setting, and logs each change by class. It may not change a value the paper states
   in order to fit a result.
4. **Verifier.** This step is deterministic. It runs four levels of checks on every
   round, on both the development and the withheld results:
   * **Structure.** Every variable is defined once and units balance. The causal-link
     signs and the feedback-loop polarities the paper draws hold in the equations.
   * **Numerical behaviour.** Runs are finite. Stocks stay in admissible ranges.
     Conserved totals are conserved. Results are stable when the time step is halved.
   * **Base-run reproduction.**
   * **Policy reproduction.** Value, direction and ranking.

   Tolerances follow the precision of the source. A table value may differ by half its
   last printed digit plus 1%. A vector curve may differ by 1% of the axis range, and a
   raster curve by 2.5%. A curve passes when at least 95% of its points do.
5. **Auditor.** It reviews the Builder's changes against the paper and has its own
   access to the paper and to all results. It decides whether each unreproduced result
   comes from an extraction error, a tolerance, the model, or the paper itself, for
   example a printed table that contradicts the paper's own figure. Its verdict is
   *accept*, *revise* (another Builder round, up to three by default) or *not
   reproducible*. Results it judges misread are sent back to the Results Reader.
6. **Packager.** This step is deterministic. It releases the server only on *accept*.

Not every published model can be reproduced exactly, and the usual cause is the paper:
a missing table, a misprinted sign, or a value that contradicts a figure. System2Planner
does not hide these gaps. It reports them in `fidelity.json`. When the audit rejects a
model, no server is released, and `audit/rN/audit.md` explains why. The model format
and the checks are specified in [`src/system2planner/SPEC.md`](src/system2planner/SPEC.md),
and the pipeline is described in more detail in [docs/how-it-works.md](docs/how-it-works.md).

## Requirements

* Python 3.11 or newer, on macOS or Linux (on Windows, use WSL).
* [Claude Code](https://claude.com/claude-code), installed and logged in. Run `claude`
  once. The agents run through it, so a conversion uses your Claude subscription or
  API credit. The default agent model is `claude-opus-5-5`. You can choose another with
  `--model` or the `SYSTEM2PLANNER_MODEL` variable.
* A paper whose model is a system dynamics model, either with its equations and
  parameter values printed or with the authors' Vensim (`.mdl`) file.

```bash
pip install "git+https://github.com/Nicholas0027/System2Planner.git"
system2planner doctor        # checks Python packages and the Claude Code CLI
```

## Try it without converting anything

The repository includes two models that System2Planner converted and accepted.

* [`examples/hou2023-shenzhen-co2`](examples/hou2023-shenzhen-co2): Shenzhen's passenger
  transport and its CO2 emissions, 1995-2035 (Hou et al., 2023). The model was
  transcribed from the paper's printed equations. It reproduces 97 of 172 reported
  results. The audit traced the remaining gaps to inconsistencies inside the paper.
* [`examples/keith2020-afv-diffusion`](examples/keith2020-afv-diffusion): a generalized
  model of alternative fuel vehicle diffusion (Keith, Struben & Naumov, 2020). It runs
  the authors' Vensim file and reproduces 64 of 65 reported results, including 24 of 24
  withheld results. The authors' file is not redistributed here. Download it from the
  paper's supplementary material and place it in the folder; see the folder's README.

```bash
git clone https://github.com/Nicholas0027/System2Planner.git
cd System2Planner && pip install -e .
system2planner connect examples/hou2023-shenzhen-co2
claude "With the sd_hou2023 tools: by how much would a fuel tax of 0.3 and a 10% \
cut in private-car travel frequency lower Shenzhen's 2035 passenger transport CO2? \
Read the fidelity report first."
```

## Convert your own paper

```bash
system2planner convert path/to/paper.pdf                       # equations printed in the paper
system2planner convert paper.pdf --files "Model.mdl" run1.cin  # with the authors' Vensim files
system2planner convert paper.pdf --name shenzhen-ev --citation "Author (2024) ..."
```

The command prints each agent as it starts and finishes. If you stop it, or a run hits a
usage limit, continue where it stopped:

```bash
system2planner status                 # all conversions in ./conversions
system2planner status shenzhen-ev     # every step, with the agent cost so far
system2planner resume shenzhen-ev
```

Useful options:

* `--max-rounds` sets the number of Builder-Auditor rounds (default 3).
* `--budget-usd` sets the spending limit of each agent run (default 15).
* `--root` chooses where workspaces are kept (default `./conversions`).

For reference, the two example conversions each took 5-6 agent runs, about 1-2 hours,
and USD 14-21 of model usage at API prices, for papers of 19-20 pages.

When the audit accepts the model, the command prints the fidelity summary and the next
step:

```bash
system2planner connect shenzhen-ev                    # Claude Code, user scope
system2planner connect shenzhen-ev --scope project    # only for the current project
system2planner connect shenzhen-ev --print            # JSON entry for Claude Desktop or any MCP client
system2planner serve shenzhen-ev                      # run the server yourself (stdio)
```

### Converting from inside Claude Code

The repository includes a Claude Code skill in
[`.claude/skills/system2planner`](.claude/skills/system2planner/SKILL.md). Open Claude
Code in a clone of this repository, or copy the folder to `~/.claude/skills/` to use it
everywhere. Then say *"convert ~/papers/my-paper.pdf into a System2Planner model"*. Claude
runs the conversion in the background, reports progress, connects the accepted model and
can start planning with it.

### Running a role with another agent

Every role can be run step by step, so another agent host can play it:

```bash
system2planner role sandbox NAME source_reader   # prepares the sandbox, prints the task prompt
# ... run your agent in that folder; it writes to out/ ...
system2planner role collect NAME source_reader   # checks and files the outputs
system2planner verify NAME                       # deterministic verification
```

## Planning with several models

Connect several servers and an agent can use them together, for example a vehicle
diffusion model and a city emissions model. The paper's joint-planning study goes
further. It gives each model its own agent, a diffusion-model agent and an
emissions-model agent. The two agents plan through a declared coupling, a small
explicit interface that maps one model's output onto the other's input. They exchange
policy offers and requirements, and each model's own equations stay unchanged. This
release contains the conversion pipeline, the model servers and the toolkit. The coupled
Shenzhen study is described in the paper.

## Limits

* System2Planner handles system dynamics models. It does not handle agent-based models,
  microsimulation or network assignment.
* A server answers questions with the paper's model under the paper's assumptions. Its
  outputs are conditional on that model. Read `fidelity_report` before relying on a
  result. Treat inputs outside the ranges the paper tested as extrapolation.
* The agents read your paper through Claude Code. Use only papers and model files you
  have the right to use. Do not redistribute authors' model files without their
  permission. For this reason, `.gitignore` excludes the `conversions/` folder and the
  author files in `examples/`.

## Repository layout

```
src/system2planner/
  cli.py            command line
  pipeline.py       conversion: sandboxes, agent launches, verification, packaging
  server.py         MCP server for one model
  roles/            instructions of the four agent roles
  SPEC.md           model specification format and expression language
  sdkit/            simulation, unit, structure and reproduction checks; Vensim bridge (PySD)
  figtools.py       page rendering and vector extraction for reading figures
examples/           two accepted conversions
tests/              engine tests against closed-form solutions
```

## Citation

If you use System2Planner, please cite:

> Zhang, C., Yu, J. (2026). System2Planner: Agentic transportation policy planning with
> system dynamics models. Manuscript in preparation.

Please also cite the papers whose models you convert.

## Related work

Paper2Agent (Miao et al., *Nature*, 2026, doi:10.1038/s41586-026-11044-y) showed that
research papers and their code can be turned into agents with callable tools.

## License

MIT. See [LICENSE](LICENSE). The example models are derived from the cited papers; the
authors' own model files are not included.
