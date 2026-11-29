# The first deployment in a subscription and a tenant that have never held the demo

**Status.** Written on 27 November 2026, and carried out once that day, with version 3.0.3: a deployment from nothing, Phases 1 to 4 and the provisioning of Phase 5, in a subscription that had held the demo before, on a capacity that existed. The record of that run is in [validation-log.md](validation-log.md#the-first-deployment-on-a-tenant-27-november-2026), and this page was rewritten after it for version 3.0.4, around one rule: **the runner ends what it prints with the line to run next; copy that line.** What a subscription and a tenant that were never used add is still tested against stand-ins only, and is marked **not seen** below. [00-quick-start.md](00-quick-start.md) is this page on one screen.

The runner changes nothing until you approve a plan. `preflight` and `plan` only read, and write one small record on this computer.

## What you need

| | |
|---|---|
| An Azure subscription | You are Owner, or Contributor and User Access Administrator: the runner makes a resource group and gives the VM's identity two roles on that group. It reads your roles first and says when they do not reach; it never widens its own access |
| A Fabric tenant | You may create workspaces. A Fabric administrator is at hand for a few tenant settings, which the runner can neither read nor change. In a new tenant that is you |
| A Fabric capacity, or none | An F SKU, a trial, or a P SKU with Fabric enabled, that you may create workspaces on; for the agents of Phase 3 a paid one. Or none: the runner makes an F16 in the demo's own resource group when you choose that and approve it. It costs money for as long as it runs, and the runner never pauses, resizes or deletes it |
| Microsoft Teams | Only for the operations agent of Phase 3, which writes to the person who created it |
| A workstation with `bash` | Ubuntu on WSL 2 and Azure Cloud Shell are what the scripts have run on. The Azure CLI with the extension `azure-iot-ops`, Python 3.10 or newer, `ssh`; for the twin of Phase 4, Node.js 22 |

The line of the workstation matters once. Azure IoT Operations is installed with answers of several megabytes, and on one workstation WSL received them at a few kilobytes a second while Windows on the same machine had megabytes. The runner tests the line before that step and, when it is too slow, stops with the one script to run from Azure Cloud Shell.

## Step 1: A folder of its own, and a sign-in

Unpack the archive into a folder of its own. Not over the folder of an earlier repository: this one does not work in a folder that holds a deployment another repository made, and says so.

```bash
python3 -m zipfile -e fabric-windfarm-digital-twin-v3.zip . && cd fabric-windfarm-digital-twin-v3
```

Sign in as yourself. A service principal is refused, because several steps accept a person only.

```bash
az login
```

With several tenants, `az login --tenant TENANT`. A deployment belongs to the subscription the Azure CLI is on when the deployment is started, or to the one you name with `--subscription ID`; from then on every call names that subscription itself.

## Step 2: See what is missing

```bash
python3 tools/deploy.py preflight
```

It starts the record of a deployment, with three random characters that every name will end in, and looks. Nothing is changed in Azure or Fabric. On a subscription and a tenant that were never used, expect these blocks, each with the line to act on:

| Block | What it says | What you do |
|---|---|---|
| `pre.extensions` | The Azure CLI extension `azure-iot-ops` is not installed | `az extension add --name azure-iot-ops --yes` |
| `pre.rights` | Your roles on the subscription do not reach | Have the roles above assigned. The runner asks for nothing wider |
| `pre.providers` | Which resource providers are not registered, and one line that registers them in the deployment's subscription | Paste the line. Registration takes minutes; until it is through, the block says which ones Azure is still registering, with nothing to run. **Not seen** |
| `pre.custom_locations` | The Custom Locations service has no identity in the tenant yet | Nothing of its own: register the providers. Afterwards the runner reads the identity itself. **Not seen** |
| `pre.region` | No Azure region is chosen for the edge; the regions Azure IoT Operations supports | Choose one, in the next step. The runner chooses no geography |
| `pre.quota` | The vCPU quota of the region or of the VM's size family has no room for 8 vCPUs | Ask for quota in the Azure portal, or put a size of another family first with `--vm-size` |
| `pre.capacity` | No capacity is named; the ones Fabric lists for you, or none | Name one, or have one made, in the next step |
| `phase1.tenant_settings` | Two tenant settings a Fabric administrator checks: service principals can use Fabric APIs, and users can create Fabric items | Check them in the admin portal. You confirm this with the apply |

Run it again whenever you want to see what is left. What it could not read it shows as `NOT CHECKED`, never as done.

## Step 3: The plan

Preflight ends with the plan line, with the deployment in it. Run that line. In a terminal the plan asks what it cannot settle by itself, and lists the candidates for each:

- **The Azure region of the edge.** It lists the regions Azure IoT Operations supports. The runner chooses no geography.
- **The Fabric capacity**, when more than one can hold the demo. One usable capacity with no other in sight is taken, and the plan says so.

Without a terminal, or to have it all in one line, the choices are options of `plan`: `--edge-region`, `--capacity` with the ID or the name of a capacity, or `--new-capacity --capacity-region --approve-capacity-creation` to have an F16 made for this deployment. A capacity that is made costs money for as long as it runs. For its region the runner goes by a dated copy of Microsoft's table of what Fabric offers where, and says when a region lacks something the demo uses, such as the operations agent. `--save-profile` in the plan line keeps the region, an existing capacity, the VM sizes, the hour of the daily shutdown and the SSH range for the next deployments in this subscription; without it nothing is kept for them.

Read the plan before you approve it:

- **The target**: tenant, subscription, the resource group and the workspace that will be made, the capacity with its SKU, and for a capacity to be made, who administers it and that it costs money while it runs.
- **Every step**, in order, with what it changes and what it rests on.
- **The last lines**: the plan's identifier, the apply line, and the apply line once more with `--confirm phase1.tenant_settings` at its end.

## Step 4: Apply

Run the second of the two lines the plan ended with, once a Fabric administrator has checked the tenant settings the plan names. The confirmation at its end is your word for that.

It makes the resource group, the capacity if you chose one, the VM with K3s, the Azure Arc connection and Azure IoT Operations, the simulator, the workspace with its Eventhouse, Lakehouse, shortcuts and eventstream, the data flow from the edge, the reference tables and the history, and then measures the telemetry in the Eventhouse and the tables in the Lakehouse. It looks before every step, makes nothing twice, and says at the end whether the deployment is provisioned, blocked, or demo-ready.

**It will stop, and it ends each stop with the line to run next.** Copy that line; do not put one together.

| It ended with | Do | Then |
|---|---|---|
| exit code 3, `blocked` | what the block says | the line the apply ended with. For a step that is a statement of yours, that line has the `--confirm` in it |
| exit code 4, `waiting` | nothing | the line the apply ended with, a few minutes later |
| exit code 1, `FAILED` | repair what the last lines name | the line the apply ended with |
| `REFUSED` | read what differs | the plan line the refusal ends with, then the apply line of that plan |

What the run of 27 November met in Phase 1, and what the runner does about each since version 3.0.4:

| Met | Now |
|---|---|
| A script for the VM got no answer from Azure in five minutes, and the apply ended | The runner sends such a script again, four tries, a minute and a half apart, and says so while it waits |
| The Lakehouse gate asked for a row in `AlarmEvents`, which a site without a fault does not have | `AlarmEvents` has to be readable and may be empty. A live table that OneLake has not been given yet is waited for, three runs, five minutes apart |
| The gate notebook, opened in the browser and run by hand to see more, read nothing and kept the runner out | Do not run it by hand. The block of a failed gate says what was found, table by table |
| Fifteen minutes at the end of the Azure IoT Operations script, on one question that hung | One minute; the runner reads the answer itself |
| Port 22 of the VM closed by a policy of the subscription | As before: the runner goes through the VM agent, and never opens the port again by itself |

Two more, from the runs before:

- **The line.** Before the Azure IoT Operations script, the runner tests whether large answers from Azure arrive on this computer, and when they do not, stops with the one script to run from Azure Cloud Shell.
- **The night.** The VM stops itself every day at the hour of `VM_AUTO_SHUTDOWN_UTC` in the deployment's settings, 08:00 UTC unless you change it. With the VM stopped the telemetry gate cannot pass. `python3 tools/deploy.py status` prints the line that starts it, with this deployment's settings in front.

**Measured on 27 November**, one run, one workstation under WSL: the Azure Arc connection about 5 minutes; Azure IoT Operations about 38 minutes, the last 15 of them the question that hung; notebook 02, the history, about 10 minutes. These are three clock readings, not a promise for another line or another day.

## Step 5: Phases 2 to 4

The apply that ends Phase 1 prints the plan line for Phases 2 to 4 twice: plain, and with `--allow-preview data-agent-sdk --allow-preview operations-agent`. Run one of them, read the plan, run its apply line.

Each `--allow-preview` lets the runner use one preview. With the first it runs the notebook that builds the data agent with a pre-release SDK; without it that notebook is yours. With the second it reads the definition of the operations agent you make, and says whether the agent has a playbook and is started; without it, all it sees is that an item of the name exists. A third, `--allow-preview ontology`, has the runner build the ontology with notebook 11; the data agent runs without it.

What stays yours in any case, each named by the plan with its steps, and each ending with the line to run when it is done:

| Step | What you do |
|---|---|
| `phase3.tenant_settings` | A Fabric administrator checks the settings for data agents and Copilot, for operations agents, and for the ontology where the tenant shows them |
| The operations agent (`p3.operations_agent_item` and `p3.operations_agent` with the second preview, `p3.operations_agent` without) | In the portal, all of it: create the agent, paste its instructions, add the KQL database, generate the playbook and read its rules, install the Teams app, start the agent. About ten minutes. The runner creates no agent: Fabric refused the one request Microsoft describes for it on 27 November 2026 |
| `phase4.tenant_settings` | The tenant setting Fabric Apps |
| The sign-in of the app's tool | Once on this computer, in the deployment's app folder; the block prints the line |
| The twin's connection check | Open the twin, select the badge, read the age of the newest reading on the Eventhouse route, and run the line the apply printed for it with that number in the place of the word `SECONDS`. Only the deployed app can say whether it reaches its data. A `FAIL` in a line of the Lakehouse route does not matter while the Eventhouse route passes: the check says so under its lines |
| The agent's message | When it has arrived in Teams, the line the apply printed that ends with `--confirm p3.agent_message` |

## Step 6: Phase 5, if you want it

Phase 5 lets a person approve a curtailment that reaches the simulator on the edge. It is off unless you ask for it. The apply that ends Phase 4 prints its plan line, which is the plan line of step 5 with `--enable-phase5-isolated-simulator` at its end.

**Leave the operations agent as it is, started, until the apply of that plan stops at `p5b.agent`.** That apply imports the notebook the agent's new action needs; an agent stopped before it makes the plan show `DRIFT`, and the apply never gets there. At `p5b.agent` the block prints the change, which is yours and is made in the portal: the Phase 5b instructions, the action, a new playbook, the start. In the action, choose this deployment's workspace before the notebook.

The first apply of that plan stops at `p5a.isolation`: your statement that nothing but this demo's simulator listens on the edge's broker. It ends with the line that carries your `--confirm p5a.isolation`.

The runner provisions the command path switched off and imports the notebooks. It never runs them, never sends a command, never switches the path on and never changes an operations agent that exists. Those are yours, and one page takes you through all of them in order, with a sheet for the clock times: [17-phase5-rehearsal.md](17-phase5-rehearsal.md). `provisioned yes` says that Phase 5 exists; that page filled in says that it works. **Nothing the agent proposes reaches a turbine while the path is off**, and neither Teams nor the notebook's run says so. The guides behind it are [12-deployment-guide-phase5a.md](12-deployment-guide-phase5a.md), [13-deployment-guide-phase5b.md](13-deployment-guide-phase5b.md) and [14-deployment-guide-phase5c.md](14-deployment-guide-phase5c.md).

## The next deployment

In the same subscription, with the profile you saved:

```bash
python3 tools/deploy.py plan --new --approve-role-changes
```

`--new` starts a deployment's record at once and makes it the current one of the folder, before anything is applied. Do not try the line out beside a deployment you are working on: on 27 November that left a second record, which held nothing, as the one scripts started by hand would have worked on. A record that made nothing is forgotten by removing its folder, which `status` names.

It gets names of its own, a resource group and a workspace of its own, and takes from the profile what you saved there. A capacity that an earlier deployment of the demo made is never taken by itself, because it goes when that deployment's resource group is removed: name it with `--capacity ID` to share it, or have one made. In another subscription or tenant there is no profile, and the first plan is that of step 3.

## Removing a deployment

```bash
bash infra/99-cleanup.sh --deployment SUFFIX
```

`SUFFIX` stands for the three characters of the deployment, which every line the runner prints has after `--deployment`. Without a further option the script shows what exists and what it would remove, and changes nothing. `--all` removes the Fabric items and then the resource group with everything in it, a capacity the deployment made included; a capacity that existed before is left as it is. The app registration for the twin's live route is in Microsoft Entra ID, outside both, and `--all` leaves it: the preview shows it, and the last lines name it. To remove it too, name it:

```bash
bash infra/99-cleanup.sh --deployment SUFFIX --entra-principal
```

That deletes the one registration named `windfarm-twin-eventhouse-reader-SUFFIX`, after you typed its name, and nothing else. It refuses when the Azure CLI is in another tenant than the deployment's, and deletes nothing in the directory when two registrations share the name. The runner itself deletes nothing.

## What to keep from a first run

The outputs of `preflight`, of the plan, and of every apply that stopped, as they were printed. They hold no token and no key. With them, a stop that this guide does not describe can be read; without them it can only be guessed at. [15-deployment-runner.md](15-deployment-runner.md) lists, under "Unproven on a tenant", what a run can still be the first to show.
