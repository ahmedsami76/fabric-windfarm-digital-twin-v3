# Validation log of this repository

The record of `fabric-windfarm-digital-twin-v3`, kept from its first day, 27 November 2026. As in the logs of the repositories before it: **seen** means output or a screen was sent to me, **reported** means the user said so, **not run** means nobody has run it. The logs of the earlier repositories stayed with them; [06-lineage.md](06-lineage.md) says where.

**Version 3.0.3 of this repository was deployed on a tenant on 27 November 2026**, with the runner: one deployment from nothing, Phases 1 to 4 and the provisioning of Phase 5, and that evening the operations agent's first command through the edge. [The record of that run](#the-first-deployment-on-a-tenant-27-november-2026) is below. **What version 3.0.4 changed after it has not run on a tenant.**

This log does not name the tenant, the subscription or the resources of that run, as it names none of the runs before it: the deployment is "the deployment".

## Issues

| Issue | Delivered | What |
|---|---|---|
| 1, version 3.0.1 | 27 November 2026, 02:47 Houston time, as `fabric-windfarm-digital-twin-v3.zip` | The repository itself: everything below |
| 2, version 3.0.2 | 27 November 2026, 03:19 Houston time, as `changes-v3-2.zip` against issue 1, and the full archive | Possible power against delivered power in the twin, with the gap in dollars an hour: [the second issue](#second-issue-possible-power-against-delivered-power) |
| 3, version 3.0.3 | 27 November 2026, 10:53 Houston time, as `changes-v3-3.zip` against issue 2, and the full archive | The edge holds a command from Fabric to its word, the log and the twin say only what is known, three amends to the runner, and an option of the clean-up: [the third issue](#third-issue-what-a-command-and-its-record-may-claim) |
| 4, version 3.0.4 | 28 November 2026, 17:35 Houston time, as `changes-v3-4.zip` against issue 3, and the full archive | What the first deployment on a tenant taught: a gate that does not ask a healthy site for an alarm, waits where waiting helps, the operations agent made in the portal, a runner that ends what it prints with the line to run next, and the twin's words for a limit beside a derate: [the fourth issue](#fourth-issue-what-the-first-deployment-taught) |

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

## The first deployment on a tenant, 27 November 2026

The first run of this repository on a tenant, with version 3.0.3 and the runner, by the user, on his workstation under WSL. One deployment from nothing: its own resource group, VM and workspace, in a subscription that had held the demo before, on a Fabric capacity that existed (an F16). Everything in this section was **seen**: the output or the screen was sent to me while it ran, and I answered while it ran. Times are Houston time; the run's own records are in UTC, six hours ahead.

**Where it ended:** `provisioned yes: 49 of 49 steps complete` at 16:02, with Phases 1 to 4 and Phase 5 behind its option. At 16:44 the edge took a curtailment that the operations agent had proposed and a person had approved in Teams, and the twin showed it. Not done by the end of the day: `--app-check`, `--confirm p3.agent_message`, and so `demo-ready yes`; the rehearsal of [17-phase5-rehearsal.md](17-phase5-rehearsal.md) with its sheet.

### The run, stop by stop

| Time | What was run or asked | What happened | Whose it was |
|---|---|---|---|
| 11:05 | The apply line of a plan, with `--approve-role-changes` added to it | `REFUSED`: the approvals of the apply were not those of the plan. The refusal printed two lists of options and no way on | The line was not the one the plan had printed. The refusal's wording: mine (finding 33) |
| 11:06 | A new plan, then an apply with `--approve PLAN` | `REFUSED  You approved plan PLAN`. The word of my instructions had been typed as it stood | My instructions wrote `PLAN`, `SUFFIX`, `REGION` (finding 33) |
| 11:14 | "can you please provide a minimal version of (a quick start) or minial setup guide as it's always confusing to get started given the verbose setup guide you have provided" | A quick start in the reply | Asked |
| about 11:15 to 12:02 | The apply | Resource group, VM, edge host, the Azure Arc connection in about 5 minutes, Azure IoT Operations in about 38, of which the last 15 were one question of the script that got no answer (finding 36). Then `FAILED p1.simulator`: the call that starts the script on the VM, through the VM agent, got no answer in 300 seconds. 7 of 25 | A connection of the workstation; that the apply ended on it: mine (finding 29) |
| 12:02 to 12:53 | The same apply again | It found the simulator installed and went on: workspace, Eventhouse, KQL, Lakehouse, shortcuts, eventstream, the data flow, the telemetry gate, the reference upload, the notebooks, the history in about 10 minutes. Then `blocked p1.gate_lakehouse`. 24 of 25 | |
| 12:53 | | The block quoted Fabric's reason for the failed run: `System cancelled the Spark session due to statement execution failures`. Nothing about a table | The gate's reason was not shown: mine (finding 26) |
| 12:54 | "if there are multiple timely failures why don't we implement a wait and retry logic?" | I took the block for the delay of a first write to OneLake, and said to wait and apply again | Asked. My reading was a guess, and wrong |
| 13:04 | The same apply | The same block | |
| 13:07 | The Spark driver's log of the run | It said nothing about the cause either | |
| 13:12 | On my advice: the gate notebook opened in the browser, **Run all** | `Deployment gate passed: 0 tables read.` By hand the notebook has no list of tables | My advice (finding 27) |
| 13:13 | The file the failed run had written, `Files/deployment/gate-phase1.json` | `"failures": ["AlarmEvents: 0 rows, expected at least 1"]`. Twenty tables had rows; the site had no alarm, because nothing was wrong with it | **The gate's defect, mine** (finding 25) |
| 13:30 | The same apply | `A run of 90_deployment_gate is under way in Fabric that this deployment has no record of`: the session the run by hand had left open | The consequence of my advice (finding 27) |
| 13:31 | `AlarmEvents \| count` in a queryset | 0 | |
| 13:33 | A limit on one turbine for five minutes with the simulator's tool, to raise the controller's note `POWER-CURTAILED` | `curtailed`. I had first advised a gearbox fault of severity 0.2, which raises no alarm at that wind | The workaround. The first advice: mine (finding 28) |
| 13:41, 13:44 | The same apply, twice | The same block, twice: the notebook's session was still open. `AlarmEvents \| count`: 3 | |
| about 13:50 | The same apply, after the session had ended | The gate passed. **Phase 1 complete, 25 of 25** | |
| 14:29 | The plan and apply up to Phase 4, with `--allow-preview data-agent-sdk --allow-preview operations-agent` | Phase 2 and the data agent ran. Then `blocked p3.operations_agent_item`: Fabric answered the request that creates the agent with `400 InvalidInput`, "No rule definitions available in the playbook". 36 of 43 | The request is the one Microsoft's reference describes, with the empty playbook its definition article asks for (finding 30) |
| 14:29 to 15:00 | The agent made in the portal by hand: instructions, the KQL database, **Generate playbook**, the Teams app, **Start**. The apply again, more than once; "ok what's next?" twice | The runner's look read the agent's definition and passed; the app was built and deployed twice, the service principal made, the Lakehouse route probed. **`provisioned yes: 43 of 43`** | |
| 15:03 | "but I haven't implemeneted the action and cloud to device yet" | Phase 5 is behind its own option. I gave the option, and the agent's change for Phase 5b | |
| 15:29 | "I wasn't able to find notebook 12 for the agent's action!" | He had stopped the agent and gone to add its action. Notebook 12 is imported by the apply with Phase 5, which had not run | The order was not written anywhere (finding 31) |
| 15:31 | Two commands pasted as one line | `error: unrecognized arguments` | |
| 15:38 | The plan with Phase 5; then an apply with the identifier of the plan before | The plan showed `DRIFT` at `p3.operations_agent`: the agent was stopped, and the look of Phase 3 read that as a step undone. The apply: `REFUSED`, another plan | Finding 31, and 33 |
| 15:40 | I had said to start the agent again. "the action isn't configured yet. why would I run the agent?" | He was right. The better way: put the Phase 5b instructions in, stopped; with them the step reads as being changed, and the apply goes on | My advice |
| 15:46 | The apply | The command path made, switched off; the two tables and the function; notebooks 12 and 13 imported. Then `blocked p5b.agent`: the action added in the portal named an item that is not this workspace's notebook 12. 48 of 49 | The portal's picker lists the notebooks of every workspace. The block's hint spoke of a notebook imported again (finding 32) |
| 15:52 | Two plans from a line of mine, with `REGION` and `ID` in it | `REFUSED`, twice. One of the lines had `--new`: a second deployment's record was started, which held nothing, and became the current one of the folder | My instructions (findings 33 and 35) |
| 16:02 | The action added again with this workspace chosen; the apply | **`provisioned yes: 49 of 49`**, and `Also in this folder:` the second record | |
| 16:04 | The twin's connection check | Every line of the Eventhouse route `PASS`, readings 3 seconds old. One line `FAIL Lakehouse route: query` | |
| 16:05 | "why did the lakehouse route fail?" | The SQL endpoint of the Lakehouse lags after a time without use; the twin was not reading that route | The check did not say that the line did not matter (finding 37) |
| 16:10 | "how do i introduce failure?" | A gearbox fault on WT-07, severity 0.8, at a wind near 14 m/s. The controller raised its critical vibration alarm and derated the turbine to 30 percent | |
| 16:12 | The agent's message in Teams, with the action `Curtail turbine` for WT-07, 30 percent, 60 minutes | Approved: "Action submitted" | |
| 16:20 | "how long after approving in teams will the problem resolve?" | I said three to four minutes. Notebook 12 ran as the agent's job: `Succeeded` in 3 min 28 s | My estimate was low (finding 40) |
| 16:31 | "after about 15 mins i still don't see the command in the dashboard" | The command path was still switched off, as the runner had made it. Nothing in Teams or in the notebook's run said so. A second run of notebook 12 had started at 16:31 | Finding 41 |
| 16:44 | The command path switched on by hand | The edge took a curtailment of WT-07. The twin: `Limited: 1,260 kW · 30 % of rated`, `Asked by operations agent WindFarmGearboxWatch`, the line about where the approval is recorded, `Since 04:44 PM · ends 05:44 PM`; in the list, `in force, already so before` | |
| 16:45 | "the command is now showing but when should the status changed to  curtailed?" | The turbine read `Derated`: its own controller had it at 30 percent already, for a critical gearbox vibration, and that word comes first in the state. The card did not say so | Finding 38 |

### What it showed that had not been seen

| | Seen |
|---|---|
| The runner with this repository, from nothing to `provisioned yes`, 49 of 49 steps | Yes. Stopped and resumed more than a dozen times |
| The scripts for the VM through the VM agent, with port 22 closed | Yes. During the run port 22 of the new VM was found closed, with no SSH rule and no just-in-time policy, as on 20 and 26 November; from then on every script for the VM went through the agent. The copy of the repository was on the VM by then |
| `infra/04` started by the runner, to its end, from the workstation | Yes, about 38 minutes |
| Notebooks 01, 02, 03, 05, 06, 07, 08, 09 and the gate notebook as jobs | Yes |
| Block 1 of `fabric/kql/07-command-log.kql`, the function `CommandLog` of version 3.0.3, in an Eventhouse | Accepted. The twin's service principal, a viewer of the workspace, ran it |
| Simulator 1.3.0 on the edge, taking a command from Fabric | Yes, one command |
| The agent's Phase 5b setup made by hand and read by the runner; an action on another item found by the runner | Yes |
| The agent's proposal, an approval in Teams, notebook 12 as the agent's job, the edge, the twin's card | Yes, once, on WT-07 |
| `Evidence` = `already so`: a limit at the level the controller already holds | Yes, in the twin's list |
| A command written while the command path was switched off | It did not show after the path came on, about twenty minutes later. The query of the rehearsal's step A3 was not run, so whether the data flow dropped it or the edge refused it is not known |

**Measured, one run each:** the Azure Arc connection about 5 minutes; Azure IoT Operations about 38 minutes, the last 15 of them one unanswered question; notebook 02 about 10 minutes; notebook 12 as the agent's job 3 min 28 s. From the first apply that ran to `49 of 49` it was a little under five hours by the clock. That is not what a deployment takes: most of it went to the stops above, and the larger part of those to a defect and to advice of mine.

**Not seen:** `--app-check` and the confirmation of the agent's message given to an apply; `demo-ready yes`; the rehearsal sheet; the times of Block 5 of the command log; what the agent's activity shows of an approval; a subscription or a tenant that had never held the demo.

## Fourth issue: what the first deployment taught

On 28 November 2026 at 15:16 the user wrote: "proceed with your proposed order and provide both repos (the manual one and auto one). make sure to incorporate the latest issues above." The order I had proposed on 27 November at 17:16: the findings of the run first, as this issue; then the guided tour, the markers and the part numbers; then real terrain. "Both repos" I read as this repository, which has the runner, and an edition of it for deploying by hand from the guides, made from its last issue at the end; I said so before starting and was not corrected. The two sealed repositories are not changed.

Two things he had asked for during the run are in this issue: the quick start (11:14), and "why don't we implement a wait and retry logic?" (12:54).

Nothing of this issue has run on a tenant.

### Decisions

| Decision | Why |
|---|---|
| The gate of Phase 1 asks that `AlarmEvents` can be read, and lets it be empty. Every other table is asked for what it was asked before. `TurbineStateChanges` stays out of the gate | An alarm is raised when something is wrong. A gate that waits for one blocks a plant in good order, which is what it did. Nobody has seen `TurbineStateChanges` read while empty, so it is not added |
| The runner tries again in three places, each a bounded number of times and each for one named cause: a numbered script of `edge/scripts` sent through the VM agent (four tries, 90 seconds apart), the Lakehouse gate when only tables that the Eventhouse writes to OneLake are behind (three runs, 300 seconds apart), and the question to the Lakehouse's SQL endpoint when it finds no rows (three, 120 seconds apart) | "If there are multiple timely failures why don't we implement a wait and retry logic?" Each of the three is safe to repeat: the scripts skip what is there, the gate writes one small file, the question only reads |
| Nothing else is tried again: not a notebook that writes data, not a request that changes something and was sent, not a script on the workstation, not a command for the VM that a person sends | The rule the runner was built under: no second run of something whose first outcome is not known. A wait that hides a fault costs more than a stop that names it |
| The runner does not create the operations agent any more, and tries no other form of the request | Fabric refused the form Microsoft documents. A playbook that would be taken has a form Microsoft has not written down, and the runner guesses no payload. The agent takes about ten minutes in the portal |
| `--allow-preview operations-agent` stays, and now means one thing: read the agent's definition | The read is a preview operation, so it stays behind an opt-in. It was seen to work, and it is what found the stopped agent and the action on the wrong notebook |
| Whatever the runner prints ends with the line to run next, with the deployment's values in it: a preflight with the plan line, a plan with its apply line and with the same line carrying the confirmation that is due, an apply that stops with the line that goes on, a refused apply with the plan to make, an apply that finishes with a line for each thing that makes it demo-ready and with the plan of what comes after | Three refusals of the run came from lines put together by hand, three from words of my instructions typed as they stood, and "ok what's next?" was asked three times |
| A printed line approves nothing by being printed. The plan line of the next phase carries the approvals and opt-ins of the run it follows, which are the operator's own, and takes effect only through a plan that is run and read and an apply that is a command of its own. The line with the two previews is printed beside the line without them. Phase 5 is named as off unless asked for. No line confirms a statement for the reader, except the line that follows a block which is that statement, and it says that its end is the reader's word | The rules of 25 and 26 November: an apply only with the approval of a plan; previews behind an opt-in; Phase 5 off by default |
| A `status` that names no phase speaks of what the deployment's last plan covered | It spoke of Phase 1 unless every option of the plan was typed again, and a deployment that stood complete with Phase 5 read "25 of 25" |
| After an update of the repository, `status` says that the approval of the last plan no longer holds and prints the plan to make. The report asks for no connection check of a build that is not deployed | An update is copied by hand over the folder of a deployment that stands. The first question then is which line to run |
| Every script line the runner prints carries the deployment's settings in front of it. A script started by hand says which deployment it took when the folder holds more than one. `status` prints the scripts for the VM that way, and one `export` line that makes a terminal the deployment's | A plan tried out with `--new` had made a record that held nothing the current deployment of the folder, and every script typed from a guide would have worked on it |
| The runner's own texts name no tool that sets the wind, injects a fault or limits a turbine, also where one would only be looked at | I wrote the simulator's status command into the list `status` prints. The test that keeps such words out of the runner failed, and it stands: the list has the VM's state, stop and start |
| A word in capitals where a value belongs is refused, with what belongs there | `PLAN`, `REGION` and `ID` were typed as they stood. The words stay in the option table of the runner's document, where a value has no other name; the quick start and the first-deployment guide no longer need them |
| No KQL is changed. That a turbine reads `Curtailed` or `Derated` beside a limit is said by the twin's page from the state it already reads | The runner does not send a changed KQL file to a deployment that has it (a known limit). A change there would have been a step by hand for the deployment that stands |
| The text of the SQL probe is not changed; the question is asked again instead | The probe is the app's own query, kept the same in three files |
| The quick start and the first-deployment guide are written around the one rule; the rehearsal page has no word to replace | "It's always confusing to get started" |
| The names of the tenant, the subscription and the resources of the run are in none of these files, and identifiers of that run that had got into a test, two scenarios and a message of the runner were replaced | The rule this log began with |

### Found

| # | What I assumed | What is true | Source | Changed |
|---|---|---|---|---|
| 25 | A site that runs has rows in every live table | A site in good order has no alarm. The gate of Phase 1 asked for one row in `AlarmEvents` and blocked the deployment twice | The result file of the failed run, 27 November 13:13 | `QUIET_TABLES` in `tools/deployer/steps.py`: readable, may be empty. The step's line says `AlarmEvents readable and empty, as on a site without an alarm` |
| 26 | Fabric's reason for a failed notebook run says why it failed | One general line for every failure of a cell. What the gate found was in the file it writes before it fails, which the runner read only after a pass | The blocks of 12:53 and 13:04 | The runner reads the file of a failed run and puts its findings into the block, table by table. Each run has a mark that comes back in the file, so that an older file is not taken for this run's |
| 27 | "Run all" on the gate notebook shows more | By hand the notebook is given no list, reads nothing, and printed `passed: 0 tables read`. Its session then counted as a run in progress and stopped three applies | 13:12 to 13:44 | The notebook says that nothing was read and that this says nothing about the deployment. The block for an unknown run names an open notebook first, with how to end it, and keeps `--adopt-job` for a run an apply lost. Every text that sent a person to run the gate by hand is gone |
| 28 | A gearbox fault of severity 0.2 raises an alarm | At an ordinary wind it stays under the controller's limits, by design: it is the fault of Phase 3, which the agent notices and the controller does not | 13:31, by reading `simulator/windfarm_sim/turbine.py` afterwards | Nothing in the simulator. The troubleshooting guide says it. The lesson is mine: read the code before advising a command |
| 29 | A call through the VM agent that gets no result is rare enough to leave to the next apply | It ended an apply after fifty minutes of work, and the next apply went through | 12:02 | `VM_RUN_REPEATABLE` in `infra/vm.sh`, set by the runner for the numbered scripts of `edge/scripts` only. An answer that begins `Enable failed` is an error now: `az` ends with 0 for a command that failed on the VM |
| 30 | Create Operations Agent takes the definition Microsoft documents, with the empty playbook its article asks for | `400 InvalidInput`, "No rule definitions available in the playbook" | 14:29. The article, read again on 28 November, still says to send an empty object | The step that created the agent is a person's step. The code that built the request is gone |
| 31 | The agent may be stopped for its change to Phase 5b at any time | Stopped before the apply with Phase 5, it made that apply stop at Phase 3, before the notebook its action needs was imported | 15:29 to 15:40 | The order is in the block, the quick start, the first-deployment guide, the Phase 5b guide and the troubleshooting guide. A stopped agent's block names the two ways on |
| 32 | An action that names another item means a notebook that was imported again | It was, most likely, the notebook of the same name in another workspace: the portal's picker offers them all. A command through it goes to another edge | 15:46 | `differences` in `tools/operations_agent.py` reads the action's workspace and says so. The by-hand steps say to choose the workspace first |
| 33 | A person runs the line a plan prints | An approval was added to one, a word of my instructions was typed in three, an older identifier was used in one, two commands were pasted as one. The refusals answered with lists of sets | 11:05, 11:06, 15:31, 15:38, 15:52 | The lines the runner ends with; the refusal in words; words in capitals refused with their meaning; the quick start |
| 34 | `status` says where a deployment stands | Without options it spoke of Phase 1 | Reading what I had told him to run next, 28 November | The scope of the last plan |
| 35 | A plan tried out with `--new` changes nothing | It starts a record and makes it the current deployment of the folder | 16:02, `Also in this folder` | Scripts say which deployment they took; the runner's lines carry the settings; `status` says `nothing made yet` with the folder to remove; `app/create-principal.sh` takes the app folder of the deployment whose settings it was given, where it took the current one's; the clean-up takes `--deployment` and `ENV_FILE` together when they agree |
| 36 | The last question of `infra/04` is quick | It was asked twice, and the second time the Azure CLI waited three times 300 seconds for an answer, with everything deployed | The apply of 11:15 | One question, one minute. The script had no scenario for its end; it has two now |
| 37 | A `FAIL` in the twin's connection check means something is wrong with the twin | The route the twin was not using had a line that fails after a time without use | 16:04 | The check says so under its lines. The runner's own probe of that route asks again before it blocks |
| 38 | The state of a turbine says whether a command holds it | The controller's derate comes first in the state. A limit in force beside a derate reads `Derated` | 16:45, and `turbine.py` | The card has a line for it, and one for the reading in which the state turns `Curtailed` |
| 39 | The line under a turbine's power is read with the figure above it | The figure is the newest reading, the line an average of five minutes, and the line showed only what was missing: 2.87 MW over "1.97 MW · 0.55 MW below" | A picture of the evening | The line shows what was delivered, and ends `5 min averages` |
| 40 | From the approval to the turbine it is three to four minutes | The job alone took 3 min 28 s | 16:20 to 16:34 | The guides say four to six minutes, and not to approve a second time while waiting |
| 41 | A proposal approved with the command path off shows somewhere that nothing was sent | Teams says "Action submitted" and the notebook's run `Succeeded`. Only the runner's report says that the path is off | 16:31 | The Phase 5b and 5c guides, the first-deployment guide and the troubleshooting guide say it where a person is at that moment. Nothing in notebook 12: it cannot see the edge's data flow |
| 42 | The tests of the runner are the tests of what I changed | A test of the agent's tool, in another file, still expected the words of `differences` from before this issue, and had been failing for hours | The whole suite, run late | The test, and one more for another workspace. The whole suite is run after a change to a file that more than one test file reads |
| 43 | A list of scripts in `status` may include the simulator's status | The runner's guard keeps the simulator's control tool out of the runner's source, whatever the command | The test | The line is not there |
| 44 | The report after an update asks for the right thing | It asked for the connection check of the repository's new build while the workspace held the one before | Writing the quick start's part about an update | The report compares the build the runner deployed with the repository's |
| 45 | The runner's document describes this repository | A paragraph still said that a settings file in `config/` is moved into `.deploy/`, which this repository has not done since its first issue; a table was cut in two by an empty line; a row said that a data flow created switched off had not been seen, which it had on 26 November | Reading the document through | Corrected |
| 46 | A scenario that sets a wait and a limit tests the limit | The scenarios run with stand-ins for `sleep` and `timeout` that return at once and limit nothing. My scenario for the last question of `infra/04` passed with the limit taken out | A planted fault that nothing stopped | The stand-in for `timeout` runs a question to Azure under the real one, and the stand-in for Azure waits with the real `sleep`. The fault was planted again and caught |
| 47 | A planted fault that makes a test fail is caught | An assertion I had just added failed without the fault as well: the pretend shell did not count a question to the SQL endpoint that could not be put. For one run the fault was counted as caught by a test that could not pass | The whole suite, run after the faults | The pretend shell counts every question. The test passes without the fault and fails with it. The second time in this work that a catch was one in name only: after a test is added for a fault, it is run without the fault first |

### Checked

| What | Result |
|---|---|
| The Python tests | 467 pass (449 before), with the workbench of `app/` installed and without it |
| Of them, the runner's | 175 (158 before) |
| The scenarios of the scripts | 232 of 232 pass (214 before), under gawk and under mawk |
| The app | 148 tests (144 before), the type check, the preview built, nine pictures in a headless browser with the script's checks, which now include the delivered power and `5 min averages` |
| The KQL | Unchanged. Both checks: no diagnostics, as before. Not run again in an Eventhouse |
| Generators | All seven current |
| Links | 352 checked, none broken |
| Planted faults | 91 planted one at a time in what this issue changed: 61 in the runner, 4 in the source of the gate notebook, 3 in the agent's tool, 15 in the scripts, 8 in the twin. 88 made a test or a scenario fail at once. Three passed until a test looked for them: a probe of the Lakehouse route asked again after it could not ask, the time limit on the last question of `infra/04`, and a skipped line of the connection check counted as a failed one (findings 46 and 47 are about the first two). Not reached by a planted fault: the line under a turbine's power in `ui/panels.tsx`, which has no test of its own; the picture script looks for its words in the preview |
| The archives | The changes archive laid over the third issue gives the full archive, file for file and mode for mode. In such a copy, made in an empty folder, the Python tests and the scenarios were run again |

### Not run

Everything of this issue, on a tenant. For the deployment of 27 November, the update to this issue is the first use of several things: `status` after an update, the plan it names, a new build of the twin deployed by the runner (point 38 under "Unproven on a tenant" in [15-deployment-runner.md](15-deployment-runner.md)), and the lines for demo-ready. The gate of Phase 1 has passed there and does not run again, so the gate's new behaviour will not show in that deployment; neither will the retried scripts for the VM unless a call fails. Points 42 to 44 of that list are what a new deployment can be the first to show.

### Files

48 files against the third issue: 47 changed and 1 new (`docs/00-quick-start.md`). None removed. The repository has 280 files.

| What | Files |
|---|---|
| The runner: the gate of Phase 1 and what it asks of each table; what is tried again; the operations agent made in the portal; the lines every plan, apply and status ends with; the scope of status; scripts named with their settings; words in capitals refused. **A plan made with the third issue is void: one new plan for a deployment that stands** | `tools/deployer/cli.py`, `tools/deployer/cloud.py`, `tools/deployer/core.py`, `tools/deployer/deployments.py`, `tools/deployer/ready.py`, `tools/deployer/steps.py`, `tools/deployer/steps_later.py` |
| The gate notebook and its source: a run's mark in the result file; no list of tables is no verdict | `tools/build-deploy-gate.py`, `fabric/notebooks/90_deployment_gate.ipynb` |
| The agent's tool: an action on an item of another workspace is named as that | `tools/operations_agent.py` |
| The scripts: a repeatable command for the VM sent again; one question with a limit at the end of step 4; which deployment a script took; the app folder of the deployment whose settings are given; `--deployment` and `ENV_FILE` together | `infra/vm.sh`, `infra/04-deploy-iot-operations.sh`, `config/load-env.sh`, `app/create-principal.sh`, `infra/99-cleanup.sh` |
| The twin: the state's line on the card, the power delivered beside the possible power, the note under the connection check | `app/overlay/packages/frontend/src/twin/data/commands.ts`, `app/overlay/packages/frontend/src/twin/data/routes.ts`, `app/overlay/packages/frontend/src/twin/ui/panels.tsx`, `app/screenshots.mjs` |
| Generated: the build stamp `37e98de7a062` twice, the preview. **The app is deployed again by the apply of the next plan** | `app/overlay/packages/frontend/src/twin/data/build.ts`, `app/overlay/packages/functions/src/build.ts`, `app/preview/windfarm-twin-preview.html` |
| The generator of the table of steps in the runner's document | `tools/build-runner-docs.py` |
| Tests and scenarios, and the stand-ins they run against | `simulator/tests/test_deploy_runner.py`, `simulator/tests/deploy_fakes.py`, `simulator/tests/test_phase5b.py`, `app/test/commands.spec.ts`, `app/test/routes.spec.ts`, `tools/script-tests/run.sh`, `tools/script-tests/stubs/az`, `tools/script-tests/stubs/timeout` |
| Documents | `docs/00-quick-start.md`, `README.md`, `VERSION`, `app/README.md`, `docs/00-architecture.md`, `docs/03-roadmap.md`, `docs/06-lineage.md`, `docs/09-deployment-guide-phase3.md`, `docs/11-deployment-guide-phase4.md`, `docs/13-deployment-guide-phase5b.md`, `docs/14-deployment-guide-phase5c.md`, `docs/15-deployment-runner.md`, `docs/16-first-deployment.md`, `docs/17-phase5-rehearsal.md`, `docs/troubleshooting.md`, `docs/validation-log.md` |
| A picture, taken again from the preview: the line that names what was delivered | `docs/images/twin-possible-power.jpg` |

## Fifth issue: a guided tour, markers and part numbers

The second of the three things in the order the user confirmed on 28 November 2026 at 15:16 ("proceed with your proposed order and provide both repos"): what the list of 27 November called "small things in the scene". A guided tour, for showing the twin with no hand on the mouse; labels that read from far away; the part number on a component's label. The fourth thing of that group, a modelled turbine, was named there as the least important and is left out; the roadmap says so.

Two questions came from him while this issue was being built, and both were answered at once:

- 18:05, "can I start from a clean state with the auto version?" Yes: a new deployment takes nothing from an earlier one. He was given the two lines for it with version 3.0.4, which was delivered, and told that 3.0.4 has not run on a tenant, that the earlier deployment is neither needed nor touched, and that this issue would reach a deployment as changed files and one new plan.
- 18:10, "also, are you done with all changes including the terrain?" No: the fourth issue was delivered, this one was built and not yet delivered, and the terrain was not started.

Nothing of this issue has run on a tenant. It changes the twin's page and its generated site data, adds one tool and corrects one sentence of a guide; **the runner is as it was**, so a plan is not made void by the runner. The app has a new build, which the next plan shows as a change at `p4.scaffold` and `p4.deploy`, and its apply deploys the app again.

### Decisions

| Decision | Why |
|---|---|
| A label is a marker beyond 2.4 km: it keeps its size, is filled with the colour of the state and carries one word for a turbine that is not running freely. Near, the label is what it was | The old label shrank with the distance until the view of the whole site showed twelve specks. A turbine that runs freely says nothing, so that the one word on the screen is the one that matters. The word repeats what the colour says, because colour alone must not carry it |
| The gearbox shows on a marker as a ring, apart from the fill | The state and the condition of the gearbox are two things on the ground already, ring and halo, and a turbine can run at full power with a gearbox alarm |
| 200 m of slack either side of the distance | A camera that drifts about 2.4 km would flip a label with every frame |
| The part number on a component's label is the model and the serial number of the part installed in that turbine, from `components.csv`. The spare parts of the stores are in the panel, under a line that is opened | "Part number" meant the number of the part on the page. The spare parts belong to a kind of component, not to the one that is installed, and seven of them do not fit on a label |
| Part numbers and spare parts are built into the page's site data from the reference files. The app asks Fabric nothing for them | They change when the reference data changes, which is when the app is built. Both routes and the preview then have them, and a number on the page is the one in `ref_components`. The cost: the stock is the figure of the file, and the page says so |
| The tour is a fixed route of nine stops with fixed times. Only the words follow the values | A time that followed the length of its caption started a stop again whenever a figure gained a digit. Fixed times can be tested: no caption may be longer than can be read in its stop |
| The tour visits the turbine with the most to tell, chosen when a round starts, and says why | A tour that always went to the same turbine would show a healthy one beside one in fault |
| The tour sends no question to the data agent, starts no fault and sends no command, and a test reads the code for that | It can run by itself for hours on a screen nobody attends. What it costs must be what the open page costs: the live values, and one trend for the turbine it selects |
| Anything a person does to the scene or a panel makes the tour wait | The other choice, a tour that takes the page back at its next stop, would close a chat somebody is typing into |
| **Repeat**, and `?tour=loop` in the address | The use the list named: a screen in a hall. The address is not tried through the sign-in of the app, and the button does not need it |
| The modelled turbine is left out | It would change the look of the outside and tell nothing new. It needs a modelling program to make and a file format the app does not load today |
| `tools/make-manual-edition.py` is part of this repository, with a test that makes the edition from the files as they are | The by-hand edition is delivered with every version. Its rules name sentences of the guides, and a guide that changes must fail a test here, not the packaging of the edition later. Its checks are stops that cannot be switched off, where the first form used `assert` |

### Found

| # | I assumed | It was | Seen in | Changed |
|---|---|---|---|---|
| 48 | A caption under the top bar, over the sky, covers the least of the picture | At the turbine the tour had stopped at, it covered the hub and the upper half of the rotor, and the turbine's own label | The first picture of the fourth stop | The caption lies at the foot of the page, over the ground in front of the camera, centred in what the alarms, the chat and a turbine's panel leave free. The opened turbine is fitted above it |
| 49 | One more button fits in the top bar | At 1,600 pixels the bar had about 55 pixels to spare, and the button needs more. The name of the site broke in two, and so did `12 of 12` | The pictures | The bar keeps to one line: smaller gaps, the two buttons together, no figure may break. On a narrow window the name of the site and the detail under "Below possible" are cut short with three dots, and the meter goes below 1,500 pixels. A window narrower than about 1,300 pixels was not looked at |
| 50 | The panel's list can carry maker, numbers and all spare parts under every component | Lines broke in two, and with eleven components the list no longer fitted the panel: the last three were below its edge | The picture of the opened turbine | One line of numbers under each component, with a mark when the stores are out of a spare part. Opened, it gives the maker and the spare parts. The tour holds the line of its component open |
| 51 | A stop the tour was sent to is the stop my picture script then sees | A stop lasts thirteen seconds, and under a software renderer a picture takes about as long. The tour went on by itself while the script waited, a key press then moved it one stop further, and the script waited three minutes for a stop that had passed. I first read the output as a key that steps twice | The first run of the picture script, and a probe that printed the stop every second | The script tells the tour to wait for each picture, as a presenter would. It still lets the first stop run out by itself, and checks that a tour that waits is at the same stop seventeen seconds later. Nothing in the page was wrong |
| 52 | The scene knows where the panels are | It read them when new values arrived, every five seconds. The caption changes its height with every stop, and for some seconds the label of the yaw system lay half under it and the tower's wholly | A picture of the fifth stop | While a turbine is open the engine looks at the panels again a few times a second |
| 53 | A drag anywhere on the picture takes the camera | My script's drag began on a label of a component, which is a button over the scene: the scene heard nothing, and the tour did not wait. A person who drags a label does not move the camera either | The second run of the picture script | The script drags in free sky. Not changed in the page: that was so before, and a label is small |
| 54 | "None of it has run on a tenant yet" in the Phase 5a guide, of what the edge asks of a command | Simulator 1.3.0 took one command of the operations agent on 27 November | Reading the guide for this issue | The sentence says what was seen, one accepted command, and what was not: the refusals |
| 55 | The tests of the tour's captions look at every case | A caption that named a gap before the figure had settled passed them: no test gave figures that were there and not settled | Planted faults: all but one caught | A test for the first minute of a page. Run without the fault first, then with it: caught |
| 56 | The README of the by-hand edition says what I wrote for it | **In the edition delivered as 3.0.4 it did not.** The script takes sentences about the runner out of the README, and it also took them out of a row it had written itself: the row that says which files ran on a tenant on 27 November, in a deployment made with the runner. What was left was one cell, "What that repository changed afterwards is tested offline only. Its log has the record", a broken row in the status table, and the statement about the tenant was gone. Nothing false stood there, but something true was missing | Reading the edition's README while making 3.0.5 | The script leaves its own row alone and stops when a sentence that is taken out would take a cell of a table with it. A test reads every table of the edition's README for whole rows. Both were tried with the fault put back: the script's stop caught it, and with the stop taken out the test did |
| 57 | The log of the by-hand edition says of its files what is true of them | For 3.0.4 it said that the edition's scripts and twin "are the files that ran" on the tenant on 27 November. Five scripts and three files of the twin had changed in 3.0.4, after that run | Reading the log's template for 3.0.5, in which the twin changes again | The paragraph says what ran there and with which version, and what changed after that day. The edition's log has a paragraph "Corrected" that names both this and finding 56 |

### Checked

| What | Result |
|---|---|
| The Python tests | 472 pass (467 before), with the workbench of `app/` installed and without it. New: the parts in the site data against the two reference files, three files that do not fit and stop the build, and four tests that make the by-hand edition |
| Of them, the runner's | 175, unchanged |
| The scenarios of the scripts | 232 of 232 pass, unchanged, under gawk and under mawk |
| The app | 188 tests (148 before), the type check, the preview built. New: the tour's subject, route, captions against the figures of the top bar and the reference files, reading time, keys and address; the markers; part numbers and spare parts; the site's figures; and a reading of the page's code for what a tour may do |
| Pictures | Seventeen, in a headless browser, looked at. The script reads the page too: twelve markers from the whole site and what they look like, the marker of a turbine in fault, eleven part numbers in the scene and in the panel, the gearbox's seven spare parts, and the tour from its first stop to Esc, with the waiting and with no question sent. No error in the console |
| The template's own lint | **Not run.** Microsoft's scaffolder is not run in this session, and the lint rules come with its template. The type check of the workbench passes |
| The KQL | Unchanged |
| Generators | All seven current |
| Links | 357 checked, none broken |
| Planted faults | 84 planted one at a time: 14 in the markers, 12 in the part numbers, 5 in the site's figures, 35 in the tour's rules and captions, 8 in what the page does with a tour, 10 in the script of the by-hand edition. 83 made a test fail at once; the one that did not is finding 55 |
| The by-hand edition | Made by the script from the packaged files of this version, and checked in its own folder; its own log has the numbers |
| The archives | The changes archive laid over the fourth issue gives the full archive, file for file and mode for mode. In such a copy, made in an empty folder, the Python tests and the scenarios were run again |

### Not run

Everything of this issue, on a tenant. The page was looked at in its preview only, on sample values, in one browser at 1,600 by 900 pixels. Not tried: `?tour` in the address of the deployed app; a tour over hours; a touch screen; a window narrower than about 1,300 pixels; the look of the markers with live values of a site in trouble beyond the one fault the preview can make.

### Files

33 files against the fourth issue: 23 changed and 10 new (`app/overlay/packages/frontend/src/twin/data/figures.ts`, `app/overlay/packages/frontend/src/twin/data/markers.ts`, `app/overlay/packages/frontend/src/twin/data/tour.ts`, `app/overlay/packages/frontend/src/twin/scene/views.ts`, `app/overlay/packages/frontend/src/twin/ui/TourBar.tsx`, `app/test/markers.spec.ts`, `app/test/tour.spec.ts`, `docs/images/twin-tour.jpg`, `simulator/tests/test_manual_edition.py`, `tools/make-manual-edition.py`). None removed. The repository has 290 files.

| What | Files |
|---|---|
| The guided tour: its route, its captions and its keys; the caption bar; the page that runs it, waits when somebody takes over, and outlines the panel a stop is about | `app/overlay/packages/frontend/src/twin/data/tour.ts`, `app/overlay/packages/frontend/src/twin/ui/TourBar.tsx`, `app/overlay/packages/frontend/src/twin/TwinApp.tsx`, `app/overlay/packages/frontend/src/twin/TwinView.tsx` |
| The markers: when a label is one, its word, the gearbox's ring; the named places of the camera, apart from the engine | `app/overlay/packages/frontend/src/twin/data/markers.ts`, `app/overlay/packages/frontend/src/twin/scene/views.ts` |
| The scene: markers, the part number on a component's label, the camera sent to the place of a stop, the word that somebody took the camera, panels looked at again while a turbine is open | `app/overlay/packages/frontend/src/twin/scene/SceneEngine.ts` |
| Part numbers and spare parts: in the site data and its generator, read by the page, shown in the panel | `tools/build-twin-assets.py`, `app/overlay/packages/frontend/src/twin/assets/site-data.ts`, `app/overlay/packages/frontend/src/twin/data/site.ts`, `app/overlay/packages/frontend/src/twin/ui/panels.tsx` |
| The site's figures in one place, for the top bar and the tour's captions | `app/overlay/packages/frontend/src/twin/data/figures.ts` |
| Styles: markers, part numbers, the caption, the outline of a panel, a top bar that keeps to one line | `app/overlay/packages/frontend/src/twin/twin.css` |
| Generated: the build stamp `98aab0a128d7` twice, the preview. **The app is deployed again by the apply of the next plan** | `app/overlay/packages/frontend/src/twin/data/build.ts`, `app/overlay/packages/functions/src/build.ts`, `app/preview/windfarm-twin-preview.html` |
| The script that makes the by-hand edition | `tools/make-manual-edition.py` |
| Tests, and the picture script with its new checks | `app/test/tour.spec.ts`, `app/test/markers.spec.ts`, `app/test/data.spec.ts`, `app/screenshots.mjs`, `simulator/tests/test_phase4.py`, `simulator/tests/test_manual_edition.py` |
| Documents | `README.md`, `VERSION`, `app/README.md`, `docs/03-roadmap.md`, `docs/06-lineage.md`, `docs/11-deployment-guide-phase4.md`, `docs/12-deployment-guide-phase5a.md`, `docs/14-deployment-guide-phase5c.md`, `docs/validation-log.md` |
| A picture of the tour, from the preview | `docs/images/twin-tour.jpg` |

## Sixth issue: the site on real ground

The third of the three things in the order confirmed on 28 November 2026. At 20:57 the user wrote: "proceed with issue 5 and 6 and walk me through what you need me to manually do if the unattended method doesn't go through". The fifth issue was delivered first, in both editions. I read "the unattended method" as the download of the elevation data without him, and "manually" as what he does when that fails: first here, where the repository is built, and then on his own computer.

**It did not go through here.** One request to `elevation.nationalmap.gov` from the build's shell was refused by the network's proxy (403: the host is not allowed for the session). It was not tried a second way. So the tool is delivered for his computer, with the way by hand in it for the case that his network refuses too, and he was walked through both.

What could be done from here was done through the session's web reader, which can read a page and cannot fetch a file: the service's description, its answer to the tool's request, and the height of one point.

### Decisions

| Decision | Why |
|---|---|
| The site generator builds the same wind farm on a ground it is given, by the layout rules it always had. `tools/real-terrain.py` fetches the ground and calls it | One generator means every file that names a position follows, and everything that names none stays the same file. The simulator, the notebooks and the twin already read those files |
| The delivered site stays the invented one. The real ground is something he puts there with one line | The tool has not run against the service. Shipping a ground that nobody fetched was not possible, and shipping the tool as the default would make an unproven step part of every deployment |
| The wind farm stays invented and the page says so | The default place has real wind farms around it. Twelve turbines with invented faults must not look like somebody's real ones |
| The same square, 129 by 129 heights over six kilometres, with the picture asked for half a cell larger on each side | The service gives a value for the middle of each cell, and the site's grid has its points on the edge of the square. Asked for that way, each value is a point of the grid and nothing has to be resampled |
| The service is first asked where the picture lies (`f=json`), then the picture is fetched from there, on the same host only | That answer was seen from the real service; it says what the picture covers and gives a plain error when there is none. The address for a browser asks for the picture itself (`f=image`), which the service's documentation describes and which was not seen |
| A TIFF reader in the tool, with nothing installed | The tool must run where the repository runs. It reads strips and tiles, no compression, LZW and deflate, with predictors, and says what it found when it reads something else |
| The by-hand way is the same address in a browser, and `--elevation-file` | It covers what is likely to stand in the way on a workstation: a proxy, a firewall, WSL without a route. It does not cover the service being down |
| The tool stops in a folder that holds a deployment of the runner | A deployment keeps its site on the edge, in the Lakehouse and in its history. A folder that describes another site than its deployment has would make the next plan redo some steps and not others |
| `sitegen` keeps a real ground when it is run again over the folder | The guide for demonstrations after the warranty's end tells the reader to run it with another date. That line would otherwise have put the invented ground back without a word |
| The twin's view of the whole site is worked out from where the turbines stand | It was three numbers made for the invented ridge. On another ground the turbines can stand anywhere in the square, and the tour says of that view that every label in it is a marker |
| Public roads from open map data: not built | The site's own roads lead to turbines that do not exist, so they stay drawn. Public roads would be a second layer from a second service, also untried from here. Said in the guide and the roadmap |

### Found

| # | I assumed | It was | Seen in | Changed |
|---|---|---|---|---|
| 58 | The place where the repository is built might reach the elevation service | Refused by the proxy, as the assessment of 27 November expected | The one request | Nothing; the tool runs on his computer. The proxy's message says that allowed hosts are a setting of his account, which he was told |
| 59 | `sr=4326` on the service's `identify` puts a point given in degrees where it belongs | The service took the numbers as metres of its own frame and answered "NoData" for a point off Africa. The point has to carry its frame itself | The web reader's answer | Only the tool's `exportImage` request is used, with both frames named, and its answer is checked against the square asked for |
| 60 | A request without `imageSR` and `adjustAspectRatio=false` is the same request | The service answered with another square, in metres of its own frame, stretched to the picture's shape | The web reader, two requests | Both are sent, a test holds the address to the parameters that were seen to work, and the tool refuses an answer over another square |
| 61 | A reader that reads what my own test writer writes is right | For a file that names a predictor and compresses nothing, both agreed with each other and the library that wrote the fixtures read other numbers: it takes no notice of a predictor without a compression | The test that reads the tests' own files with that library too | The reader does as the library does. The test stays |
| 62 | Numbers most significant byte first with a floating point predictor are read the way the technical note says | The same library read other numbers than my reader for my writer's file, and I could not settle which is right: a second library could not be installed in this session | The same test | The reader refuses that form and says so. The elevation service's servers write the other byte order |
| 63 | On a table land the turbines stand above nine tenths of the ground | The layout takes the highest free spots 630 m apart, and a table land has more high ground than twelve turbines can cover | My own test, on its first run | The test checks the layout's rule: no free spot is higher than the lowest turbine |
| 64 | The simulator's tests hold on any ground | One did not: the limit of the Phase 5 rehearsal on WT-03 "bites from 10 m/s on". On the stand-in's ground WT-03 stands 1.6 km downwind of WT-02 and delivered 1,440 kW at 10 m/s, where the delivered site gives 1,769 | The whole suite on a copy of the repository standing on the stand-in's ground | The test decides by the power, and holds the delivered site to "from 10 m/s on" as before. The guide says that a story which names a turbine by number shows less where that turbine stands in a wake, and that no real place was looked at for it |
| 65 | The guide of Phase 5c can name the build of the app | On another ground the twin's site data, and so the build, has another number | The same run | The guide says where to read the number then; the test holds it to the number for the delivered site only |
| 66 | The reference data "matches the generator" means the generator with seed 42 | On a real ground it is the generator's output for the ground the folder holds | The same run | The test regenerates on the kept ground |
| 67 | The tests of the view catch a camera that does not step back, and one that stands as near to a wide site as to a narrow one | Neither: no layout of the test needed either | Planted faults: 52 of 55 caught at once | Two layouts and a check that every turbine is in the picture. Each run without its fault first, then with it. The third one that passed was a fault I had planted badly: it left the text the test looks for in place. Planted again properly, it was caught |

### Checked

| What | Result |
|---|---|
| The Python tests | 520 pass (472 before), with the workbench of `app/` installed and without it. 48 new, of the tool and the generator, against a stand-in for the service |
| Of them, the runner's | 175, unchanged. The runner's code is unchanged |
| The scenarios of the scripts | 232 of 232, unchanged, under gawk and under mawk |
| The app | 190 tests (188 before), the type check, the preview built, the seventeen pictures and their checks again on the delivered site |
| The delivered site | Byte for byte the files it had: the generator's output for seed 42 is unchanged, and the tool's way back gives the same bytes |
| A copy of the repository on the stand-in's ground | All the Python tests and all the twin's tests pass there. The preview was built and its first view looked at |
| The request, against the real service | The tool's parameters, by the session's web reader on 28 November 2026: a picture of 129 by 129 over exactly the square asked for. The height at 32.215° N, 100.48° W: 779.353 |
| The template's own lint | Not run, as before |
| Generators | All seven current |
| Links | 365 checked, none broken |
| Planted faults | 55 planted one at a time: 33 in the tool, 13 in the generator and the twin's site data (one of them a change to the delivered site's own formula), 6 in the view, 3 in the tour's caption. 52 made a test fail at once; the three that did not are finding 67 |
| The by-hand edition | Made by the script and checked in its own folder; its log has the numbers |
| The archives | The changes archive laid over the fifth issue gives the full archive, file for file and mode for mode. In such a copy the Python tests and the scenarios were run again |

### Not run

The tool against the elevation service. The file that service sends has not been seen, so the reader is proven on other writers' files only. No real place has been looked at in the twin, and no deployment has been made on a real ground: the simulator on the edge, notebooks 01 and 02 and the report read the same files as before, with other numbers in them, and none of that has run. Nothing of this issue has run on a tenant.

### Files

33 files against the fifth issue: 24 changed and 9 new (`docs/18-real-terrain.md`, `simulator/tests/fixtures/terrain/deflate-predictor3.tif`, `simulator/tests/fixtures/terrain/deflate.tif`, `simulator/tests/fixtures/terrain/lzw-predictor3.tif`, `simulator/tests/fixtures/terrain/lzw.tif`, `simulator/tests/fixtures/terrain/plain.tif`, `simulator/tests/fixtures/terrain/whole-numbers.tif`, `simulator/tests/test_real_terrain.py`, `tools/real-terrain.py`). None removed. The repository has 299 files.

| What | Files |
|---|---|
| The tool that puts the site on the ground of a real place: the request, the reader of the file, the checks, the way by hand | `tools/real-terrain.py` |
| The site generator: the same wind farm on a ground it is given; a real ground kept when it runs again; the way back | `simulator/windfarm_sim/sitegen.py` |
| The twin: whose ground it stands on, in its site data, its type, the list of turbines and the tour's first caption; the view of the whole site worked out from where the turbines stand | `tools/build-twin-assets.py`, `app/overlay/packages/frontend/src/twin/assets/site-data.ts`, `app/overlay/packages/frontend/src/twin/data/site.ts`, `app/overlay/packages/frontend/src/twin/data/tour.ts`, `app/overlay/packages/frontend/src/twin/ui/panels.tsx`, `app/overlay/packages/frontend/src/twin/scene/views.ts` |
| Generated: the build stamp `4fabf973e4eb` twice, the preview. **The app is deployed again by the apply of the next plan** | `app/overlay/packages/frontend/src/twin/data/build.ts`, `app/overlay/packages/functions/src/build.ts`, `app/preview/windfarm-twin-preview.html` |
| The script of the by-hand edition: the new guide's one line about the runner; a row of its own that it must not cut; what its log says ran on a tenant | `tools/make-manual-edition.py` |
| Tests: the tool and the generator against a stand-in for the service, and the files another library wrote for the reader | `simulator/tests/test_real_terrain.py`, `simulator/tests/fixtures/terrain/plain.tif`, `simulator/tests/fixtures/terrain/lzw.tif`, `simulator/tests/fixtures/terrain/deflate.tif`, `simulator/tests/fixtures/terrain/lzw-predictor3.tif`, `simulator/tests/fixtures/terrain/deflate-predictor3.tif`, `simulator/tests/fixtures/terrain/whole-numbers.tif` |
| Tests that tell the delivered site from another ground, and the tests of the view and the caption | `simulator/tests/test_site_and_model.py`, `simulator/tests/test_phase5.py`, `simulator/tests/test_command_log.py`, `app/test/markers.spec.ts`, `app/test/tour.spec.ts` |
| Documents | `docs/18-real-terrain.md`, `README.md`, `VERSION`, `app/README.md`, `simulator/README.md`, `docs/03-roadmap.md`, `docs/data-contracts.md`, `docs/14-deployment-guide-phase5c.md`, `docs/validation-log.md` |

