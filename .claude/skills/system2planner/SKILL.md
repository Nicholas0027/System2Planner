---
name: system2planner
description: Convert a system dynamics paper (a PDF, optionally with the authors' Vensim .mdl/.cin files) into a verified model server with System2Planner, connect it to Claude Code, and plan policies with it. Use when the user asks to convert or reproduce a system dynamics paper, to turn a paper's model into a tool or agent, to check a conversion's progress or fidelity, or to plan with a converted model.
---

# System2Planner

System2Planner runs a team of agents that read a paper, rebuild its system dynamics
model and test it against the results the paper reports. An independent audit then
judges the model. Only an accepted model is released, as an MCP server with a fidelity
report.

## Convert a paper

1. Run `system2planner doctor`. If the command is missing, ask the user before installing
   it with `pip install "git+https://github.com/Nicholas0027/System2Planner.git"`.
2. Get the paper's PDF path and ask whether the authors published model files (Vensim
   `.mdl`, scenario `.cin`). Choose a short name, for example `author2024-topic`.
3. Before starting, tell the user what the conversion costs. It uses their Claude
   usage, typically 5-10 agent runs, 1-2 hours and roughly USD 15-25 at API prices for
   a 20-page paper. Start only after the user agrees.
4. Start the conversion **in the background**, because it takes hours:
   `system2planner convert PAPER.pdf --name NAME [--files MODEL.mdl RUN.cin ...]`.
   Check progress with `system2planner status NAME` when the user asks or when the
   background command finishes. Do not poll in a loop.
5. If the run stopped, continue with `system2planner resume NAME`. Causes include a
   usage limit, a timeout or a closed terminal.

## Report the outcome

* **Accepted.** Run `system2planner status NAME`, then read
  `conversions/NAME/server/fidelity.json`. Explain which reported results the model
  reproduces and which it does not, and give the auditor's reasons and the recorded
  assumptions. Be concrete: name the figures, tables and variables.
* **Not released.** Read the last `conversions/NAME/audit/rN/audit.md` and explain why
  the audit refused the model. Often the cause is the paper itself: missing values, or
  tables that contradict its figures.

## Connect and plan

1. Ask before changing the Claude Code configuration, then run
   `system2planner connect NAME`. The server is named `sd_NAME`. New MCP servers load
   when a Claude Code session starts, so the user needs a new session to use it.
2. When planning with a model server:
   * Call `describe_model` and `fidelity_report` first.
   * Change only `decision` and `exogenous` inputs within their bounds.
   * Use `compare_scenarios` with a reference that shares the same future.
   * Change one input at a time before attributing an effect.
   * Report results as conditional on the paper's model, and flag outputs that the
     fidelity report says were not reproduced.
