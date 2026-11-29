# Wind farm digital twin on Microsoft Fabric

An end-to-end demo that starts at a wind farm's edge server and ends in a live 3D digital twin with agents, built in phases. It reconstructs, from scratch, the kind of solution shown in Microsoft's "real-time 3D digital twin built on Microsoft Fabric" demo, and places it in an Azure IoT Operations architecture.

**Phase 1** is the ground everything stands on: an Azure VM as the edge server, Azure IoT Operations, a turbine simulator with fault injection, ingestion into a Fabric eventstream, Eventhouse and Lakehouse, and the data that the questions of a wind farm's staff need: two years of operating history, a forecast, a budget, contracts and reference data. **Phase 2** adds a star schema, a semantic model and a report; **Phase 3** a data agent, an ontology and an operations agent; **Phase 4** the 3D twin itself, as a Fabric app built with Rayfin. Phases 1 to 4 have been deployed. **Phase 5** is remediation with approval, in three steps: a command path from Fabric to the edge, the operations agent proposing a limit that a person approves in Teams, and the edge's own record of what it was told, shown in the twin. All three have run on a tenant; the story with the agent and the record was seen once, on 27 November 2026, and its timed rehearsal is still to do.

```
Edge server (Azure VM, K3s, Azure Arc)                Microsoft Fabric
+----------------------------------------+            +---------------------------------------+
| Turbine simulator --MQTT--> Azure IoT   |   Kafka    | Eventstream --> Eventhouse (KQL)      |
|                             Operations  | ---------> |                   | OneLake           |
|                             data flow   |            |                   v availability      |
| Site documents --> reference data sync  | ---------> | Lakehouse: live shortcuts, reference  |
+----------------------------------------+  OneLake   | tables, operating history, forecast   |
                                                      +---------------------------------------+
```

The site, Northwind Ridge Wind Farm, is fictional: 12 turbines of 4.2 MW on procedurally generated terrain. The history, the live data and the forecast share one weather and the same twelve machines, so that a question can combine "now" with "normally". All data is synthetic; the companies and people are invented.

## This repository

`fabric-windfarm-digital-twin-v3`, started on 27 November 2026. It holds every phase of the demo, the guides to deploy each by hand, and the deployment runner, `tools/deploy.py`, which carries out the supported steps of Phases 1 to 4, and of Phase 5 behind an option, and tells the operator exactly what to do when a step is a person's. It starts from the last state of `fabric-windfarm-digital-twin-auto`, which is sealed, as is the version before that one: [docs/06-lineage.md](docs/06-lineage.md).

**Every deployment starts from nothing.** Unpack the archive into a folder of its own, not over a folder of an earlier repository. Nothing is filled in beforehand and no settings file is prepared. A deployment gets three random characters when it is started, a resource group and a workspace of its own, and keeps its settings, checkpoint, plans and app build in `.deploy/<suffix>/`. Its settings name this repository, and neither the runner nor a script works on a deployment that another repository made. Nothing is taken over from one deployment into the next unless you save a profile and say so. One folder holds as many deployments as you start, in one tenant or in several.

**The shortest way in is [docs/00-quick-start.md](docs/00-quick-start.md)**: one page, one rule. Whatever the runner prints ends with the line to run next, with the deployment's own values in it; copy that line and run it as it stands.

```bash
# what a subscription and a tenant still lack, without changing anything; it ends with the plan line
python3 tools/deploy.py preflight
# where a deployment stands: provisioned, blocked or demo-ready; it ends with the line to run next
python3 tools/deploy.py status
```

A plan ends with its apply line, an apply that stops with the line that goes on, an apply that finishes with the plan of what comes after it. Every script line the runner prints carries the deployment's settings in front of it. After an update of the repository, `status` says which plan to make.

[docs/16-first-deployment.md](docs/16-first-deployment.md) is the first deployment step by step, with what the run of 27 November 2026 met. [docs/17-phase5-rehearsal.md](docs/17-phase5-rehearsal.md) is the one run that shows Phase 5 end to end, with a sheet for the clock times. [docs/15-deployment-runner.md](docs/15-deployment-runner.md) has every step with who does it, the handoffs, what an approval covers, what is tried again and what never is, and what has been proven where.

**How a choice is settled**, in this order: an option of the run (`--edge-region`, `--capacity`, `--new-capacity --capacity-region`, `--workspace-id`, `--vm-size`, `--ssh-source`); the deployment's settings; the profile saved for the tenant and subscription (`--save-profile`); a default the cloud establishes as the only one, which is a single capacity that can hold the demo. A value that is not valid is refused; nothing else is put in its place. What is left is asked together in a terminal, or blocks the plan with the candidates and the option that settles it. A paid capacity is made only on `--new-capacity` with `--approve-capacity-creation`, for one deployment.

**To resume**, run the line the apply ended with: it looks before it does anything and makes nothing twice. Exit code 3 names what is yours to do, 4 means something is still running. After an apply that ended before Fabric answered a request to run a notebook, the runner lists the runs and takes `--adopt-job STEP=ID` or `--resubmit STEP`. A refused apply says what differs from the plan that was approved, in words, and ends with the plan to make.

**The by-hand edition.** `fabric-windfarm-digital-twin-v3-manual` is this repository without the runner: the same phases, guides, scripts, data and twin, deployed by hand from the guides. It is not developed apart. `python3 tools/make-manual-edition.py SOURCE OUTPUT` makes it from a clean copy of this repository, and stops when a guide says something about the runner that its rules do not know; `simulator/tests/test_manual_edition.py` makes it from the files as they are. It is delivered with every version of this repository.

**Three words, kept apart**: *provisioned* (the things exist), *blocked* (a step waits, failed or still runs), *demo-ready* (fresh telemetry measured now, usable Lakehouse data, and for the twin the deployed app's own connection check, given with `--app-check`).

## Status

**Version 3.0.6, of 28 November 2026.** Version 3.0.3 of this repository was deployed on a tenant on 27 November 2026 with the runner: one deployment from nothing, Phases 1 to 4 and the provisioning of Phase 5, `provisioned yes: 49 of 49`. That evening the operations agent proposed a curtailment, a person approved it in Teams, the edge took the command and the twin showed it. [docs/validation-log.md](docs/validation-log.md#the-first-deployment-on-a-tenant-27-november-2026) has the run stop by stop. Version 3.0.4 is what that run taught. Version 3.0.5 adds to the twin a guided tour, labels that read from far away, and the part numbers and spare parts of every component ([app/README.md](app/README.md#the-guided-tour)). Version 3.0.6 adds a tool that puts the site on the ground of a real place ([docs/18-real-terrain.md](docs/18-real-terrain.md)); as delivered the site is the invented one, unchanged. Neither changes anything in the runner. **None of these versions' changes have run on a tenant**: they are tested offline, and the twin's in its preview.

Before this repository, every phase was deployed on a tenant by hand between 19 and 25 November 2026, and the runner deployed Phases 1 to 4 and provisioned Phase 5 between 25 and 27 November, with the repositories before this one. [docs/06-lineage.md](docs/06-lineage.md) says what was seen there, part by part.

| Part | State |
|---|---|
| Phases 1 to 4 and the provisioning of Phase 5, with the runner | Seen on a tenant with version 3.0.3, 27 November 2026. Not seen there: `--app-check`, the confirmation of the agent's message, and so `demo-ready yes` |
| Phase 5 end to end | The agent's proposal, the approval, the command at the edge and the card in the twin: seen once, 27 November, out of order. The rehearsal of [docs/17-phase5-rehearsal.md](docs/17-phase5-rehearsal.md) with its sheet: not done |
| What version 3.0.4 changed (the gate without a minimum of alarms; what is tried again; the operations agent made in the portal; the lines the runner ends with; scripts by hand; the twin's texts) | Tested offline against stand-ins for Azure and Fabric. Not run on a tenant |
| The site on real ground (version 3.0.6): `tools/real-terrain.py` | Tested against a stand-in for the elevation service; its request was tried against the real service on 28 November 2026, from outside. **The tool itself has not run against the service**: the first run on your computer is the first real one. The delivered site is the invented one |
| What version 3.0.5 changed (the twin: the guided tour, the markers, part numbers and spare parts) | Tested, and looked at in the preview on sample values. Not deployed. Not tried: `?tour` in the address through the sign-in of the app |
| A subscription and a tenant that have never held the demo (resource providers, the Custom Locations identity, a capacity made by the runner) | Tested offline. Not seen: the run of 27 November was in a subscription that had held the demo |
| The automated tests | `python -m pytest` in `simulator/`: 520 tests, 175 of them the runner's. `bash tools/script-tests/run.sh`: 232 scenarios of the shell scripts against stand-in commands, under mawk and GNU awk |
| The twin's own tests | `npm test` in `app/`: 190 tests of the page's and the functions' code. A picture script opens the preview in a browser, takes seventeen pictures and checks what they show |
| The log of this repository | [docs/validation-log.md](docs/validation-log.md): what was asked, what was decided, what was found, what is unproven |

"What has and has not been verified" in [docs/00-architecture.md](docs/00-architecture.md) has the details for each phase.

## Start here

| Document | Purpose |
|---|---|
| [docs/00-quick-start.md](docs/00-quick-start.md) | With the runner, on one page: the order, the one rule, and what to do when it stops |
| [docs/01-deployment-guide-phase1.md](docs/01-deployment-guide-phase1.md) | Phase 1 by hand: step-by-step deployment from an empty subscription and workspace |
| [docs/07-deployment-guide-phase2.md](docs/07-deployment-guide-phase2.md) | Phase 2: prepared views, model tables, semantic model, its test, and a report |
| [docs/08-semantic-model.md](docs/08-semantic-model.md) | The model's tables, relationships and 39 measures with their DAX |
| [docs/09-deployment-guide-phase3.md](docs/09-deployment-guide-phase3.md) | Phase 3: data agent and its test, ontology, operations agent, and how to show them |
| [docs/10-ontology.md](docs/10-ontology.md) | The ontology's entity types, properties and relationships with the tables behind them |
| [docs/11-deployment-guide-phase4.md](docs/11-deployment-guide-phase4.md) | Phase 4: create the Fabric app, deploy it, check its connections, show it |
| [docs/12-deployment-guide-phase5a.md](docs/12-deployment-guide-phase5a.md) | Phase 5a: send a command from Fabric to a turbine and see it take effect |
| [docs/13-deployment-guide-phase5b.md](docs/13-deployment-guide-phase5b.md) | Phase 5b: the operations agent proposes a curtailment with what it costs, you approve it in Teams, the turbine follows |
| [docs/14-deployment-guide-phase5c.md](docs/14-deployment-guide-phase5c.md) | Phase 5c: the edge records what it was told, and the command center and the twin show who asked and whether the turbine followed |
| [app/README.md](app/README.md) | The twin: what is in the folder, how it gets its values, what the picture means |
| [docs/02-demo-runbook.md](docs/02-demo-runbook.md) | How to inject a fault, what to show, and the story in the history behind it |
| [docs/04-use-cases-and-data-audit.md](docs/04-use-cases-and-data-audit.md) | Who asks what at a wind farm, how the measures are defined, which data answers which question, and what is not modelled |
| [docs/05-question-bank.md](docs/05-question-bank.md) | 43 questions from six roles; [docs/question-bank-example-answers.md](docs/question-bank-example-answers.md) shows the answers for one run |
| [docs/00-architecture.md](docs/00-architecture.md) | The whole solution across all phases, design decisions, security, what was verified |
| [docs/data-contracts.md](docs/data-contracts.md) | Topics, message formats, commands, reference files, history tables column by column |
| [docs/troubleshooting.md](docs/troubleshooting.md) | What to check when a step does not behave as described |
| [docs/03-roadmap.md](docs/03-roadmap.md) | Phase 5, further options, and what Phases 2 to 4 delivered |
| [docs/15-deployment-runner.md](docs/15-deployment-runner.md) | The deployment runner: every step, what it will never do, how a choice is settled, what an approval covers |
| [docs/16-first-deployment.md](docs/16-first-deployment.md) | The first deployment with the runner, step by step, with what the run of 27 November 2026 met |
| [docs/17-phase5-rehearsal.md](docs/17-phase5-rehearsal.md) | Phase 5, one rehearsal with the clock: the path alone, then the agent's proposal and your approval, with what to write down at each point. `provisioned` is not "verified end to end" until its sheet is filled in |
| [docs/18-real-terrain.md](docs/18-real-terrain.md) | The site on the ground of a real place: one line, the way by hand when the download does not go through, what changes and what was tried |
| [docs/06-lineage.md](docs/06-lineage.md) | Where this repository comes from, what ran on a tenant with the repositories before it, and where their records are |
| [docs/validation-log.md](docs/validation-log.md) | The log of this repository |

## Repository layout

| Path | Content |
|---|---|
| `config/` | `demo.env.example`, the template of the one settings file all scripts read. A deployment by hand copies it to `config/demo.env`; the runner makes a copy for each of its deployments under `.deploy/` |
| `infra/` | Scripts that run on your workstation: create the VM, deploy Azure IoT Operations, connect the edge to Fabric; `vm.sh` to start, stop, reach and update the VM; `rebuild-env.sh` to rebuild the settings file from what is deployed; `99-cleanup.sh` to remove a deployment |
| `edge/scripts/` | Scripts that run on the edge VM, started from the workstation through `infra/vm.sh ssh`: prepare the host, connect to Azure Arc, deploy the simulator, sync reference data, control the simulator |
| `edge/k8s/` | Kubernetes manifests for the simulator and a diagnostic MQTT client |
| `edge/dataflows/` | The Azure IoT Operations data flow definition |
| `edge/reference-sync/` | Uploads reference files to OneLake |
| `simulator/` | The turbine simulator, the climate model, the history generator and the site generator (Python), their tests and the Dockerfile |
| `data/reference/` | Generated site definition, master data, contracts, people, GIS layers and terrain |
| `data/sop/` | Operating procedures |
| `data/samples/` | 45 minutes of sample messages with one gearbox fault, and its ground truth |
| `fabric/kql/` | Eventhouse tables, update policies, OneLake availability, validation queries, live questions; for Phase 5 the table the agent decides on and the command log |
| `fabric/notebooks/` | Eleven notebooks. 01 to 04, Phase 1: load the reference tables, generate the history, refresh the forecast, answer the question bank. 05 to 08, Phase 2: model tables, semantic model, its test, report. 09 to 11, Phase 3: build the data agent, test it, build the ontology |
| `fabric/data-agent/`, `fabric/ontology/`, `fabric/operations-agent/` | Phase 3: the data agent's instructions and example queries, the ontology's definition, the operations agent's goals and instructions. Generated from `tools/agent_spec.py`. `bash infra/10-read-ontology.sh` reads the definition of the workspace's ontology items as Fabric gives it and saves it under `fabric/ontology/saved/`, for the move to the new ontology experience (the old one, which notebook 11 writes, retires on 31 January 2027); it changes nothing in Fabric and has not run on a tenant |
| `app/` | Phase 4: the twin. `overlay/` holds the page (React, Three.js) and the seven functions; `create-app.sh` puts them on Microsoft's Rayfin template; `create-principal.sh` sets up the service principal for real-time values; `preview/` is the twin on sample data in one file; `test/` the tests of its code |
| `tools/` | Builds the notebooks from their sources; the question bank; the semantic model's definition (`model_spec.py`) and the builder of the Phase 2 notebooks; the definition of the agents and the ontology (`agent_spec.py`), the builder of the Phase 3 files and the check of the T-SQL example queries; local Spark runs of the notebooks; offline KQL checks, one for the grammar and one against the tables' columns and types; guards and scenario tests for the shell scripts; `real-terrain.py`, which puts the site on the ground of a real place |

## The demo in one minute

On the workstation, in the root folder of the repository:

```bash
bash infra/vm.sh ssh bash ./edge/scripts/simctl.sh wind --mean 11 --duration 60m
bash infra/vm.sh ssh bash ./edge/scripts/inject-anomaly.sh     # gearbox degradation on WT-07, clears by itself after 15 minutes
```

In Fabric, the validation queries show WT-07's gearbox vibration and oil temperature pulling away from its neighbours, the alarms, the controller derating the turbine, the production gap, and the return to normal. The question bank then shows that this was coming: four months of drift, rising iron in the oil, the same failure on WT-02 a year earlier, an inspection planned in two weeks and a warranty that ends on 31 December.

## Try it without Azure and Fabric

```bash
cd simulator
pip install -r requirements-dev.txt
python -m pytest                                                              # 520 tests
SITE_FILE=../data/reference/site.json SINK=stdout python -m windfarm_sim | head -n 20   # live messages
python -m windfarm_sim.history --site ../data/reference/site.json --out /tmp/history    # two years of history as CSV
cd .. && bash tools/script-tests/run.sh                                       # the shell scripts against stand-in commands
explorer.exe app/preview    # on WSL: then open windfarm-twin-preview.html, the 3D twin on sample data
```

See [simulator/README.md](simulator/README.md).
