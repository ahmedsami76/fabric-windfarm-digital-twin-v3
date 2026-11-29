# Quick start

The short way through a deployment with the runner, `tools/deploy.py`. [16-first-deployment.md](16-first-deployment.md) describes every step in full; this page is the order.

**The rule: whatever the runner prints ends with the line to run next. Copy that line and run it as it stands.**

- A preflight ends with the plan line.
- A plan ends with its apply line.
- An apply that stops ends with the line that goes on.
- An apply that finishes ends with the plan of what comes after it.

Nothing has to be put together from two lines, and nothing in those lines stands for something else. The one exception is named where it comes: the word `SECONDS`, in step 6.

Each command is one line. Run one at a time, in the folder of the repository.

## The steps

**1. Sign in**, as yourself.

```bash
az login
```

**2. See what is missing.**

```bash
python3 tools/deploy.py preflight
```

This starts the deployment's record on this computer, gives the deployment its three characters, and changes nothing in Azure or Fabric. Do what it lists as blocked and run it again, until it says `nothing stands in the way`. Its last lines are the plan line.

**3. Plan.** Run the plan line preflight ended with. In a terminal it asks what it cannot settle by itself: the Azure region of the edge, and the Fabric capacity when more than one can hold the demo. Then it prints the plan: every step, what the runner will change, and what is yours. Nothing is changed yet.

**4. Apply.** The plan ends with two lines. The first is the apply. The second is the same apply with `--confirm phase1.tenant_settings` at its end: your word that a Fabric administrator has checked the tenant settings the plan names. Run the second one when that is done.

**5. Go on.** The apply runs until something is yours, says what, and ends with the line that goes on. When Phase 1 stands it ends with the plan line for Phases 2 to 4; when those stand, with the plan line for Phase 5, which is off unless you ask for it. Copy, run, read, copy.

What will be yours on the way, each with its steps printed when the apply gets there:

| | What it is |
|---|---|
| Tenant settings of Phases 3 and 4 | A statement: an administrator has checked them |
| The operations agent | Made in the portal, with its playbook and its start. About ten minutes |
| The sign-in of the app's tool | Once, `npx rayfin login`, when the apply says so |
| Phase 5: `p5a.isolation` | A statement: nothing but this demo's simulator listens on the edge |
| Phase 5: the agent's new setup | In the portal, **after** the apply has stopped at `p5b.agent`. Leave the agent as it is until then |

**6. Demo-ready.** `provisioned` says the things exist. `demo-ready` needs two things only you can give, and the apply that ends with `provisioned yes` prints a whole line for each:

- **The twin's connection check.** Open the app, select the badge at the top right, and read the age of the newest reading on the Eventhouse route. Run the printed line with that number in the place of the word `SECONDS`.
- **The agent's message.** When you have seen the operations agent's message in Teams, run the printed line that ends with `--confirm p3.agent_message`.

**7. Where it stands**, at any time.

```bash
python3 tools/deploy.py status
```

It speaks of what the last plan covered, lists the scripts for the VM with this deployment's values in them, and ends with the line to run next.

## When it stops

| It says | Do |
|---|---|
| `blocked` | What the block says. Then the line the apply ended with |
| `waiting` | Nothing. The line the apply ended with, a few minutes later |
| `FAILED` | Repair what the last lines name. Then the line the apply ended with |
| `REFUSED` | The apply was not the line a plan printed, or something changed since that plan. Run the plan line the refusal ends with, read the plan, run its apply line |

The runner waits by itself where waiting helps: for a table the Eventhouse has not written to OneLake yet, for a SQL endpoint that is behind, and for a script on the edge that got no answer from Azure. It says so while it waits. What it stops at is what a person has to look at.

Two things not to do, both learned on 27 November 2026:

- **Do not open the notebook `90_deployment_gate` and run it by hand.** By hand it reads nothing, and its open session keeps the runner from starting it.
- **Do not add an option to an apply line.** An approval or an option is part of the plan: make the plan with it, and run the line that plan prints. `--confirm` and `--app-check` are the two that go with an apply, and the runner prints the line for each.

## After an update of the repository

Copy the changed files over the folder, then run `python3 tools/deploy.py status`. A change to the runner voids the plan that was approved before it: the apply line that status prints is refused, and the refusal ends with the plan line to run. That plan shows what the update changes as `DRIFT`; a new build of the twin is deployed by its apply.

## Scripts by hand

Every script line the runner prints carries the deployment's settings in front of it, `ENV_FILE=.deploy/…/demo.env`, so that it works on this deployment and on no other one of the folder. Copy such lines whole. `status` lists the ones for the VM: its state, stop, start.

Stop the VM between sessions to end its compute cost; everything else stays as it is. It also stops by itself every day at 08:00 UTC.

A line typed from a guide has no settings in front. The script then works on the deployment the folder calls current, and says which one that is when the folder holds more than one.

## At the end

`bash infra/99-cleanup.sh --deployment` followed by the deployment's three characters shows what exists and what a clean-up would remove, and removes nothing. With `--all` after it, the same line removes the deployment, after a question. The runner removes nothing, ever.

A deployment that was planned and never applied is a record on this computer only. `status` says so and names the folder to remove.
