# Phase 5, one rehearsal with the clock

**Status.** Written on 27 November 2026, with version 3.0.3 of this repository. **This page has not been carried out in its order, and its sheet has not been filled in.** Its commands are those of the guides of Phases 5a, 5b and 5c, which ran in parts on a tenant on 24 and 25 November with the repository before this one ([06-lineage.md](06-lineage.md)). On the evening of 27 November, in the first deployment made with this repository, pieces of it happened out of order, and are noted where they belong below: the agent's proposal, the approval in Teams, notebook 12 as the agent's job, the edge taking the command and the twin showing it (steps B5 to B9, on WT-07 and beside a derate of the controller's); and a command sent while the path was off (step A3, by accident and without its query). What the edge's rule for an old command does on a real path, and what the agent's activity shows of an approval, are still not seen.

The runner ends Phase 5 with `provisioned yes`. That says the things exist. It does not say that a command from Fabric reaches a turbine, that the agent writes to Teams, or that the twin shows who asked. This page is the one run that shows all of that, in order, with a line to write down at each point.

## Two words, kept apart

| Word | Who says it | It means |
|---|---|---|
| **provisioned** | `python3 tools/deploy.py status`, from the checkpoint | Every step up to the chosen phase is complete: the command path exists and is switched off, the two tables and the function are there, notebooks 12 and 13 are imported and were never run, the agent has its Phase 5b setup |
| **Phase 5 verified end to end** | You, with this page filled in | A command went from Fabric to the edge and came back as a line of the log and as a reading; the agent proposed, a person approved, and the twin showed it; each with its clock time |

Until the sheet at the end of this page is filled in, a deployment is the first and not the second, whatever `status` says.

## Before you start

1. Phases 1 to 4 and Phase 5 are provisioned, and the twin's connection check was read today:

   ```bash
   python3 tools/deploy.py status
   ```

   Its first lines name the deployment it speaks of and the scope, that of the last plan: `up to phase4, with Phase 5`. Expect `provisioned   yes`, and under `demo-ready` one line about Phase 5: `the command path is switched off, as the runner made it`. If the twin's line says its connection check was read more than twelve hours ago, read it again and run the line status prints for it.

   **Then make this terminal the deployment's.** Under `By hand, for this deployment`, status prints one line that begins `export ENV_FILE=`. Copy it and run it, once, in the terminal you use for this page. Every script below is written without anything in front of it, and works on this deployment because of that line. In another terminal, run the line again first. A script that finds no such line goes by the deployment the folder calls current, and says which one that is when the folder holds more than one: read that line before you go on.

2. The simulator is 1.3.0 and has refused nothing yet:

   ```bash
   bash infra/vm.sh ssh bash ./edge/scripts/simctl.sh status
   ```

   The first line names `simulator 1.3.0`, the last one reads `Commands from the cloud: taken for 120 s after they were written. Since this start: 0 refused as too old, 0 repeats ignored`.

3. A KQL queryset on `WindFarmEH` is open, the notebook `13_command_center` is open with its first two code cells run, and the twin is open.

4. A clock. The KQL database, the notebooks and the edge all write UTC; write UTC too.

## Part A: the path alone, on WT-07

About twenty minutes. No agent, nobody approving: this part shows the path and the edge's rules.

**A1. A command sent while the path is switched off.** In the command center, in a new cell:

```python
send("curtail", "WT-07", percent=30, duration="10m", wait=False)
```

It prints the command and `Sent: curtail for WT-07, request …, at … UTC`. Write down the request and the time. Nothing happens at the edge: the data flow is switched off.

This is the command that must not act later. Until simulator 1.3.0 nothing stopped it: a command that waited in the eventstream was taken whenever it arrived, for its full ten minutes from that moment.

**A2. Wait three minutes, then switch the path on.** Three minutes, so that the command of A1 is older than the two minutes the edge takes a command for.

```bash
bash infra/08-create-command-path.sh
```

Write down the time it ends. Then:

```bash
bash infra/08-create-command-path.sh --show
```

shows the data flow `fabric-to-windfarm-control` with the mode `Enabled`.

**A3. What became of the command that waited.** In the queryset, for five minutes, every minute or so:

```kusto
CommandLog(1h)
| where Status == 'refused'
| project Timestamp, TurbineId, Command, Error, RequestedBy, IssuedAt, FabricToEdgeSeconds, RequestId
| order by Timestamp desc
```

One of two things, and either is a pass. Write down which:

| What you see | What it shows |
|---|---|
| A line for WT-07 with the request of A1, `refused`, `Error` beginning `too old: the command was written N s before it arrived` | The data flow delivers what was written while it was switched off, and the edge refused it. `N` is how long it waited |
| No line after five minutes | The data flow did not deliver it. The edge's rule was not needed this time. This is what 27 November looked like, by accident: a command of the agent written about twenty minutes before the path was switched on did not show in the twin's list afterwards. The query of this step was not run then, so it is not yet a finding |

In both cases WT-07 runs free. In the command center:

```python
status("WT-07")
```

shows no limit. If WT-07 is limited, the edge took the command: stop here, release it (`send("release", "WT-07")`), and send me the lines of `history()`.

Which of the two a data flow does is in none of Microsoft's pages I read for this; this step is where it becomes known for your tenant.

**A4. The action's notebook, started as the agent starts it.** On the workstation:

```bash
bash infra/09-remediation-agent.sh --rehearse WT-07
```

It runs notebook 12 as a job with the values of the action: WT-07, 30 percent, two minutes. It prints how long the job waited and ran. This is also the first send of a session, when the notebook installs its two libraries before it sends; the time is written into the command after that.

In the queryset:

```kusto
CommandLog(1h)
| where TurbineId == 'WT-07'
| project Timestamp, Command, Status, Evidence, LimitKw, RequestedBy, IssuedAt, ConfirmedAt, EndedAt, EndedBy, FabricToEdgeSeconds, EdgeToTelemetrySeconds, RequestId
| order by Timestamp desc
```

| When | Expect | Write down |
|---|---|---|
| Within a minute of the job's send | A line `curtail`, `in force`, `Evidence` = `changed`, `LimitKw` 1260, `RequestedBy` = `rehearsal of the agent's action (…)` | `RequestId`, `IssuedAt`, `Timestamp`, `FabricToEdgeSeconds`, `EdgeToTelemetrySeconds` |
| The same minute, in the twin, on WT-07 | The card **Limited: 1,260 kW · 30 % of rated**, with who asked, since, ends, and `Confirmed by the telemetry N s after the edge took the command`. No line about an approval: the rehearsal is not the agent | The time the card appeared |
| Two minutes after the command | The line reads `ended`, `EndedBy` = `its time`. The card is gone; the **Commands** tab says `ended by its time` | The time the card went |

If the line reads `refused` with `too old`, the way from the notebook to the edge took more than two minutes. `FabricToEdgeSeconds` says how long. Send me the line; the limit is `CONTROL_MAX_AGE_S` in `edge/k8s/simulator.yaml`.

**A5. The action's size, without sending.** Notebook 12 is the agent's: its values are left alone. The command center carries the same code, so the check that notebook 12 makes can be called there. In a new cell:

```python
within_action(from_parameters("curtail", "WT-07", percent=10, duration="10m"))
```

The cell fails with `percent is 10; this notebook limits a turbine to 20 percent or more`, and nothing was sent. With `percent=30, duration="5h"` it fails with `for at most 4 hours`. That notebook 12 makes this check before it sends, in the cell no caller can change, is held by a test of the repository; this step shows that the check in your workspace is the one of version 3.0.3 or later.

## Part B: the agent proposes, a person approves, on WT-03

About forty-five minutes of attention, and the hour of the limit after it. The wind and the fault are those of the Phase 5b guide, [step 6](13-deployment-guide-phase5b.md#step-6-show-it), which says why 13 m/s.

**B1. The agent is as Phase 5b set it up, and started.**

```bash
bash infra/09-remediation-agent.sh --show
```

It names the action `Curtail turbine` on notebook `12_send_edge_command` with its four parameters, and says that the agent is started. In the agent's instructions, number 6 ends with `the text 'operations agent WindFarmGearboxWatch' as 'requested_by'`.

**B2. The wind.**

```bash
bash infra/vm.sh ssh bash ./edge/scripts/simctl.sh wind --mean 13 --duration 90m
```

Write down the time. Have the twin open on WT-03.

**B3. Ten minutes later, the fault.**

```bash
bash infra/vm.sh ssh bash ./edge/scripts/inject-anomaly.sh WT-03 gearbox_degradation 0.2 60m
```

Write down the time: every later time on this page is counted from it.

**B4 to B9. What happens then, and what to write down.**

| Step | When | What happens | Where | Write down |
|---|---|---|---|---|
| B4 | 3 to 4 minutes after the fault | The vibration of WT-03 crosses 4.0 mm/s | Twin: the halo of WT-03 turns amber. Block 3 of `fabric/kql/06-remediation-readiness.kql` | The time |
| B5 | Some minutes later; how many is the agent's, and not known | The agent's message arrives | Teams | The time. The first lines of the message, with the cost. The four values of the proposed action as Teams shows them |
| B6 | When you decide | You approve | Teams | The time, and **who approved**. It is written here because the command will not carry it |
| B7 | Three to five minutes later. On 27 November one job of the agent took 3 min 28 s from its start to `Succeeded`; how long the agent takes before it starts the job is not known | Notebook 12 runs as a job and sends. Do not approve a second time while you wait: a second approval is a second command | The notebook's **Recent runs**: one row, `In progress`, then `Succeeded`. The run's output ends with `Sent: curtail for WT-03, request …, at … UTC` | When the run started and ended; the request; the time in that line |
| B8 | Seconds later | The edge takes the command | The query below: `Timestamp`, `Status`, `RequestedBy` = `operations agent WindFarmGearboxWatch` | `Timestamp`, `FabricToEdgeSeconds` |
| B9 | One round of telemetry later | WT-03 reports the limit | The same line: `in force`, `Evidence` = `changed`. Twin: the ring turns blue, and the card reads as below | `ConfirmedAt`, `EdgeToTelemetrySeconds`, the time the card appeared |

```kusto
CommandLog(2h)
| where TurbineId == 'WT-03'
| project Timestamp, Command, Status, Evidence, LimitKw, RequestedBy, IssuedAt, ConfirmedAt, EndedAt, EndedBy, EndsAt, FabricToEdgeSeconds, EdgeToTelemetrySeconds, RequestId
| order by Timestamp desc
```

The card on WT-03, line by line:

```text
Limited: 1,260 kW · 30 % of rated
Asked by operations agent WindFarmGearboxWatch
Approval: recorded in Teams and in the agent's activity, not in this record
Since HH:MM · ends HH:MM, in 59 min
Confirmed by the telemetry N s after the edge took the command
```

**If the state reads `Derated` and the line says `already so`.** With the fault of B3, severity 0.2, the turbine's own controller only warns, and the limit is what holds the turbine down: the state reads `Curtailed`, the evidence `changed`. With a stronger fault the controller derates the turbine itself before the agent's command arrives. That is what 27 November showed, on WT-07 with a fault of severity 0.8: the controller had the turbine at 30 percent for a critical gearbox vibration, the agent's limit of 30 percent arrived, the line read `in force`, `Evidence` = `already so`, and the state stayed `Derated`. The limit holds all the same. The card says so since version 3.0.4, and the state turns `Curtailed` once the alarm has cleared and five minutes have passed, if the limit still holds.

**B10. Where the approval is recorded.** Open the agent, **View activity**. Write down what it shows for this proposal: whether it names the person who approved, and the time. Microsoft's page says the activity records the recommendations the agent made and the responses it received; whether the approver's name is among them it does not say. What you see here settles it.

**B11. The end of the limit, sixty minutes after B8.**

| Expect | Where | Write down |
|---|---|---|
| The card on WT-03 is gone, the ring is no longer blue | Twin | The time |
| `ended by its time` | Twin, the **Commands** tab | |
| `ended`, `EndedBy` = `its time`, `EndedAt` = `EndsAt` | The query above | `EndedAt` |

The fault ends by itself an hour after B3 and the wind returns to the site's weather after its ninety minutes.

**B12. What the edge counted.**

```bash
bash infra/vm.sh ssh bash ./edge/scripts/simctl.sh status
```

Write down the last line. `repeats ignored` above zero means the path delivered a command twice and the edge applied it once: worth knowing, and no fault.

## Part C: how you leave it

The command path is switched on now. A command from Fabric reaches the simulator for as long as it stays on. To switch it off again:

```bash
COMMAND_DATAFLOW_MODE=Disabled bash infra/08-create-command-path.sh
```

Whatever is sent while it is off is refused as too old if the path is switched on more than two minutes later. Part A showed whether it arrives at all.

Then the runner's word on the whole deployment:

```bash
python3 tools/deploy.py status
```

## The sheet

Fill in what you saw. With it, Phase 5 is verified end to end for this deployment; send it to me and it goes into the repository's record with its date.

| | Value | Clock (UTC) |
|---|---|---|
| Deployment suffix, repository version (`cat VERSION`) | | |
| The twin's build (the three `build` lines of its connection check) | | |
| Simulator version, and the last line of its status before Part A | | |
| A1: the command sent with the path off: request | | |
| A2: the path switched on | | |
| A3: `refused, too old` with N seconds, or no line after five minutes | | |
| A3: WT-07 not limited | yes / no | |
| A4: the rehearsal's seconds (waited, ran) | | |
| A4: request, `FabricToEdgeSeconds`, `EdgeToTelemetrySeconds` | | |
| A4: the card appeared; the card went | | |
| A5: the check refused 10 percent, and five hours | yes / no | |
| B2: wind set | | |
| B3: fault started | | |
| B4: vibration crossed 4 mm/s | | |
| B5: the message arrived; its first lines; the action's four values | | |
| B6: approved, and by whom | | |
| B7: the job started; the request; the time in `Sent: …` | | |
| B8: the edge took it: `Timestamp`, `FabricToEdgeSeconds` | | |
| B9: `ConfirmedAt`, `Evidence`, `EdgeToTelemetrySeconds`; the card appeared | | |
| B10: what the agent's activity shows of the approval | | |
| B11: the limit ended: `EndedAt`, `EndedBy`; the card went | | |
| B12: the last line of the simulator's status | | |

## What this rehearsal does not show

- **A command that arrives twice.** The command center makes a new identifier for every send, so a second arrival cannot be produced from Fabric on purpose. The edge's rule for it is tested against the simulator; on a tenant it shows only as `repeats ignored` in the simulator's status, when the path happens to deliver twice.
- **A simulator that is started again.** It keeps nothing: every limit and stop ends with it, and it knows no earlier request. After a restart nothing older than two minutes can act.
- **The card for a limit whose time ran out while the edge was silent.** Tested with the function's rules written a second time in Python, and with the page's own tests; not seen in Fabric. (A limit at or above what the controller already holds a turbine to was in this list until 27 November, when it was seen: `in force, already so before`, on WT-07.)
- **Real equipment.** The edge is a simulator, and the runner provisions this path only for one that you confirmed to be isolated.
