# Validation log of this repository

The record of `fabric-windfarm-digital-twin-v3`, kept from its first day, 27 November 2026. As in the logs of the repositories before it: **seen** means output or a screen was sent to me, **reported** means the user said so, **not run** means nobody has run it. The logs of the earlier repositories stayed with them; [06-lineage.md](06-lineage.md) says where.

**Nothing of this repository has run on a tenant.**

## Issues

| Issue | Delivered | What |
|---|---|---|
| 1, version 3.0.1 | 27 November 2026, 02:47 Houston time, as `fabric-windfarm-digital-twin-v3.zip` | The repository itself: everything below |
| 2, version 3.0.2 | 27 November 2026, 03:19 Houston time, as `changes-v3-2.zip` against issue 1, and the full archive | Possible power against delivered power in the twin, with the gap in dollars an hour: [the second issue](#second-issue-possible-power-against-delivered-power) |
| 3, version 3.0.3 | 27 November 2026, 10:53 Houston time, as `changes-v3-3.zip` against issue 2, and the full archive | The edge holds a command from Fabric to its word, the log and the twin say only what is known, three amends to the runner, and an option of the clean-up: [the third issue](#third-issue-what-a-command-and-its-record-may-claim) |

## What was asked

On 27 November 2026 at 02:07, after an assessment of five references and a list of eight things to take from them, the user wrote: "let's take it one step at a time, i'd say start with the small ones you highlighted, no 2 and 8 along with no 5. but before that I would like you to make it a brand new repo leaving the previous one sealed (in case I wanted to make changes to it later). Also make sure the new repo builds on the latest one we have now (also automated). Make sure it can work safely and smoothly on brand new azure and fabric tenants without building on any previous builds".

Items 2, 8 and 5 of that list are: the expected power beside the actual, with the gap in percent and in dollars an hour, in the twin; a guided tour, markers that read from far away, part numbers and a modelled turbine; and real terrain for the site. They follow, one at a time, as issues of this repository. The first issue is the repository itself.

The rules the earlier repository was built under stand here unchanged, by the person who wrote them (25 and 26 November 2026): read-only by default; an apply only with the approval of a plan and its target; no tenant setting changed, no broad access granted, nothing deleted by the runner; a capacity made only on a choice with its own approval; previews behind an opt-in; undocumented operations left to a person; Phase 5 off by default, and never a command, a fault or a switched-on command path from the runner; no secret logged; no step called complete because a command returned; no time promised without a measurement.

## Decisions

| Decision | Why |
|---|---|
| The earlier repository is sealed as the archive of its twenty-fourth issue, byte for byte as delivered at 02:02 on 27 November 2026. Nothing was added to it, not even a note that it is sealed | "Leaving the previous one sealed (in case I wanted to make changes to it later)": what he has is what it is |
| The new repository is `fabric-windfarm-digital-twin-v3`: the deployment by hand was the first, the one with the runner the second | A name that says where it stands in the line. My choice; a rename is a mechanical change |
| It starts from the twenty-fourth issue file for file, with the runner | "Builds on the latest one we have now (also automated)" |
| A deployment's settings name the repository that started it, and the runner and the scripts work on no other deployment. A folder that holds a deployment of another repository is refused whole | "Without building on any previous builds". The realistic way to mix the two is to copy this repository over the folder of the earlier one, as every issue so far was copied; then the deployments of the earlier repository are in the folder, and the runner would have gone on with them |
| No way to take such a deployment over is built | It would be building on a previous build. A deployment of the sealed repository is changed, and removed, with the sealed repository |
| A settings file named by hand with `ENV_FILE` is taken as it is | It is a person's explicit act, and the scripts by hand have always worked that way |
| The code that moved settings from `config/`, and the option kept for plans of earlier issues, are gone. Code that only tolerates what an earlier checkpoint could hold was left | The first two are behaviour a person meets. The rest is unreachable here, since no earlier checkpoint is accepted, and taking it out would be change without a test that shows a difference |
| A capacity that another deployment of this demo made is not taken by discovery | In a tenant without a capacity the first deployment makes one, and the second would have found it as "the only one in sight" and depended on the first deployment's resource group |
| Three more resource providers are checked, and both ways of deploying name them | Every run so far was in a subscription that had made VMs. A new one has not, and would have met the gap at the VM step |
| The logs of the earlier repositories are not copied here | They name the tenant, the subscription, the resources and the public address of those runs. What they showed is summarised in the lineage document, and they stay where they are |
| The pilot checklist is replaced by a guide for a first deployment | It was written around one tenant, with its capacity and its outcomes |
| Version `3.0.1` in a file `VERSION`; changes archives are named `changes-v3-N.zip` | The issues of the earlier repository were numbered 1 to 24. This repository counts its own |

## Found while making the repository

| # | What I assumed | What is true | Source | Changed |
|---|---|---|---|---|
| 1 | The test bench of the runner starts from an empty folder | It writes a profile for its pretend subscription, so that a plan with nobody at the terminal has a region. That profile did not name the repository, and the first plan of every test was refused by the new rule | The first run of the tests | The bench's profile names the repository. A test saves one through the runner and reads the name back |
| 2 | A check inside the function that reads the workspace's name can stop `app/create-app.sh` | The function is called in a command substitution, where `exit` ends the substitution and not the script | Reading the script before the first scenario | The check is made at the top of the script. A scenario counts that no tool was started |
| 3 | The one line that registers providers is enough for a person | The Azure CLI may be on another subscription than the deployment's: every call of the runner names the subscription, and the line it printed for a person did not | Writing the line | The line names the deployment's subscription |
| 4 | After the line is pasted the next plan shows progress | It showed the same block with the same line, because a provider in the state `Registering` was read as missing | Reading the check for what a person sees ten seconds later | A registration under way is its own block, with nothing to run |
| 5 | A missing identity of the Custom Locations service means a missing directory permission | In a tenant that has never used Azure Arc the identity is most likely not there yet, and the advice to have somebody read it leads nowhere. That it appears when the provider is registered is implied by the order of Microsoft's steps; I did not find it written, and it is not seen | Thinking a new tenant through | Where the provider is not registered, the block says to register the providers first. Marked as not seen in the guide and the runner's document |
| 6 | A second deployment in a tenant starts from nothing because its names are new | Its capacity did not: see the decision above | The test for a tenant never used before, which asserted the opposite and failed | `steps.of_another_deployment`, in the check and in the discovery |
| 7 | The clean-up's header describes the script | It said the script works "with the first and with the current version of the repository" | Reading what a new repository still says about earlier ones | Reworded |

## Checked

| Check | Result |
|---|---|
| `python -m pytest` in `simulator/` | 395 tests pass, 152 of them the runner's. New: a folder with a deployment of another repository, in three forms of its settings, refused by seven commands with no file changed; the line that names the repository taken out and put back; settings in `config/` left alone; a profile of another repository; the scripts and the template naming the same repository; a subscription and a tenant never used before, to a complete Phase 1 with a capacity of its own, and a second deployment beside it. Gone: the move of settings from `config/` |
| `bash tools/script-tests/run.sh` | 198 scenarios, under mawk and under GNU awk. Six new: a deployment of another repository found through `.deploy/current` by a script that reads the settings, by the app's script and by the principal's script; the same file named with `ENV_FILE`; the clean-up, for the current deployment and for one named with `--deployment` |
| Faults planted in what this repository changed, one at a time | 22, each caught by a test or a scenario: see the list below |
| The names of the earlier runs | No file holds the tenant, the subscription, a capacity, a workspace, an endpoint, the public address or the workstation of those runs. Checked by a search for each, and by reading every identifier of the form of a GUID outside the tests |
| `bash tools/check-scripts.sh`, the generators with `--check`, the links of the documents | Pass |
| The archive | Unpacked into an empty folder, the tests and the scenarios run there |

The twenty-two planted faults. In the runner: a folder with a deployment of another repository worked in; the repository not written into a new deployment; any deployment counted as this repository's; settings that name another repository let through; a profile of another repository used; a saved profile that does not name the repository; a capacity of another deployment taken by discovery, and by the check; a capacity only named like the runner's taken for another deployment's; a provider that is being registered called missing, and called registered; the line that registers without the subscription; the VM's own providers not checked; a tenant without the Custom Locations identity sent to look for a directory right. In the scripts and the template: a script that names another repository than the runner; a template without the line; the VM's providers not registered by hand; and in each of the four scripts the check for a deployment of another repository taken out, for the clean-up in both of its places.

## Not run

On a tenant: everything. Of what is new, a first run can show: what Azure answers for a provider while it registers; whether the identity of the Custom Locations service appears with the registration; a capacity made by the runner, which no run has done yet; the refusal in a folder that really holds an earlier deployment. [15-deployment-runner.md](15-deployment-runner.md), "Unproven on a tenant", has these as points 34 to 37, after the 33 the earlier repository left.

## Files

Against the twenty-fourth issue of `fabric-windfarm-digital-twin-auto` (278 files): 29 files changed, 4 new, 8 not here any more; 274 files.

| File | What changed |
|---|---|
| `tools/deployer/names.py` | The repository's name, and the setting that carries it |
| `tools/deployer/deployments.py` | Only deployments of this repository are listed; a folder with another one is refused; the move of settings from `config/` is gone |
| `tools/deployer/resolve.py` | A profile names the repository that saved it; a capacity of another deployment is not taken by discovery |
| `tools/deployer/steps.py` | Eleven providers, one line to register, a registration under way; the Custom Locations identity in a new tenant; a capacity of another deployment |
| `tools/deployer/cli.py` | The option `--opt-in` is gone |
| `config/load-env.sh`, `app/create-app.sh`, `app/create-principal.sh`, `infra/99-cleanup.sh` | A deployment found through `.deploy/` has to be this repository's |
| `config/demo.env.example` | `DEPLOYMENT_REPOSITORY` |
| `infra/01-create-edge-vm.sh` | By hand, the three providers of the VM are registered with the others |
| `simulator/tests/test_deploy_runner.py`, `simulator/tests/deploy_fakes.py`, `simulator/tests/test_ontology_definitions.py`, `tools/script-tests/run.sh` | The tests and scenarios above; a provider that is registering; neutral names in the place of those of the earlier runs |
| `docs/06-lineage.md`, `docs/16-first-deployment.md`, `docs/validation-log.md`, `VERSION` (new) | The lineage, the first deployment, this log, the version |
| `README.md`, `docs/15-deployment-runner.md`, `docs/03-roadmap.md` | This repository: what it is, its status, what is new and unproven |
| `docs/00-architecture.md`, `docs/01`, `07`, `09`, `11`, `12`, `14` of the guides, `docs/troubleshooting.md` | References to the logs point to the lineage document; the names of the earlier runs are out |
| Not here any more | `docs/phase1-validation-log.md` to `docs/phase5-validation-log.md`, `docs/runner-validation-log.md`, `docs/06-upgrade-from-first-delivery.md`, `docs/16-runner-pilot-checklist.md` |

## Second issue: possible power against delivered power

Item 2 of the list of 27 November: "expected against actual and dollars an hour in the twin". Nothing of it has run on a tenant; it is in the page of the twin, so a deployment shows it after `bash app/create-app.sh` and a new deployment of the app.

### Decisions

| Decision | Why |
|---|---|
| The word is "possible", not "expected" | The report, the semantic model and the agents of this demo already define possible power and possible energy, by the power curve at the air density of the moment. One word for one thing |
| The page works it out from the readings it is given anyway. No query, function, table, tenant step or approval is added | The power curve of the turbine model and the contract price are reference data and travel with the page; wind, power and state of each turbine and the air density of the met mast are in every answer. So the deployed app and the preview show the same, and nothing new can fail in Fabric |
| An average of the last five minutes, shown once a minute and eight readings are behind it | Finding 8 |
| No figure on the Lakehouse route, and the page says so | That route gives a new reading of a turbine every few minutes. An average of one or two readings would be the noise of finding 8 with a dollar sign |
| Dollars at the fixed price of the power purchase agreement, from `data/reference/site.json`, carried into the page's site data by `tools/build-twin-assets.py` | The price the report's revenue uses. A market price would be another figure, and the site sells at the fixed one |
| The cause is the kind of state under which most of the missing power fell in those five minutes | A limit that ended two minutes ago still accounts for the gap, and the latest state would name the wrong thing |
| The site adds the gaps turbine by turbine | A turbine a little above its curve for some minutes does not pay for one that stands |
| Not built: marks in the fleet list, a history of the gap, the same figure in a function for other clients | Asked for was the figure on the screen. A KQL function with the same rule is the natural base for the fixed tools and the dashboard of the list, and belongs to those |

### Found

| # | What I assumed | What is true | Source | Changed |
|---|---|---|---|---|
| 8 | Possible power beside the power of the same reading is the gap | The simulator's wind at a turbine varies by about a tenth within 8 to 15 seconds (a gust common to the site and a turbulence of each turbine), power follows the cube of the wind, and the rotor follows with a lag of 8 seconds. One reading can be a third off, either way, on a healthy turbine; the figure would have jumped between nothing and hundreds of dollars | Reading `simulator/windfarm_sim/wind.py` and `turbine.py` before writing the figure | The window of readings in `data/performance.ts`, each reading with the possible power of its own wind. Possible power from the average wind would be another number, and a test says so |
| 9 | The simulation built into the preview follows the rule of the simulator on the edge | It took its power from the curve at the standard density and reported an air density of 1.11. With the rule for thin air on the page, every turbine of the preview delivered more than possible. With the rule applied to its power as well, an older test, which looks for a windy quarter of an hour, found none in a day | The first run of the new tests | The built-in simulation reports the standard density and takes its power from the same function as the page. The rule for thin air is tested by itself |
| 10 | The picture script shows what was added | It moves the simulation's clock ahead by minutes to reach a fault and a wind, which empties the five minutes each time. Every picture said "after a minute of readings" | The first pictures | A ninth picture that waits for the figure, and a check of its words |
| 11 | An example in a message may name the build of the day | Three messages of the runner and a line of its document gave `--app-check` with the build of 25 November as the example. A test holds the Phase 5c guide to the build in the repository; nothing held these, and the build changes with every change of the page | The test that failed on the guide, and a search for the old build | The examples name `0123456789ab`. The guide names the build of this issue |
| 12 | `npm install` in `app/` works | With npm 10.9.9 it ends with `Cannot read properties of null (reading 'edgesOut')`, as the app's README already said | Setting up the workbench in a new folder | The README names what works with that npm: `--no-package-lock --legacy-peer-deps` |
| 13 | The Python tests do not care whether the workbench of `app/` is installed | One test of the runner runs the Lakehouse probe without a folder and expects it to find no SQL driver. After `npm install` in `app/`, which the tests of the page need, Node.js finds the workbench's driver from there, and the test failed | The gate of this issue, the first one run with the workbench installed | The test makes that last check only where neither an app nor the workbench's driver is beside the probe |

### Checked

| Check | Result |
|---|---|
| `npm test` in `app/` | 140 tests (123 before). The 17 new ones: possible power equal to `data/reference/power_curve.csv` row by row; thin air moving the curve and keeping rated power; the price equal to `site.json`; no figure before a minute of readings; each reading averaged with the possible power of its own wind; nothing named within 3 percent of the curve, and no negative gap; a reading taken once, five minutes kept, a clock that goes back; the three causes with their words; a limit that ended; no loss outside the wind's range; the met mast's density; the site's sums, its largest gap, and when it is settled; readings every four minutes giving no figure; and the built-in simulation, where WT-05 and WT-09 are named and a limit shows in dollars |
| `npm run typecheck` | Passes |
| Faults planted in the calculation, one at a time | 22, each caught by a test: the density ignored, used to lower rated power, taken when it is no number; wind over the cut-out speed; another price; negative dollars; a reading counted twice; old readings kept; a clock that goes back; an unreadable time; a loss counted outside the wind's range; negative power; the met mast's density unused; a negative gap; a figure from the first reading, or from too few; the cause of the latest reading; a small gap named; the site setting one turbine against another; settled with one turbine; the largest gap not sorted; dollars without a separator |
| The preview, opened in Chrome by `screenshots.mjs` | Nine pictures, no error on the page. The ninth, after the wait: `Below possible 5.0% · 2.28 MW · $88 an hour · 5 min average`, and for the limited WT-03 `Possible in this wind 3.08 MW · 1.83 MW below · 59.4% · $70 an hour · limited by a command` |
| `python -m pytest` in `simulator/`, the script scenarios under both awks, `check-scripts`, the generators, the links | 395 tests and 198 scenarios pass, the scenarios under mawk and under GNU awk; the checks pass. The Python tests were run with and without the workbench of `app/` installed (finding 13) |

### Files

Against the first issue: 22 files changed and 3 new, counting this log; 277 files.

| File | What changed |
|---|---|
| `app/overlay/packages/frontend/src/twin/data/performance.ts` (new) | The window of readings; possible against delivered for a turbine and for the site; the cause; dollars |
| `app/overlay/packages/frontend/src/twin/data/site.ts` | `possiblePower`, the standard air density, the price in the site's type |
| `app/overlay/packages/frontend/src/twin/TwinApp.tsx`, `ui/panels.tsx`, `twin.css` | **Below possible** in the top bar; **Possible in this wind** under a turbine's power |
| `app/overlay/packages/frontend/src/twin/data/sampleProvider.ts` | The built-in simulation takes its power from the same rule (finding 9) |
| `app/overlay/packages/frontend/src/twin/assets/site-data.ts`, the two `build.ts`, `app/preview/windfarm-twin-preview.html` | Generated: the price in the site data, the build `78a3ca81a2e4`, the preview |
| `tools/build-twin-assets.py` | Carries `ppaPriceUsdPerMwh` into the site data |
| `app/test/performance.spec.ts` (new), `app/screenshots.mjs` | The tests; the ninth picture and its check |
| `tools/deployer/steps_later.py`, `tools/deployer/ready.py` | The example build in three messages (finding 11). A change of the runner's code, so a plan made with the first issue is not accepted any more: make the plan again |
| `app/README.md`, `docs/11-deployment-guide-phase4.md`, `docs/14-deployment-guide-phase5c.md`, `docs/15-deployment-runner.md`, `docs/03-roadmap.md`, `README.md`, `docs/validation-log.md`, `VERSION` | Possible power; the build; the counts; this log; 3.0.2 |
| `docs/images/twin-possible-power.jpg` (new) | The picture |

## Third issue: what a command and its record may claim

On 27 November 2026 at 09:04 the user sent a review of the twenty-fourth issue of the earlier repository and asked whether it was valid and worth addressing: four amends to the runner and the clean-up, and a hardening of the command path and the command log of Phase 5. Each claim was checked against the sealed issue, by reading and, for the command path and the log, by running the sealed issue's own simulator and its own Python copy of the log's rules. All of it held but one point that could not be found (a reading taken before a command confirming it). The files concerned were the same in this repository, so every finding held here too. At 09:23 the user wrote: "ok please proceed with the 3rd issue of v3 incorporatnig the above. bear in mind that I will deploy v3 on a clean environment".

Nothing of this issue has run on a tenant.

### What was reproduced before anything was changed

| Case, with the code of the twenty-fourth issue | Result |
|---|---|
| The same `requestId` twice on the control topic, 45 s apart | Both taken. The end of the limit moved by 45 s. Two lines in the edge's log: the first read ended by its own repeat, the second in force |
| A request written two hours before it arrived | Taken. The limit ran its full 60 minutes from arrival |
| No turbine named, on the control topic | `curtail` limited twelve turbines, `stop` stopped twelve |
| `curtail` to 0 percent for `9999h` | Taken: 417 days |
| Limit to 50 percent, then to 30 percent two seconds later, no reading between | The first line read confirmed at 126 s, by a reading that showed the second command, three seconds after its own end at 123 s |
| A turbine already held at 1,260 kW by its controller; a command for 3,360 kW | In force, confirmed one second after the command; the setpoint never moved |
| A limit of two minutes; telemetry silent from 30 s on | Ended at the limit's own time, with no reading behind it |
| `reset` of a turbine that had no fault | Confirmed one second later |

### Decisions

| Decision | Why |
|---|---|
| Built in this repository only. The sealed one is as it was | "The 3rd issue of v3". A deployment of the sealed repository is not changed by this |
| No code for checkpoints of an earlier issue. Where a record is missing, the runner says that it does not know | "I will deploy v3 on a clean environment". A deployment that starts with this issue has every record; one that lacks the deployed build or the time of a check is told so, never assumed current |
| The edge sets how long a command from Fabric is taken: 120 seconds from `issuedAt`, on its own clock. `expiresAt` in the message can shorten that and cannot lengthen it. A command from Fabric without `issuedAt` is refused | The review asked for an expiry the sender writes. An expiry that only the sender writes protects against nothing an older notebook or another writer sends. 120 is a default nobody has measured against a tenant: Block 5 of the KQL file gives the times, the setting is `CONTROL_MAX_AGE_S` |
| The age is measured on the computer's clock when the simulator runs live | The simulated clock falls behind when a step takes longer than a second, and an age measured against a slow clock is too kind |
| The notebooks write the time as the command leaves, inside the open connection | Finding 14 |
| An identifier is applied once. The edge remembers what it handled, taken or refused, for a day and at most 4,096 of them, in memory | A day is how long an eventstream keeps an event by default. Nothing is kept across a restart: with the two minutes, nothing older can act after one |
| On the control topic a command names its turbine. `simctl` at the edge is unchanged: `release` without a turbine still means all | A person at the plant, and a message that lost a field on the way, are different things |
| Notebook 12 holds a limit to 20 percent or more and four hours at most. The command center stays as wide as it was | The action's values are filled in by a language model. Their form was checked; `0` percent for `9999h` has the right form. The two numbers are my choice; the agent is told 30 percent and 60 minutes |
| The agent's requester is its name. "Approved in Teams" is gone from the text, the KQL description, the sample data and the tests | It was a constant, written the same whoever started the notebook |
| The twin and the command center say where an approval is recorded: in Teams and in the agent's activity. No field "approver: not available" | Microsoft's page says an action runs on behalf of the agent's creator and does not say that the approver's name reaches it. A field that can never be filled says less than a line that says where to look |
| A reading confirms a command only before the next command of its kind for that turbine. Kinds: a limit and a release; a stop and a start; a reset | The review's `ReadingAt >= NextAt`. A stop is not a limit: the setpoint still shows the limit while the turbine stands |
| Two new columns, `Evidence` and `EndedBy`, and one new status, `replaced before a reading showed it`. The six statuses of before keep their words | What a reading proves and how an end is known are facts of their own. A release replaced two seconds later is not "never seen in telemetry" |
| For the build in the workspace the runner's own record comes first, and of a connection check only the one an apply has kept counts | Finding 18 |
| A reading of the connection check counts for twelve hours | The runner's own figure for the answers it keeps |
| `--entra-principal` is never part of `--all`, and everything that can refuse it is looked at before anything at all is removed | The rule that removing stays a person's explicit act; and finding 20 |
| One page for the rehearsal of Phase 5, with a sheet. `provisioned` and "verified end to end" are two words | The review's last point, and the one that needs no code |
| Not built: the same `requestId` on a retry | Nothing in the repository sends a command a second time. The rule is written into the sender's file |
| Not built: applying a KQL file again when a later issue changes it | The step of the command log is complete when a function of that name exists, whatever its body: the same kind of gap as the app's build was. A deployment that starts with this issue is not touched by it. Named in the runner's guide; it wants the same cure as the app's step |

### Found

| # | What I assumed | What is true | Source | Changed |
|---|---|---|---|---|
| 14 | The time in a command is the time it was sent | Both notebooks wrote it when they checked the command, before they installed their two libraries. With an edge that takes a command for two minutes, the first send of a session could arrive too old | Reading the notebooks' cells in order while writing the edge's rule | `stamp()` in the sender's file writes the time again, inside the open connection, just before the event is built. The identifier stays. A test holds the order in both notebooks |
| 15 | A helper of the KQL function may be named `kind` | It is a word of the language (`join kind=`). The third time a name of mine was one: `first` and `earliest` on 25 November | The repository's semantic check | `familyOf` |
| 16 | Two commands for one turbine in the same second are told apart by their request | The rule of before made each of them the other's successor. The running number of the message says which came later | Writing the rule for "the next command" | `NextSeq > Seq`, in the function and in its Python copy, with a test |
| 17 | A reading with the command's own time was taken after it | The edge handles a command between two steps. A reading that carries the command's second went out in the step before | The test for a later limit, which confirmed nothing with `>` and something with `>=` | `ReadingAt > Timestamp` for after, `<=` for before, in both texts, with a test |
| 18 | A connection check given with an apply may decide what that apply does | An apply makes its plan with what it was given and compares it with the plan that was approved. A check that changed a step made the apply another plan: refused, and nothing of the command kept, the check included. The next plan knew nothing of it. A loop | The first version of the step, read against `run_apply` before it was tested | Only the check an apply has kept counts for the step, and the runner's own record comes before it. A check that names another build than the runner deployed is then a page the browser kept: said, with what to do |
| 19 | `$(test && echo …)` is safe wherever it stands | Inside an assignment a false test ends a script that runs with `set -e`. The clean-up stopped after its warning, without its last lines | The scenario for a registration that is still listed after the deletion | A variable, set before |
| 20 | "Not confirmed. Nothing was deleted." | With two options in one run the second question comes after the first deletion. The new option would have added a third | Reading the confirmation while adding one | "Nothing further was deleted". And the new option's own refusals, a missing suffix and another tenant, are made before anything is removed, so that theirs is true |
| 21 | The action is bounded | In form only: see the decision above | The review said "keep … bounded curtailment"; the patterns of the sender's file said otherwise | `within_action`, called in the cell no caller can change |
| 22 | A command without a turbine is refused | By the notebooks. The edge read it as all twelve, whoever sent it | Reproduced | Refused on the control topic |
| 23 | A rehearsal step may set values in notebook 12 | The command center's own first cell says to leave that notebook alone: the agent runs it | Reading the checklist against the repository's notebooks | The check is called from the command center, which carries the same code |
| 24 | A test of mine for the action's ceiling used `14400s` | The sender's pattern takes four digits | The test | `9999s` |

### Checked

| What | Result |
|---|---|
| The Python tests | 449 pass (395 before), with the workbench of `app/` installed and without it |
| Of them, the runner's | 158 (152 before): every write of the checkpoint during a Phase 1 looked at; a failed run; a new build deployed once, after its wait, with no new secret; a failed deployment; an app the runner did not deploy; the check's twelve hours |
| Of them, the edge's rules | 39 new in `test_control_guard.py`: the age at 0, 30, 119, 121 and 7,200 seconds; the setting; `expiresAt`; a missing, a naive and a far-ahead time; the computer's clock; a repeat, also of a refused request and after a release; the memory's bounds and a restart; ten ways of naming no turbine; no identifier; the edge tool untouched; the status line; the sender's stamp; the action's bounds |
| Of them, the log's rules | 8 new in `test_command_log.py`, on the simulator's own messages: a later limit, two commands in one second, a limit above the controller's, the four ways an end is known, a replaced release, a stop that is no limit, no reading before, a reading of the command's second, a request that arrived twice |
| The scenarios of the scripts | 214 of 214 pass (198 before), under gawk and under mawk; 16 new for `--entra-principal` |
| The KQL | Both checks: no diagnostics in 59 functions and blocks (58 before; Block 6 is new). Not run in an Eventhouse |
| The app | 144 tests (140 before), the type check, the preview built, nine pictures in a headless browser with the script's checks, which now include the card's two new lines and that it does not say "approved" |
| Generators | All seven current |
| Links | 329 checked, none broken |
| Planted faults | 78 planted one at a time in what this issue changed: 17 in the edge's rules, 9 in the sender, the notebooks and the agent's texts, 14 in the log's rules (6 of them in the KQL text), 15 in the runner, 10 in the clean-up, 13 in the twin. 77 were stopped: 76 by a test or a scenario, and one, a percentage for the agent outside what the action takes, by the file itself, which then does not load. The one that nothing stopped: writing down the repository's build after a deployment in place of the folder's. Under the runner's order of steps the two are the same build whenever a deployment runs, because the step before makes the folder the repository's build or the apply stops there. The line names the folder because that is what `npx rayfin up` deploys |
| The archives | The changes archive laid over the second issue gives the full archive, file for file. In such a copy, made in an empty folder, the Python tests and the scenarios were run again |

### Not run

Everything, on a tenant. The points the first run can show are numbers 38 to 41 under "Unproven on a tenant" in [15-deployment-runner.md](15-deployment-runner.md), and the page [17-phase5-rehearsal.md](17-phase5-rehearsal.md) is the run that shows the rest: whether a command arrives within its two minutes, what a data flow does with a command that was written while it was switched off, and what the agent's activity shows of an approval.

### Files

69 files against the second issue: 67 changed and 2 new (`docs/17-phase5-rehearsal.md`, `simulator/tests/test_control_guard.py`). None removed. The repository has 279 files.

| What | Files |
|---|---|
| The edge: what the simulator asks of a command from Fabric, its setting, version 1.3.0 | `simulator/windfarm_sim/engine.py`, `simulator/windfarm_sim/config.py`, `simulator/windfarm_sim/ctl.py`, `simulator/windfarm_sim/__init__.py`, `simulator/pyproject.toml`, `simulator/Dockerfile`, `edge/k8s/simulator.yaml`, `edge/scripts/05-deploy-simulator.sh`, `config/demo.env.example` |
| The sender, the command center and the agent's texts | `tools/edge_command.py`, `tools/command_center.py`, `tools/remediation_spec.py`, `tools/build-phase5.py` |
| Generated from them by `tools/build-phase5.py` | `fabric/notebooks/12_send_edge_command.ipynb`, `fabric/notebooks/13_command_center.ipynb`, `fabric/operations-agent/phase5b-agent-setup.txt`, `fabric/operations-agent/phase5b-action.txt` |
| The command log: the function, and its rules a second time in Python | `fabric/kql/07-command-log.kql`, `simulator/tests/command_log_reference.py` |
| The twin: the words of the card and the lists, the two new fields, the agent's requester in the site data | `app/overlay/packages/frontend/src/twin/data/commands.ts`, `app/overlay/packages/frontend/src/twin/data/contract.ts`, `app/overlay/packages/functions/src/contract.ts`, `app/overlay/packages/functions/src/live.ts`, `app/overlay/packages/frontend/src/twin/data/site.ts`, `app/overlay/packages/frontend/src/twin/data/sampleProvider.ts`, `app/overlay/packages/frontend/src/twin/ui/panels.tsx`, `app/overlay/packages/frontend/src/twin/twin.css`, `tools/build-twin-assets.py`, `app/screenshots.mjs` |
| Generated: the site data, the build stamp `06a62e9f97d9` twice, the preview | `app/overlay/packages/frontend/src/twin/assets/site-data.ts`, `app/overlay/packages/frontend/src/twin/data/build.ts`, `app/overlay/packages/functions/src/build.ts`, `app/preview/windfarm-twin-preview.html` |
| The runner: one write for a finished run, the deployed build, the check's twelve hours. **A plan made with the second issue is void; nobody has one** | `tools/deployer/cloud.py`, `tools/deployer/core.py`, `tools/deployer/steps.py`, `tools/deployer/steps_later.py`, `tools/deployer/ready.py` |
| The clean-up, with `--entra-principal` | `infra/99-cleanup.sh` |
| Tests and scenarios | `simulator/tests/test_control_guard.py`, `simulator/tests/conftest.py`, `simulator/tests/test_anomalies_and_commands.py`, `simulator/tests/test_command_log.py`, `simulator/tests/test_deploy_runner.py`, `simulator/tests/test_phase5.py`, `simulator/tests/test_phase5_center.py`, `app/test/commands.spec.ts`, `app/test/functions.spec.ts`, `tools/script-tests/run.sh`, `tools/script-tests/stubs/az` |
| Documents | `docs/17-phase5-rehearsal.md`, `README.md`, `VERSION`, `app/README.md`, `simulator/README.md`, `docs/01-deployment-guide-phase1.md`, `docs/02-demo-runbook.md`, `docs/03-roadmap.md`, `docs/06-lineage.md`, `docs/12-deployment-guide-phase5a.md`, `docs/13-deployment-guide-phase5b.md`, `docs/14-deployment-guide-phase5c.md`, `docs/15-deployment-runner.md`, `docs/16-first-deployment.md`, `docs/data-contracts.md`, `docs/troubleshooting.md`, `docs/validation-log.md` |
| Pictures, taken again from the preview: the card and the tab with the new words | `docs/images/phase5c-twin-limit.jpg`, `docs/images/phase5c-twin-commands.png` |
