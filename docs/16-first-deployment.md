# The first deployment in a subscription and a tenant that have never held the demo

**Status.** Written on 27 November 2026, with this repository. Nothing of this guide has been carried out in this form. The runner it uses deployed Phases 1 to 4 on a tenant with the repository before this one, in a subscription whose resource providers were registered and with a Fabric capacity that existed ([06-lineage.md](06-lineage.md)). What a subscription and a tenant that were never used add to that is tested against stand-ins only, and is marked **not seen** below.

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

With a capacity that exists:

```bash
python3 tools/deploy.py plan --edge-region REGION --capacity ID --approve-role-changes --save-profile
```

With a capacity made for this deployment:

```bash
python3 tools/deploy.py plan --edge-region REGION --new-capacity --capacity-region REGION --approve-capacity-creation --approve-role-changes --save-profile
```

`REGION` is an Azure region as Azure writes it, `westus2` for instance. For the capacity's region the runner goes by a dated copy of Microsoft's table of what Fabric offers where, and says when a region lacks something the demo uses, such as the operations agent. `--save-profile` keeps the region, an existing capacity, the VM sizes, the hour of the daily shutdown and the SSH range for the next deployments in this subscription; without it nothing is kept for them.

Read the plan before you approve it:

- **The target**: tenant, subscription, the resource group and the workspace that will be made, the capacity with its SKU, and for a capacity to be made, who administers it and that it costs money while it runs.
- **Every step**, in order, with what it changes and what it rests on.
- **The last lines**: the plan's identifier and the apply line, which names the deployment and carries the approvals you gave.

## Step 4: Apply

Run the line the plan printed, and add the confirmation of the tenant settings to it:

```bash
python3 tools/deploy.py apply --deployment SUFFIX --approve PLAN --approve-role-changes --confirm phase1.tenant_settings
```

It makes the resource group, the capacity if you chose one, the VM with K3s, the Azure Arc connection and Azure IoT Operations, the simulator, the workspace with its Eventhouse, Lakehouse, shortcuts and eventstream, the data flow from the edge, the reference tables and the history, and then measures the telemetry in the Eventhouse. It looks before every step, makes nothing twice, and says at the end whether the deployment is provisioned, blocked, or demo-ready.

It will stop. Whatever stopped it, the way on is the same line again:

| It ended with | Do | Then |
|---|---|---|
| exit code 3, `blocked`, a step of yours | what the block says | the same line, with the `--confirm STEP` it names where there is one |
| exit code 4, `waiting` | nothing | the same line, later |
| exit code 1, `FAILED` | fix what the last lines name | the same line |
| `REFUSED … What differs: …` | read what differs; if you meant the change, make the plan again and apply that | |

Three stops of the first run on a tenant, which the runner now meets by itself or explains:

- **The line.** Before the Azure IoT Operations script, the test described above.
- **SSH.** A policy of the subscription may close port 22 some hours after the VM is made. The runner then goes through the VM agent, and never opens the port again by itself.
- **The night.** The VM stops itself every day at the hour of `VM_AUTO_SHUTDOWN_UTC` in the deployment's settings, 08:00 UTC unless you change it. With the VM stopped the telemetry gate cannot pass. Start it with:

```bash
ENV_FILE=.deploy/SUFFIX/demo.env bash infra/vm.sh start
```

## Step 5: Phases 2 to 4

```bash
python3 tools/deploy.py plan --deployment SUFFIX --up-to phase4 --approve-role-changes --allow-preview data-agent-sdk --allow-preview operations-agent
```

and the apply line it prints. Each `--allow-preview` lets the runner use one preview: the pre-release SDK that builds the data agent, and the creation of the operations agent with its instructions and data source. Without them those two are your steps, from [09-deployment-guide-phase3.md](09-deployment-guide-phase3.md). A third, `--allow-preview ontology`, has the runner build the ontology with notebook 11; the data agent runs without it.

What stays yours in any case, each named by the plan with its steps:

| Step | What you do |
|---|---|
| `phase3.tenant_settings` | A Fabric administrator checks the settings for data agents and Copilot, for operations agents, and for the ontology where the tenant shows them |
| `p3.operations_agent` | Generate the agent's playbook in the portal and read its rules, install the Teams app, start the agent. Fabric publishes no way to write a playbook |
| `phase4.tenant_settings` | The tenant setting Fabric Apps |
| The sign-in of the app's tool | Once on this computer, in the deployment's app folder; the block prints the line |
| `--app-check` | Open the twin, read its connection check, and give the runner the build, the route and the age it shows. Only the deployed app can say whether it reaches its data |
| `--confirm p3.agent_message` | When the agent's message has arrived in Teams |

## Step 6: Phase 5, if you want it

Phase 5 lets a person approve a curtailment that reaches the simulator on the edge. It is off unless you ask for it:

```bash
python3 tools/deploy.py plan --deployment SUFFIX --up-to phase4 --approve-role-changes --allow-preview data-agent-sdk --allow-preview operations-agent --enable-phase5-isolated-simulator
```

The apply wants `--confirm p5a.isolation`: your statement that nothing but this demo's simulator listens on the edge's broker. The runner provisions the command path switched off and imports the notebooks. It never runs them, never sends a command, never switches the path on and never changes an operations agent that exists. Those are yours, and one page takes you through all of them in order, with a sheet for the clock times: [17-phase5-rehearsal.md](17-phase5-rehearsal.md). `provisioned yes` says that Phase 5 exists; that page filled in says that it works. The guides behind it are [12-deployment-guide-phase5a.md](12-deployment-guide-phase5a.md), [13-deployment-guide-phase5b.md](13-deployment-guide-phase5b.md) and [14-deployment-guide-phase5c.md](14-deployment-guide-phase5c.md).

## The next deployment

In the same subscription, with the profile you saved:

```bash
python3 tools/deploy.py plan --new --approve-role-changes
```

It gets names of its own, a resource group and a workspace of its own, and takes from the profile what you saved there. A capacity that an earlier deployment of the demo made is never taken by itself, because it goes when that deployment's resource group is removed: name it with `--capacity ID` to share it, or have one made. In another subscription or tenant there is no profile, and the first plan is that of step 3.

## Removing a deployment

```bash
bash infra/99-cleanup.sh --deployment SUFFIX
```

Without a further option it shows what exists and what it would remove, and changes nothing. `--all` removes the Fabric items and then the resource group with everything in it, a capacity the deployment made included; a capacity that existed before is left as it is. The app registration for the twin's live route is in Microsoft Entra ID, outside both, and `--all` leaves it: the preview shows it, and the last lines name it. To remove it too, name it:

```bash
bash infra/99-cleanup.sh --deployment SUFFIX --entra-principal
```

That deletes the one registration named `windfarm-twin-eventhouse-reader-SUFFIX`, after you typed its name, and nothing else. It refuses when the Azure CLI is in another tenant than the deployment's, and deletes nothing in the directory when two registrations share the name. The runner itself deletes nothing.

## What to keep from a first run

The outputs of `preflight`, of the plan, and of every apply that stopped, as they were printed. They hold no token and no key. With them, a stop that this guide does not describe can be read; without them it can only be guessed at. [15-deployment-runner.md](15-deployment-runner.md) lists, under "Unproven on a tenant", what a run can still be the first to show.
