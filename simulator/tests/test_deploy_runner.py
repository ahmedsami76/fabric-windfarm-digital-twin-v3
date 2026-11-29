"""tools/deploy.py against a pretend Azure and Fabric (deploy_fakes.py).

What these tests can show: what the runner does with the answers it gets. Refusing a wrong target, resuming,
never making a thing twice, handing over what has no API, keeping secrets out of its output. What they cannot
show: that Azure and Fabric answer as the stand-ins do. docs/15-deployment-runner.md keeps the two apart.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy_fakes import APP_KINDS, CONNECTION, KEY, FakeAz, FakeFabric, FakeKusto, FakeOneLake, FakeShell, World  # noqa: E402
from deployer import cli, core, deployments, names, ready, steps, steps_later  # noqa: E402
from deployer.cloud import CloudError, run_notebook  # noqa: E402

ROLES, SETTINGS = "--approve-role-changes", "phase1.tenant_settings"


class Bench:
    """One copy of the repository's files, one pretend cloud, and the runner between them."""

    def __init__(self, folder: Path):
        self.root, self.world, self.now, self.kusto = folder, World(), [0.0], None
        self.wall = [1795600000.0]
        for part in ("fabric/kql", "fabric/notebooks", "fabric/operations-agent", "app/overlay/packages/functions/src"):
            shutil.copytree(ROOT / part, folder / part)
        (folder / "config").mkdir()
        shutil.copy(ROOT / "config" / "demo.env.example", folder / "config" / "demo.env.example")

    def adapters(self, redact):
        self.kusto = FakeKusto(self.world)

        def sleep(seconds):
            self.now[0] += seconds
        az = FakeAz(self.world, redact)
        az.token("https://api.fabric.microsoft.com")            # as the real adapters do before their first call
        return {"az": az, "fabric": FakeFabric(self.world), "kusto": self.kusto,
                "shell": FakeShell(self.world, self.root, redact), "onelake": FakeOneLake(self.world),
                "clock": lambda: self.now[0], "sleep": sleep, "wall": lambda: self.wall[0],
                "ask": self.answer if self.answers is not None else None}

    answers: list | None = None     # None: nobody at the terminal. A list: what a person types, question after question

    def answer(self, prompt: str) -> str:
        """A person at the terminal: the question is shown, the next scripted answer is typed."""
        assert self.answers, f"the runner asked a question the test did not expect: {prompt}"
        typed = self.answers.pop(0)
        if typed in (EOFError, KeyboardInterrupt):
            raise typed
        self.out.write(f"{prompt}{typed}\n")
        return typed

    profile = True      # a profile for the pretend subscription: the region of the edge, as a person saved it once

    def run(self, *argv, answers=None, as_typed=False) -> tuple[int, str]:
        """One command. Unless as_typed, an apply is given the current deployment by name, as the line a plan prints has
        it; and a run with nobody at the terminal finds the profile a person saved for the subscription."""
        self.out, self.answers = io.StringIO(), (list(answers) if answers is not None else None)
        argv = list(argv)
        if not as_typed and argv[0] == "apply" and "--deployment" not in argv and self.suffix:
            argv += ["--deployment", self.suffix]
        saved = self.root / ".deploy" / "profiles" / "sub-1111.json"
        if self.profile and answers is None and argv[0] in ("plan", "preflight") and not saved.exists():
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_text(json.dumps({"repository": names.REPOSITORY, "tenant_id": "tenant-aaaa", "subscription_id": "sub-1111", "values": {"LOCATION": "southcentralus"}}))
        code = cli.main(argv, out=self.out, root=self.root, adapters=self.adapters)
        assert not self.answers, f"answers the runner never asked for: {self.answers}"
        self.last, self.answers = self.out.getvalue(), None
        return code, self.last

    def plan(self, *options) -> str:
        code, text = self.run("plan", *options)
        assert code == 0, text
        return re.search(r"^Plan (\w+)$", text, re.M)[1]

    def apply(self, *options, confirm=()) -> tuple[int, str]:
        digest = self.plan(*options)
        extra = [item for step in confirm for item in ("--confirm", step)]
        return self.run("apply", "--approve", digest, *options, *extra)

    @property
    def suffix(self) -> str:
        """The deployment commands work on now."""
        return deployments.current(self.root)

    @property
    def env(self) -> Path:
        return deployments.env_of(self.root, self.suffix)

    @property
    def cfg(self) -> dict:
        return names.read_env(self.env)

    @property
    def state(self) -> dict:
        return json.loads((self.root / ".deploy" / self.suffix / "state.json").read_text())

    def everything_written(self) -> str:
        """All the runner left behind on disk and said: where a secret would show."""
        texts = [self.last]
        for path in list((self.root / ".deploy").rglob("*")):
            if path.is_file():
                texts.append(path.read_text())
        return "\n".join(texts)


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


@pytest.fixture
def deployed(bench):
    """Phase 1, applied to the end."""
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == 0, text
    return bench


# ------------------------------------------------------------------------------------------ plan and names
def test_the_first_plan_chooses_names_and_changes_nothing(bench):
    code, text = bench.run("plan")
    assert code == 0 and "Nothing was changed in Azure or Fabric" in text
    assert "now: " in text and "now: after " not in text      # what was found is shown where it says why; "after p1.x" says nothing
    cfg, suffix = bench.cfg, bench.cfg["DEPLOYMENT_SUFFIX"]
    assert re.fullmatch(r"[a-z0-9]{3}", suffix)
    assert cfg["RESOURCE_GROUP"] == f"rg-windfarm-edge-{suffix}" and cfg["STORAGE_ACCOUNT_NAME"] == f"sawindfarm{suffix}"
    assert cfg["FABRIC_WORKSPACE_NAME"] == f"WindFarmDigitalTwin-{suffix}" and cfg["VM_NAME"] == f"vm-windfarm-edge-{suffix}"
    assert cfg["SUBSCRIPTION_ID"] == "sub-1111" and cfg["SIM_IMAGE"] == "windfarm-simulator:1.3.0"
    assert bench.world.writes == [] and bench.world.shell_calls == []
    # the target is shown before anything else, and the second plan speaks of the same names
    for word in ("tenant-aaaa", "sub-1111", cfg["RESOURCE_GROUP"], cfg["FABRIC_WORKSPACE_NAME"], "cap-0001"):
        assert word in text
    assert bench.plan() == re.search(r"^Plan (\w+)$", text, re.M)[1]


def test_names_are_three_characters_from_a_small_alphabet_and_differ():
    seen = {names.new_suffix() for _ in range(200)}
    assert len(seen) > 150 and all(names.valid_suffix(suffix) for suffix in seen)
    assert len(names.generated("3x9")["STORAGE_ACCOUNT_NAME"]) <= 24
    with pytest.raises(ValueError):
        names.write_env(Path("/nonexistent"), {"VM_NAME": 'a"; rm -rf ~; "'})


def test_apply_needs_the_approval_of_the_plan_it_would_run(bench):
    digest = bench.plan(ROLES)
    code, text = bench.run("apply", ROLES)
    assert code == core.EXIT_REFUSED and f"--approve {digest}" in text
    code, text = bench.run("apply", "--approve", "0123456789ab", ROLES)
    assert code == core.EXIT_REFUSED and "You approved plan 0123456789ab" in text
    code, text = bench.run("apply", "--approve", digest)        # the same plan without the option it was made with
    assert code == core.EXIT_REFUSED
    assert bench.world.writes == []


# ------------------------------------------------------------------------------------------ the whole of Phase 1
def test_phase_1_runs_to_its_gates_and_says_what_was_measured(deployed):
    world, text = deployed.world, deployed.last
    assert "provisioned   yes: " in text and "demo-ready    yes: Eventhouse, measured now" in text and "Lakehouse tables populated" in text
    assert "688 readings from 12 turbines in the last 5 minutes, the newest 38 s old" in text
    # a site without a fault has raised no alarm: AlarmEvents is read, found empty, and that is no failure (27 November 2026)
    assert "Lakehouse: 20 tables with rows; AlarmEvents readable and empty, as on a site without an alarm; TurbineTelemetry newest 6.5 min old" in text
    gate = next(job for jobs in world.jobs.values() for job in jobs if job["notebook"] == "90_deployment_gate")
    asked = {check["table"]: check for check in json.loads(gate["parameters"]["checks"]["value"])}
    assert asked["AlarmEvents"]["min_rows"] == 0 and asked["TurbineTelemetry"]["min_rows"] == 1 and "TurbineStateChanges" not in asked
    assert all(check["min_rows"] == 1 for table, check in asked.items() if table != "AlarmEvents")
    assert re.fullmatch(r"[0-9a-f]{12}", gate["parameters"]["run"]["value"]) and world.gate_result["run"] == gate["parameters"]["run"]["value"]
    ws = world.workspaces[0]
    assert ws["capacityId"] == "cap-0001" and deployed.cfg["DEPLOYMENT_SUFFIX"] in ws["description"]
    kinds = sorted((entry["type"], entry["displayName"]) for entry in world.items[ws["id"]])
    assert ("Eventhouse", "WindFarmEH") in kinds and ("Lakehouse", "WindFarmLH") in kinds and ("Eventstream", "es-windfarm-edge") in kinds
    assert [name for kind, name in kinds if kind == "Notebook"] == sorted(steps.NOTEBOOKS["phase1"])
    # the destination of the eventstream is the one of Microsoft's article, with the mapping the guide insists on
    destination = world.definition["destinations"][0]
    assert destination["properties"] == {"dataIngestionMode": "DirectIngestion", "workspaceId": ws["id"],
                                         "itemId": world.find(ws["id"], "KQLDatabase", "WindFarmEH")["id"], "tableName": "RawEvents",
                                         "connectionName": f"es-windfarm-raw-{deployed.cfg['DEPLOYMENT_SUFFIX']}",
                                         "mappingRuleName": "RawEvents_mapping"}
    assert len(destination["properties"]["connectionName"]) <= 40
    assert world.definition["sources"] == [{"name": "aio-edge", "type": "CustomEndpoint", "properties": {}}]
    # the settings got the endpoint's two names, and every notebook its Lakehouse
    assert deployed.cfg["EVENTSTREAM_BOOTSTRAP_SERVER"] == "esehabc123.servicebus.windows.net:9093" and deployed.cfg["EVENTSTREAM_TOPIC"] == "esehabc123_eh"
    lakehouse = world.find(ws["id"], "Lakehouse", "WindFarmLH")["id"]
    assert all(e["lakehouse"]["default_lakehouse"] == lakehouse for e in world.items[ws["id"]] if e["type"] == "Notebook")
    # six shortcuts to the KQL database, and none to RawEvents
    assert sorted(s["name"] for s in world.shortcuts[lakehouse]) == sorted(steps.LIVE_TABLES)
    # run: notebooks 01, 02, 03 and the gate, each once. 04 is imported and left for a person
    ran = [w.split()[-1] for w in world.writes if w.startswith("POST job")]
    assert ran == ["01_load_reference_data", "02_generate_history", "03_refresh_forecast", "90_deployment_gate"]


def test_a_second_apply_makes_nothing_twice(deployed):
    before, calls = list(deployed.world.writes), list(deployed.world.shell_calls)
    code, text = deployed.apply(ROLES)
    assert code == 0 and "running " not in text
    assert deployed.world.writes == before and deployed.world.shell_calls == calls
    world = deployed.world
    assert sum(len(jobs) for jobs in world.jobs.values()) == 4
    assert sum(len(entries) for entries in world.schedules.values()) == 1
    assert len(world.role_assignments) == 2 and len(world.access[world.workspaces[0]["id"]]) == 2
    assert len(world.workspaces) == 1 and len(world.groups) == 1


def test_role_changes_wait_for_their_own_approval_and_stay_inside_the_demo(bench):
    code, text = bench.apply(confirm=[SETTINGS])
    assert code == core.EXIT_BLOCKED and "p1.vm_identity_roles" in text and "--approve-role-changes" in text
    assert bench.world.role_assignments == [] and bench.world.vm
    code, text = bench.apply(ROLES)
    assert code == 0
    group = next(iter(bench.world.groups.values()))["id"]
    assert sorted(bench.world.role_assignments) == [                                      # by ID; nothing on the subscription
        ("principal-vm", steps.ROLE_IDS["Kubernetes Cluster - Azure Arc Onboarding"], group), ("principal-vm", steps.ROLE_IDS["Reader"], group)]
    assert bench.world.access[bench.world.workspaces[0]["id"]] == {"principal-vm": "Contributor", "principal-aio": "Contributor"}


def test_the_history_is_generated_once_and_again_only_for_a_new_label(deployed):
    jobs = lambda: [w for w in deployed.world.writes if w == "POST job 02_generate_history"]    # noqa: E731
    assert len(jobs()) == 1
    assert deployed.apply(ROLES, "--regenerate-history", "2026-12-01")[0] == 0 and len(jobs()) == 2
    assert deployed.apply(ROLES, "--regenerate-history", "2026-12-01")[0] == 0 and len(jobs()) == 2
    assert deployed.apply(ROLES)[0] == 0 and len(jobs()) == 2


def test_the_schedule_starts_in_the_future_so_that_fabric_does_not_run_the_job_at_once(deployed):
    schedule = next(iter(deployed.world.schedules.values()))[0]["configuration"]
    assert schedule["type"] == "Daily" and schedule["times"] == ["05:00"] and schedule["localTimeZoneId"] == "UTC"
    assert schedule["startDateTime"] > "2026-11-25T" and schedule["endDateTime"] > schedule["startDateTime"]
    assert schedule["startDateTime"] == "2026-11-25T09:56:00"        # ten minutes after the pretend clock (09:46:40 UTC)


# ------------------------------------------------------------------------------------------ the wrong target
def test_a_settings_file_of_a_deployment_made_by_hand_is_left_alone_and_not_used(bench):
    by_hand = Path(bench.root, "config", "demo.env")
    shutil.copy(bench.root / "config" / "demo.env.example", by_hand)
    before = by_hand.read_bytes()
    code, text = bench.run("plan")
    assert code == 0 and by_hand.read_bytes() == before and "Moved config/demo.env" not in text
    assert bench.cfg["RESOURCE_GROUP"] == f"rg-windfarm-edge-{bench.suffix}" and bench.world.writes == []


def test_a_resource_group_or_a_workspace_the_runner_did_not_make_is_never_used(bench):
    bench.plan(ROLES)
    cfg, world = bench.cfg, bench.world
    world.groups[cfg["RESOURCE_GROUP"]] = {"id": "/subscriptions/sub-1111/resourceGroups/x", "name": cfg["RESOURCE_GROUP"], "location": "eastus", "tags": {}}
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_BLOCKED and "this deployment did not make it" in text and "plan --new" in text and world.writes == []
    del world.groups[cfg["RESOURCE_GROUP"]]
    world.workspaces.append({"id": "ws-someone", "displayName": cfg["FABRIC_WORKSPACE_NAME"], "description": "Sales", "capacityId": "cap-0001"})
    code, text = bench.apply(ROLES)
    assert code == core.EXIT_BLOCKED and "A workspace named" in text
    assert not any(w.startswith("POST") for w in world.writes) and world.items == {}


def test_a_deployment_is_pinned_to_its_subscription_whatever_the_cli_is_on(deployed):
    """Pin every call to the approved tenant and subscription; do not depend on the CLI's active subscription."""
    world, mine = deployed.world, dict(deployed.world.account)
    writes = list(world.writes)
    # another terminal ran `az account set`: the deployment's subscription is still signed in, and every call names it
    world.account, world.others, world.named = dict(mine, id="sub-2222", name="Production"), {"sub-1111": mine}, set()
    code, text = deployed.run("plan", ROLES)
    assert code == 0 and "subscription    Demo subscription  (sub-1111)" in text and world.named == {"sub-1111"}
    assert re.search(r"p1\.resource_group\s+done", text) and world.writes == writes
    # an option that names another subscription for this deployment is refused, not followed
    code, text = deployed.run("plan", ROLES, "--subscription", "sub-2222")
    assert code == core.EXIT_REFUSED and f"Deployment {deployed.suffix} is in subscription sub-1111, and --subscription names sub-2222" in text
    assert "plan --new --subscription sub-2222" in text
    # the sign-in no longer reaches the deployment's subscription: refused, with what to do; nothing falls back to sub-2222
    world.others = {}
    for mode in (("plan", ROLES), ("apply", "--approve", "x", ROLES), ("status",)):
        code, text = deployed.run(*mode)
        assert code == core.EXIT_REFUSED and f"The Azure CLI cannot use subscription sub-1111, which deployment {deployed.suffix} is in" in text
        assert "az login --tenant tenant-aaaa" in text and "plan --new" in text
    # the same subscription ID answering from another tenant
    world.account = dict(mine, tenantId="tenant-bbbb")
    code, text = deployed.run("apply", "--approve", "x", ROLES)
    assert code == core.EXIT_REFUSED and "began in tenant tenant-aaaa" in text and world.writes == writes


def test_things_that_are_not_the_demos_stop_the_runner_until_they_are_named(deployed):
    world = deployed.world
    world.resources.append({"id": "/subscriptions/sub-1111/rg/providers/Microsoft.Sql/servers/payroll", "type": "Microsoft.Sql/servers"})
    stranger = world.add_item(world.workspaces[0]["id"], "Notebook", "Quarterly numbers")
    code, text = deployed.run("plan", ROLES)
    assert "Microsoft.Sql/servers" in text and "Notebook Quarterly numbers" in text and text.count("BLOCKED") == 2
    digest = re.search(r"^Plan (\w+)$", text, re.M)[1]
    code, text = deployed.run("apply", "--approve", digest, ROLES)
    assert code == core.EXIT_BLOCKED
    held = deployed.state["steps"]["p1.resource_group"]         # a finding about a complete step, unlike a question without an answer
    assert held["status"] == "blocked" and "unseen" not in held and "next: p1.resource_group" in text
    code, text = deployed.run("apply", "--approve", digest, ROLES, "--acknowledge", world.resources[-1]["id"], "--acknowledge", stranger["id"])
    assert code == 0, text


def test_a_new_deployment_goes_with_a_plan_and_names_one_that_exists_or_is_refused(deployed):
    assert "--new goes with preflight or plan" in deployed.run("apply", "--approve", "x", ROLES, "--new", as_typed=True)[1]
    assert "Give one of them" in deployed.run("plan", "--new", "--deployment", deployed.suffix)[1]
    code, text = deployed.run("status", "--deployment", "zzz")
    assert code == core.EXIT_REFUSED and "This folder has no deployment zzz" in text and f"{deployed.suffix}: subscription sub-1111" in text


# ------------------------------------------------------------------------------------------ interruption and resume
def test_an_operation_fabric_has_not_finished_is_asked_about_again_and_not_started_twice(bench):
    bench.world.slow = {"eventhouse"}
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_RUNNING and "still running in Fabric" in text and "Nothing is lost" in text
    pending = bench.state["pending"]["p1.eventhouse"]["eventhouse"]["location"]
    assert pending.endswith("/operations/" + next(iter(bench.world.operations)))
    assert bench.state["steps"]["p1.eventhouse"]["status"] == "running"
    code, text = bench.apply(ROLES)                              # still running: the same wait, no second request
    assert code == core.EXIT_RUNNING and bench.world.writes.count("POST eventhouses WindFarmEH") == 1
    next(iter(bench.world.operations.values()))["finish"] = True
    code, text = bench.apply(ROLES)
    assert code == 0, text
    assert bench.world.writes.count("POST eventhouses WindFarmEH") == 1 and "pending" in bench.state and not bench.state["pending"]


def test_an_operation_whose_address_fabric_names_on_a_regional_host_is_asked_about_on_the_api(bench):
    # 26 November 2026, the first eventstream the runner made: "The Fabric API pointed to another address
    # (wabi-us-central-b-primary-redirect.analysis.windows.net). Stopped." The request had been accepted.
    bench.world.slow, bench.world.operations_elsewhere = {"eventstream"}, True
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_RUNNING and "pointed to another address" not in text, text[-600:]
    kept = bench.state["pending"]["p1.eventstream"]["eventstream"]["location"]
    assert kept.startswith("https://api.fabric.microsoft.com/v1/operations/")           # what is kept is where the token may go
    # the checkpoint of that day holds the regional address as Fabric wrote it: the next apply asks the API all the same
    state_file = bench.root / ".deploy" / bench.suffix / "state.json"
    state = json.loads(state_file.read_text())
    state["pending"]["p1.eventstream"]["eventstream"]["location"] = kept.replace("https://api.fabric.microsoft.com", "https://wabi-us-central-b-primary-redirect.analysis.windows.net")
    state_file.write_text(json.dumps(state))
    next(iter(bench.world.operations.values()))["finish"] = True
    code, text = bench.apply(ROLES)
    assert code == 0 and bench.world.writes.count("POST eventstreams es-windfarm-edge") == 1, text[-600:]
    # and a request the runner lost track of, whose result is there all the same, is not listed as under way for ever
    state = json.loads(state_file.read_text())
    state["pending"]["p1.eventstream"] = {"eventstream": {"location": "https://wabi-x.analysis.windows.net/v1/operations/gone"}}
    state["steps"]["p1.eventstream"]["status"] = "failed"
    state_file.write_text(json.dumps(state))
    code, text = bench.apply(ROLES)
    assert code == 0 and not bench.state["pending"] and bench.world.writes.count("POST eventstreams es-windfarm-edge") == 1
    # any other address on another host is still refused, and the token goes nowhere
    from operations_agent import FabricError, api_address
    api = "https://api.fabric.microsoft.com/v1"
    assert api_address(api, "https://x.analysis.windows.net/v1/operations/abc/result") == api + "/operations/abc/result"
    assert api_address(api, "https://x.analysis.windows.net/v1/workspaces/w/items/i/jobs/instances/j") == api + "/workspaces/w/items/i/jobs/instances/j"
    for elsewhere in ("https://example.invalid/v1/jobs/1", "https://example.invalid/operations/abc", "https://example.invalid/v1/workspaces/w/items"):
        with pytest.raises(FabricError, match="pointed to another address"):
            api_address(api, elsewhere)


def test_a_run_started_by_an_apply_that_died_is_waited_for_not_repeated(deployed):
    """The request went out, the computer went down before the checkpoint was written."""
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    state_file = deployed.root / ".deploy" / deployed.cfg["DEPLOYMENT_SUFFIX"] / "state.json"
    state = json.loads(state_file.read_text())
    del state["steps"]["p1.history"]
    state_file.write_text(json.dumps(state))
    notebook = world.find(ws, "Notebook", "02_generate_history")["id"]
    world.jobs[notebook].append({"id": "job-orphan", "status": "InProgress", "polls": 0, "notebook": "02_generate_history"})
    # A run in progress that the checkpoint knows nothing of is not taken for this step's, and no second one is started
    code, text = deployed.apply(ROLES)
    assert code == core.EXIT_BLOCKED and "under way in Fabric that this deployment has no record of: job-orphan (InProgress" in text
    assert "--adopt-job p1.history=job-orphan" in text and world.writes.count("POST job 02_generate_history") == 1
    # the person says that it is this step's run: it is waited for, and its result taken
    code, text = deployed.apply(ROLES, "--adopt-job", "p1.history=job-orphan")
    assert code == 0 and "taking run job-orphan of 02_generate_history for this step, as you said" in text
    assert world.writes.count("POST job 02_generate_history") == 1
    assert deployed.state["steps"]["p1.history"]["evidence"]["job:02_generate_history"]["id"] == "job-orphan"


def test_a_failed_script_stops_the_apply_and_the_next_one_goes_on_from_there(bench):
    bench.world.fail_script = "04-deploy-iot-operations.sh"
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_FAILED and "FAILED   p1.iot_operations" in text
    assert bench.state["steps"]["p1.iot_operations"]["status"] == "failed" and bench.state["steps"]["p1.arc"]["status"] == "complete"
    done_before = [call for call in bench.world.shell_calls if "01-create" in call or "03-arc" in call]
    code, text = bench.apply(ROLES)
    assert code == 0, text
    assert [call for call in bench.world.shell_calls if "01-create" in call or "03-arc" in call] == done_before


def test_a_command_that_returns_without_its_result_does_not_count(bench):
    class Quiet(FakeShell):
        def run(self, argv, env=None, cwd=None, timeout=0):
            if "03-arc-enable.sh" in " ".join(argv):
                return 0, "ok"                                 # exit code 0, and no cluster
            return super().run(argv, env, cwd, timeout)
    real = bench.adapters
    bench.adapters = lambda redact: dict(real(redact), shell=Quiet(bench.world, bench.root, redact))
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_FAILED and "ran without an error, and its result is not there" in text
    assert bench.state["steps"]["p1.arc"]["status"] == "failed"


def test_two_applies_at_once_are_refused_and_a_dead_ones_lock_is_taken_over(deployed):
    folder = deployed.root / ".deploy" / deployed.cfg["DEPLOYMENT_SUFFIX"]
    digest = deployed.plan(ROLES)
    (folder / "apply.lock").write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname(), "started": "now"}))
    code, text = deployed.run("apply", "--approve", digest, ROLES)
    assert code == core.EXIT_REFUSED and "Another apply is running" in text
    (folder / "apply.lock").write_text(json.dumps({"pid": 2 ** 22 + 12345, "host": socket.gethostname(), "started": "long ago"}))
    assert deployed.run("apply", "--approve", digest, ROLES)[0] == 0 and not (folder / "apply.lock").exists()
    (folder / "apply.lock").write_text(json.dumps({"pid": 1, "host": "another-computer", "started": "now"}))
    assert deployed.run("apply", "--approve", digest, ROLES)[0] == core.EXIT_REFUSED


# ------------------------------------------------------------------------------------------ plan changes and drift
def test_a_file_changed_after_the_plan_voids_the_approval(bench):
    digest = bench.plan(ROLES)
    path = bench.root / "fabric" / "kql" / "01-tables.kql"
    path.write_text(path.read_text() + "\n// one more line\n")
    code, text = bench.run("apply", "--approve", digest, ROLES)
    assert code == core.EXIT_REFUSED and "What differs: steps.p1.kql_schema.fabric/kql/01-tables.kql: was " in text
    assert "nothing of this command was kept" in text and bench.world.writes == []


def test_something_removed_behind_the_runners_back_is_drift_and_needs_a_new_approval(deployed):
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    old = deployed.plan(ROLES)
    lakehouse = world.find(ws, "Lakehouse", "WindFarmLH")
    world.items[ws] = [e for e in world.items[ws] if e["displayName"] != "WindFarmLH"]
    writes = list(world.writes)
    code, text = deployed.run("apply", "--approve", old, ROLES)
    assert code == core.EXIT_REFUSED and world.writes == writes
    code, text = deployed.run("plan", ROLES)
    assert "p1.lakehouse" in text and "DRIFT, will be redone" in text
    assert lakehouse and deployed.apply(ROLES)[0] in (0, core.EXIT_BLOCKED)       # approved again, the runner rebuilds what it can


def test_a_refused_apply_says_the_difference_as_what_to_do_about_it(deployed):
    """27 November 2026, three refusals in one afternoon: an approval added at the apply that the plan was made without;
    an agent stopped in the portal between plan and apply; and an identifier of an earlier plan, typed again and again.
    Each was told the difference as a row of the plan's record, which is exact and does not say what to do."""
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    without = deployed.plan()
    code, text = deployed.run("apply", "--approve", without, ROLES)
    assert code == core.EXIT_REFUSED and "this apply carries --approve-role-changes, and the plan was made without it" in text
    assert "approvals_and_opt_ins: was" not in text and "make the plan with it" in text
    assert "run the apply line it prints as it stands: an identifier from an earlier plan is refused in the same way" in text
    code, text = deployed.run("apply", "--approve", deployed.plan(ROLES))
    assert code == core.EXIT_REFUSED and "the plan was made with --approve-role-changes, and this apply leaves it out" in text
    code, text = deployed.run("apply", "--approve", deployed.plan(ROLES, "--allow-preview", "ontology"), ROLES)
    assert "the plan was made with --allow-preview ontology, and this apply leaves it out" in text
    # something changed outside the runner between plan and apply
    old = deployed.plan(ROLES)
    world.items[ws] = [e for e in world.items[ws] if e["displayName"] != "WindFarmLH"]
    code, text = deployed.run("apply", "--approve", old, ROLES)
    assert code == core.EXIT_REFUSED and "since the plan was made, something changed outside the runner at p1.lakehouse, p1.notebooks, p1.shortcuts: the plan, made again" in text
    assert "drift: was" not in text and ".. " not in text.split("REFUSED")[1]
    # an identifier this deployment never printed
    code, text = deployed.run("apply", "--approve", "0123456789ab", ROLES)
    assert code == core.EXIT_REFUSED and "This deployment has no plan 0123456789ab" in text


def test_a_placeholder_of_the_guides_typed_as_it_stands_is_named_as_one(bench):
    """27 November 2026: --approve PLAN, and --edge-region REGION twice, as the guide prints them. The first was answered
    "You approved plan PLAN; what an apply would do now is plan …", the others with the list of regions."""
    for argv, word, meaning in (
            (("apply", "--approve", "PLAN"), "--approve PLAN", "the identifier in the last lines of the plan you read"),
            (("plan", "--edge-region", "REGION", "--capacity", "ID"), "--edge-region REGION", "for example southcentralus"),
            (("plan", "--capacity", "ID"), "--capacity ID", "preflight lists the ones you can use"),
            (("status", "--deployment", "SUFFIX"), "--deployment SUFFIX", "the three characters of a deployment"),
            (("apply", "--approve", "0123456789ab", "--app-check", "06a62e9f97d9,eventhouse,SECONDS"), "--app-check BUILD,ROUTE,SECONDS", "0123456789ab,eventhouse,40"),
            (("apply", "--approve", "0123456789ab", "--confirm", "STEP"), "--confirm STEP", "for example phase1.tenant_settings")):
        code, text = bench.run(*argv, as_typed=True)
        assert code == core.EXIT_REFUSED and f"REFUSED  {word}: " in text and "stands for a value in the guides and is not one" in text, text
        assert meaning in text and "Nothing was changed" in text and "You approved plan" not in text
    assert bench.world.writes == [] and deployments.listed(bench.root) == []          # not even a deployment was started
    # a value that only looks like one of the words is a value
    assert "stands for a value" not in bench.run("plan", "--regenerate-history", "ID")[1]


# ------------------------------------------------------------------------------------------ handing over
WIZARD_WORDS = ("Use existing mapping", "RawEvents_mapping", "Direct ingestion")


def test_an_eventstream_the_runner_made_with_the_eventhouse_as_its_destination_is_written_again_with_the_database(bench):
    # 26 November 2026: made word for word from Microsoft's article, with the Eventhouse's ID in the destination. Fabric:
    # "Artifact with id '...' is not a database artifact. It is of type 'KustoEventHouse'", destination Failed.
    bench.world.slow = {"eventstream"}
    assert bench.apply(ROLES, confirm=[SETTINGS])[0] == core.EXIT_RUNNING       # up to the eventstream, which is not made yet
    world = bench.world; ws = world.workspaces[0]["id"]
    house, database = world.find(ws, "Eventhouse", "WindFarmEH"), world.find(ws, "KQLDatabase", "WindFarmEH")
    world.operations.clear(); world.slow = set()
    wrong = {"sources": [{"name": "aio-edge", "type": "CustomEndpoint", "properties": {}}],
             "destinations": [{"name": "eventhouse-raw", "type": "Eventhouse", "inputNodes": [{"name": "es-windfarm-edge-stream"}],
                               "properties": {"dataIngestionMode": "DirectIngestion", "workspaceId": ws, "itemId": house["id"],
                                              "tableName": "RawEvents", "connectionName": "es-windfarm-raw-x", "mappingRuleName": "RawEvents_mapping"}}],
             "streams": [{"name": "es-windfarm-edge-stream", "type": "DefaultStream", "properties": {}, "inputNodes": [{"name": "aio-edge"}]}],
             "operators": [], "compatibilityLevel": "1.1"}
    stream = world.add_item(ws, "Eventstream", "es-windfarm-edge")
    world.topology[stream["id"]] = FakeFabric(world)._topology(ws, wrong)
    source = world.topology[stream["id"]]["sources"][0]["id"]
    state_file = bench.root / ".deploy" / bench.suffix / "state.json"
    state = json.loads(state_file.read_text()); state["pending"] = {}; state_file.write_text(json.dumps(state))
    code, text = bench.run("plan", ROLES)
    assert re.search(r"p1\.eventstream\s+will run", text) and "definition will be written again" in text and "(destination Failed)" not in text
    code, text = bench.apply(ROLES)
    assert code == 0, text[-900:]
    assert "writing the eventstream's definition again, with the KQL database as the destination" in text
    assert world.definition["destinations"][0]["properties"]["itemId"] == database["id"]
    assert len([w for w in world.writes if w.startswith("POST eventstreams updateDefinition")]) == 1
    assert world.writes.count("POST eventstreams es-windfarm-edge") == 1                                   # no second eventstream
    assert len([i for i in world.items[ws] if i["type"] == "Eventstream"]) == 1
    assert world.topology[stream["id"]]["sources"][0]["id"] == source and world.topology[stream["id"]]["destinations"][0]["status"] == "Running"
    assert bench.apply(ROLES)[0] == 0 and len([w for w in world.writes if "updateDefinition" in w]) == 1     # and not again


def test_a_failed_destination_is_not_called_done_and_says_what_fabric_says(bench):
    # 26 November 2026, the plan after the first eventstream: "p1.eventstream  done  ... (destination Failed)".
    bench.world.destination_status = "Failed"
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_BLOCKED and "blocked  p1.eventstream" in text and "state Failed" in text
    assert "Fabric gives no reason in the topology" in text and all(word in text for word in WIZARD_WORDS)
    for topology in bench.world.topology.values():
        topology["destinations"][0]["error"] = {"errorCode": "DataConnectionFailed", "errorMessage": "the table was not found"}
    code, text = bench.run("plan", ROLES)
    assert re.search(r"p1\.eventstream\s+BLOCKED", text) and "Fabric says: DataConnectionFailed the table was not found" in text
    assert not [w for w in bench.world.writes if "updateDefinition" in w]        # the right item is named: nothing to write again
    assert "(destination Failed)" not in text


def test_a_destination_that_fabric_took_and_that_ingests_nothing_is_handed_over_with_the_portal_steps(bench):
    bench.world.destination_status = "Warning"
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_BLOCKED and "blocked  p1.eventstream" in text and "state Warning" in text
    assert all(word in text for word in WIZARD_WORDS)
    assert bench.state["steps"]["p1.eventstream"]["status"] == "blocked" and "p1.data_flow" not in bench.state["steps"]
    # the operator repairs it in the portal; the same apply looks again and goes on
    for topology in bench.world.topology.values():
        topology["destinations"][0]["status"] = "Running"
    code, text = bench.apply(ROLES)
    assert code == 0, text
    assert bench.world.writes.count("POST eventstreams es-windfarm-edge") == 1


def test_no_rows_after_the_wait_is_a_block_with_where_to_look_not_a_success(bench):
    bench.world.ingestion_works = False
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_BLOCKED and "blocked  p1.gate_telemetry" in text and "No event has reached RawEvents" in text
    assert all(word in text for word in WIZARD_WORDS) and bench.now[0] >= 600          # it waited its ten minutes first
    assert "p1.reference_upload" not in bench.state["steps"]
    bench.world.ingestion_works = True
    assert bench.apply(ROLES)[0] == 0


def undo_gate(bench) -> None:
    """The Lakehouse gate of Phase 1 as if it had not run yet."""
    state_file = bench.root / ".deploy" / bench.cfg["DEPLOYMENT_SUFFIX"] / "state.json"
    state = json.loads(state_file.read_text())
    del state["steps"]["p1.gate_lakehouse"]
    state_file.write_text(json.dumps(state))


def gate_runs(bench) -> int:
    return sum(1 for jobs in bench.world.jobs.values() for job in jobs if job["notebook"] == "90_deployment_gate")


def test_the_gate_notebook_decides_by_failing_and_its_reason_is_shown_without_the_token(deployed):
    undo_gate(deployed)
    deployed.world.vm["powerState"] = "VM deallocated"        # the telemetry stops, the tables go stale
    code, text = deployed.apply(ROLES)
    assert code == core.EXIT_BLOCKED and "The gate notebook did not pass" in text and "TurbineTelemetry: 0 rows" in text
    assert not any(token in deployed.everything_written() for token in deployed.world.tokens)


def test_a_failed_gate_names_what_it_found_and_never_sends_a_person_to_run_it_by_hand(deployed):
    """27 November 2026: Fabric said of the failed run "System cancelled the Spark session due to statement execution
    failures", the block passed that on and advised to open the notebook, and the notebook, run by hand, read nothing,
    printed "passed" and left a session behind that stopped the next three applies. What it had found was in its file."""
    undo_gate(deployed)
    before = gate_runs(deployed)
    deployed.world.gate_findings = [["ops_work_orders: 0 rows, expected at least 1", "ref_turbines: cannot be read (Table or view not found)"]]
    code, text = deployed.apply(ROLES)
    block = text.split("blocked  p1.gate_lakehouse")[1]
    assert code == core.EXIT_BLOCKED and "It found: ops_work_orders: 0 rows, expected at least 1; ref_turbines: cannot be read" in block
    assert "filled by a notebook the runner ran" in block and "Files/deployment/gate-phase1.json" in block
    assert "Do not open the gate notebook and run it by hand" in block and "its last run names the table" not in block
    assert "System cancelled the Spark session" not in block             # Fabric's line adds nothing once the cause is known
    assert gate_runs(deployed) == before + 1                               # a table a notebook fills is not waited for
    assert "p1.gate_lakehouse" not in {step for step, entry in deployed.state["steps"].items() if entry.get("status") == "complete"}
    # the next apply starts another run, which passes
    code, text = deployed.apply(ROLES)
    assert code == 0 and "done     p1.gate_lakehouse" in text and gate_runs(deployed) == before + 2


def test_a_gate_whose_result_file_cannot_be_read_says_so_and_guesses_nothing(deployed, monkeypatch):
    undo_gate(deployed)
    deployed.world.gate_findings = [["TurbineTelemetry: 0 rows, expected at least 1"]]
    deployed.world.gate_file = False
    before = gate_runs(deployed)
    code, text = deployed.apply(ROLES)
    block = text.split("blocked  p1.gate_lakehouse")[1]
    assert code == core.EXIT_BLOCKED and "System_Cancelled_Session_Statements_Failed" in block and "result file of this run was not found" in block
    assert "Recent runs" in block and "It found" not in block and gate_runs(deployed) == before + 1
    # a file of an earlier run is not this run's: the name the runner gave the run is not in it
    deployed.world.gate_file = True
    deployed.world.gate_findings = [["AssetRegistry: 0 rows, expected at least 1"]]
    monkeypatch.setattr(FakeOneLake, "read", lambda self, ws, item, path: json.dumps({**self.w.gate_result, "run": "an-earlier-run"}).encode())
    code, text = deployed.apply(ROLES)
    assert code == core.EXIT_BLOCKED and "result file of this run was not found" in text and "AssetRegistry" not in text


def test_a_first_write_to_onelake_that_is_late_is_waited_for_and_the_gate_run_again(deployed):
    """Asked for on 27 November 2026: "if there are multiple timely failures why don't we implement a wait and retry logic?"
    Where waiting can help, and only there: tables the Eventhouse writes to OneLake."""
    undo_gate(deployed)
    world, before, clock = deployed.world, gate_runs(deployed), deployed.now[0]
    world.gate_findings = [["WeatherObservations: 0 rows, expected at least 1", "EdgeHeartbeats: cannot be read (Table or view not found)"],
                           ["EdgeHeartbeats: 0 rows, expected at least 1"]]
    code, text = deployed.apply(ROLES)
    assert code == 0 and "done     p1.gate_lakehouse" in text, text[-1500:]
    assert gate_runs(deployed) == before + 3 and deployed.now[0] - clock >= 2 * steps.GATE_PAUSE
    assert "the gate found: WeatherObservations: 0 rows, expected at least 1; EdgeHeartbeats: cannot be read" in text
    assert f"waiting {steps.GATE_PAUSE} s, then the gate runs again (run 2 of 3)" in text and "(run 3 of 3)" in text
    # three runs and no more: then it is a person's, with what the last run found and what to look at
    undo_gate(deployed)
    world.gate_findings = [["EdgeHeartbeats: 0 rows, expected at least 1"]] * 5
    before = gate_runs(deployed)
    code, text = deployed.apply(ROLES)
    block = text.split("blocked  p1.gate_lakehouse")[1]
    assert code == core.EXIT_BLOCKED and gate_runs(deployed) == before + steps.GATE_RUNS
    assert "It found: EdgeHeartbeats: 0 rows, expected at least 1 (in 3 runs, 300 s apart)" in block
    assert "'EdgeHeartbeats | count' says whether the Eventhouse itself has rows" in block and "bash infra/vm.sh status" in block
    # a table of the history beside it: time does not fill that one, so nothing is waited for
    undo_gate(deployed)
    world.gate_findings = [["EdgeHeartbeats: 0 rows, expected at least 1", "ops_alarm_log: 0 rows, expected at least 1"]]
    before = gate_runs(deployed)
    code, text = deployed.apply(ROLES)
    assert code == core.EXIT_BLOCKED and gate_runs(deployed) == before + 1 and "the gate runs again" not in text
    world.gate_findings = []


def test_a_notebook_somebody_opened_and_ran_is_named_as_what_stands_in_the_way(deployed):
    """27 November 2026: the gate notebook, opened in the browser and run with Run all, stayed "in progress" for as long
    as its tab was open. Three applies ended at it; the block offered --adopt-job first."""
    undo_gate(deployed)
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    notebook = world.find(ws, "Notebook", "90_deployment_gate")
    world.jobs.setdefault(notebook["id"], []).append({"id": "by-hand-1", "status": "InProgress", "polls": -10 ** 6, "notebook": "90_deployment_gate",
                                                    "parameters": None, "startTimeUtc": "2026-11-27T19:07:46"})
    before = gate_runs(deployed)
    code, text = deployed.apply(ROLES)
    block = text.split("blocked  p1.gate_lakehouse")[1]
    assert code == core.EXIT_BLOCKED and "by-hand-1 (InProgress" in block
    assert block.index("If you opened 90_deployment_gate in the browser and ran it") < block.index("--adopt-job")
    assert "Stop session" in block and "Monitor" in block and "Never for a run started by hand" in block
    assert gate_runs(deployed) == before                    # no second run beside the one that is under way
    # the person ends the session: the same apply starts the gate, with its own values
    world.jobs[notebook["id"]][-1]["status"] = "Cancelled"
    code, text = deployed.apply(ROLES)
    assert code == 0 and gate_runs(deployed) == before + 1 and "done     p1.gate_lakehouse" in text


def test_a_script_on_the_edge_is_started_as_one_that_may_be_sent_again(deployed):
    """27 November 2026: one call through the VM agent got no answer, and the apply ended on a script that skips what is
    there. The runner starts only such scripts on the VM, and says so to the script that sends them (infra/vm.sh)."""
    sent = [(command, env) for command, env in deployed.world.script_envs if "infra/vm.sh ssh bash" in command]
    assert {command.split()[-1] for command, _ in sent} == {"./edge/scripts/02-prepare-host.sh", "./edge/scripts/03-arc-enable.sh",
                                                           "./edge/scripts/05-deploy-simulator.sh", "./edge/scripts/07-sync-reference-data.sh"}
    assert all(env.get("VM_RUN_REPEATABLE") == "1" for _, env in sent)
    assert not any("VM_RUN_REPEATABLE" in env for command, env in deployed.world.script_envs if "infra/vm.sh ssh bash" not in command)


def later(bench, *options, confirm=()):
    return bench.apply(ROLES, "--up-to", "phase4", *options, confirm=confirm)


def test_phases_2_to_4_stop_at_each_thing_only_a_person_can_do_and_go_on_when_it_is_there(deployed):
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    code, text = later(deployed, "--no-pip-jobs")
    assert code == core.EXIT_BLOCKED and "blocked  p2.semantic_model" in text and "06_build_semantic_model" in text and "Run all" in text
    assert "made with --no-pip-jobs" in text
    assert not any("06_build" in w for w in world.writes if w.startswith("POST job"))
    world.add_item(ws, "SemanticModel", "WindFarm Operations")
    code, text = later(deployed, "--no-pip-jobs")
    assert "blocked  p2.acceptance" in text and "--confirm p2.acceptance" in text
    world.add_item(ws, "Report", "WindFarm Operations Report")
    code, text = later(deployed, "--no-pip-jobs", confirm=["p2.acceptance"])
    assert code == core.EXIT_BLOCKED and "blocked  phase3.tenant_settings" in text and "Enable Operations Agents" in text
    code, text = later(deployed, "--no-pip-jobs", confirm=["phase3.tenant_settings"])
    assert "blocked  p3.data_agent" in text
    world.add_item(ws, "DataAgent", "WindFarmDataAgent")
    code, text = later(deployed, "--no-pip-jobs")
    assert "optional p3.ontology" in text and "blocked  p3.operations_agent" in text and "Fabric Operations Agent" in text
    assert "GearboxVsFleetLive" in world.kql["tables"]
    world.add_item(ws, "OperationsAgent", "WindFarmGearboxWatch")
    world.rayfin_signed_in = False
    code, text = later(deployed, "--no-pip-jobs", confirm=["phase4.tenant_settings"])
    assert code == core.EXIT_BLOCKED and "not signed in" in text and "npx rayfin login" in text
    world.rayfin_signed_in = True
    code, text = later(deployed, "--no-pip-jobs")
    assert code == 0, text
    assert "SQL probe with the operator's token: 7548 rows from 12 turbines in the last 60 minutes, the newest 2.0 min old" in text
    assert "as you and not as the app" in text
    # the live route, as asked for on 26 November 2026: a service principal of the deployment's own, then the app once more
    reader = f"windfarm-twin-eventhouse-reader-{deployed.suffix}"
    assert f"done     p4.eventhouse_principal: service principal {reader}" in text and "Viewer in the workspace" in text
    assert list(world.registrations) == [reader] and world.made_secrets == [reader]
    assert world.access[ws][world.registrations[reader]["objectId"]] == "Viewer"
    folder = str(deployed.root / ".deploy" / deployed.suffix / "app" / "windfarm-twin")
    assert world.ups == [(folder, None), (folder, "2026-11-26T23:01:00Z")]            # deployed, handed its secrets, deployed again
    assert "waiting 150 s: an app's functions are not deployed twice within two minutes" in text
    assert KEY not in deployed.everything_written() and "KUSTO_CLIENT_SECRET" not in deployed.everything_written()
    config = (deployed.root / ".deploy" / deployed.suffix / "app/windfarm-twin/packages/functions/src/config.ts").read_text()
    assert deployed.cfg["FABRIC_WORKSPACE_NAME"] in config
    assert world.find(ws, "AppBackend", "WindFarmTwin")
    # hourly schedule for notebook 05, made once
    assert [s[0]["configuration"]["type"] for s in world.schedules.values()] == ["Daily", "Cron"]
    # Provisioned is not demo-ready. An item of the operations agent and an app item prove neither Teams nor the twin
    assert "provisioned   yes" in text and "demo-ready    no" in text
    assert "an item exists, which is not proof that it is configured, running or delivering to Teams" in text
    assert "the deployed app's own connection check has not been given" in text and "SQL probe with the operator's token passed (not the app's identity)" in text
    build = re.search(r"--app-check ([0-9a-f]{12}),eventhouse,SECONDS", text)[1]
    # what the app's own check shows, read by a person: another build, or data that is too old, is no pass
    code, text = later(deployed, "--no-pip-jobs", "--app-check", "000000000000,eventhouse,60", "--confirm", "p3.agent_message")
    # The runner deployed the build the repository holds, so a check that names another is a page the browser kept or a
    # slip of the hand: said as that, with what to do, and nothing is deployed again for it.
    assert "demo-ready    no" in text and f"named build 000000000000, and the runner deployed build {build}" in text
    assert "Reload the page" in text and f"--app-check {build},eventhouse,SECONDS" in text and len(world.ups) == 2
    code, text = later(deployed, "--no-pip-jobs", "--app-check", f"{build},eventhouse,4000")
    assert "demo-ready    no" in text and "the newest reading was 4000 s old, more than 120 s" in text
    # a twin that passes on the Lakehouse route only has fallen back: not what this deployment is to show
    code, text = later(deployed, "--no-pip-jobs", "--app-check", f"{build},lakehouse,120")
    assert "demo-ready    no" in text and "passed on the Lakehouse route" in text and "--lakehouse-only" in text
    code, text = later(deployed, "--no-pip-jobs", "--app-check", f"{build},eventhouse,40")
    assert code == 0 and "demo-ready    yes" in text and f"the twin's own check: build {build}, eventhouse route, newest reading 40 s old" in text
    assert world.made_secrets == [reader] and len(world.ups) == 2                    # and none of those applies made a secret or deployed again
    assert "a Teams message seen, confirmed by sami@contoso.example" in text
    assert "--app-check takes BUILD,ROUTE,SECONDS" in later(deployed, "--no-pip-jobs", "--app-check", "looks fine")[1]
    # status says the same from the checkpoint, and a stopped edge takes the word back
    world.vm["powerState"] = "VM deallocated"
    text = deployed.run("status", "--up-to", "phase4")[1]
    assert "provisioned   yes" in text and "demo-ready    no" in text and "no fresh telemetry now" in text
    assert later(deployed, "--no-pip-jobs")[0] == 0 and sum(len(s) for s in world.schedules.values()) == 2


def test_the_lakehouse_route_that_is_only_behind_blocks_with_what_was_seen_on_the_tenant(deployed):
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    for kind, name in (("SemanticModel", "WindFarm Operations"), ("Report", "WindFarm Operations Report"),
                       ("DataAgent", "WindFarmDataAgent"), ("OperationsAgent", "WindFarmGearboxWatch")):
        world.add_item(ws, kind, name)
    world.sql_route = {"rows": 0, "turbines": 0, "newest_minutes": None}
    probes = lambda: world.shell_calls.count("node app/probe-lakehouse-route.mjs")          # noqa: E731
    code, text = later(deployed, confirm=["p2.acceptance", "phase3.tenant_settings", "phase4.tenant_settings"])
    assert code == core.EXIT_BLOCKED and "blocked  p4.gate_data_route" in text and "only behind" in text
    # the question that finds nothing is what wakes the endpoint: it is asked three times, two minutes apart, and no more
    assert probes() == steps_later.ROUTE_PROBES == 3 and "asking again in 120 s (2 of 3)" in text and "(3 of 3)" in text
    assert "found no telemetry in the last 60 minutes, 3 times in 240 seconds" in text and "Refresh brings it up to date" in text
    # an endpoint that has caught up by the second question: no block, and no third question
    world.sql_route, world.sql_route_behind, asked, clock = {"rows": 7548, "turbines": 12, "newest_minutes": 2.0}, 1, probes(), deployed.now[0]
    code, text = later(deployed)
    assert code == 0 and probes() == asked + 2 and "asking again in 120 s (2 of 3)" in text and "(3 of 3)" not in text
    assert deployed.now[0] - clock >= steps_later.ROUTE_PAUSE and "done     p4.gate_data_route: SQL probe with the operator's token: 7548 rows" in text


def test_with_the_opt_ins_the_runner_tries_the_notebooks_itself_and_falls_back_to_the_person(deployed):
    world = deployed.world
    options = ("--allow-preview", "data-agent-sdk", "--allow-preview", "ontology")
    world.failing_notebooks = {"08_build_report"}
    code, text = later(deployed, *options, confirm=["phase3.tenant_settings", "phase4.tenant_settings"])
    assert code == core.EXIT_BLOCKED and "blocked  p2.report" in text and "Run all" in text
    job = next(j for jobs in world.jobs.values() for j in jobs if j["notebook"] == "06_build_semantic_model")
    assert job["parameters"] == {"_inlineInstallationEnabled": {"value": "True", "type": "bool"}}
    world.failing_notebooks = set()
    world.add_item(world.workspaces[0]["id"], "Report", "WindFarm Operations Report")
    world.add_item(world.workspaces[0]["id"], "OperationsAgent", "WindFarmGearboxWatch")
    code, text = later(deployed, *options)
    assert code == 0, text
    assert world.find(world.workspaces[0]["id"], "Ontology", "WindFarmOntology") and world.find(world.workspaces[0]["id"], "DataAgent", "WindFarmDataAgent")
    # without the preview allowed, the pip opt-in alone does not start the pre-release SDK
    plan = deployed.run("plan", ROLES, "--up-to", "phase3")[1]
    assert "p3.data_agent" in plan


def test_a_trial_capacity_stops_phase_3_and_the_runner_offers_no_way_around(deployed):
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    world.capacities[0]["sku"] = "FT1"
    world.add_item(ws, "SemanticModel", "WindFarm Operations")
    world.add_item(ws, "Report", "WindFarm Operations Report")
    code, text = later(deployed, confirm=["p2.acceptance"])
    assert code == core.EXIT_BLOCKED and "blocked  p3.capacity" in text and "trial" in text and "yours to decide" in text


# ------------------------------------------------------------------------------------------ Phase 5a
PHASE5A = "--enable-phase5a-isolated-simulator"


def test_phase_5a_is_not_there_unless_asked_for(deployed):
    assert "p5a." not in deployed.run("plan", ROLES, "--up-to", "phase4")[1]
    assert "p5a.isolation" in deployed.run("plan", ROLES, PHASE5A)[1]


def test_phase_5a_provisions_the_path_switched_off_and_never_sends_anything(deployed):
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    code, text = deployed.apply(ROLES, PHASE5A)
    assert code == core.EXIT_BLOCKED and "blocked  p5a.isolation" in text and "no real controller" in text
    assert "fabric-to-windfarm-control" not in world.dataflows
    code, text = deployed.apply(ROLES, PHASE5A, confirm=["p5a.isolation"])
    assert code == 0, text
    assert world.dataflows["fabric-to-windfarm-control"]["properties"]["mode"] == "Disabled"
    assert "switched off: no command reaches the simulator" in text and "optional p5a.enable" in text
    notebook = world.find(ws, "Notebook", "12_send_edge_command")
    assert notebook and notebook["id"] not in world.jobs
    assert not any(word in call for call in world.shell_calls for word in ("inject", "simctl", "mqtt"))
    # a person switches it on later: the runner reports it and changes nothing
    world.dataflows["fabric-to-windfarm-control"]["properties"]["mode"] = "Enabled"
    writes = list(world.writes)
    code, text = deployed.apply(ROLES, PHASE5A)
    assert code == 0 and "SWITCHED ON" in text and world.writes == writes


def test_the_runner_has_no_way_to_run_the_notebooks_that_send_commands(deployed):
    ctx, _ = cli.build(cli.parser().parse_args(["status"]), deployed.root, io.StringIO(), deployed.adapters)
    for name in ("12_send_edge_command", "13_command_center"):
        with pytest.raises(CloudError, match="does not run"):
            run_notebook(ctx, "ws", "nb", name)
    source = "".join((ROOT / "tools" / "deployer" / name).read_text() for name in ("steps.py", "steps_later.py", "cloud.py", "cli.py"))
    assert "inject-anomaly" not in source and "_control/request" not in source and "simctl.sh" not in source
    assert not re.search(r"run_step\(\"1[23]_", source)


# ------------------------------------------------------------------------------------------ secrets
def test_no_token_key_or_connection_string_reaches_the_output_the_checkpoint_or_the_settings(deployed):
    later(deployed)
    deployed.run("status")
    written = deployed.everything_written() + json.dumps(deployed.state)
    assert deployed.world.tokens, "the run asked for no token: the test would prove nothing"
    # the middle of each key as well: a key that lost its last character on the way is still a key
    for secret in deployed.world.tokens + [KEY, KEY[::-1], KEY[4:28], KEY[::-1][4:28], CONNECTION, "SharedAccessKey="]:
        assert secret not in written
    assert "esehabc123_eh" in written                      # the topic is a name, and is kept


def test_a_script_that_prints_a_secret_is_shown_without_it(bench):
    bench.world.fail_script = "01-create-edge-vm.sh"
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_FAILED and KEY not in bench.everything_written()


def test_the_redactor_takes_out_what_looks_like_a_secret_and_what_it_was_told_is_one():
    redact = core.Redactor()
    redact.learn("an-opaque-value-1234")
    text = redact('Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345 {"accessToken": "xyz", "primaryKey":"k"} '
                  f'{CONNECTION} url?sig=abc%2Fdef&se=2026 AccountKey=QUJD== an-opaque-value-1234 '
                  'eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJl esehabc123_eh')
    for secret in ("abcdefghijklmnopqrstuvwxyz012345", '"xyz"', '"k"', KEY, "abc%2Fdef", "QUJD==", "an-opaque-value-1234", "eyJhbGci"):
        assert secret not in text
    assert "esehabc123_eh" in text and "se=2026" in text


# ------------------------------------------------------------------------------------------ preflight
def test_preflight_names_what_is_missing_and_changes_nothing(bench):
    world = bench.world
    world.unregistered = {"Microsoft.IoTOperations", "Microsoft.DeviceRegistry"}
    world.capacities.append({"id": "cap-0002", "displayName": "other", "sku": "F2", "region": "West Europe", "state": "Active"})
    world.custom_locations = None
    world.my_roles = ["Reader"]
    code, text = bench.run("preflight", "--up-to", "phase4")
    assert code == core.EXIT_BLOCKED and world.writes == []
    assert ('for rp in Microsoft.IoTOperations Microsoft.DeviceRegistry; do az provider register --subscription sub-1111 '
            '--namespace "$rp"; done') in text
    assert "a change to the whole subscription" in text
    assert "cap-0001" in text and "cap-0002" in text and "only when exactly one that can hold the demo is in sight" in text
    assert "python3 tools/deploy.py plan --capacity ID" in text and "--new-capacity --capacity-region REGION --approve-capacity-creation" in text
    assert "az ad sp show --id bc313c14" in text
    assert "Creating the resource group needs Contributor or Owner" in text and "does not widen its own access" in text
    assert "Fabric Apps" in text and "phase4.tenant_settings" in text
    assert "p1.edge_vm" not in text                       # preflight shows the prerequisites, not the deployment


def test_a_service_principal_sign_in_is_refused_for_what_only_a_person_may_do(bench):
    bench.plan()
    bench.world.account = dict(bench.world.account, user={"name": "app-id", "type": "servicePrincipal"})
    code, text = bench.run("preflight")
    assert code == core.EXIT_BLOCKED and "signed in as a servicePrincipal" in text


# ------------------------------------------------------------------------------------------ the pieces
def test_every_setup_command_of_the_kql_files_is_sent_and_nothing_that_removes():
    for name, expected in (("01-tables.kql", 1), ("02-update-policies.kql", 1), ("03-onelake-availability.kql", 1),
                           ("04-prepared-views.kql", 3), ("05-agent-readiness.kql", 2)):
        text = (ROOT / "fabric" / "kql" / name).read_text()
        blocks = steps.kql_blocks(text)
        assert len(blocks) == expected, name
        sent = "\n".join(blocks)
        assert all(block.startswith(".") for block in blocks), name     # no comment in front: a command begins with its dot
        for row in text.splitlines():           # no setup command is lost to the split; the check queries below them are not sent
            if row.startswith((".execute", ".create", ".alter")):
                assert row in sent, f"{name}: {row[:60]}"
        assert not re.search(r"^\.(drop|clear|delete|set)", sent, re.M), name
    assert steps.kql_blocks((ROOT / "fabric" / "kql" / "99-reset-demo-data.kql").read_text()) == []
    assert steps.kql_blocks(".drop table X\n\n.clear table Y data\n\nTurbineTelemetry | count\n") == []


def gate_logic():
    notebook = json.loads((ROOT / "fabric" / "notebooks" / "90_deployment_gate.ipynb").read_text())
    return ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]


def test_the_gate_notebook_fails_for_an_empty_a_stale_and_an_unreadable_table(monkeypatch):
    import contextlib
    import types
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 11, 25, 9, 0, tzinfo=timezone.utc)

    class Frame:
        def __init__(self, rows, newest=None):
            self.rows, self.newest = rows, newest
        count = lambda self: self.rows                                   # noqa: E731
        agg = lambda self, _: self                                       # noqa: E731
        collect = lambda self: [[self.newest]]                           # noqa: E731

    class Spark:
        tables = {"good": Frame(10, now.replace(tzinfo=None) - timedelta(minutes=4)), "empty": Frame(0),
                  "stale": Frame(5, now - timedelta(hours=3))}

        @property
        def read(self):
            return self

        def table(self, name):
            if name not in self.tables:
                raise RuntimeError(f"[TABLE_OR_VIEW_NOT_FOUND] {name}")
            return self.tables[name]

    parameters, logic, verdict = gate_logic()
    scope = {"spark": Spark()}
    exec(parameters, scope)                         # the form the runner fills in
    assert scope["checks"] == "[]"
    exec(logic.split("\nresult = run_checks")[0], scope)
    live = {"newest": "Timestamp", "within_minutes": 60}
    result = scope["run_checks"](Spark(), [dict(table="good", **live), {"table": "empty"}, dict(table="stale", **live), {"table": "missing"}], now)
    assert [row["rows"] for row in result["tables"]] == [10, 0, 5, None] and result["tables"][0]["age_minutes"] == 4.0
    assert len(result["failures"]) == 3 and "stale: the newest row is 180.0 minutes old" in result["failures"][1]
    assert "raise RuntimeError" in verdict and "Files/deployment/gate-" in verdict
    assert scope["run_checks"](Spark(), [dict(table="good", **live)], now)["failures"] == []
    # a table that a site in good order leaves empty has to be readable, and need not hold a row (27 November 2026)
    quiet = scope["run_checks"](Spark(), [{"table": "empty", "min_rows": 0}, {"table": "missing", "min_rows": 0}], now)
    assert quiet["tables"][0]["rows"] == 0 and quiet["failures"] == ["missing: cannot be read ([TABLE_OR_VIEW_NOT_FOUND] missing)"]

    # the notebook from its first cell to its last, with the values a job is given
    written = {}
    stand_in = types.ModuleType("notebookutils")
    stand_in.fs = types.SimpleNamespace(put=lambda path, text, overwrite: written.update({path: json.loads(text)}))
    monkeypatch.setitem(sys.modules, "notebookutils", stand_in)

    def run_all(checks, label="phase1", run="0a1b2c3d4e5f"):
        said, scope = io.StringIO(), {"spark": Spark()}
        exec(parameters, scope)
        scope.update(checks=json.dumps(checks), label=label, run=run)
        with contextlib.redirect_stdout(said):
            exec(logic, scope)
            exec(verdict, scope)
        return said.getvalue()

    said = run_all([{"table": "good"}, {"table": "empty", "min_rows": 0}])
    assert "Deployment gate passed: 2 tables read." in said
    assert written["Files/deployment/gate-phase1.json"]["run"] == "0a1b2c3d4e5f"       # how the runner knows the file is this run's
    with pytest.raises(RuntimeError, match="empty: 0 rows, expected at least 1"):
        run_all([{"table": "good"}, {"table": "empty"}], run="ffffffffffff")
    kept = written["Files/deployment/gate-phase1.json"]                               # written before the notebook fails
    assert kept["failures"] == ["empty: 0 rows, expected at least 1"] and kept["run"] == "ffffffffffff"
    # opened in the browser and run as it stands, it has no list: it must not say "passed" (it did, on 27 November 2026)
    said = run_all([], label="manual", run="")
    assert "passed" not in said and "No list of tables was given, so nothing was read" in said
    assert written["Files/deployment/gate-manual.json"]["tables"] == []


def test_the_generated_and_copied_texts_are_what_they_are_copies_of():
    import subprocess
    assert subprocess.run([sys.executable, str(ROOT / "tools" / "build-deploy-gate.py"), "--check"], capture_output=True).returncode == 0
    probe = (ROOT / "app" / "probe-lakehouse-route.mjs").read_text()
    live = (ROOT / "app" / "overlay" / "packages" / "functions" / "src" / "live.ts").read_text()
    theirs = re.search(r"export const SQL_PROBE = `(.*?)`;", live, re.S)[1].replace("${LAKEHOUSE_WINDOW_MINUTES}", "60")
    ours = re.search(r"export const QUERY = `(.*?)`;", probe, re.S)[1]
    assert " ".join(ours.split()) == " ".join(theirs.split())
    # every step is named once, and every file a step names exists
    from deployer.steps_later import catalogue
    everything = catalogue(core.Options(up_to="phase4", phase5a=True))
    assert len({step.id for step in everything}) == len(everything)
    for step in everything:
        for name in step.inputs:
            assert (ROOT / name).exists(), f"{step.id} names {name}"
        assert step.basis, step.id


# ------------------------------------------------------------------------------------------ the real adapters
def test_the_azure_cli_adapter_tells_missing_from_failed_and_hides_the_token():
    import types
    from deployer.cloud import Az, Blocked
    answers = {
        ("group", "show"): (3, "", "ERROR: (ResourceGroupNotFound) Resource group 'rg-x' could not be found."),
        ("vm", "show"): (1, "", "ERROR: AADSTS700082: The refresh token has expired. Bearer abcdefghijklmnopqrstuvwxyz0123"),
        ("account", "show"): (0, '{"id": "sub-1"}', ""),
        ("account", "get-access-token"): (0, "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJl\n", ""),
    }
    seen = []

    def run(argv, **how):
        seen.append(argv)
        import subprocess
        assert how["stdin"] == subprocess.DEVNULL, "the Azure CLI could wait for a key that nobody is asked to press"
        code, out, err = answers[tuple(argv[1:3])]
        return types.SimpleNamespace(returncode=code, stdout=out, stderr=err)
    redact = core.Redactor()
    az = Az(redact, run=run)
    assert az.maybe("group", "show", "--name", "rg-x") is None
    assert az.json("account", "show") == {"id": "sub-1"} and seen[-1][-2:] == ["--output", "json"]
    with pytest.raises(CloudError) as failure:
        az.maybe("vm", "show")
    assert "AADSTS700082" in str(failure.value) and "abcdefghijklmnopqrstuvwxyz0123" not in str(failure.value)
    token = az.token("https://api.fabric.microsoft.com")
    assert redact(f"sent {token}") == "sent [secret removed]"
    answers[("account", "get-access-token")] = (1, "", "ERROR: Please run 'az login'")
    with pytest.raises(Blocked) as stop:
        az.token("https://storage.azure.com")
    assert "az login --scope https://storage.azure.com/.default" in stop.value.action


def test_the_shell_adapter_shows_a_scripts_output_without_its_secrets(tmp_path, capsys):
    from deployer.cloud import Shell
    shell = Shell(tmp_path, core.Redactor(), out=sys.stdout)
    code, text = shell.run(["bash", "-c", f"echo 'using {CONNECTION}'; echo second; exit 7"])
    shown = capsys.readouterr().out
    assert code == 7 and KEY not in text and KEY not in shown and "second" in shown and "[connection string removed]" in shown
    with pytest.raises(CloudError, match="exit code 7"):
        shell.must(["bash", "-c", "exit 7"])
    assert shell.capture(["no-such-program-here"])[0] == 127


def test_the_eventhouse_adapter_reads_rows_and_turns_a_refusal_into_a_block():
    from deployer.cloud import Blocked, Kusto, http
    calls = []

    def request(method, url, token, body=None, headers=None, timeout=0, read=False):
        calls.append((method, url, body, read))
        if "refused" in body["csl"]:
            return 403, b"Forbidden"
        return 200, json.dumps({"Tables": [{"Columns": [{"ColumnName": "TableName"}, {"ColumnName": "Rows"}],
                                            "Rows": [["RawEvents", 5], ["TurbineTelemetry", 7]]}]}).encode()

    class TokenOnly:
        token = staticmethod(lambda resource: "t")
    kusto = Kusto(TokenOnly(), core.Redactor(), request=request)
    kusto._audience["https://cluster.example"] = "https://cluster.example"         # as read from the cluster's metadata
    assert kusto.rows("https://cluster.example", "db", ".show tables", mgmt=True) == [
        {"TableName": "RawEvents", "Rows": 5}, {"TableName": "TurbineTelemetry", "Rows": 7}]
    assert calls[0][1] == "https://cluster.example/v1/rest/mgmt" and calls[0][2] == {"db": "db", "csl": ".show tables"}
    kusto.rows("https://cluster.example", "db", "RawEvents | count")
    assert calls[1][1].endswith("/v1/rest/query")
    with pytest.raises(Blocked):
        kusto.rows("https://cluster.example", "db", "refused")
    with pytest.raises(CloudError, match="not https"):
        http("GET", "http://plain.example/x", "token")


def test_the_checkpoint_is_written_in_one_move_and_a_broken_one_is_not_guessed_at(tmp_path):
    state = core.State(tmp_path / "d", core.Redactor())
    state.mark("p1.x", "complete", detail=f"made with {CONNECTION}")
    assert KEY not in (tmp_path / "d" / "state.json").read_text()
    assert [path.name for path in (tmp_path / "d").iterdir()] == ["state.json"]            # no temporary file left behind
    (tmp_path / "d" / "state.json").write_text('{"steps": {"p1.x": ')
    with pytest.raises(core.Refused, match="cannot be read"):
        core.State(tmp_path / "d", core.Redactor())


# ------------------------------------------------------------------------------------------ a few more of the target
def test_status_shows_the_checkpoint_and_the_freshness_of_now_and_changes_nothing(deployed):
    writes = list(deployed.world.writes)
    code, text = deployed.run("status")
    assert code == 0 and deployed.world.writes == writes
    assert re.search(r"p1\.gate_telemetry\s+complete", text) and "p1.edge_host" in text and "(not looked at by the runner itself)" in text
    assert "Eventhouse, measured now: 688 readings from 12 turbines in the last 5 minutes, the newest 38 s old" in text
    assert "provisioned   yes" in text and "demo-ready    yes" in text
    # A stopped edge: everything is still provisioned and the gate stays passed, and the demo cannot be shown now
    deployed.world.vm["powerState"] = "VM deallocated"
    text = deployed.run("status")[1]
    assert "provisioned   yes" in text and "demo-ready    no" in text and "no fresh telemetry now: 0 readings from 0 turbines" in text
    assert "what holds: Lakehouse tables populated" in text and deployed.world.writes == writes
    # Fresh telemetry does not make a deployment ready for more than has been built: asked about Phase 2, of which nothing is there
    deployed.world.vm["powerState"] = "VM running"
    text = deployed.run("status", "--up-to", "phase2")[1]
    assert "provisioned   no: 25 of 33 steps complete; next: p2.prepared_views" in text
    assert re.search(r"demo-ready    no\n\s+- not everything is provisioned", text) and "demo-ready    yes" not in text
    assert "what holds: Eventhouse, measured now" in text and deployed.world.writes == writes


def test_status_without_an_option_speaks_of_what_the_last_plan_covered(deployed):
    """Until version 3.0.4 a status that named no phase spoke of Phase 1: a deployment that stood complete up to Phase 4
    read "25 of 25 steps complete", and the whole of it was only shown with every option of its plan typed again."""
    writes, me = list(deployed.world.writes), deployed.suffix
    text = deployed.run("status")[1]
    digest = deployed.state["last_plan"]
    assert f"Scope: that of this deployment's last plan ({digest}): up to phase1." in text and "25 of 25 steps complete" in text
    # the next plan goes further, and from then on a bare status speaks of that
    options = ("--allow-preview", "data-agent-sdk", PHASE5)
    wider = deployed.plan(ROLES, "--up-to", "phase4", *options)
    text = deployed.run("status")[1]
    assert f"Scope: that of this deployment's last plan ({wider}): up to phase4, with Phase 5." in text
    assert "p5b.agent" in text and "p4.deploy" in text and re.search(r"provisioned   no: 25 of \d+ steps complete; next: p2\.", text)
    assert f"Where deployment {me} stands, up to phase4:" in text
    # it is the plan's own catalogue: the step a preview adds is there with the preview and not without it
    assert "p3.data_agent" in text and "p3.operations_agent_item" not in text
    # not provisioned: the line that goes on is the apply line of that plan, as the plan printed it
    line = f"python3 tools/deploy.py apply --deployment {me} --approve {wider} --up-to phase4 --approve-role-changes --allow-preview data-agent-sdk {PHASE5}"
    assert f"To go on: the apply line of the last plan, {wider}, as that plan printed it." in text and f"\n  {line}\n" in text
    assert line in deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    # an option of scope given with status is taken as it is, as before
    text = deployed.run("status", "--up-to", "phase1")[1]
    assert "Scope: that of" not in text and "25 of 25 steps complete" in text and "p2." not in text
    text = deployed.run("status", "--up-to", "phase2")[1]
    assert "Scope: that of" not in text and "provisioned   no: 25 of 33 steps complete" in text
    assert "To go on: a plan with these options, and the apply line it prints:" in text
    assert f"\n  python3 tools/deploy.py plan --deployment {me} --up-to phase2\n" in text
    assert deployed.world.writes == writes                                  # status changed nothing, whatever it spoke of


def test_a_status_before_any_plan_speaks_of_phase_1(bench):
    bench.run("preflight")
    code, text = bench.run("status")
    assert code == 0 and "Scope: that of" not in text and f"Where deployment {bench.suffix} stands, up to phase1:" in text
    assert "By hand, for this deployment" not in text                         # no VM yet: no script of it to name


def test_status_lists_the_scripts_of_a_session_with_this_deployments_settings_in_front(deployed):
    """Stopping the VM, starting it and looking at the simulator are a person's, between two sessions. Typed from a guide
    they carried a word to replace, or nothing, and then went by whichever deployment the folder called current."""
    text = deployed.run("status")[1]
    settings = f"ENV_FILE=.deploy/{deployed.suffix}/demo.env"
    block = text.split("By hand, for this deployment, each line as it is typed:")[1].split("\n\n")[0]
    for line in ("bash infra/vm.sh status", "bash infra/vm.sh stop", "bash infra/vm.sh start"):
        assert f"\n  {settings} {line}\n" in block
    # and the one line that makes a terminal this deployment's, for the scripts the guides write without anything in front
    assert f"\n  export ENV_FILE={deployed.root / '.deploy' / deployed.suffix / 'demo.env'}\n" in block
    # nothing to replace; removing stays out of the runner; and so does the tool that sets wind, faults and limits
    assert "SUFFIX" not in block and "99-cleanup" not in text and "simctl" not in text and "inject" not in text
    assert not any("vm.sh stop" in call or "vm.sh start" in call for call in deployed.world.shell_calls)     # named, not run


def test_every_stop_of_an_apply_ends_with_the_line_to_run_next(deployed):
    """27 November 2026, asked three times in one deployment: "ok what's next?". And three refusals of that day came from
    lines put together by hand. An apply now ends with the command that comes next, with this deployment's values in it."""
    me = deployed.suffix
    # Phase 1 is complete: the plan of the phases after it, as it is typed, and the same with the two previews
    code, text = deployed.apply(ROLES)
    assert code == 0 and "provisioned   yes: 25 of 25" in text
    tail = text.rsplit("\n  demo-ready ", 1)[1]
    assert "Further, when you want it: Phases 2 to 4. Run this plan, read it, and run the apply line it prints as it stands:" in tail
    assert f"\n  python3 tools/deploy.py plan --deployment {me} --up-to phase4 --approve-role-changes\n" in tail
    assert f"\n  python3 tools/deploy.py plan --deployment {me} --up-to phase4 --approve-role-changes --allow-preview data-agent-sdk --allow-preview operations-agent\n" in tail
    # a block that is a statement of yours: the same line with the confirmation at its end
    options = ("--allow-preview", "data-agent-sdk", *AGENT)
    digest = deployed.plan(ROLES, "--up-to", "phase4", *options)
    line = f"python3 tools/deploy.py apply --deployment {me} --approve {digest} --up-to phase4 --approve-role-changes --allow-preview data-agent-sdk --allow-preview operations-agent"
    code, text = deployed.run("apply", "--approve", digest, ROLES, "--up-to", "phase4", *options)
    assert code == core.EXIT_BLOCKED and "blocked  phase3.tenant_settings" in text
    assert text.rstrip().endswith("Next: what the block above says. Then this line, which ends with your word that the step is done:\n"
                                  f"  {line} --confirm phase3.tenant_settings")
    # a block that is something to do: the same line, as it stands
    code, text = deployed.run("apply", "--approve", digest, ROLES, "--up-to", "phase4", *options, "--confirm", "phase3.tenant_settings")
    assert code == core.EXIT_BLOCKED and "blocked  p3.operations_agent_item" in text
    assert text.rstrip().endswith(f"Next: what the block above says. Then this line again, as it stands:\n  {line}")
    assert deployed.run(*line.split()[2:])[0] == core.EXIT_BLOCKED            # the printed line is a command the runner takes
    # the person makes the agent; the tenant setting of Phase 4 is the next statement of theirs
    portal_agent(deployed, playbook={"RuleDefinitions": [{}, {}, {}]}, shouldRun=True)
    code, text = deployed.run(*line.split()[2:])
    assert code == core.EXIT_BLOCKED and text.rstrip().endswith(f"  {line} --confirm phase4.tenant_settings")
    code, text = deployed.run(*line.split()[2:], "--confirm", "phase4.tenant_settings")
    assert code == 0, text[-1500:]
    # Phases 1 to 4 are complete: Phase 5 is named as what it is, off unless asked for, with its plan line
    tail = text.rsplit("\n  demo-ready ", 1)[1]
    assert "Further, when you want it: Phase 5, a command from Fabric back to the edge, off unless you ask for it." in tail
    assert "Leave the operations agent as it is until the apply of this plan stops at p5b.agent" in tail
    assert f"\n  python3 tools/deploy.py plan --deployment {me} --up-to phase4 --approve-role-changes --allow-preview data-agent-sdk --allow-preview operations-agent {PHASE5}\n" in tail
    assert "--confirm" not in tail.split("Further, when you want it")[1]      # nothing is confirmed for the reader
    # no line of all this holds a word to replace
    for word in ("SUFFIX", "PLAN", "REGION", " ID"):
        assert word not in tail.split("Further, when you want it")[1]
    # provisioned is not demo-ready: what a person can give for it, each as a whole line, before what goes further
    build = re.search(r"--app-check ([0-9a-f]{12}),eventhouse,SECONDS", tail)[1]
    assert tail.index("Next, for demo-ready, each when you have it:") < tail.index("Further, when you want it")
    assert f"  the operations agent's message, once you have seen it in Teams:\n    {line} --confirm p3.agent_message\n" in tail
    assert "SECONDS is the age of the newest reading it shows on that route, as a number:\n" f"    {line} --app-check {build},eventhouse,SECONDS\n" in tail
    # the word typed as it stands is refused and explained; with the number it is taken, and the line for it is gone
    code, text = deployed.run(*line.split()[2:], "--app-check", f"{build},eventhouse,SECONDS")
    assert code == core.EXIT_REFUSED and "stands for a value in the guides and is not one" in text
    code, text = deployed.run(*line.split()[2:], "--app-check", f"{build},eventhouse,40")
    tail = text.rsplit("\n  demo-ready ", 1)[1]
    assert code == 0 and "--app-check" not in tail and "Next, for demo-ready:\n  the operations agent's message" in tail
    code, text = deployed.run(*line.split()[2:], "--confirm", "p3.agent_message")
    assert code == 0 and "demo-ready    yes" in text and "Next, for demo-ready" not in text and "Further, when you want it: Phase 5" in text
    # status says the same, with the apply line of the last plan
    wall = deployed.wall[0]
    deployed.wall[0] += 13 * 3600                                             # the check was read more than twelve hours ago
    text = deployed.run("status")[1]
    assert "Next, for demo-ready:\n  the twin's connection check" in text and f"    {line} --app-check {build},eventhouse,SECONDS\n" in text
    deployed.wall[0] = wall


def test_a_step_that_failed_ends_with_the_same_line_and_a_refused_apply_with_the_plan_to_make(bench):
    digest = bench.plan(ROLES)
    line = f"python3 tools/deploy.py apply --deployment {bench.suffix} --approve {digest} --approve-role-changes"
    bench.world.fail_script = "infra/01-create-edge-vm.sh"
    code, text = bench.run("apply", "--approve", digest, ROLES, "--confirm", SETTINGS)
    assert code == core.EXIT_FAILED and "FAILED   p1.edge_vm" in text
    assert text.rstrip().endswith(f"Next: repair what the lines above name. Then this line again, as it stands:\n  {line}")
    bench.world.fail_script = ""
    # something still running in Fabric: the same line, later. The confirmation was kept and is not asked for twice
    bench.world.slow = {"eventhouse"}
    code, text = bench.run("apply", "--approve", digest, ROLES)
    assert code == core.EXIT_RUNNING and text.rstrip().endswith(f"Next: nothing but to wait. In a few minutes, this line again, as it stands:\n  {line}")
    next(iter(bench.world.operations.values()))["finish"] = True
    bench.world.slow = set()
    # an approval added to the line makes another plan of it: the refusal ends with the plan to run, written out
    code, text = bench.run("apply", "--approve", digest, "--confirm", SETTINGS)
    assert code == core.EXIT_REFUSED and "the plan was made with --approve-role-changes, and this apply leaves it out" in text
    assert text.rstrip().endswith(f"That plan:\n  python3 tools/deploy.py plan --deployment {bench.suffix}")
    code, text = bench.run("apply", "--approve", "0123456789ab", ROLES, "--up-to", "phase2")
    assert code == core.EXIT_REFUSED and text.rstrip().endswith(f"That plan:\n  python3 tools/deploy.py plan --deployment {bench.suffix} --up-to phase2 --approve-role-changes")


def test_a_plan_that_covers_less_than_the_one_before_it_says_so_with_the_line_of_the_wider_one(deployed):
    """An update of the repository costs one new plan. Typed without its options, that plan covers Phase 1 only, its apply
    finds everything done, and what the update was for, a new build of the app for instance, stays undone."""
    me, options = deployed.suffix, ("--allow-preview", "data-agent-sdk", PHASE5)
    assert "covers less than" not in deployed.run("plan", ROLES)[1]                     # the same scope again: nothing to say
    wide = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert "covers less than" not in wide                                              # wider: nothing to say
    text = deployed.run("plan", ROLES)[1]
    assert "This plan covers less than the one before it, which went up to phase4, with Phase 5." in text
    assert text.rstrip().endswith(f"python3 tools/deploy.py plan --deployment {me} --up-to phase4 --approve-role-changes --allow-preview data-agent-sdk {PHASE5}")
    # and the plan itself is still the plan that was asked for
    assert f"python3 tools/deploy.py apply --deployment {me} --approve {deployed.state['last_plan']} --approve-role-changes\n" in text
    # Phase 5 left out is less too
    deployed.run("plan", ROLES, "--up-to", "phase4", *options)
    text = deployed.run("plan", ROLES, "--up-to", "phase4", "--allow-preview", "data-agent-sdk")[1]
    assert "This plan covers less than the one before it, which went up to phase4, with Phase 5." in text


def test_a_deployment_that_has_its_resource_group_is_not_moved_by_an_option(deployed):
    region, writes = deployed.cfg["LOCATION"], list(deployed.world.writes)
    other = "westus3" if region != "westus3" else "eastus2"
    code, text = deployed.run("plan", ROLES, "--edge-region", other)
    assert code == core.EXIT_REFUSED and f"this deployment made its resource group in {region}" in text
    assert "For another one: python3 tools/deploy.py plan --new" in text
    assert deployed.cfg["LOCATION"] == region and deployed.world.writes == writes
    # the region it has is no change, and is taken
    assert deployed.run("plan", ROLES, "--edge-region", region)[0] == 0 and deployed.cfg["LOCATION"] == region


def test_on_a_line_that_large_answers_do_not_cross_the_iot_operations_script_is_handed_over_and_not_started(bench):
    # 26 November 2026: from a workstation that got 5 kB a second from Azure, `az iot ops init` stood for ninety minutes,
    # twice. The script finished from Azure Cloud Shell with the deployment's settings, and the apply went on from there.
    bench.world.slow_line = True
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_BLOCKED and "blocked  p1.iot_operations" in text, text[-900:]
    assert "did not arrive on this computer within 45 seconds" in text and "Azure Cloud Shell" in text
    assert 'ENV_FILE="$HOME/demo.env" bash infra/04-deploy-iot-operations.sh' in text and f".deploy/{bench.suffix}/demo.env" in text
    assert not [c for c in bench.world.shell_calls if "04-deploy-iot-operations" in c]        # the script was not started
    # the operator ran it elsewhere: the instance is there, the next apply asks for no large answer and goes on to the end
    bench.world.instance = {"id": "/subscriptions/sub-1111/x/instances/aio", "name": "aio", "properties": {"provisioningState": "Succeeded"}}
    asked = bench.world.large_answers
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == 0 and "done     p1.iot_operations" in text and bench.world.large_answers == asked
    # and where the line is good, the answer is asked for once, said, and the script runs
    other = Bench(bench.root.parent / "fast")
    code, text = other.apply(ROLES, confirm=[SETTINGS])
    assert code == 0 and "a large answer from Azure arrived in" in text and other.world.large_answers == 1


def test_a_confirmation_keeps_the_time_it_was_first_given(deployed):
    first = deployed.state["confirmed"][SETTINGS]
    code, _ = deployed.apply(ROLES, confirm=[SETTINGS])
    assert code == 0 and deployed.state["confirmed"][SETTINGS] == first


def test_role_assignments_that_azure_lists_a_little_later_are_waited_for_and_not_made_twice(bench):
    # The first apply on a tenant, 25 November 2026: "the step ran without an error, and its result is not there.
    # 0 of 2 role assignments are there", seconds after `az role assignment create` had returned twice.
    bench.world.role_lag = 3
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == 0 and "FAILED" not in text, text[-800:]
    assert "p1.vm_identity_roles: the VM's identity holds Arc onboarding and Reader" in text
    assert len([w for w in bench.world.writes if w.startswith("az role assignment create")]) == 2
    # a list that stays empty for longer than the step waits is still a failure, and the next apply makes nothing twice
    other = Bench(bench.root.parent / "slow"); other.world.role_lag = 10_000
    code, text = other.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_FAILED and "0 of 2 role assignments are there" in text
    other.world.role_reads_empty = 0
    code, text = other.apply(ROLES, confirm=[SETTINGS])
    assert code == 0 and len([w for w in other.world.writes if w.startswith("az role assignment create")]) == 2


def test_a_setting_changed_by_hand_in_a_deployment_comes_before_the_profile(bench):
    # Found on 25 November while a first deployment waited for its apply: the shutdown hour, changed in the deployment's
    # settings, was put back from the profile by the next plan, without a word, because the profile had been saved from
    # this very deployment and "from the profile" had never been recorded for it.
    code, text = bench.run("plan", ROLES, "--edge-region", "southcentralus", "--vm-size", "Standard_D8s_v7 Standard_D8s_v6", "--save-profile", answers=[])
    assert code == 0, text
    first = re.search(r"Plan (\w+)", text).group(1)
    env = bench.env
    env.write_text(env.read_text().replace('VM_AUTO_SHUTDOWN_UTC="0800"', 'VM_AUTO_SHUTDOWN_UTC="1200"'))
    code, text = bench.run("plan", ROLES, answers=[])
    assert code == 0 and bench.cfg["VM_AUTO_SHUTDOWN_UTC"] == "1200", text[-600:]
    assert re.search(r"Plan (\w+)", text).group(1) != first          # and the change is one the approval sees
    code, text = bench.run("apply", "--approve", first, ROLES)
    assert code == core.EXIT_REFUSED and 'settings.VM_AUTO_SHUTDOWN_UTC: was "0800", is now "1200"' in text, text[-500:]
    # the next deployment of the subscription still starts from the profile, where the hour is the one that was saved
    code, text = bench.run("plan", ROLES, "--new", answers=[])
    assert code == 0 and bench.cfg["VM_AUTO_SHUTDOWN_UTC"] == "0800" and bench.cfg["VM_SIZE"] == "Standard_D8s_v7 Standard_D8s_v6"


def test_no_hint_shows_an_apply_line_that_apply_would_refuse(bench):
    # Seen on a tenant on 25 November: the hint of a step of the operator's read "apply --approve <plan> --confirm ...",
    # without the deployment that apply insists on. The one line to copy is the one the plan ends with.
    text = bench.run("plan", ROLES, "--up-to", "phase4", PHASE5A)[1]
    lines = [row for row in text.splitlines() if "tools/deploy.py apply" in row]
    assert lines and all("--deployment " in row for row in lines), lines
    assert "the apply line the plan ends with, and --confirm phase1.tenant_settings added to it" in text


def test_what_an_apply_made_and_did_not_live_to_write_down_is_recognised_by_its_mark(deployed):
    state_file = deployed.root / ".deploy" / deployed.cfg["DEPLOYMENT_SUFFIX"] / "state.json"
    state = json.loads(state_file.read_text())
    group, workspace = state["target"].pop("resource_group_id"), state["target"].pop("workspace_id")
    state_file.write_text(json.dumps(state))
    writes = list(deployed.world.writes)
    code, text = deployed.apply(ROLES)
    assert code == 0, text
    assert deployed.world.writes == writes and deployed.state["target"]["resource_group_id"] == group
    assert deployed.state["target"]["workspace_id"] == workspace


def test_a_workspace_moved_to_another_capacity_stops_the_runner(deployed):
    deployed.world.workspaces[0]["capacityId"] = "cap-9999"
    code, text = deployed.run("plan", ROLES)
    assert "BLOCKED" in text and "Someone moved it" in text
    assert deployed.run("apply", "--approve", re.search(r"^Plan (\w+)$", text, re.M)[1], ROLES)[0] == core.EXIT_BLOCKED


def test_a_new_deployment_gets_every_generated_name_anew_and_together(bench):
    bench.plan()
    first = bench.cfg
    code, text = bench.run("plan", "--new")
    second = bench.cfg
    assert code == 0 and second["DEPLOYMENT_SUFFIX"] != first["DEPLOYMENT_SUFFIX"]
    assert second["RESOURCE_GROUP"].endswith(second["DEPLOYMENT_SUFFIX"]) and second["STORAGE_ACCOUNT_NAME"] == "sawindfarm" + second["DEPLOYMENT_SUFFIX"]
    assert second["SUBSCRIPTION_ID"] == first["SUBSCRIPTION_ID"] and bench.world.writes == []
    # a name edited by hand is refused: the names of a deployment go together
    names.write_env(bench.env, {"VM_NAME": "my-own-vm"})
    code, text = bench.run("plan")
    assert code == core.EXIT_REFUSED and "VM_NAME no longer carry the suffix" in text


def test_a_missing_tool_and_a_missing_right_are_named_and_nothing_is_widened(bench):
    bench.world.missing_tools = {"ssh"}
    code, text = bench.run("preflight")
    assert code == core.EXIT_BLOCKED and "Not on this computer: ssh" in text
    bench.world.missing_tools = set()
    bench.world.may_create_workspaces = False
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_BLOCKED and "blocked  p1.workspace" in text and "Contributor permissions" in text
    assert bench.world.workspaces == [] and len(bench.world.role_assignments) == 2       # the two on the resource group, no more
    bench.world.may_create_workspaces = True
    assert bench.apply(ROLES)[0] == 0


def test_a_long_apply_gets_a_new_token_before_the_old_one_ends():
    from deployer.cloud import RunnerFabric
    asked, now = [], [0.0]

    class OneAz:
        def token(self, resource):
            asked.append(resource)
            return f"token-{len(asked)}-padding-padding"
    fabric = RunnerFabric(OneAz(), clock=lambda: now[0], api="https://127.0.0.1:9/v1", sleep=lambda seconds: None)
    assert fabric._token.startswith("token-1")
    now[0] = 1300.0
    with pytest.raises(CloudError):           # nothing listens there; the token is renewed before the attempt
        fabric.call("GET", "workspaces")
    assert len(asked) == 2 and fabric._token.startswith("token-2")


# ------------------------------------------------------------------------------------------ after the first run on a tenant
def test_every_check_is_announced_as_it_starts_so_that_waiting_does_not_look_like_a_hang(bench):
    """25 November 2026, 09:47: preflight printed one line and then nothing, and the user asked whether that was expected."""
    code, text = bench.run("preflight", "--up-to", "phase4")
    rows = text.splitlines()
    notice = next(i for i, row in enumerate(rows) if row.startswith("Looking at "))
    assert "changes nothing" in rows[notice] and "can take a few minutes" in rows[notice]
    announced = [row.split()[2].rstrip(":") for row in rows if row.startswith("  looking at ")]
    assert announced[:4] == ["pre.tools", "pre.signin", "pre.extensions", "pre.rights"] and "pre.region" in announced and "p4.node" in announced
    assert rows.index("Target") > max(i for i, row in enumerate(rows) if row.startswith("  looking at "))   # the table comes after
    assert "  looking at p1.workspace" in bench.run("plan")[1]
    # a check that took long says how long, which is where the first real numbers come from
    real = bench.adapters

    class Slow(FakeAz):
        def maybe(self, *args, timeout=0):
            if args[:1] == ("rest",) and "Microsoft.Compute/skus" in " ".join(args):
                bench.now[0] += 74
            return super().maybe(*args, timeout=timeout)
    bench.adapters = lambda redact: dict(real(redact), az=Slow(bench.world, redact))
    rows = bench.run("preflight", "--recheck")[1].splitlines()
    assert rows[next(i for i, row in enumerate(rows) if "looking at pre.region" in row) + 1] == "    74 s"
    assert sum(1 for row in rows if re.fullmatch(r"    \d+ s", row)) == 1


def test_one_check_that_cannot_be_made_is_one_line_and_the_others_are_still_made(bench):
    real = bench.adapters

    class Slow(FakeAz):
        def maybe(self, *args, timeout=0):
            if args[:2] == ("provider", "show"):
                raise CloudError("az provider show did not answer within 180 seconds.")
            return super().maybe(*args, timeout=timeout)
    bench.adapters = lambda redact: dict(real(redact), az=Slow(bench.world, redact))
    code, text = bench.run("preflight")
    assert code == core.EXIT_BLOCKED and "FAILED" not in text
    assert "could not be looked at: az provider show" in text and "Run the same command again" in text
    assert re.search(r"pre\.capacity\s+done", text) and re.search(r"pre\.region\s+done", text)


def test_the_vm_sizes_are_asked_with_one_filtered_call_that_cannot_stop_a_run(bench):
    """25 November 2026, 09:53: `az vm list-skus --location did not answer within 300 seconds`, and preflight ended there."""
    world = bench.world
    world.refused = {"Standard_D8s_v5": "NotAvailableForSubscription"}
    code, text = bench.run("preflight")
    assert "VM size Standard_D8s_v6 is offered (Standard_D8s_v5, Standard_D8as_v5, Standard_D8as_v6, Standard_D8as_v7 not offered)" in text
    # none of them: a block that names each size with its reason
    world.refused = {name: "NotAvailableForSubscription" for name in world.skus}
    text = bench.run("preflight", "--recheck")[1]
    assert "None of the sizes in VM_SIZE is offered" in text and "Standard_D8s_v7: NotAvailableForSubscription" in text
    assert "Standard_D8as_v5: not known in southcentralus" in text
    # the question cannot be asked: said in one line as NOT CHECKED, never as done, and no reason to stop
    world.refused = {"Standard_D8s_v5": "NotAvailableForSubscription"}
    real, unanswered = bench.adapters, []

    class Deaf(FakeAz):
        def maybe(self, *args, timeout=0):
            if args[:1] == ("rest",) and "Microsoft.Compute/skus" in " ".join(args):
                unanswered.append(timeout)
                raise CloudError("az rest --method get did not answer within 60 seconds.")
            return super().maybe(*args, timeout=timeout)
    bench.adapters = lambda redact: dict(real(redact), az=Deaf(world, redact))
    text = bench.run("preflight")[1]              # a block is not kept: the question is asked again without --recheck
    assert re.search(r"pre\.region\s+NOT CHECKED", text) and not re.search(r"pre\.region\s+done", text)
    assert "could not be read" in text and "p1.edge_vm tries the sizes of VM_SIZE in their order" in text
    assert unanswered == [60]
    # the apply does not ask a third and a fourth time, and the script is told to try the sizes instead of asking for itself
    assert bench.apply(ROLES, confirm=[SETTINGS])[0] == 0 and unanswered == [60]
    assert world.vm_env.get("VM_SIZE_SKIP_CHECK") == "1" and "VM_SIZE_OFFERED" not in world.vm_env


def test_the_vm_script_is_handed_the_sizes_that_were_checked_and_the_question_ends_with_the_vm(bench):
    bench.world.refused = {"Standard_D8s_v5": "NotAvailableForSubscription"}
    assert bench.apply(ROLES, confirm=[SETTINGS])[0] == 0
    assert bench.world.vm_env["VM_SIZE_OFFERED"] == "Standard_D8s_v6 Standard_D8s_v7"
    asked = bench.world.sku_calls
    code, text = bench.run("plan", ROLES)
    assert bench.world.sku_calls == asked and "the VM exists, so its size is no longer a question" in text


def test_a_missing_cli_extension_is_the_operators_to_install_and_is_never_asked_for_on_the_way(bench):
    bench.world.extensions = ["ssh"]
    code, text = bench.run("preflight")
    assert code == core.EXIT_BLOCKED and "az extension add --name azure-iot-ops --yes" in text and "nobody would see the question" in text
    # and the cluster is read as a plain resource: the fake fails the test on any `az connectedk8s`, which a workstation may lack
    bench.world.extensions = ["azure-iot-ops"]
    assert bench.apply(ROLES, confirm=[SETTINGS])[0] == 0


# ------------------------------------------------------------------------------------------ after the second run on a tenant
PPU = {"id": "c0ffee00-0000-0000-0000-00000000pp30", "displayName": "Premium Per User - Reserved", "sku": "PP3",
       "region": "Central US", "state": "Active"}
ELSEWHERE = "7c1e2d3f-0000-0000-0000-0000000trial"


def as_on_the_tenant(world) -> None:
    """25 November 2026, 10:09: the only capacity Fabric listed was Premium Per User; the existing workspace ran on another."""
    world.capacities = [dict(PPU)]
    world.workspaces = [{"id": "ws-by-hand", "displayName": "WindFarmDigitalTwin", "description": "", "capacityId": ELSEWHERE},
                        {"id": "ws-mine", "displayName": "My workspace", "description": "", "type": "Personal"}]


def set_capacity(bench, value: str) -> None:
    names.write_env(bench.env, {"FABRIC_CAPACITY_ID": value})


def test_a_capacity_that_cannot_hold_fabric_items_is_never_chosen_and_never_accepted(bench):
    """The second issue took "the only capacity you see" for "the capacity to use", wrote a Premium Per User capacity
    into the settings, showed `done`, and called it a paid capacity for Phase 3."""
    as_on_the_tenant(bench.world)
    code, text = bench.run("preflight", "--up-to", "phase3")
    assert code == core.EXIT_BLOCKED and bench.cfg["FABRIC_CAPACITY_ID"] == ""             # nothing chosen, nothing written
    assert re.search(r"pre\.capacity\s+BLOCKED", text) and "Fabric lists 0 for you that can hold the demo" in text
    assert f"{PPU['id']}  Premium Per User - Reserved (PP3, Central US)  -> cannot hold the demo: a Premium Per User capacity" in text
    assert f"{ELSEWHERE}  used by: WindFarmDigitalTwin" in text and "My workspace" not in text
    assert "capacity        not chosen yet" in text
    # the ID the second issue wrote: refused by what it is, with the same list to choose from
    set_capacity(bench, PPU["id"])
    code, text = bench.run("preflight", "--up-to", "phase3")
    assert code == core.EXIT_BLOCKED and "FABRIC_CAPACITY_ID names Premium Per User - Reserved (PP3, Central US): a Premium Per User capacity" in text
    assert "cannot be created on it" in text and f"{ELSEWHERE}  used by: WindFarmDigitalTwin" in text
    assert f"capacity        Premium Per User - Reserved (PP3, Central US)  {PPU['id']}" in text     # the target names it
    assert re.search(r"p3\.capacity\s+BLOCKED", text) and "a paid capacity" not in text.split("p3.capacity")[2].split("\n")[1]
    # an ID nobody has
    set_capacity(bench, "cap-nowhere")
    text = bench.run("preflight")[1]
    assert "Fabric lists no capacity with that ID for you, and no workspace you can open runs on it" in text
    assert bench.world.writes == []


def test_a_capacity_fabric_does_not_list_is_accepted_as_not_checked_and_the_workspace_decides(bench):
    as_on_the_tenant(bench.world)
    bench.plan()
    set_capacity(bench, ELSEWHERE)
    code, text = bench.run("plan", ROLES, "--up-to", "phase3")
    assert re.search(r"pre\.capacity\s+NOT CHECKED", text) and "is not in the list Fabric gives you" in text
    assert "Workspaces you can open run on it (WindFarmDigitalTwin)" in text and "Contributor permissions" in text
    assert f"capacity        {ELSEWHERE}  (not in the list of capacities Fabric gives you)" in text
    assert re.search(r"p3\.capacity\s+NOT CHECKED", text) and "cannot read whether it is a paid one" in text
    # Fabric refuses the workspace on that capacity: a block that names the capacity, and nothing half-made
    bench.world.closed_capacities = {ELSEWHERE}
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_BLOCKED and "blocked  p1.workspace" in text and f"on capacity {ELSEWHERE}" in text
    assert "put another capacity into FABRIC_CAPACITY_ID" in text and len(bench.world.workspaces) == 2
    # it lets him: the workspace is made there, and the deployment goes on to the end of Phase 1
    bench.world.closed_capacities = set()
    code, text = bench.apply(ROLES)
    assert code == 0, text
    made = next(entry for entry in bench.world.workspaces if entry["displayName"] == bench.cfg["FABRIC_WORKSPACE_NAME"])
    assert made["capacityId"] == ELSEWHERE and "unchecked pre.capacity" in text


@pytest.mark.parametrize("sku, kind", [("F2", "fabric"), ("F64", "fabric"), ("FT1", "trial"), ("Trial", "trial"), ("P1", "premium"),
                                       ("PP3", "per-user"), ("A4", "embedded"), ("EM3", "embedded"), ("DCT1", "unknown"),
                                       ("", "unknown"), (None, "unknown")])
def test_what_a_capacity_can_hold_is_read_from_its_sku(sku, kind):
    assert steps.capacity_kind(sku) == kind
    assert (kind in steps.CAN_HOLD) + (kind in steps.CANNOT_HOLD) + (kind == "unknown") == 1


def test_one_usable_capacity_and_no_other_in_sight_is_taken_and_two_candidates_are_a_choice(bench):
    bench.world.capacities.append(dict(PPU))                       # a second one that cannot hold the demo is no rival
    text = bench.run("preflight")[1]
    assert bench.cfg["FABRIC_CAPACITY_ID"] == "cap-0001" and "capacity existing cap-0001 (the only capacity in sight that can hold the demo)" in text
    assert "capacity        demo-capacity (F64, South Central US)  cap-0001" in text
    # with a workspace on a capacity that is not listed there are two candidates, and the runner does not pick
    set_capacity(bench, "")
    bench.world.workspaces = [{"id": "ws-other", "displayName": "Sales", "description": "", "capacityId": ELSEWHERE}]
    code, text = bench.run("preflight")
    assert code == core.EXIT_BLOCKED and bench.cfg["FABRIC_CAPACITY_ID"] == "" and "with others in use by your workspaces" in text
    assert "cap-0001  demo-capacity (F64, South Central US)  -> can hold the demo: a Fabric capacity" in text
    # a paused capacity is said to be paused, and is not resumed
    bench.world.workspaces, bench.world.capacities[0]["state"] = [], "Inactive"
    set_capacity(bench, "cap-0001")
    text = bench.run("preflight")[1]
    assert "Capacity demo-capacity (F64, South Central US) is Inactive" in text and "does not change a capacity" in text


class Unanswered(FakeAz):
    """The two calls with large answers stand until the time limit, as on the workstation of 25 November."""
    asked: list = []

    def maybe(self, *args, timeout=0):
        text = " ".join(args)
        if args[:1] == ("rest",) and ("Microsoft.Compute/skus" in text or "roleAssignments" in text and "assignedTo" in text):
            Unanswered.asked.append("sizes" if "skus" in text else "roles")
            raise CloudError(f"az rest --method get did not answer within {timeout} seconds.")
        return super().maybe(*args, timeout=timeout)


@pytest.fixture
def slow_line(bench):
    Unanswered.asked = []
    real = bench.adapters
    bench.adapters = lambda redact: dict(real(redact), az=Unanswered(bench.world, redact))
    return bench


def test_what_could_not_be_checked_is_never_called_done(slow_line):
    """The second issue printed `pre.rights  done  ... could not read your roles`."""
    code, text = slow_line.run("preflight")
    for step in ("pre.rights", "pre.region"):
        assert re.search(rf"{re.escape(step)}\s+NOT CHECKED", text) and not re.search(rf"{re.escape(step)}\s+done", text)
    assert "your roles could not be read (az rest --method get did not answer within 60 seconds.)" in text
    assert " 2 not checked," in text and "NOT CHECKED: the runner could not read it. It does not stop the deployment" in text
    assert code == core.EXIT_BLOCKED and "Preflight: 1 things need you" in text          # the tenant settings; not the two checks
    code, text = slow_line.apply(ROLES, confirm=[SETTINGS])
    assert code == 0, text
    assert "unchecked pre.rights:" in text and "unchecked pre.region:" in text and "done     pre.rights" not in text
    assert "confirmed phase1.tenant_settings:" in text
    plan = slow_line.run("plan", ROLES)[1]
    # the VM exists now, so its size is no longer a question; the roles stay what they were: not read
    assert re.search(r"phase1\.tenant_settings\s+confirmed by you", plan) and " 1 confirmed by you, 1 not checked," in plan
    assert re.search(r"pre\.rights\s+NOT CHECKED", plan) and re.search(r"pre\.region\s+done", plan)
    status = slow_line.run("status")[1]
    assert status.count("(not looked at by the runner itself)") >= 3


def test_preflight_shows_no_plan_to_approve(bench):
    """The second issue ended preflight with `Plan a45d1f787e4f`, which no apply would have taken."""
    text = bench.run("preflight", "--up-to", "phase4")[1]
    assert not re.search(r"^Plan ", text, re.M) and not re.search(r"--approve [0-9a-f]{12}", text)
    # the plan to make is written out with this deployment in it, and says what the approval in it is for
    assert f"Preflight is not a plan. The plan to read and approve:\n  python3 tools/deploy.py plan --deployment {bench.suffix} --up-to phase4 --approve-role-changes\n" in text
    assert "--approve-role-changes in that line allows the role assignments the plan lists" in text
    assert re.search(r"^Plan \w{12}$", bench.run("plan", "--up-to", "phase4")[1], re.M)


def test_your_roles_are_read_with_one_small_question_and_never_with_the_slow_one(bench):
    """`az role assignment list` fetches every role definition to print names; the fake fails the test if it is asked."""
    world = bench.world
    text = bench.run("preflight")[1]
    assert re.search(r"pre\.rights\s+done", text) and "roles on the subscription: Owner" in text and world.role_calls == 1
    world.my_roles = ["Contributor"]
    text = bench.run("preflight", "--recheck")[1]
    assert re.search(r"pre\.rights\s+done", text) and "You hold none of the roles that assign roles" in text
    world.my_roles = ["Reader", "Corp Custom Operator"]                 # a role the runner has no ID for
    text = bench.run("preflight", "--recheck")[1]
    assert re.search(r"pre\.rights\s+NOT CHECKED", text) and "1 role(s) on the subscription that the runner does not know by their ID, and Reader" in text
    world.my_roles = []
    code, text = bench.run("preflight", "--recheck")
    assert re.search(r"pre\.rights\s+BLOCKED", text) and "Your roles on the subscription are: none" in text
    # a role held above the resource group counts for the VM's identity, one below it does not
    assert steps.covers("/subscriptions/s", "/subscriptions/s/resourceGroups/rg") and steps.covers("/", "/subscriptions/s/resourceGroups/rg")
    assert steps.covers("/subscriptions/S/resourceGroups/RG", "/subscriptions/s/resourceGroups/rg")
    assert not steps.covers("/subscriptions/s/resourceGroups/rg/providers/x/y/z", "/subscriptions/s/resourceGroups/rg")
    assert not steps.covers("/subscriptions/s/resourceGroups/rg-other", "/subscriptions/s/resourceGroups/rg")


def test_a_question_that_stood_without_an_answer_is_not_asked_again_by_every_run(slow_line):
    """25 November 2026, 10:09: 180 s and 120 s of waiting in preflight, due again in every plan and twice in every apply."""
    slow_line.run("preflight")
    assert Unanswered.asked == ["roles", "sizes"]
    text = slow_line.run("plan", ROLES)[1]
    assert Unanswered.asked == ["roles", "sizes"] and text.count("--recheck asks again]") == 4      # and the providers and the quota
    assert re.search(r"pre\.region\s+NOT CHECKED", text)                # kept as what it was, not promoted
    assert slow_line.apply(ROLES, confirm=[SETTINGS])[0] == 0 and Unanswered.asked == ["roles", "sizes"]
    # asked again: on request, after twelve hours, and when what the answer depends on has changed
    slow_line.run("plan", ROLES, "--recheck")
    assert Unanswered.asked == ["roles", "sizes", "roles"]              # the VM exists: its size is no longer a question
    slow_line.wall[0] += 11 * 3600
    assert "[asked 11 h ago; --recheck asks again]" in slow_line.run("plan", ROLES)[1] and len(Unanswered.asked) == 3
    slow_line.wall[0] += 2 * 3600
    slow_line.run("plan", ROLES)
    assert Unanswered.asked == ["roles", "sizes", "roles", "roles"]


def test_a_kept_answer_is_for_the_settings_it_was_read_with_and_a_block_is_never_kept(bench):
    world = bench.world
    world.unregistered = {"Microsoft.IoTOperations"}
    assert "do az provider register --subscription sub-1111" in bench.run("preflight")[1]
    world.unregistered = set()
    assert re.search(r"pre\.providers\s+done\s+Resource providers registered\n\s+11 resource providers registered\n", bench.run("preflight")[1])
    asked = world.sku_calls
    bench.run("preflight")
    assert world.sku_calls == asked
    names.write_env(bench.env, {"VM_SIZE": "Standard_D8s_v7 Standard_D8s_v6"})
    text = bench.run("preflight")[1]
    assert world.sku_calls == asked + 1 and "VM size Standard_D8s_v7 is offered" in text
    # the sizes that were read reach the script from the checkpoint, without another question
    assert bench.apply(ROLES, confirm=[SETTINGS])[0] == 0 and world.sku_calls == asked + 1
    assert world.vm_env["VM_SIZE_OFFERED"] == "Standard_D8s_v7 Standard_D8s_v6" and "VM_SIZE_SKIP_CHECK" not in world.vm_env


def test_a_plan_made_while_an_apply_runs_reads_the_checkpoint_and_writes_nothing_to_it(deployed):
    folder = deployed.root / ".deploy" / deployed.cfg["DEPLOYMENT_SUFFIX"]
    (folder / "apply.lock").write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname(), "started": "2026-11-25T16:00:00Z"}))
    before = (folder / "state.json").read_bytes()
    deployed.wall[0] += 60
    code, text = deployed.run("plan", ROLES, "--recheck")              # would clear and rewrite what was kept
    assert code == 0 and "An apply is running against this deployment" in text and "writes nothing to the checkpoint" in text
    assert (folder / "state.json").read_bytes() == before
    # a lock left by a process that has ended is nobody's
    (folder / "apply.lock").write_text(json.dumps({"pid": 2 ** 22 + 12345, "host": socket.gethostname(), "started": "x"}))
    text = deployed.run("plan", ROLES, "--recheck")[1]
    assert "An apply is running" not in text and (folder / "state.json").read_bytes() != before


# ------------------------------------------------------------------------------------------ after the run of 25 November, 15:40
def test_a_gate_the_runner_measures_is_not_shown_as_the_operators_step(bench):
    """A first plan showed `p1.gate_telemetry  YOUR STEP ... > See the plan line above.`: nothing for a person to do, and counted as theirs."""
    text = bench.run("plan", ROLES)[1]
    assert re.search(r"p1\.gate_telemetry\s+will be measured\s+GATE: fresh telemetry in the Eventhouse", text)
    assert "See the plan line above" not in text and not re.search(r"p1\.gate_telemetry\s+YOUR STEP", text)
    assert " 1 for you," in text                                        # the tenant settings, and nothing else
    # when it is measured and nothing arrives, the block still says where to look
    bench.world.ingestion_works = False
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_BLOCKED and "blocked  p1.gate_telemetry" in text and "Find where the events stop" in text


def test_phase_3_sends_an_unusable_capacity_back_to_the_choice_not_to_a_move(bench):
    """The run of 15:40 told a person with no workspace yet to move the workspace to another capacity."""
    as_on_the_tenant(bench.world)
    bench.plan()
    set_capacity(bench, PPU["id"])
    text = bench.run("preflight", "--up-to", "phase3")[1]
    after = text.split("p3.capacity")[2]
    assert "the step pre.capacity lists them" in after.split("phase3.tenant_settings")[0] and "Moving a workspace" not in after


# ------------------------------------------------------------------------------------------ the questions of plan
# 25 November 2026, 15:51: "instead of running sed command ... ask: would you like to create a new fabric capacity or use
# one of the existing ones ... enumerate all the existing capacities, and ask the user to pick one - next workspace - do
# the same - etc". Answers are what a person types; "" is Enter.
F32 = {"id": "c0ffee00-0000-0000-0000-0000000000f3", "displayName": "fabcapacity01", "sku": "F32", "region": "Central US",
       "state": "Active"}
KEEP_REGION, NEW_WORKSPACE = "", ""
APPROVE_CAPACITY = "--approve-capacity-creation"


def two_capacities_listed(world) -> None:
    """15:40: an F32 and a Premium Per User capacity listed; the workspace of the deployment by hand on the F32, with items."""
    world.capacities = [dict(F32), dict(PPU)]
    world.workspaces = [{"id": "ws-by-hand", "displayName": "WindFarmDigitalTwin", "description": "", "capacityId": F32["id"],
                         "type": "Workspace"}]
    world.items["ws-by-hand"] = [{"id": "item-1", "type": "Eventhouse", "displayName": "WindFarmEH"}]


def test_in_a_terminal_plan_asks_which_capacity_and_takes_the_one_picked(bench):
    two_capacities_listed(bench.world)
    bench.run("preflight")                                   # nobody at the terminal: nothing is asked, as before
    set_capacity(bench, PPU["id"])                           # what the second issue left in his settings
    code, text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "n", "", NEW_WORKSPACE])
    assert code == 0 and bench.cfg["FABRIC_CAPACITY_ID"] == F32["id"] and bench.cfg["FABRIC_CAPACITY_CREATE_SKU"] == ""
    assert "The settings name a capacity that cannot be used: Premium Per User - Reserved (PP3, Central US) cannot hold the demo" in text
    assert "Create a new Fabric capacity for this demo (F16)? [y/N] n" in text
    assert f"    1. fabcapacity01 (F32, Central US)   {F32['id']}" in text
    assert "    -  Premium Per User - Reserved (PP3, Central US): cannot hold the demo" in text
    assert "Chosen: edge in southcentralus; capacity fabcapacity01 (F32, Central US); workspace " in text
    assert re.search(r"pre\.capacity\s+done", text) and f"capacity        fabcapacity01 (F32, Central US)  {F32['id']}" in text
    made = bench.state["choices"]
    assert made["capacity"]["answer"] == f"existing {F32['id']}" and made["capacity"]["by"] == "sami@contoso.example"
    assert set(made) == {"region", "capacity", "workspace"}
    digest = re.search(r"^Plan (\w+)$", text, re.M)[1]
    assert f"  python3 tools/deploy.py apply --deployment {bench.suffix} --approve {digest} --approve-role-changes\n" in text
    assert ("When phase1.tenant_settings, a step of yours, is done, the same line with your word for it at its end:\n"
            f"  python3 tools/deploy.py apply --deployment {bench.suffix} --approve {digest} --approve-role-changes --confirm phase1.tenant_settings\n") in text
    # asked once: the next plan asks nothing and is the same plan
    assert f"Plan {digest}" in bench.run("plan", ROLES, answers=[])[1]
    # an answer that no longer holds is asked for again, and only that one
    set_capacity(bench, PPU["id"])
    asked = bench.run("plan", ROLES, answers=["n", "1"])[1].split("Looking at")[0]
    assert bench.cfg["FABRIC_CAPACITY_ID"] == F32["id"] and "Azure region of the edge" not in asked and "Fabric workspace" not in asked
    assert bench.world.writes == []


def test_a_new_capacity_is_made_only_when_chosen_and_approved_and_only_once(bench):
    world = bench.world
    two_capacities_listed(world)
    code, text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "", NEW_WORKSPACE])
    suffix = bench.cfg["DEPLOYMENT_SUFFIX"]
    name = f"fabwindfarm{suffix}"
    assert (bench.cfg["FABRIC_CAPACITY_CREATE_SKU"], bench.cfg["FABRIC_CAPACITY_NAME"], bench.cfg["FABRIC_CAPACITY_REGION"],
            bench.cfg["FABRIC_CAPACITY_ID"]) == ("F16", name, "centralus", "")
    assert f"A new capacity: {name}, F16, in the demo's resource group rg-windfarm-edge-{suffix}, with you as its administrator." in text
    assert "It costs money for as long as it runs. The runner makes it and never pauses, resizes or deletes it" in text
    assert "lists no Operations agent for a capacity there, so the runner proposes Central US" in text
    assert f"capacity        {name} (F16, Central US), to be made in rg-windfarm-edge-{suffix}: it costs money while it runs" in text
    assert re.search(r"p1\.capacity\s+will run", text) and "12 resource providers registered" in text
    digest = re.search(r"^Plan (\w+)$", text, re.M)[1]
    assert f"apply --deployment {suffix} --approve {digest} --approve-role-changes {APPROVE_CAPACITY}\n" in text       # the yes approved it for this plan
    # Phase 3 reads the capacity that is to be made as what it will be: a paid one
    assert re.search(r"p3\.capacity\s+done\s+A paid capacity for the agents\n\s+capacity SKU F16, a paid capacity",
                     bench.run("plan", ROLES, "--up-to", "phase3", answers=[])[1])
    # a later plan without the option: the answer is kept, the approval is not
    code, later = bench.run("plan", ROLES, answers=[])
    assert re.search(r"p1\.capacity\s+needs approval", later) and "Add --approve-capacity-creation to plan and apply" in later
    unapproved = re.search(r"^Plan (\w+)$", later, re.M)[1]
    code, text = bench.run("apply", "--approve", unapproved, ROLES, "--confirm", SETTINGS)
    assert code == core.EXIT_BLOCKED and "blocked  p1.capacity" in text and world.arm_capacities == {} and world.vm is None
    # approved: one capacity, in the demo's resource group, marked as this deployment's, with the operator as administrator
    code, text = bench.run("apply", "--approve", digest, ROLES, APPROVE_CAPACITY)
    assert code == 0, text
    made = world.arm_capacities[name]
    assert made["location"] == "centralus" and made["sku"] == {"name": "F16", "tier": "Fabric"}
    assert made["tags"]["windfarm-demo-deployment"] == suffix and f"/resourceGroups/rg-windfarm-edge-{suffix}/" in made["id"]
    listed = next(entry for entry in world.capacities if entry["displayName"] == name)
    assert bench.cfg["FABRIC_CAPACITY_ID"] == listed["id"]
    workspace = next(entry for entry in world.workspaces if entry["displayName"] == bench.cfg["FABRIC_WORKSPACE_NAME"])
    assert workspace["capacityId"] == listed["id"]
    assert [row for row in world.writes if "Microsoft.Fabric/capacities" in row] == [f"az rest PUT Microsoft.Fabric/capacities/{name} F16 centralus"]
    assert world.writes.index(f"az rest PUT Microsoft.Fabric/capacities/{name} F16 centralus") == 1      # before the VM: a refusal costs nothing
    # the same approval still holds now that the capacity exists, and a second apply makes nothing
    writes = list(world.writes)
    code, text = bench.run("apply", "--approve", digest, ROLES, APPROVE_CAPACITY)
    assert code == 0 and world.writes == writes and f"capacity        {name} (F16, Central US), made by this deployment  {listed['id']}" in text
    # the capacity is paused later: said, and not resumed
    made["properties"]["state"] = listed["state"] = "Paused"
    text = bench.run("plan", ROLES, APPROVE_CAPACITY)[1]
    assert re.search(r"p1\.capacity\s+BLOCKED", text) and "The runner does not resume a capacity" in text and world.writes == writes


def test_what_stands_in_the_way_of_a_new_capacity_is_said_before_anything_is_made(bench):
    world = bench.world
    two_capacities_listed(world)
    world.unregistered = {"Microsoft.Fabric"}
    text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "", NEW_WORKSPACE])[1]
    assert re.search(r"pre\.providers\s+BLOCKED", text) and 'for rp in Microsoft.Fabric; do az provider register --subscription sub-1111 --namespace "$rp"; done' in text
    world.unregistered = set()
    world.taken_capacity_names = {bench.cfg["FABRIC_CAPACITY_NAME"]}
    text = bench.run("plan", ROLES)[1]
    assert re.search(r"pre\.capacity\s+BLOCKED", text) and "cannot be used (AlreadyExists)" in text and "plan --new" in text
    world.taken_capacity_names = set()
    world.fabric_offers["F16"] = ["West Europe", "East US 2"]
    text = bench.run("plan", ROLES)[1]
    assert re.search(r"pre\.capacity\s+BLOCKED", text) and "plan --ask" in text
    assert "Azure's list of SKUs does not name Central US for an F16 in this subscription. It names: East US 2, West Europe." in text
    world.fabric_offers["F16"] = ["Central US", "South Central US"]
    world.account["user"]["name"] = "sami_contoso.com#EXT#@other.onmicrosoft.com"
    assert "a guest cannot be the administrator of a capacity" in bench.run("plan", ROLES)[1]
    world.account["user"]["name"] = "sami@contoso.example"
    # a region that lacks what a later phase uses: a caution for Phase 1, a block once that phase is asked for
    names.write_env(bench.env, {"FABRIC_CAPACITY_REGION": "southcentralus"})
    text = bench.run("plan", ROLES)[1]
    assert re.search(r"pre\.capacity\s+done", text) and "For later phases: no Operations agent in that region" in text
    text = bench.run("plan", ROLES, "--up-to", "phase3")[1]
    assert re.search(r"pre\.capacity\s+BLOCKED", text) and "lists no Operations agent for a capacity in South Central US" in text
    # the question cannot be asked: not checked, never done
    names.write_env(bench.env, {"FABRIC_CAPACITY_REGION": "centralus"})
    real = bench.adapters

    class NoFabricProvider(FakeAz):
        def maybe(self, *args, timeout=0):
            if args[:1] == ("rest",) and "Microsoft.Fabric/skus" in " ".join(args):
                raise CloudError("az rest --method get did not answer within 60 seconds.")
            return super().maybe(*args, timeout=timeout)
    bench.adapters = lambda redact: dict(real(redact), az=NoFabricProvider(world, redact))
    text = bench.run("plan", ROLES)[1]
    assert re.search(r"pre\.capacity\s+NOT CHECKED", text) and "could not be read" in text
    assert world.writes == [] and world.arm_capacities == {}


def new_capacity_plan(bench) -> str:
    two_capacities_listed(bench.world)
    text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "", NEW_WORKSPACE])[1]
    return re.search(r"^Plan (\w+)$", text, re.M)[1]


def test_no_quota_and_a_capacity_that_is_not_ours_stop_the_step_before_the_vm(bench):
    world = bench.world
    digest = new_capacity_plan(bench)
    world.fabric_quota = False
    code, text = bench.run("apply", "--approve", digest, ROLES, APPROVE_CAPACITY, "--confirm", SETTINGS)
    assert code == core.EXIT_BLOCKED and "blocked  p1.capacity" in text and "Quotas, Microsoft Fabric, New Quota Request" in text
    assert world.vm is None and world.arm_capacities == {}
    # somebody made a capacity of that name in the group meanwhile: not taken over
    name, group = bench.cfg["FABRIC_CAPACITY_NAME"], bench.cfg["RESOURCE_GROUP"]
    world.fabric_quota = True
    world.arm_capacities[name] = {"id": f"{world.groups[group]['id']}/providers/Microsoft.Fabric/capacities/{name}", "name": name,
                                  "tags": {}, "properties": {"provisioningState": "Succeeded", "state": "Active"}}
    code, text = bench.run("apply", "--approve", digest, ROLES, APPROVE_CAPACITY)
    assert code == core.EXIT_BLOCKED and "this deployment did not make it" in text and world.vm is None


def test_a_capacity_azure_is_still_making_is_waited_for_and_not_made_twice(bench):
    world = bench.world
    digest = new_capacity_plan(bench)
    world.capacity_state = "Provisioning"
    code, text = bench.run("apply", "--approve", digest, ROLES, APPROVE_CAPACITY, "--confirm", SETTINGS)
    assert code == core.EXIT_RUNNING and "Azure is still making the capacity" in text and "Run the same apply again later" in text
    assert bench.now[0] >= 900 and world.vm is None
    made = world.arm_capacities[bench.cfg["FABRIC_CAPACITY_NAME"]]
    # still not ready: the second apply waits for the same capacity; the stand-in fails the test on a second request
    assert bench.run("apply", "--approve", digest, ROLES, APPROVE_CAPACITY)[0] == core.EXIT_RUNNING
    made["properties"]["state"] = "Active"
    code, text = bench.run("apply", "--approve", digest, ROLES, APPROVE_CAPACITY)
    assert code == 0, text
    assert len([row for row in world.writes if "Microsoft.Fabric/capacities" in row]) == 1


def some_workspaces(world) -> None:
    world.workspaces = [
        {"id": "ws-busy", "displayName": "Busy", "description": "", "capacityId": "cap-0001", "type": "Workspace"},
        {"id": "ws-free", "displayName": "Sandbox-1", "description": "", "capacityId": "cap-0001", "type": "Workspace"},
        {"id": "ws-space", "displayName": "Has Space", "description": "", "capacityId": "cap-0001", "type": "Workspace"},
        {"id": "ws-other", "displayName": "Elsewhere", "description": "", "capacityId": "cap-0009", "type": "Workspace"},
        {"id": "ws-mine", "displayName": "My workspace", "description": "", "type": "Personal"}]
    world.items["ws-busy"] = [{"id": "r1", "type": "Report", "displayName": "Sales"}, {"id": "r2", "type": "Lakehouse", "displayName": "Bronze"}]
    world.capacities.append({"id": "cap-0009", "displayName": "other", "sku": "F8", "region": "West US 2", "state": "Active"})


def test_an_existing_workspace_is_taken_only_when_it_is_empty_and_on_the_chosen_capacity(bench):
    world = bench.world
    some_workspaces(world)
    code, text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "n", "1", "n", "1", "2"])
    assert "    1. Busy\n" in text and "    2. Sandbox-1\n" in text and "(1 more are on other capacities.)" in text
    assert "    -  Has Space: its name has characters the app's configuration does not take" in text and "My workspace" not in text
    assert "Busy holds 2 items (Bronze, Sales). The runner starts only in a workspace that is empty" in text
    assert (bench.cfg["FABRIC_WORKSPACE_NAME"], bench.cfg["FABRIC_WORKSPACE_ID"]) == ("Sandbox-1", "ws-free")
    assert "workspace       Sandbox-1  (ws-free, an existing empty one you chose)" in text
    assert re.search(r"p1\.workspace\s+will run", text) and "is empty; apply takes it into this deployment" not in text.split("p1.workspace")[0]
    digest = re.search(r"^Plan (\w+)$", text, re.M)[1]
    # somebody puts an item into it before the apply: not taken
    world.items["ws-free"] = [{"id": "x1", "type": "Notebook", "displayName": "scratch"}]
    code, text = bench.run("apply", "--approve", digest, ROLES, "--confirm", SETTINGS)
    assert code == core.EXIT_BLOCKED and "blocked  p1.workspace" in text and "holds 1 items (scratch)" in text
    world.items["ws-free"] = []
    code, text = bench.run("apply", "--approve", digest, ROLES)
    assert code == 0, text
    assert len(world.workspaces) == 5 and not [row for row in world.writes if row.startswith("POST workspaces ")]     # none was made
    assert world.find("ws-free", "Eventhouse", "WindFarmEH") and world.find("ws-free", "Lakehouse", "WindFarmLH")
    assert bench.state["target"]["workspace_id"] == "ws-free" and bench.state["target"]["workspace_chosen"] is True
    assert "the workspace you chose" in bench.run("plan", ROLES)[1]
    # a deployment stays in its workspace
    names.write_env(bench.env, {"FABRIC_WORKSPACE_ID": "ws-busy", "FABRIC_WORKSPACE_NAME": "Busy"})
    assert "A deployment stays in its workspace" in bench.run("plan", ROLES)[1]


def test_a_workspace_named_by_hand_is_held_to_the_same_rules(bench):
    world = bench.world
    some_workspaces(world)
    bench.plan()
    env = bench.env
    names.write_env(env, {"FABRIC_CAPACITY_ID": "cap-0001"})
    names.write_env(env, {"FABRIC_WORKSPACE_ID": "ws-other", "FABRIC_WORKSPACE_NAME": "Elsewhere"})
    text = bench.run("plan", ROLES)[1]
    assert re.search(r"p1\.workspace\s+BLOCKED", text) and "A workspace stays on its capacity: the runner moves none" in text
    names.write_env(env, {"FABRIC_WORKSPACE_ID": "ws-free", "FABRIC_WORKSPACE_NAME": "Sandbox-9"})
    assert "is now named Sandbox-1; the settings say Sandbox-9" in bench.run("plan", ROLES)[1]
    names.write_env(env, {"FABRIC_WORKSPACE_ID": "ws-gone", "FABRIC_WORKSPACE_NAME": "Gone"})
    assert "is not among the workspaces you can open" in bench.run("plan", ROLES)[1]
    names.write_env(env, {"FABRIC_WORKSPACE_ID": "ws-busy", "FABRIC_WORKSPACE_NAME": "Busy"})
    assert "holds 2 items (Bronze, Sales)" in bench.run("plan", ROLES)[1]
    # without an ID a name that is not the generated one is refused, as before
    names.write_env(env, {"FABRIC_WORKSPACE_ID": "", "FABRIC_WORKSPACE_NAME": "Busy"})
    code, text = bench.run("plan", ROLES)
    assert code == core.EXIT_REFUSED and "no longer carry the suffix" in text and world.writes == []


def test_with_a_new_capacity_the_workspace_is_new_too(bench):
    some_workspaces(bench.world)
    text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "", "n"])[1]
    assert "With a new capacity the workspace is new too" in text
    assert bench.cfg["FABRIC_WORKSPACE_NAME"] == f"WindFarmDigitalTwin-{bench.cfg['DEPLOYMENT_SUFFIX']}" and bench.cfg["FABRIC_WORKSPACE_ID"] == ""


def test_the_region_of_the_edge_and_of_a_new_capacity_are_asked_and_checked(bench):
    world = bench.world
    # the edge by number, the capacity's region typed; a region without the SKU and one that is none are said and asked again
    text = bench.run("plan", ROLES, "--ask", answers=["4", "y", "westus", "n", "narnia", "West Europe", NEW_WORKSPACE])[1]
    assert bench.cfg["LOCATION"] == "westus2" and bench.cfg["FABRIC_CAPACITY_REGION"] == "westeurope"
    assert ("Azure's list of SKUs does not name West US for an F16 in your subscription. It names: Australia East, Brazil South, "
            "Central US, East US 2, South Central US, West Europe, West US 2.") in text      # each region once, though Azure lists some twice
    assert "Take West US all the same, and let Azure decide when the capacity is requested? [y/N] n" in text
    assert "'narnia' is not a region with all Fabric workloads" in text and bench.state["choices"]["capacity_region_unlisted"]["answer"] == ""
    assert "so the runner proposes" not in text                       # West US 2 lacks nothing: proposed as it is
    assert "[westus2] westus" in text
    # asked again on request, by name; a region that lacks something of the demo needs a yes
    text = bench.run("plan", ROLES, "--ask", answers=["southcentralus", "y", "southcentralus", "n", "", NEW_WORKSPACE])[1]
    assert bench.cfg["LOCATION"] == "southcentralus" and bench.cfg["FABRIC_CAPACITY_REGION"] == "centralus"
    assert "Microsoft's table lists no Operations agent in South Central US, which later phases of the demo use. Take it anyway? [y/N] n" in text
    # three answers that are not in the list end the run, with nothing changed
    code, text = bench.run("plan", ROLES, "--ask", answers=["12", "mars", "0"])
    assert code == core.EXIT_REFUSED and "Three answers that were not in the list" in text and world.writes == []


def test_the_vm_size_is_asked_once_azure_could_not_say_and_moving_one_forward_asks_azure_nothing(slow_line):
    """What the sed line of 15:50 did by hand: put the size of his existing VM first."""
    answers = [KEEP_REGION, "n", "", NEW_WORKSPACE]
    text = slow_line.run("plan", ROLES, "--ask", answers=answers)[1]
    assert "VM size" not in text.split("Looking at")[0] and Unanswered.asked == ["roles", "sizes"]      # not known yet that Azure will not say
    text = slow_line.run("plan", ROLES, "--ask", answers=answers + ["3"])[1]
    assert "Azure did not say which sizes your subscription is offered" in text and "    3. Standard_D8s_v7" in text
    assert slow_line.cfg["VM_SIZE"].split()[:2] == ["Standard_D8s_v7", "Standard_D8s_v5"]
    assert Unanswered.asked == ["roles", "sizes"]                       # the same sizes in another order: no new question to Azure
    assert slow_line.run("plan", ROLES, answers=[])[0] == 0             # and the person is not asked twice
    assert slow_line.state["choices"]["vm_size"]["answer"] == "Standard_D8s_v7"


def test_nobody_to_ask_means_no_questions_and_no_answer_means_nothing_changed(bench):
    two_capacities_listed(bench.world)
    code, text = bench.run("plan", ROLES, "--no-input", "--edge-region", "southcentralus", answers=[])
    assert "A few questions first" not in text and "could not be settled" not in text and re.search(r"pre\.capacity\s+done", text)
    assert {key: one["source"] for key, one in bench.state["choices"].items()} == {
        "region": "option --edge-region", "capacity": "the only capacity in sight that can hold the demo"}
    # the terminal closes in the middle of a question
    code, text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, EOFError])
    assert code == core.EXIT_REFUSED and "A question got no answer" in text and bench.world.writes == []
    assert bench.cfg["FABRIC_CAPACITY_CREATE_SKU"] == ""
    # Ctrl+C at a question: said in a line, not as a traceback
    code, text = bench.run("plan", ROLES, "--ask", answers=[KeyboardInterrupt])
    assert code == 130 and "STOPPED  by Ctrl+C" in text and bench.world.writes == []
    # apply never asks, also when questions are open and somebody is at the terminal
    digest = bench.plan(ROLES, "--no-input")
    assert "workspace" not in bench.state["choices"]
    assert bench.run("apply", "--approve", digest, ROLES, "--confirm", SETTINGS, answers=[])[0] == 0


def test_no_questions_while_an_apply_runs_and_none_about_what_exists(bench):
    bench.plan(ROLES, "--no-input")
    folder = bench.root / ".deploy" / bench.cfg["DEPLOYMENT_SUFFIX"]
    (folder / "apply.lock").write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname(), "started": "x"}))
    text = bench.run("plan", ROLES, answers=[])[1]                           # questions are open, and are not asked now
    assert "An apply is running" in text and "A few questions first" not in text
    (folder / "apply.lock").unlink()
    assert bench.apply(ROLES, "--no-input", confirm=[SETTINGS])[0] == 0
    assert bench.run("plan", ROLES, "--ask", answers=[])[0] == 0             # everything the questions are about exists


def test_a_capacity_to_be_made_is_named_after_its_own_deployment(bench):
    two_capacities_listed(bench.world)
    bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "", NEW_WORKSPACE])
    old = bench.cfg["FABRIC_CAPACITY_NAME"]
    # the next deployment of the folder is asked for itself, and its capacity carries its own suffix
    assert bench.run("plan", ROLES, "--new", "--ask", answers=[KEEP_REGION, "y", "", NEW_WORKSPACE])[0] == 0
    assert bench.cfg["FABRIC_CAPACITY_NAME"] == f"fabwindfarm{bench.cfg['DEPLOYMENT_SUFFIX']}" != old
    names.write_env(bench.env, {"FABRIC_CAPACITY_NAME": "mycapacity"})
    code, text = bench.run("plan", ROLES)
    assert code == core.EXIT_REFUSED and "FABRIC_CAPACITY_NAME" in text


def test_the_vcpu_quota_is_looked_at_before_a_vm_is_asked_for(bench):
    """25 November 2026: the new VM stands beside the VM of the deployment by hand, and a deallocated VM counts too."""
    world = bench.world
    text = bench.run("preflight")[1]
    assert re.search(r"pre\.quota\s+done", text) and "8 vCPUs for Standard_D8s_v5: 100 free of 100 in its family, 92 of 100 in the region" in text
    assert steps.vm_family("Standard_D8as_v7") == ("standarddasv7family", 8) and steps.vm_family("Standard_E4ds_v5") == ("standardedsv5family", 4)
    assert steps.vm_family("Basic_A1") is None
    # the size of his existing VM first: its family has 2 vCPUs left of 10
    world.usage["StandardDsv7Family"] = (8, 10)
    names.write_env(bench.env, {"VM_SIZE": "Standard_D8s_v7 Standard_D8s_v6"})
    code, text = bench.run("preflight")
    assert re.search(r"pre\.quota\s+BLOCKED", text) and "the family of Standard_D8s_v7: 8 of 10 vCPUs in use" in text
    assert "A VM that is stopped still counts" in text and code == core.EXIT_BLOCKED
    world.usage["StandardDsv7Family"] = (8, 32)
    world.usage["cores"] = (96, 100)
    text = bench.run("preflight")[1]                                   # a block is not kept: asked again, and now the total
    assert "the region's total: 96 of 100 vCPUs in use" in text and "the family of" not in text.split("pre.quota")[2].split("pre.names")[0]
    world.usage["cores"] = (8, 100)
    del world.usage["StandardDsv7Family"]
    text = bench.run("preflight")[1]
    assert re.search(r"pre\.quota\s+NOT CHECKED", text) and "no row named like the family of Standard_D8s_v7" in text
    asked = world.usage_calls
    bench.run("preflight")
    assert world.usage_calls == asked                                  # kept, like the other answers that hold for a day
    assert bench.apply(ROLES, confirm=[SETTINGS])[0] == 0
    assert re.search(r"pre\.quota\s+done\s+vCPU quota for the VM\n\s+the VM exists\n", bench.run("plan", ROLES, "--recheck")[1])
    assert world.writes.count("az group create rg-windfarm-edge-" + bench.cfg["DEPLOYMENT_SUFFIX"]) == 1


# ------------------------------------------------------------------------------------------ one folder, many deployments
# 25 November 2026, 16:35: "I don't want a pre-populated .env file. I want you to generate the random 3 alphanum suffix in
# the runtime. I might be building this demo over and over in the same tenant or new tenants".
def test_nothing_is_prepared_the_first_plan_starts_a_deployment_and_keeps_its_settings_with_its_checkpoint(bench):
    assert not (bench.root / ".deploy").exists() and not Path(bench.root, "config", "demo.env").exists()
    code, text = bench.run("plan", ROLES)
    suffix = bench.suffix
    assert code == 0 and names.valid_suffix(suffix) and (bench.root / ".deploy" / "current").read_text().strip() == suffix
    assert f"New deployment {suffix}: every name ends in -{suffix}, for subscription Demo subscription (sub-1111). Its settings are in .deploy/{suffix}/demo.env." in text
    assert f"Deployment {suffix}. Settings and checkpoint: .deploy/{suffix}/. A new one beside it: add --new." in text
    assert bench.env == bench.root / ".deploy" / suffix / "demo.env" and bench.cfg["RESOURCE_GROUP"] == f"rg-windfarm-edge-{suffix}"
    opening = bench.env.read_text().split("\n\n")[0]                        # the file says what it is, not how to copy a template
    assert opening.startswith(f"# The settings of deployment {suffix}, kept by tools/deploy.py") and "Copy this file" not in bench.env.read_text()
    assert "\n# ---- Azure ---" in bench.env.read_text() and "# ---- Only for tools/deploy.py" in bench.env.read_text()   # the rest of the template is there
    assert not Path(bench.root, "config", "demo.env").exists() and bench.world.writes == []
    # every script of the deployment is handed that file, and nothing is ever written into config/
    assert bench.apply(ROLES, confirm=[SETTINGS])[0] == 0
    assert bench.world.env_files and set(bench.world.env_files) == {str(bench.env)}
    assert sorted(entry.name for entry in (bench.root / "config").iterdir()) == ["demo.env.example"]
    # the next plan goes on with it: no new names. One deployment in the folder: the apply line needs no name
    assert bench.run("plan", ROLES)[0] == 0 and bench.suffix == suffix and "New deployment" not in bench.last
    assert f"  python3 tools/deploy.py apply --deployment {suffix} --approve " in bench.last     # the apply line always names its deployment


def test_the_same_folder_holds_one_deployment_after_another_and_each_keeps_its_own(deployed):
    first, world = deployed.suffix, deployed.world
    writes = list(world.writes)
    names.write_env(deployed.env, {"VM_SIZE": "Standard_D8s_v7 Standard_D8s_v6"})
    # the choices of the first are kept for the subscription once, on request ...
    code, text = deployed.run("plan", ROLES, "--save-profile")
    assert code == 0 and "Profile saved for subscription Demo subscription: LOCATION=southcentralus, FABRIC_CAPACITY_ID=cap-0001, VM_SIZE=" in text
    kept = {path.name: path.read_bytes() for path in (deployed.root / ".deploy" / first).iterdir() if path.is_file()}
    # ... and the next deployment takes them with no question and no option: a repeat deployment
    code, text = deployed.run("plan", ROLES, "--new", answers=[])
    second = deployed.suffix
    assert code == 0 and second != first and deployments.listed(deployed.root) == [first, second]
    assert ("chosen by       edge region southcentralus (profile); capacity existing cap-0001 (profile); "
            "VM sizes Standard_D8s_v7 Standard_D8s_v6 (profile)") in text
    assert deployed.cfg["VM_SIZE"] == "Standard_D8s_v7 Standard_D8s_v6" and deployed.cfg["EVENTSTREAM_TOPIC"] == ""      # choices, not what was made
    assert deployed.cfg["CUSTOM_LOCATIONS_OID"] == world.custom_locations and " 0 blocked," in text
    assert f"Also in this folder: {first} (for that one: --deployment {first})." in text      # the option as it is typed, no word to replace
    assert re.search(r"p1\.resource_group\s+will run", text) and f"rg-windfarm-edge-{second} in southcentralus  (not created yet)" in text
    assert world.writes == writes                                           # the plan of the second changed nothing
    assert {path.name: path.read_bytes() for path in (deployed.root / ".deploy" / first).iterdir() if path.is_file()} == kept      # and the first is as it was
    plan_of_second = re.search(r"^Plan (\w+)$", text, re.M)[1]
    # with more than one deployment in the folder, the apply line that is printed names its own
    assert f"python3 tools/deploy.py apply --deployment {second} --approve {plan_of_second} {ROLES}\n" in text
    # status names both; --deployment goes back to the first, which is still complete
    status = deployed.run("status")[1]
    assert f"  {first}: subscription sub-1111; resource group rg-windfarm-edge-{first} made" in status
    assert (f"  {second}: subscription sub-1111; nothing made yet (a record on this computer only: remove the folder "
            f".deploy/{second} to forget it)   <- this one") in status
    code, text = deployed.run("plan", ROLES, "--deployment", first)
    assert deployed.suffix == first and re.search(r"p1\.resource_group\s+done", text) and " 0 for the runner," in text
    # an apply with the other deployment's plan says whose plan it is, and changes nothing
    code, text = deployed.run("apply", "--approve", plan_of_second, ROLES)
    assert code == core.EXIT_REFUSED and f"Plan {plan_of_second} is the plan of deployment {second}" in text
    assert f"Use --deployment {second} to apply that plan" in text and world.writes == writes


def test_a_new_deployment_elsewhere_is_started_on_request_and_takes_nothing_from_here(deployed):
    first, world, mine = deployed.suffix, deployed.world, dict(deployed.world.account)
    writes = list(world.writes)
    there = dict(mine, id="sub-2222", name="Another tenant's subscription", tenantId="tenant-bbbb")
    world.account, world.others = there, {"sub-1111": mine}
    world.groups, world.workspaces, world.vm, world.custom_locations = {}, [], None, "99999999-aaaa-bbbb-cccc-000000000000"
    # nobody is asked anything, and nothing is started by itself: the current deployment stays the one commands work on
    code, text = deployed.run("plan", ROLES, answers=[])
    assert deployed.suffix == first and "New deployment" not in text
    # --new starts one in the subscription the CLI is on; the profile of the other subscription is not used there
    code, text = deployed.run("plan", ROLES, "--new", "--no-input")
    second = deployed.suffix
    assert second != first and deployed.cfg["SUBSCRIPTION_ID"] == "sub-2222" and deployed.cfg["LOCATION"] == ""
    assert re.search(r"pre\.region\s+BLOCKED", text) and "python3 tools/deploy.py plan --edge-region REGION" in text
    assert "chooses no geography by itself" in text and world.writes == writes
    code, text = deployed.run("plan", ROLES, "--edge-region", "westus3")
    assert deployed.cfg["LOCATION"] == "westus3" and deployed.cfg["CUSTOM_LOCATIONS_OID"] == "99999999-aaaa-bbbb-cccc-000000000000"
    # or in a subscription named for it, whatever the CLI is on
    code, text = deployed.run("plan", ROLES, "--new", "--subscription", "sub-1111")
    assert deployed.cfg["SUBSCRIPTION_ID"] == "sub-1111" and deployed.suffix not in (first, second)
    assert world.writes == writes and names.read_env(deployments.env_of(deployed.root, first))["SUBSCRIPTION_ID"] == "sub-1111"


def test_a_deployment_whose_resource_group_is_gone_shows_drift_and_is_never_swapped_for_another(deployed):
    first, world = deployed.suffix, deployed.world
    del world.groups[deployed.cfg["RESOURCE_GROUP"]]                        # bash infra/99-cleanup.sh --all, say
    for answers in (None, []):                                              # nobody there, or somebody: no question either way
        code, text = deployed.run("plan", ROLES, answers=answers)
        assert deployed.suffix == first and "DRIFT" in text and "New deployment" not in text
    world.workspaces, world.items, world.vm, world.instance, world.cluster = [], {}, None, None, None
    code, text = deployed.run("plan", ROLES, "--new")
    assert code == 0 and deployed.suffix != first and re.search(r"p1\.resource_group\s+will run", text) and "DRIFT" not in text


# ------------------------------------------------------------------- one repository, deployments of its own, from nothing
def earlier_deployment(root: Path, line: str, suffix: str = "e4r") -> dict:
    """What a folder of another repository holds for a deployment: settings that do not name this repository, a
    checkpoint, and .deploy/current pointing at it. Returns every file under .deploy/ with its content."""
    folder = root / ".deploy" / suffix
    folder.mkdir(parents=True)
    names.write_env(folder / "demo.env", {**names.generated(suffix), "SUBSCRIPTION_ID": "sub-1111", "LOCATION": "westus2"},
                    template=root / "config" / "demo.env.example")
    text = (folder / "demo.env").read_text()
    assert text.count('DEPLOYMENT_REPOSITORY=""') == 1
    (folder / "demo.env").write_text(text.replace('DEPLOYMENT_REPOSITORY=""', line))
    (folder / "state.json").write_text(json.dumps({"version": 1, "steps": {"p1.resource_group": {"status": "complete"}},
                                                   "target": {"resource_group_id": "/subscriptions/sub-1111/resourceGroups/rg-windfarm-edge-e4r"}}))
    (root / ".deploy" / "current").write_text(suffix + "\n")
    return {path: path.read_bytes() for path in sorted((root / ".deploy").rglob("*")) if path.is_file()}


@pytest.mark.parametrize("line", ["", 'DEPLOYMENT_REPOSITORY=""', 'DEPLOYMENT_REPOSITORY="fabric-windfarm-digital-twin-auto"'])
def test_a_folder_that_holds_a_deployment_of_another_repository_is_not_worked_in(bench, line):
    """This repository copied over the folder of the one before it: the earlier deployments are there, with their
    checkpoints. Nothing is continued, nothing is started beside them, and nothing of theirs is changed."""
    bench.profile = False
    before = earlier_deployment(bench.root, line)
    for argv in (("preflight",), ("plan", ROLES), ("plan", ROLES, "--new"), ("plan", ROLES, "--deployment", "e4r"),
                 ("apply", "--approve", "0123456789ab", "--deployment", "e4r", ROLES), ("status",), ("status", "--deployment", "e4r")):
        code, text = bench.run(*argv, as_typed=True)
        assert code == core.EXIT_REFUSED and "REFUSED" in text, (argv, text)
        assert "a deployment that this repository did not make: e4r (under .deploy/)" in text and "Nothing was changed." in text
        assert "unpack it beside the other folder, not over it" in text and "New deployment" not in text
    assert {path: path.read_bytes() for path in sorted((bench.root / ".deploy").rglob("*")) if path.is_file()} == before
    assert bench.world.writes == [] and deployments.listed(bench.root) == [] and deployments.foreign(bench.root) == ["e4r"]


def test_a_deployment_names_the_repository_that_started_it_and_is_not_gone_on_with_once_the_line_is_gone(bench):
    assert bench.run("plan", ROLES)[0] == 0
    suffix, env = bench.suffix, bench.env
    assert bench.cfg["DEPLOYMENT_REPOSITORY"] == names.REPOSITORY == "fabric-windfarm-digital-twin-v3"
    env.write_text(env.read_text().replace(f'DEPLOYMENT_REPOSITORY="{names.REPOSITORY}"', 'DEPLOYMENT_REPOSITORY=""'))
    code, text = bench.run("plan", ROLES, as_typed=True)
    assert code == core.EXIT_REFUSED and f"did not make: {suffix}" in text and "put the line back" in text
    env.write_text(env.read_text().replace('DEPLOYMENT_REPOSITORY=""', f'DEPLOYMENT_REPOSITORY="{names.REPOSITORY}"'))
    assert bench.run("plan", ROLES)[0] == 0 and bench.suffix == suffix


def test_settings_in_config_belong_to_a_deployment_by_hand_whatever_they_hold(bench):
    """The repository before this one once kept the runner's settings in config/demo.env and later moved such a file
    to .deploy/. Here nothing is moved and nothing is read from it: a deployment starts from nothing."""
    old = Path(bench.root, "config", "demo.env")
    names.write_env(old, {**names.generated("e4r"), "SUBSCRIPTION_ID": "sub-1111", "FABRIC_CAPACITY_ID": "cap-0001", "LOCATION": "westus2"},
                    template=bench.root / "config" / "demo.env.example")
    before = old.read_bytes()
    code, text = bench.run("plan", ROLES)
    assert code == 0 and old.read_bytes() == before and "Moved" not in text
    assert bench.suffix != "e4r" and deployments.listed(bench.root) == [bench.suffix]
    assert bench.cfg["LOCATION"] == "southcentralus"                       # the region of the bench's profile, not the file's


def test_a_profile_this_repository_did_not_save_is_not_used(bench):
    bench.profile = False
    saved = bench.root / ".deploy" / "profiles" / "sub-1111.json"
    saved.parent.mkdir(parents=True)
    saved.write_text(json.dumps({"tenant_id": "tenant-aaaa", "subscription_id": "sub-1111",
                                 "values": {"LOCATION": "westus2", "FABRIC_CAPACITY_ID": "cap-0001"}}))
    code, text = bench.run("plan", ROLES)
    assert code == core.EXIT_REFUSED and "was not saved by this repository (fabric-windfarm-digital-twin-v3)" in text
    assert "--no-profile" in text and bench.world.writes == []
    code, text = bench.run("plan", ROLES, "--no-profile")
    assert bench.cfg["LOCATION"] == "" and re.search(r"pre\.region\s+BLOCKED", text)          # nothing of it was taken over
    saved.unlink()
    code, text = bench.run("plan", ROLES, "--edge-region", "westus2", "--save-profile")
    assert code == 0 and json.loads(saved.read_text())["repository"] == names.REPOSITORY


def test_only_a_capacity_named_the_way_the_runner_names_its_own_counts_as_another_deployments(bench):
    """`fabwindfarm` and three characters is the runner's form. A capacity a person named a little like it is theirs,
    and as the only one in sight it is taken, as any other would be."""
    bench.world.capacities = [{"id": "cap-0009", "displayName": "fabwindfarmproduction", "sku": "F64", "region": "South Central US", "state": "Active"}]
    code, text = bench.run("plan", ROLES)
    assert code == 0 and bench.cfg["FABRIC_CAPACITY_ID"] == "cap-0009" and "another deployment of this demo" not in text
    bench.world.capacities = [{"id": "cap-0010", "displayName": "fabwindfarmq7z", "sku": "F16", "region": "South Central US", "state": "Active"}]
    code, text = bench.run("plan", ROLES, "--new")
    assert bench.cfg["FABRIC_CAPACITY_ID"] == "" and "fabwindfarmq7z (F16, South Central US) was made for another deployment of this demo" in text


def test_the_script_by_hand_registers_every_provider_the_runner_checks():
    by_hand = (ROOT / "infra" / "01-create-edge-vm.sh").read_text()
    loop = by_hand[by_hand.index("for rp in Microsoft."):by_hand.index("az provider register")]
    assert sorted(re.findall(r"Microsoft\.[A-Za-z]+", loop)) == sorted(steps.PROVIDERS)


def test_the_scripts_and_the_template_name_the_same_repository_as_the_runner():
    for script in ("config/load-env.sh", "app/create-app.sh", "app/create-principal.sh", "infra/99-cleanup.sh"):
        assert ('^DEPLOYMENT_REPOSITORY="\\{0,1\\}' + names.REPOSITORY + '"\\{0,1\\}') in (ROOT / script).read_text(), script
    assert (ROOT / "config" / "demo.env.example").read_text().count('DEPLOYMENT_REPOSITORY=""') == 1
    assert names.REPOSITORY in (ROOT / "README.md").read_text()


def test_a_subscription_and_a_tenant_never_used_before_are_told_what_is_missing_and_then_deployed_from_nothing(bench):
    """A new Azure subscription and a new Fabric tenant, in a new folder: no provider registered, no identity of the
    Custom Locations service in the directory, no capacity, no workspace, no profile. That the identity appears with
    the provider's registration is what Microsoft's order of steps implies; it has not been seen on a tenant."""
    world, bench.profile = bench.world, False
    world.unregistered = set(steps.PROVIDERS) | {"Microsoft.Fabric"}
    world.capacities, world.workspaces, identity, world.custom_locations = [], [], world.custom_locations, ""
    code, text = bench.run("preflight")
    assert code == core.EXIT_BLOCKED and world.writes == []
    assert re.search(r"pre\.providers\s+BLOCKED", text)
    assert ("for rp in " + " ".join(steps.PROVIDERS) + '; do az provider register --subscription sub-1111 --namespace "$rp"; done') in text
    assert steps.PROVIDERS[:3] == ("Microsoft.Compute", "Microsoft.Network", "Microsoft.DevTestLab")       # what the VM itself needs
    assert re.search(r"pre\.region\s+BLOCKED", text) and "plan --edge-region REGION" in text and "chooses no geography by itself" in text
    assert re.search(r"pre\.capacity\s+BLOCKED", text) and "Fabric lists 0 for you that can hold the demo" in text
    assert "plan --new-capacity --capacity-region REGION --approve-capacity-creation" in text
    assert re.search(r"pre\.custom_locations\s+BLOCKED", text) and "Register the providers first (pre.providers)" in text
    assert "may read service principals" not in text                    # not the advice for a missing permission
    assert not (bench.root / ".deploy" / "profiles").exists()

    # the person pastes the line; Azure is at it; with a capacity to be made, its provider is asked for as well
    choice = ("--edge-region", "westus2", "--new-capacity", "--capacity-region", "westus2", APPROVE_CAPACITY)
    world.registering, world.unregistered = set(steps.PROVIDERS), {"Microsoft.Fabric"}
    code, text = bench.run("plan", ROLES, *choice)
    assert "for rp in Microsoft.Fabric; do az provider register" in text and "Being registered already: Microsoft.Compute" in text
    world.registering, world.unregistered = set(steps.PROVIDERS) | {"Microsoft.Fabric"}, set()
    code, text = bench.run("plan", ROLES, *choice)
    assert "Being registered in the subscription now: Microsoft.Compute" in text and "Nothing to run: make the plan again" in text
    assert "az provider register" not in text and world.writes == []

    # registered, and the directory has the identity: Phase 1 from nothing, with a capacity of the deployment's own
    world.registering, world.custom_locations = set(), identity
    digest = bench.plan(ROLES, *choice)
    assert "12 resource providers registered" in bench.last
    code, text = bench.run("apply", "--approve", digest, ROLES, APPROVE_CAPACITY, "--confirm", SETTINGS)
    assert code == 0 and re.search(r"provisioned\s+yes", text), text
    first = bench.suffix
    assert list(world.groups) == [f"rg-windfarm-edge-{first}"] and list(world.arm_capacities) == [f"fabwindfarm{first}"]
    assert [entry["displayName"] for entry in world.workspaces] == [f"WindFarmDigitalTwin-{first}"]
    assert not (bench.root / ".deploy" / "profiles").exists()            # nothing was saved for a next deployment unasked

    # a second deployment from the same folder starts from nothing as well: no region, and not the first one's capacity
    code, text = bench.run("plan", ROLES, "--new")
    assert bench.suffix != first and bench.cfg["LOCATION"] == "" and bench.cfg["FABRIC_CAPACITY_ID"] == ""
    assert re.search(r"pre\.region\s+BLOCKED", text) and re.search(r"pre\.capacity\s+BLOCKED", text)
    assert f"fabwindfarm{first} (F16, West US 2) was made for another deployment of this demo" in text
    assert "name it with --capacity if this deployment is to share it" in text
    # named by a person, it is taken
    listed = next(entry for entry in world.capacities if entry["displayName"] == f"fabwindfarm{first}")
    code, text = bench.run("plan", ROLES, "--edge-region", "westus2", "--capacity", listed["id"])
    assert bench.cfg["FABRIC_CAPACITY_ID"] == listed["id"] and re.search(r"pre\.capacity\s+done", text)


def test_a_folder_with_several_deployments_and_no_current_one_asks_which(bench):
    bench.plan()
    first = bench.suffix
    bench.run("plan", "--new")
    (bench.root / ".deploy" / "current").unlink()
    code, text = bench.run("status")
    assert code == core.EXIT_REFUSED and "Name one with --deployment" in text and first in text
    assert bench.run("status", "--deployment", first)[0] == 0 and bench.suffix == first
    # the suffix inside the settings is the deployment's own
    names.write_env(bench.env, {"DEPLOYMENT_SUFFIX": "abc"})
    code, text = bench.run("plan")
    assert code == core.EXIT_REFUSED and "DEPLOYMENT_SUFFIX is 'abc'" in text
    # and a folder with nothing in it has nothing to apply or to show
    shutil.rmtree(bench.root / ".deploy")
    assert "This folder has no deployment yet" in bench.run("status")[1] and not (bench.root / ".deploy").exists()


def test_a_new_deployment_takes_no_suffix_twice(deployed, monkeypatch):
    first = deployed.suffix
    drawn = iter([first, first, "q7k"])
    monkeypatch.setattr(names, "new_suffix", lambda: next(drawn))            # the draw comes up with the suffix in use, twice
    code, text = deployed.run("plan", ROLES, "--new")
    assert code == 0 and deployed.suffix == "q7k" and deployments.listed(deployed.root) == [first, "q7k"]


def test_settings_in_config_never_replace_those_of_a_deployment_and_a_deleted_deployment_is_not_the_current_one(bench):
    bench.plan()
    first, mine = bench.suffix, bench.env.read_bytes()
    stray = Path(bench.root, "config", "demo.env")                          # a copy someone put back, with the same suffix
    names.write_env(stray, {**names.generated(first), "SUBSCRIPTION_ID": "sub-9999"}, template=bench.root / "config" / "demo.env.example")
    code, text = bench.run("plan")
    assert code == 0 and "Moved" not in text and stray.exists() and bench.env.read_bytes() == mine
    bench.run("plan", "--new")
    second = bench.suffix
    shutil.rmtree(bench.root / ".deploy" / second)                          # the folder of the current one is thrown away
    code, text = bench.run("status")
    assert code == 0 and bench.suffix == first and f"Deployment {first}." in text


# ------------------------------------------------------------------------------------------ where a new capacity can be made
# 25 November 2026, 17:17, the first run of the questions on a tenant: "F16 is not offered to your subscription in Central US",
# with a picture of his own F16, active, in Central US. The runner had read the first entry of Azure's list for the SKU.
def test_every_entry_of_a_sku_is_read_whichever_way_azure_lists_them(bench):
    world = bench.world
    two_capacities_listed(world)
    assert world.skus_by_region and world.fabric_offers["F16"][0] == "Australia East"   # as his list of 17:55: 63 entries for F16
    text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "", NEW_WORKSPACE])[1]
    assert bench.cfg["FABRIC_CAPACITY_REGION"] == "centralus" and "does not name" not in text and "[centralus] " in text
    assert re.search(r"pre\.capacity\s+done", text) and "Azure's list of SKUs names the region for F16, and the name is free" in text
    world.skus_by_region = False                                            # or one entry for a SKU, with all its regions
    text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "", NEW_WORKSPACE])[1]
    assert bench.cfg["FABRIC_CAPACITY_REGION"] == "centralus" and "does not name" not in text and re.search(r"pre\.capacity\s+done", text)


def test_a_list_that_does_not_name_the_sku_is_not_a_refusal_and_azure_decides(bench):
    world = bench.world
    two_capacities_listed(world)
    del world.fabric_offers["F16"]
    text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "", NEW_WORKSPACE])[1]
    assert "Azure's list of SKUs does not name F16 for your subscription, so where one can be made could not be told." in text
    assert bench.cfg["FABRIC_CAPACITY_REGION"] == "centralus" and re.search(r"pre\.capacity\s+NOT CHECKED", text)
    assert "The request for the capacity decides, straight after the resource group" in text
    digest = re.search(r"^Plan (\w+)$", text, re.M)[1]
    bench.run("apply", "--approve", digest, ROLES, APPROVE_CAPACITY, "--confirm", SETTINGS)
    assert list(world.arm_capacities) == [bench.cfg["FABRIC_CAPACITY_NAME"]]


def test_a_region_the_list_does_not_name_is_said_with_the_list_and_left_to_the_person(bench):
    world = bench.world
    two_capacities_listed(world)
    world.fabric_offers["F16"] = ["West Europe", "East US 2"]
    # Enter at a question that has no proposal left asks again; the region typed is taken only on a yes
    text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "", "centralus", "n", "centralus", "y", NEW_WORKSPACE])[1]
    assert "Azure's list of SKUs does not name Central US for an F16 in your subscription. It names: East US 2, West Europe." in text
    assert "[none] \n  Please name a region." in text
    assert text.count("Take Central US all the same, and let Azure decide when the capacity is requested? [y/N]") == 2
    assert bench.cfg["FABRIC_CAPACITY_REGION"] == "centralus" and bench.state["choices"]["capacity_region_unlisted"]["answer"] == "centralus"
    assert re.search(r"pre\.capacity\s+NOT CHECKED", text) and "and you took the region all the same" in text
    assert "if Azure refuses it, choose again: python3 tools/deploy.py plan --ask" in text
    # the yes was for that region: another one written into the settings by hand is held to the list
    names.write_env(bench.env, {"FABRIC_CAPACITY_REGION": "westus2"})
    text = bench.run("plan", ROLES)[1]
    assert re.search(r"pre\.capacity\s+BLOCKED", text) and "does not name West US 2 for an F16 in this subscription" in text
    # and it ends with the next choice: a region the list names, then the first one by hand again
    text = bench.run("plan", ROLES, "--ask", answers=[KEEP_REGION, "y", "westeurope", NEW_WORKSPACE])[1]
    assert bench.cfg["FABRIC_CAPACITY_REGION"] == "westeurope" and re.search(r"pre\.capacity\s+done", text)
    names.write_env(bench.env, {"FABRIC_CAPACITY_REGION": "centralus"})
    assert re.search(r"pre\.capacity\s+BLOCKED", bench.run("plan", ROLES)[1])


# ------------------------------------------------------------------------------------------ the hardening of the seventh issue
# 25 November 2026, 18:08: "Harden the existing ... deployment runner and make repeat deployments require fewer interactions."
def test_an_ambiguous_capacity_or_region_stops_with_the_candidates_and_nothing_is_written_to_the_cloud(bench):
    world = bench.world
    world.capacities.append({"id": "cap-0002", "displayName": "second-capacity", "sku": "F8", "region": "West US 2", "state": "Active"})
    world.capacities.append(dict(PPU))
    bench.profile = False                                                    # no profile, no option, nobody to ask
    code, text = bench.run("plan", ROLES)
    assert code == 0 and re.search(r"pre\.region\s+BLOCKED", text) and re.search(r"pre\.capacity\s+BLOCKED", text)
    assert "plan --edge-region REGION     one of: eastus, eastus2" in text
    assert "cap-0001" in text and "cap-0002" in text and "python3 tools/deploy.py plan --capacity ID" in text
    assert bench.cfg["LOCATION"] == "" and bench.cfg["FABRIC_CAPACITY_ID"] == ""          # nothing was put in their place
    digest = re.search(r"^Plan (\w+)$", text, re.M)[1]
    code, text = bench.run("apply", "--approve", digest, ROLES, "--confirm", SETTINGS)
    assert code == core.EXIT_BLOCKED and world.writes == []
    # an option that is not valid is refused where it is given, and nothing else is taken instead
    for option, value, words in (("--edge-region", "moonbase", "Azure IoT Operations is supported in"),
                                 ("--capacity", "cap-9999", "is not a capacity Fabric lists for you"),
                                 ("--capacity", PPU["id"], "cannot hold the demo: a Premium Per User capacity"),
                                 ("--vm-size", "huge", "Not a size: huge"), ("--ssh-source", "0.0.0.0/0", "does not open SSH to every address"),
                                 ("--workspace-id", "ws-nowhere", "is not a workspace you can see")):
        code, text = bench.run("plan", ROLES, option, value)
        assert code == core.EXIT_REFUSED and words in text and bench.cfg["LOCATION"] == "" and bench.cfg["FABRIC_CAPACITY_ID"] == ""
    assert "Give one of them" in bench.run("plan", "--capacity", "cap-0001", "--new-capacity")[1]
    assert "goes with --new-capacity" in bench.run("plan", "--capacity-region", "centralus")[1]
    # the options settle both, together; the plan says where each choice came from
    code, text = bench.run("plan", ROLES, "--edge-region", "westus3", "--capacity", "second-capacity", "--ssh-source", "203.0.113.10")
    assert code == 0 and " 0 blocked," in text and bench.cfg["FABRIC_CAPACITY_ID"] == "cap-0002" and bench.cfg["SSH_SOURCE_CIDR"] == "203.0.113.10/32"
    assert "chosen by       edge region westus3 (option --edge-region); capacity existing cap-0002 (option --capacity)" in text
    # an apply names its deployment: it does not go by .deploy/current, which a plan in another terminal may have moved
    code, text = bench.run("apply", "--approve", "x", ROLES, as_typed=True)
    assert code == core.EXIT_REFUSED and "apply names its deployment: add --deployment SUFFIX" in text and bench.suffix in text
    # a choice is settled by a plan: apply and status take none
    for mode in (("apply", "--approve", "x"), ("status",)):
        code, text = bench.run(*mode, "--edge-region", "eastus")
        assert code == core.EXIT_REFUSED and "--edge-region: a choice is settled by a plan" in text


def test_a_pinned_capacity_that_is_gone_blocks_and_no_other_is_taken(bench):
    world = bench.world
    saved = bench.root / ".deploy" / "profiles" / "sub-1111.json"
    saved.parent.mkdir(parents=True)
    saved.write_text(json.dumps({"repository": names.REPOSITORY, "tenant_id": "tenant-aaaa", "subscription_id": "sub-1111",
                                 "values": {"LOCATION": "southcentralus", "FABRIC_CAPACITY_ID": "cap-gone"}}))
    code, text = bench.run("plan", ROLES)
    assert bench.cfg["FABRIC_CAPACITY_ID"] == "cap-gone" and re.search(r"pre\.capacity\s+BLOCKED", text)        # cap-0001 is there, and is not taken
    assert "capacity existing cap-gone (profile)" in text
    assert bench.run("plan", ROLES, "--no-profile", "--new", "--edge-region", "eastus2")[0] == 0 and bench.cfg["FABRIC_CAPACITY_ID"] == "cap-0001"
    saved.write_text(json.dumps({"repository": names.REPOSITORY, "tenant_id": "tenant-zzzz", "subscription_id": "sub-1111", "values": {"LOCATION": "eastus"}}))
    code, text = bench.run("plan", ROLES, "--new")
    assert code == core.EXIT_REFUSED and "was saved for tenant tenant-zzzz" in text and world.writes == []


def test_the_choice_to_make_a_capacity_is_never_inherited_and_needs_its_own_approval(bench):
    two_capacities_listed(bench.world)
    code, text = bench.run("plan", ROLES, "--new-capacity", "--capacity-region", "centralus")
    first = bench.suffix
    assert code == 0 and re.search(r"p1\.capacity\s+needs approval", text) and "--approve-capacity-creation" in text
    # what is to be paid for is shown in the plan itself, not only in a question: SKU, region, resource group, administrator, the bill
    assert f"SKU F16; region centralus; resource group rg-windfarm-edge-{first}; administrator sami@contoso.example" in text
    assert "Azure bills it for as long as it runs, whether or not anything uses it." in text
    assert APPROVE_CAPACITY not in text.split("To carry this plan out:")[1].splitlines()[1]            # the apply line carries no approval nobody gave
    assert "--new-capacity needs --capacity-region REGION when nobody can be asked" in bench.run("plan", "--new", "--new-capacity")[1]
    # the profile keeps the region and no capacity; the next deployment makes none and is not allowed to
    code, text = bench.run("plan", ROLES, "--deployment", first, "--save-profile")
    assert "makes a capacity of its own" in text and "the profile names no capacity" in text and "FABRIC_CAPACITY_ID" not in text.split("Profile saved")[1].split("\n")[0]
    code, text = bench.run("plan", ROLES, "--new", APPROVE_CAPACITY)
    assert bench.suffix != first and bench.cfg["FABRIC_CAPACITY_CREATE_SKU"] == "" and bench.cfg["FABRIC_CAPACITY_ID"] == F32["id"]
    assert re.search(r"p1\.capacity\s+done", text) and "none is made" in text


def test_a_changed_vm_size_ssh_scope_setting_or_shipped_file_voids_the_approval_and_says_what_differs(bench):
    (bench.root / "config" / "load-env.sh").write_text("# the helpers every script reads\n")
    (bench.root / "simulator" / "windfarm_sim").mkdir(parents=True)
    (bench.root / "simulator" / "windfarm_sim" / "engine.py").write_text("VERSION = 1\n")
    digest = bench.plan(ROLES)
    saved = json.loads((bench.root / ".deploy" / bench.suffix / "plans" / f"{digest}.json").read_text())["covers"]
    assert saved["operator"] == "sami@contoso.example" and saved["deployment"] == bench.suffix and saved["subscription_id"] == "sub-1111"
    assert saved["vm_sizes"][0] == "Standard_D8s_v5" and saved["ssh_scope"].startswith("the public address of the computer")
    assert [step for step, _ in saved["role_grants"]] == ["p1.vm_identity_roles", "p1.iot_operations", "p1.workspace_access"]
    assert "simulator/windfarm_sim" in dict(saved["steps"])["p1.simulator"] and "config/load-env.sh" in dict(saved["steps"])["p1.edge_vm"]
    apply = ("apply", "--approve", digest, ROLES, "--confirm", SETTINGS)

    def refused(words: str) -> None:
        code, text = bench.run(*apply)
        assert code == core.EXIT_REFUSED and "What differs: " in text and words in text, text
        assert bench.world.writes == [] and bench.state["confirmed"] == {}        # and the confirmation given with it was not kept
    before = bench.env.read_text()
    names.write_env(bench.env, {"VM_SIZE": "Standard_D8s_v7 Standard_D8s_v5"})
    refused('vm_sizes: was ["Standard_D8s_v5", ')
    bench.env.write_text(before)
    names.write_env(bench.env, {"SSH_SOURCE_CIDR": "198.51.100.0/24"})
    refused('ssh_scope: was "the public address of the computer that runs the apply, as a /32", is now "198.51.100.0/24"')
    bench.env.write_text(before)
    names.write_env(bench.env, {"VM_AUTO_SHUTDOWN_UTC": "1200"})
    refused("settings.VM_AUTO_SHUTDOWN_UTC: was ")
    bench.env.write_text(before)
    (bench.root / "simulator" / "windfarm_sim" / "engine.py").write_text("VERSION = 2\n")        # shipped to the VM by the simulator's step
    refused("steps.p1.simulator.simulator/windfarm_sim: was ")
    (bench.root / "simulator" / "windfarm_sim" / "engine.py").write_text("VERSION = 1\n")
    (bench.root / "config" / "load-env.sh").write_text("# changed\n")                              # read by every script
    refused("config/load-env.sh: was ")
    (bench.root / "config" / "load-env.sh").write_text("# the helpers every script reads\n")
    bench.world.account["user"]["name"] = "someone.else@contoso.example"                          # another person at the same CLI
    refused('operator: was "sami@contoso.example", is now "someone.else@contoso.example"')
    bench.world.account["user"]["name"] = "sami@contoso.example"
    # as it was planned, the same approval is accepted, and what the apply itself writes on the way does not void it
    code, text = bench.run(*apply)
    assert code == 0 and bench.cfg["EVENTSTREAM_TOPIC"] and bench.state["confirmed"][SETTINGS]["by"] == "sami@contoso.example"
    assert bench.run(*apply)[0] == 0


def test_two_deployments_never_build_the_app_in_one_folder(deployed):
    def context(*argv):
        ctx, steps = cli.build(cli.parser().parse_args(list(argv)), deployed.root, io.StringIO(), deployed.adapters)
        return ctx, {step.id: step for step in steps}
    first = deployed.suffix
    one, steps = context("plan", "--up-to", "phase4")
    steps["p4.scaffold"].act(one)
    deployed.run("plan", "--new", "--up-to", "phase4")
    two, steps_two = context("plan", "--up-to", "phase4")
    steps_two["p4.scaffold"].act(two)                                       # the second build, while the first has not been deployed
    builds = deployed.world.app_builds
    assert builds == [str(deployed.root / ".deploy" / suffix / "app" / "windfarm-twin") for suffix in (first, deployed.suffix)]
    for ctx in (one, two):
        config = (Path(builds[(one, two).index(ctx)]) / "packages/functions/src/config.ts").read_text()
        assert ctx.cfg["FABRIC_WORKSPACE_NAME"] in config
    one.current = "p4.deploy"
    steps["p4.deploy"].act(one)             # the stand-in fails a deployment from a folder that was built for another workspace
    assert deployed.world.find(deployed.world.workspaces[0]["id"], "AppBackend", "WindFarmTwin")
    assert not (deployed.root / "app" / "windfarm-twin").exists()


def test_an_apply_that_ended_before_fabric_answered_does_not_start_or_take_a_run_by_itself(bench):
    world = bench.world
    world.die_after_post = "02_generate_history"
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == 130 and world.writes.count("POST job 02_generate_history") == 1
    assert bench.state["pending"]["p1.history"]["job"]["intent"] == "run" and "id" not in bench.state["pending"]["p1.history"]["job"]
    job = next(iter(world.jobs.values()), None) and [j for runs in world.jobs.values() for j in runs if j["notebook"] == "02_generate_history"][0]["id"]
    code, text = bench.apply(ROLES)
    assert code == core.EXIT_BLOCKED and "set out to run 02_generate_history" in text and "ended before it learned whether Fabric took the request" in text
    assert f"{job} (" in text and "--adopt-job p1.history=ID" in text and "--resubmit p1.history" in text
    assert world.writes.count("POST job 02_generate_history") == 1          # no second run, and the first not taken unasked
    code, text = bench.apply(ROLES, "--adopt-job", "p1.history=no-such-run")
    assert code != 0 and world.writes.count("POST job 02_generate_history") == 1
    code, text = bench.apply(ROLES, "--adopt-job", f"p1.history={job}")
    assert code == 0 and world.writes.count("POST job 02_generate_history") == 1
    assert bench.state["steps"]["p1.history"]["evidence"]["job:02_generate_history"]["id"] == job and bench.state["pending"] == {}


def test_a_request_that_never_arrived_is_sent_again_only_when_a_person_says_so(bench):
    world = bench.world
    world.die_after_post = "02_generate_history"
    assert bench.apply(ROLES, confirm=[SETTINGS])[0] == 130
    for runs in world.jobs.values():                                        # as if Fabric had never taken the request
        runs[:] = [job for job in runs if job["notebook"] != "02_generate_history"]
    code, text = bench.apply(ROLES)
    assert code == core.EXIT_BLOCKED and "Fabric lists since then: none" in text
    assert "--adopt-job and --resubmit both name p1.history" in bench.apply(ROLES, "--resubmit", "p1.history", "--adopt-job", "p1.history=x")[1]
    code, text = bench.apply(ROLES, "--resubmit", "p1.history")
    assert code == 0 and world.writes.count("POST job 02_generate_history") == 2 and bench.state["pending"] == {}


def test_a_run_that_finished_while_nobody_waited_is_taken_and_not_run_again(bench):
    world = bench.world
    world.polls_per_job = 10 ** 6                                           # the notebooks run longer than an apply waits
    code, text = bench.apply(ROLES, confirm=[SETTINGS])
    assert code == core.EXIT_RUNNING and "01_load_reference_data" in text
    saved = bench.state["pending"]["p1.reference_tables"]["job"]["id"]
    for runs in world.jobs.values():
        for job in runs:
            job["polls"] = 10 ** 6 - 1                                      # ... and it finishes before the next apply asks
    world.polls_per_job = 3
    code, text = bench.apply(ROLES)
    assert code == 0 and world.writes.count("POST job 01_load_reference_data") == 1
    assert bench.state["steps"]["p1.reference_tables"]["evidence"]["job:01_load_reference_data"]["id"] == saved
    writes = list(world.writes)
    assert bench.apply(ROLES)[0] == 0 and world.writes == writes            # a finished plan applied again adds nothing


def test_a_script_that_prints_nothing_is_stopped_at_its_limit_with_what_it_started(tmp_path, capsys):
    from deployer.cloud import Shell
    shell = Shell(tmp_path, core.Redactor(), out=sys.stdout)
    shell.QUIET_NOTE = 1
    begun = time.monotonic()
    with pytest.raises(CloudError, match="did not finish within 3 seconds"):
        shell.run(["bash", "-c", "sleep 300 & echo $! > child.pid; echo started; wait"], timeout=3)
    assert time.monotonic() - begun < 20
    shown = capsys.readouterr().out
    assert "| started" in shown and "still running after" in shown and "no line for" in shown
    child = int((tmp_path / "child.pid").read_text())
    for _ in range(50):                                                     # the command and what it started are gone
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        raise AssertionError("the process the script had started is still running")
    assert shell.run(["bash", "-c", "echo quick"], timeout=5) == (0, "quick")


def test_under_the_lock_the_checkpoint_is_read_again_before_anything_is_decided(bench, monkeypatch):
    """Another apply finished between this one's start and its turn at the lock: what it wrote is not written over."""
    digest = bench.plan(ROLES)
    state_file = bench.root / ".deploy" / bench.suffix / "state.json"
    enter = core.Lock.__enter__

    def another_apply_wrote_first(lock):
        held = enter(lock)
        data = json.loads(state_file.read_text())
        data["steps"]["p1.note"] = {"status": "complete", "detail": "written by the apply that held the lock before this one"}
        state_file.write_text(json.dumps(data))
        return held
    monkeypatch.setattr(core.Lock, "__enter__", another_apply_wrote_first)
    code, text = bench.run("apply", "--approve", digest, ROLES)
    assert code == core.EXIT_BLOCKED and bench.state["steps"]["p1.note"]["detail"].startswith("written by the apply")


# ------------------------------------------------------------------------------------------ a line that drops single connections
# 26 November 2026, 14:45 to 15:02: three applies in a row ended on one call that got no answer (a TLS handshake to the
# Fabric API, `az resource list`, a TLS handshake again), on a workstation whose connections to the same hosts, timed
# seconds before, took a fifth of a second. Each time nothing had been changed, and a step that was complete was no
# longer counted.
def test_a_read_through_the_azure_cli_that_gets_no_answer_is_asked_again_and_a_change_is_made_once():
    import subprocess
    import types
    from deployer.cloud import Az
    given, hang = [], [0]

    def run(argv, **how):
        given.append(how["timeout"])
        if hang[0] > 0:
            hang[0] -= 1
            raise subprocess.TimeoutExpired(argv, how["timeout"])
        return types.SimpleNamespace(returncode=0, stdout="[]", stderr="")
    az = Az(core.Redactor(), run=run)
    hang[0] = 2
    assert az.json("resource", "list", "--resource-group", "rg-x") == [] and given == [30, 60, 90]      # of 180 seconds
    given.clear()
    hang[0] = 3
    with pytest.raises(CloudError, match="az resource list --resource-group did not answer within 180 seconds, asked 3 times"):
        az.json("resource", "list", "--resource-group", "rg-x")
    assert given == [30, 60, 90]
    given.clear()
    hang[0] = 1                                               # a call that changes something: once, with all of its time
    with pytest.raises(CloudError, match=r"did not answer within 1800 seconds\.$"):
        az.run("group", "create", "--name", "list", "--location", "southcentralus")
    assert given == [1800] and hang[0] == 0
    given.clear()
    hang[0] = 1                                               # a read with a short limit of its own is not cut into pieces
    with pytest.raises(CloudError, match=r"within 45 seconds\.$"):
        az.json("rest", "--method", "get", "--url", "https://management.azure.com/x", timeout=45)
    assert given == [45]
    given.clear()
    hang[0] = 1                                               # a read with a minute is asked twice: 26 November, the plan of 16:15
    assert az.json("rest", "--method", "get", "--url", "https://management.azure.com/roles", timeout=60) == [] and given == [20, 40]
    given.clear()
    hang[0] = 2
    with pytest.raises(CloudError, match="within 60 seconds, asked 2 times"):
        az.json("rest", "--method", "get", "--url", "https://management.azure.com/roles", timeout=60)
    assert Az.reads(["rest", "--method", "GET", "--url", "u"]) and not Az.reads(["rest", "--method", "put", "--url", "u/list"])
    assert Az.reads(["account", "get-access-token", "--resource", "r"]) and Az.reads(["iot", "ops", "show", "--name", "n"])
    assert not Az.reads(["vm", "run-command", "invoke", "--name", "show"]) and not Az.reads(["role", "assignment", "create"])


class _Answer:
    status, headers = 200, {}

    def read(self):
        return b'{"value": []}'

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def line(monkeypatch):
    """urllib's door, with a list of what goes wrong on the next requests. Yields (sent, faults)."""
    import urllib.request
    sent, faults = [], []

    def urlopen(request, timeout=0):
        sent.append((request.get_method(), timeout))
        if faults:
            fault = faults.pop(0)
            if fault is not None:
                raise fault
        return _Answer()
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return sent, faults


def _handshake():
    import urllib.error
    return urllib.error.URLError(TimeoutError("_ssl.c:1063: The handshake operation timed out"))


def test_a_connection_to_fabric_that_hangs_is_made_again_and_a_request_that_went_out_is_not_sent_twice(line):
    from operations_agent import UNREACHED, Fabric, FabricError
    sent, faults = line
    naps = []
    fabric = Fabric("token-token-token-token", sleep=naps.append)
    faults[:] = [_handshake(), _handshake()]
    assert fabric.get("workspaces") == {"value": []}
    assert sent == [("GET", 20), ("GET", 20), ("GET", 60)] and naps == [2.0, 4.0]      # given up sooner, then given time
    sent.clear()
    faults[:] = [_handshake()]                                 # nothing was sent: a request that changes something goes again
    assert fabric.call("POST", "workspaces/w/items", {"displayName": "x"})[0] == 200 and len(sent) == 2
    sent.clear()
    faults[:] = [TimeoutError("The read operation timed out")]  # it was sent, and no answer came: not sent a second time
    with pytest.raises(FabricError, match=r"did not answer a request it was sent \(POST\)") as stop:
        fabric.call("POST", "workspaces/w/items", {"displayName": "x"})
    assert len(sent) == 1 and stop.value.code == UNREACHED and stop.value.status is None
    sent.clear()
    faults[:] = [TimeoutError("The read operation timed out"), TimeoutError("The read operation timed out")]
    assert fabric.get("workspaces") == {"value": []} and len(sent) == 3            # a read is asked again
    sent.clear()
    faults[:] = [_handshake(), _handshake(), _handshake()]
    with pytest.raises(FabricError, match="in 3 tries: .*handshake operation timed out") as stop:
        fabric.get("workspaces")
    assert len(sent) == 3 and stop.value.code == UNREACHED


def test_the_other_addresses_are_asked_again_the_same_way_and_a_management_command_is_sent_once(line):
    from deployer.cloud import UNREACHED, Kusto, http
    sent, faults = line
    naps = []
    faults[:] = [_handshake(), TimeoutError("The read operation timed out")]
    assert http("GET", "https://onelake.example/ws/item/Files", "token", timeout=180, sleep=naps.append)[0] == 200 and len(naps) == 2
    assert sent == [("GET", 60), ("GET", 180), ("GET", 180)]          # a hung read is given up after a minute, then given its time
    sent.clear()
    faults[:] = [TimeoutError("The read operation timed out")]
    with pytest.raises(CloudError, match=r"onelake.example did not answer a request it was sent \(PUT\)") as stop:
        http("PUT", "https://onelake.example/ws/item/Files/x", "token", body={}, sleep=naps.append)
    assert len(sent) == 1 and stop.value.code == UNREACHED
    sent.clear()
    faults[:] = [_handshake(), _handshake(), _handshake()]
    with pytest.raises(CloudError, match="Could not reach onelake.example, in 3 tries"):
        http("PUT", "https://onelake.example/ws/item/Files/x", "token", body={}, sleep=naps.append)
    # the Eventhouse: a query is a read although it is a POST, a management command is not
    asked = []

    def request(method, url, token, body=None, headers=None, timeout=0, read=False):
        asked.append((url.rsplit("/", 1)[-1], read))
        return 200, json.dumps({"Tables": [{"Columns": [], "Rows": []}]}).encode()

    class TokenOnly:
        token = staticmethod(lambda resource: "t")
    kusto = Kusto(TokenOnly(), core.Redactor(), request=request)
    kusto._audience["https://cluster.example"] = "https://cluster.example"
    kusto.rows("https://cluster.example", "db", "RawEvents | count")
    kusto.rows("https://cluster.example", "db", ".create table T (a: int)", mgmt=True)
    kusto.rows("https://cluster.example", "db", ".show table T policy mirroring | project Policy", mgmt=True)   # shows, changes nothing
    kusto.rows("https://cluster.example", "db", ".alter-merge table T policy mirroring kind=delta", mgmt=True)
    assert asked == [("query", True), ("mgmt", False), ("mgmt", True), ("mgmt", False)]


def test_a_complete_step_that_cannot_be_asked_about_for_a_moment_is_still_counted_as_complete(deployed):
    complete = sum(1 for entry in deployed.state["steps"].values() if entry.get("status") == "complete")
    before, calls = list(deployed.world.writes), list(deployed.world.shell_calls)
    digest = deployed.plan(ROLES)
    deployed.world.no_answer[("resource", "list")] = 2               # once as the apply reads the plan again, once at the step
    code, text = deployed.run("apply", "--approve", digest, ROLES)
    assert code == core.EXIT_BLOCKED and "blocked  p1.resource_group" in text and "could not be looked at" in text, text[-900:]
    entry = deployed.state["steps"]["p1.resource_group"]
    assert entry["status"] == "complete" and "did not answer within" in entry["unseen"]["detail"]
    assert sum(1 for e in deployed.state["steps"].values() if e.get("status") == "complete") == complete
    assert "provisioned   no: " in text and "steps complete; this run did not get to look at all of them" in text
    assert "p1.resource_group is complete and could not be looked at just now" in text
    assert "demo-ready    no" in text                                  # a run that ended early vouches for nothing
    code, text = deployed.run("apply", "--approve", digest, ROLES)   # the line is back: nothing is done again
    assert code == 0 and "provisioned   yes" in text and "unseen" not in deployed.state["steps"]["p1.resource_group"]
    assert deployed.world.writes == before and deployed.world.shell_calls == calls


def test_a_step_that_is_not_complete_and_cannot_be_looked_at_is_blocked_as_before(bench):
    digest = bench.plan(ROLES)
    bench.world.no_answer[("resource", "list")] = 1
    code, text = bench.run("apply", "--approve", digest, ROLES, "--confirm", SETTINGS)
    assert code == core.EXIT_BLOCKED and bench.state["steps"]["p1.resource_group"]["status"] == "blocked"
    assert "unseen" not in bench.state["steps"]["p1.resource_group"]


def test_fabric_not_reached_is_called_the_connection_and_not_the_sign_in(bench):
    bench.run("plan", ROLES)
    bench.world.no_answer["fabric"] = 1
    code, text = bench.run("preflight")
    row = next(r for r in text.splitlines() if "pre.fabric" in r and "BLOCKED" in r)
    assert "could not be reached from this computer" in text and "handshake operation timed out" in text, row
    assert "This is the connection, not your sign-in" in text and "time_appconnect" in text
    assert "az login   (in a session" not in text
    bench.world.no_answer["fabric refuses"] = 1                        # an answer, and it is a refusal: that is the sign-in
    code, text = bench.run("preflight")
    assert "did not answer the signed-in user" in text and "TokenExpired" in text and "az login   (in a session" in text
    assert "not your sign-in" not in text


def test_the_six_mirroring_policies_are_asked_together_and_not_one_after_the_other(deployed):
    # 26 November 2026: `looking at p1.onelake_availability ... 187 s`, in every plan and twice in every apply. The command
    # takes one table, and each answer took about half a minute.
    import threading
    together = threading.Barrier(6, timeout=10)
    asked = []

    class Slow(FakeKusto):
        def rows(self, uri, database, csl, mgmt=False):
            if "policy mirroring" in csl and csl.lstrip().startswith(".show"):
                asked.append(csl.split()[2])
                together.wait()               # goes on only when all six are in flight at once
            return super().rows(uri, database, csl, mgmt)
    real = deployed.adapters
    deployed.adapters = lambda redact: dict(real(redact), kusto=Slow(deployed.world))
    code, text = deployed.run("plan", ROLES)
    assert code == 0 and "OneLake availability is on for the six typed tables" in text, text[-600:]
    assert len(asked) == 6 and len(set(asked)) == 6
    deployed.world.kql["mirroring"].discard("AlarmEvents")       # and each answer still belongs to its table
    together.reset()
    code, text = deployed.run("plan", ROLES)
    assert "OneLake availability is off for: AlarmEvents" in text


def test_a_token_that_ended_during_a_long_apply_is_replaced_and_the_request_made_once_more(monkeypatch):
    # 26 November 2026, 16:50: the apply that completed Phase 1 ended with "demo-ready no ... The Fabric API answered
    # 401: TokenExpired", fifty minutes after it began. The CLI hands out its cached token until that token ends.
    import urllib.error
    import urllib.request
    from deployer.cloud import RunnerFabric
    asked, sent, refusals = [], [], [1]

    class OneAz:
        def token(self, resource):
            asked.append(resource)
            return f"token-{len(asked)}-padding-padding"

    def urlopen(request, timeout=0):
        sent.append((request.get_method(), request.get_header("Authorization")))
        if refusals[0] > 0:
            refusals[0] -= 1
            raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO(
                b'{"errorCode": "TokenExpired", "message": "Access token has expired, resubmit with a new access token"}'))
        return _Answer()
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    fabric = RunnerFabric(OneAz(), clock=lambda: 0.0, sleep=lambda seconds: None)
    assert fabric.call("POST", "workspaces/w/items", {"displayName": "x"})[0] == 200
    assert len(asked) == 2 and [token for _, token in sent] == ["Bearer token-1-padding-padding", "Bearer token-2-padding-padding"]
    sent.clear()
    refusals[0] = 2                                           # refused with the new token too: said, and not asked for ever
    with pytest.raises(CloudError, match="TokenExpired") as stop:
        fabric.get("workspaces")
    assert stop.value.status == 401 and len(sent) == 2 and len(asked) == 3


# ------------------------------------------------------------------------------------------ the live route of the twin
# 26 November 2026, 17:13: "I need the demo to run as in the previous run (live from KQL and delayed with lakehouse) please
# update the runner to include that step". Until then the service principal was the operator's, optional, by a script.
def through_phase3(bench):
    """Everything a person does for Phases 2 and 3, done; and the tenant settings confirmed."""
    ws = bench.world.workspaces[0]["id"]
    for kind, display in (("SemanticModel", "WindFarm Operations"), ("Report", "WindFarm Operations Report"),
                          ("DataAgent", "WindFarmDataAgent"), ("OperationsAgent", "WindFarmGearboxWatch")):
        bench.world.add_item(ws, kind, display)
    return ws, ["p2.acceptance", "phase3.tenant_settings", "phase4.tenant_settings"]


def test_the_service_principal_waits_for_the_approval_of_role_changes_and_is_made_once(deployed):
    world = deployed.world
    ws, confirmed = through_phase3(deployed)
    text = deployed.run("plan", "--up-to", "phase4")[1]
    assert re.search(r"p4\.eventhouse_principal\s+needs approval", text) and "--approve-role-changes" in text
    assert not world.registrations
    plan = deployed.run("plan", ROLES, "--up-to", "phase4")[1]
    assert "one client secret valid for a year, which replaces any earlier secret of that registration" in plan
    assert "The secret is never shown or stored" in plan
    code, text = later(deployed, confirm=confirmed)
    reader = f"windfarm-twin-eventhouse-reader-{deployed.suffix}"
    assert code == 0 and world.made_secrets == [reader] and len(world.ups) == 2, text[-1500:]
    plans = [json.loads(saved.read_text())["covers"] for saved in (deployed.root / ".deploy" / deployed.suffix / "plans").glob("*.json")]
    assert any("p4.eventhouse_principal" in [step for step, _ in covers["role_grants"]] for covers in plans)     # a role grant of the plan
    # a second apply looks, and makes neither a secret nor a deployment
    writes, calls = list(world.writes), list(world.shell_calls)
    code, text = later(deployed)
    assert code == 0 and world.writes == writes and world.shell_calls == calls and world.made_secrets == [reader]
    # a secret somebody made since is not the one the app holds: the plan says so, and the approved apply hands over a new one
    world.registrations[reader]["secrets"] = [("2026-11-27T09:00:00Z", "2027-11-27T09:00:00Z")]
    text = deployed.run("plan", ROLES, "--up-to", "phase4")[1]
    assert re.search(r"p4\.eventhouse_principal\s+DRIFT", text) and "has not been handed the registration's present secret" in text
    code, text = later(deployed)
    assert code == 0 and world.made_secrets == [reader, reader] and len(world.ups) == 3 and world.ups[-1][1] == world.registrations[reader]["secrets"][-1][0]
    # a secret that has ended, and a principal that lost its role, are seen too
    start = world.registrations[reader]["secrets"][-1][0]
    world.registrations[reader]["secrets"] = [(start, "2026-01-01T00:00:00Z")]
    assert "has no client secret that is still valid" in deployed.run("plan", ROLES, "--up-to", "phase4")[1]
    world.registrations[reader]["secrets"] = [(start, "2027-11-26T23:02:00Z")]
    del world.access[ws][world.registrations[reader]["objectId"]]
    assert "has no role in the workspace yet" in deployed.run("plan", ROLES, "--up-to", "phase4")[1]


def test_without_the_live_route_the_twin_is_deployed_on_its_lakehouse_route_and_nothing_is_registered(deployed):
    world = deployed.world
    ws, confirmed = through_phase3(deployed)
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", "--lakehouse-only")[1]
    assert plan.rstrip().splitlines()[-2].strip().endswith("--lakehouse-only") or "--lakehouse-only" in plan.split("To carry this plan out:")[1]
    assert "p4.deploy_secrets" not in plan and re.search(r"p4\.eventhouse_principal\s+optional, yours", plan)
    code, text = later(deployed, "--lakehouse-only", confirm=confirmed)
    assert code == 0 and not world.registrations and len(world.ups) == 1 and "create-principal" not in " ".join(world.shell_calls)
    build = re.search(r"--app-check ([0-9a-f]{12}),lakehouse,SECONDS", text)[1]
    code, text = later(deployed, "--lakehouse-only", "--app-check", f"{build},lakehouse,120", "--confirm", "p3.agent_message")
    assert code == 0 and "demo-ready    yes" in text and "lakehouse route" in text
    # the option is part of what was approved: a plan made with it is not applied without it
    digest = deployed.plan(ROLES, "--up-to", "phase4", "--lakehouse-only")
    code, text = deployed.run("apply", "--approve", digest, ROLES, "--up-to", "phase4")
    assert code == core.EXIT_REFUSED and not world.registrations


def test_a_tenant_that_registers_no_applications_blocks_with_the_way_to_go_on_without(deployed):
    world = deployed.world
    ws, confirmed = through_phase3(deployed)
    world.no_registrations = True
    code, text = later(deployed, confirm=confirmed)
    assert code == core.EXIT_BLOCKED and "blocked  p4.eventhouse_principal" in text, text[-1200:]
    assert "did not let you make the app registration" in text and "Insufficient privileges" in text and "--lakehouse-only" in text
    assert not world.registrations and not world.made_secrets and len(world.ups) == 1
    assert "provisioned   no" in text


def test_the_secret_never_stays_on_disk_and_a_directory_that_lags_is_waited_for(deployed):
    world = deployed.world
    ws, confirmed = through_phase3(deployed)
    world.rayfin_signed_in = True
    code, text = later(deployed, "--lakehouse-only", confirm=confirmed)          # the app is there, without the live route
    assert code == 0
    world.rayfin_signed_in = False                                             # the app's tool has lost its sign-in since
    code, text = later(deployed)
    assert code == core.EXIT_BLOCKED and "did not take the secrets" in text and "npx rayfin login" in text
    leftover = deployed.root / ".deploy" / deployed.suffix / "app" / "windfarm-twin" / "rayfin" / ".env.secrets"
    assert not leftover.exists() and KEY not in deployed.everything_written()
    world.rayfin_signed_in, world.directory_lag = True, 3                      # signed in again; Graph shows the new secret a little later
    code, text = later(deployed)
    reader = f"windfarm-twin-eventhouse-reader-{deployed.suffix}"
    assert code == 0 and f"done     p4.eventhouse_principal: service principal {reader}" in text, text[-1500:]
    newest = world.registrations[reader]["secrets"][-1][0]
    assert world.made_secrets == [reader, reader] and world.ups[-1][1] == newest         # the first try had made one, and it was replaced
    assert deployed.state["steps"]["p4.eventhouse_principal"]["evidence"]["secret_start"] == newest      # not the one the directory showed at first
    # two registrations of that name: the runner takes neither
    world.registrations[reader]["copies"] = 2
    text = deployed.run("plan", ROLES, "--up-to", "phase4")[1]
    assert "2 app registrations are named" in text and "takes none of them" in text


def test_a_confirmation_of_a_result_given_before_the_result_can_exist_does_not_count(deployed):
    # 26 November 2026, 18:05: the first apply for Phase 2 carried --confirm p2.acceptance beside the two confirmations of
    # tenant settings, as the plan's last line listed them. The semantic model that notebook 07 tests did not exist, and
    # the confirmation was kept.
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", "--no-pip-jobs")[1]
    assert "--no-pip-jobs" in plan.split("To carry this plan out:")[1]      # the apply line carries what the plan was made with
    assert "When these steps of yours are done (phase3.tenant_settings, phase4.tenant_settings), the same line with your word for each at its end." in plan
    assert re.search(r"\n  python3 tools/deploy\.py apply --deployment \w+ --approve \w+ --up-to phase4 --approve-role-changes --no-pip-jobs "
                     r"--confirm phase3\.tenant_settings --confirm phase4\.tenant_settings\n", plan)
    assert "--confirm p2.acceptance speaks of a result: it counts once p2.semantic_model is complete" in plan
    code, text = later(deployed, "--no-pip-jobs", "--confirm", "p3.agent_message", confirm=["p2.acceptance", "phase3.tenant_settings", "phase4.tenant_settings"])
    assert code == core.EXIT_BLOCKED and "blocked  p2.semantic_model" in text
    assert "--confirm p2.acceptance was not kept" in text and "p2.semantic_model is not complete yet" in text
    assert "--confirm p3.agent_message was not kept" in text and "a Teams message seen" not in text      # nor does it count for this report
    kept = deployed.state["confirmed"]
    assert "p2.acceptance" not in kept and "phase3.tenant_settings" in kept and "phase4.tenant_settings" in kept
    assert "the operations agent: an item exists" not in text            # no such item yet: the sentence would not be true
    # notebook 06 has been run by hand since. The runner stops for notebook 07, and takes the confirmation given then
    world.add_item(ws, "SemanticModel", "WindFarm Operations")
    code, text = later(deployed, "--no-pip-jobs")
    assert code == core.EXIT_BLOCKED and "blocked  p2.acceptance" in text and "07_model_acceptance" in text
    code, text = later(deployed, "--no-pip-jobs", confirm=["p2.acceptance"])
    assert "confirmed p2.acceptance" in text and "blocked  p2.report" in text
    assert deployed.state["confirmed"]["p2.acceptance"]["after"] == "p2.semantic_model"
    # a confirmation that an earlier issue kept, without knowing whether it came too early, is asked for again
    checkpoint = deployed.root / ".deploy" / deployed.suffix / "state.json"
    data = json.loads(checkpoint.read_text())
    del data["confirmed"]["p2.acceptance"]["after"]
    checkpoint.write_text(json.dumps(data))
    code, text = later(deployed, "--no-pip-jobs")
    assert code == core.EXIT_BLOCKED and "blocked  p2.acceptance" in text
    # and a confirmation given in the very apply that first sees the result is taken: the usual way
    world.add_item(ws, "Report", "WindFarm Operations Report")
    world.add_item(ws, "DataAgent", "WindFarmDataAgent")
    world.add_item(ws, "OperationsAgent", "WindFarmGearboxWatch")
    code, text = later(deployed, "--no-pip-jobs", "--confirm", "p3.agent_message", confirm=["p2.acceptance"])
    assert code == 0 and deployed.state["confirmed"]["p3.agent_message"]["after"] == "p3.operations_agent", text[-1500:]
    assert "a Teams message seen, confirmed by" in text


# ------------------------------------------------------------------------------------------ fewer steps for a person
# 26 November 2026, 20:33: with the opt-in, notebooks 06 to 09 ran as jobs on a tenant at the first try. 20:36: "so there
# is no way to automate the creation of the two agents?", and the choice of the documented part of the operations agent.
AGENT = ("--allow-preview", "operations-agent")
SETTINGS34 = ["phase3.tenant_settings", "phase4.tenant_settings"]


def portal_agent(bench, **more) -> dict:
    """The operations agent as a person makes it in the portal: the item, with the instructions of Phase 3 and the KQL
    database as its data source, no playbook yet, not started."""
    world, ws = bench.world, bench.world.workspaces[0]["id"]
    agent = world.find(ws, "OperationsAgent", "WindFarmGearboxWatch") or world.add_item(ws, "OperationsAgent", "WindFarmGearboxWatch")
    database = world.find(ws, "KQLDatabase", "WindFarmEH")["id"]
    world.agents[agent["id"]] = {"configuration": {"instructions": (ROOT / "fabric" / "operations-agent" / "agent-setup.txt").read_text(encoding="utf-8"),
                                                   "dataSources": {database: {"id": database, "type": "KustoDatabase", "workspaceId": ws}},
                                                   "actions": {}},
                                 "playbook": {}, "shouldRun": False, **more}
    return world.agents[agent["id"]]


def test_the_pip_notebooks_are_run_by_the_runner_without_an_option_and_the_data_agent_once_its_preview_is_allowed(deployed):
    world = deployed.world
    plan = deployed.run("plan", ROLES, "--up-to", "phase4")[1]
    for step in ("p2.semantic_model", "p2.acceptance", "p2.report"):
        assert re.search(step.replace(".", r"\.") + r"\s+will run", plan), step
    assert re.search(r"p3\.data_agent\s+YOUR STEP", plan) and "--allow-preview data-agent-sdk" in plan
    assert "--opt-in" not in plan.split("To carry this plan out:")[1] and "--no-pip-jobs" not in plan.split("To carry this plan out:")[1]
    code, text = later(deployed, confirm=SETTINGS34)
    assert code == core.EXIT_BLOCKED and "blocked  p3.data_agent" in text, text[-900:]
    ran = [job["notebook"] for jobs in world.jobs.values() for job in jobs]
    assert all(name in ran for name in ("06_build_semantic_model", "07_model_acceptance", "08_build_report")) and "09_build_data_agent" not in ran
    assert "07_model_acceptance ran to the end" in text and "p2.acceptance" not in deployed.state["confirmed"]     # the run is the proof
    code, text = later(deployed, "--allow-preview", "data-agent-sdk")
    assert "done     p3.data_agent" in text and "blocked  p3.operations_agent" in text
    assert "--allow-preview operations-agent" in text                 # the hand-over names what the option reads


def test_the_operations_agent_is_made_in_the_portal_and_the_runner_reads_its_playbook_and_its_start(deployed):
    """27 November 2026, the first try on a tenant: Fabric answered the documented request to create the agent, an empty
    playbook included, with 400 "No rule definitions available in the playbook". The runner does not send it any more.
    The plan names the agent as a person's step before the apply; what the opt-in gives is the look at its definition."""
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    options = ("--allow-preview", "data-agent-sdk", *AGENT)
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert re.search(r"p3\.operations_agent_item\s+YOUR STEP", plan) and "New item, Operations agent, name WindFarmGearboxWatch" in plan
    assert "Fabric's API takes no agent without the rules of a playbook" in plan and "will run               Operations agent" not in plan
    assert "--allow-preview operations-agent" in plan.split("To carry this plan out:")[1]
    assert re.search(r"p3\.operations_agent\s+YOUR STEP", plan)
    code, text = later(deployed, *options, confirm=SETTINGS34)
    block = text.split("blocked  p3.operations_agent_item")[1]
    assert code == core.EXIT_BLOCKED and "paste the text of fabric/operations-agent/agent-setup.txt" in block
    assert not world.find(ws, "OperationsAgent", "WindFarmGearboxWatch") and not any("operationsAgents" in write for write in world.writes)
    # the person makes it; the runner takes it, and looks for the playbook and the start
    made = portal_agent(deployed)
    code, text = later(deployed, *options)
    assert code == core.EXIT_BLOCKED and "done     p3.operations_agent_item" in text and "blocked  p3.operations_agent:" in text, text[-1200:]
    assert "Generate playbook" in text and "the agent has no playbook yet" in text and "The runner created" not in text
    # the person generates the playbook and does not start the agent yet; then starts it
    made["playbook"] = {"RuleDefinitions": [{}, {}, {}], "OntologyDefinitions": [{}]}
    code, text = later(deployed, *options)
    assert code == core.EXIT_BLOCKED and "the agent has a playbook with 3 rules and is not started" in text
    assert "If you stopped it to change it for Phase 5b" not in text          # that is said in a plan of Phase 5 only
    made["shouldRun"] = True
    code, text = later(deployed, *options)
    assert "done     p3.operations_agent: operations agent WindFarmGearboxWatch: a playbook with 3 rules, started" in text
    assert "Whether its message reaches Teams, the runner cannot read" in text
    assert not any("operationsAgents" in write for write in world.writes) and len([e for e in world.items[ws] if e["type"] == "OperationsAgent"]) == 1
    # 26 November 2026, on a tenant: three rules, and the look said "a playbook, started". The rules are a map there.
    made["playbook"] = {"RuleDefinitions": {"rule-a": {}, "rule-b": {}, "rule-c": {}}, "OntologyDefinitions": {}}
    text = later(deployed, *options)[1]
    assert "a playbook with 3 rules, started" in text
    assert "its definition shows a playbook and a started agent, which is not proof that it delivers to Teams" in text
    # a playbook of a form the runner has not seen is a playbook, and its rules are not counted
    made["playbook"] = {"rules": "in another form"}
    assert "a playbook, started" in deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    # a definition Fabric does not give out: the item is there, and that is said as all that is known
    world.agent_unreadable = True
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert re.search(r"p3\.operations_agent\s+NOT CHECKED", plan) and "its definition could not be read" in plan


def test_without_the_opt_in_the_agent_is_one_step_and_the_runner_says_what_the_opt_in_would_read(deployed):
    code, text = later(deployed, "--allow-preview", "data-agent-sdk", confirm=SETTINGS34)
    block = text.split("blocked  p3.operations_agent")[1]
    assert code == core.EXIT_BLOCKED and "p3.operations_agent_item" not in text
    assert "With --allow-preview operations-agent the runner reads the agent's definition" in block and "create the agent" not in block


def test_an_app_whose_script_stopped_half_way_is_not_taken_for_a_built_one(deployed):
    """26 November 2026: the install of one library stood for sixteen minutes. Had it been stopped, the twin's files were
    there, the runner's look took them for the app, and the next apply would have deployed a half-built folder."""
    world = deployed.world
    world.scaffold_stops = 1
    portal_agent(deployed)
    code, text = later(deployed, "--allow-preview", "data-agent-sdk", *AGENT, confirm=SETTINGS34)
    while code == core.EXIT_BLOCKED and "p3.operations_agent:" in text:        # the person's part of the agent
        agent = world.find(world.workspaces[0]["id"], "OperationsAgent", "WindFarmGearboxWatch")
        world.agents[agent["id"]].update(playbook={"RuleDefinitions": [{}]}, shouldRun=True)
        code, text = later(deployed, "--allow-preview", "data-agent-sdk", *AGENT)
    assert code == 1 and "FAILED   p4.scaffold" in text, text[-900:]
    app = deployed.root / ".deploy" / deployed.suffix / "app" / "windfarm-twin"
    assert (app / "packages/functions/src/build.ts").exists() and not (app / ".twin-ready").exists()
    assert not [c for c in world.shell_calls if c.startswith("npx rayfin up")]
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", "--allow-preview", "data-agent-sdk", *AGENT)[1]
    assert re.search(r"p4\.scaffold\s+will run", plan) and "has not ended with its check passed" in plan
    code, text = later(deployed, "--allow-preview", "data-agent-sdk", *AGENT)
    assert "done     p4.scaffold" in text and len(world.app_builds) == 2 and (app / ".twin-ready").exists()
    # a mark left by the build of another issue of the overlay is no mark for this one
    (app / ".twin-ready").write_text("000000000000\n")
    assert re.search(r"p4\.scaffold\s+DRIFT", deployed.run("plan", ROLES, "--up-to", "phase4", "--allow-preview", "data-agent-sdk", *AGENT)[1])


def test_a_deployed_app_is_found_whether_the_workspace_lists_it_as_one_item_or_as_two(deployed):
    """26 November 2026: `npx rayfin up` deployed the app, the workspace listed two items named WindFarmTwin, and the look,
    which wanted exactly one, called the step failed."""
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    options = ("--allow-preview", "data-agent-sdk", *AGENT)
    portal_agent(deployed)
    code, text = later(deployed, *options, confirm=SETTINGS34)
    agent = world.find(ws, "OperationsAgent", "WindFarmGearboxWatch")
    world.agents[agent["id"]].update(playbook={"RuleDefinitions": [{}]}, shouldRun=True)
    code, text = later(deployed, *options)
    assert "done     p4.deploy: app WindFarmTwin is in the workspace: 2 items of that name (AppBackend, UserDataFunction)" in text, text[-1500:]
    assert "FAILED   p4.deploy" not in text and "done     p4.eventhouse_principal" in text
    ups = [c for c in world.shell_calls if c.startswith("npx rayfin up")]
    assert len(ups) == 2                 # the first deployment, and the one after the secrets: none because of a failed look
    assert "done     p4.gate_data_route" in text       # the probe was told where this deployment's app, and so the driver, is
    assert "app WindFarmTwin is in the workspace: 2 items" in deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]


def test_a_deployed_app_listed_as_one_item_is_found_too(deployed):
    world = deployed.world
    world.app_item_count = 1
    options = ("--allow-preview", "data-agent-sdk", *AGENT)
    # a report somebody gave the app's name is not the app
    stray = world.add_item(world.workspaces[0]["id"], "Report", "WindFarmTwin")
    assert "app WindFarmTwin is in the workspace" not in deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    world.items[world.workspaces[0]["id"]].remove(stray)
    portal_agent(deployed)
    later(deployed, *options, confirm=SETTINGS34)
    agent = world.find(world.workspaces[0]["id"], "OperationsAgent", "WindFarmGearboxWatch")
    world.agents[agent["id"]].update(playbook={"RuleDefinitions": [{}]}, shouldRun=True)
    assert "done     p4.deploy: app WindFarmTwin is in the workspace: one item of that name (AppBackend)" in later(deployed, *options)[1]


def test_a_probe_that_cannot_ask_is_not_called_an_endpoint_that_is_behind(deployed):
    """26 November 2026: the probe found no SQL driver, because it looked beside itself and not in the deployment's app,
    and the block advised to wait a few minutes for the SQL endpoint to catch up."""
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    options = ("--allow-preview", "data-agent-sdk", *AGENT)
    portal_agent(deployed)
    later(deployed, *options, confirm=SETTINGS34)
    agent = world.find(ws, "OperationsAgent", "WindFarmGearboxWatch")
    world.agents[agent["id"]].update(playbook={"RuleDefinitions": [{}]}, shouldRun=True)
    world.sql_probe_error = "the SQL driver (mssql) was not found from /somewhere/packages/functions"
    probes = lambda: world.shell_calls.count("node app/probe-lakehouse-route.mjs")          # noqa: E731
    asked = probes()
    code, text = later(deployed, *options)
    block = text.split("blocked  p4.gate_data_route")[1]
    assert code == core.EXIT_BLOCKED and "the SQL driver (mssql) was not found" in block
    assert "the runner's own probe failing" in block and "only behind" not in block and "run apply again in a few minutes" not in block
    # waiting is for an endpoint that answered and found nothing: a probe that could not ask is asked once
    assert probes() == asked + 1 and "asking again" not in text
    world.sql_probe_error, world.sql_route = "", {"rows": 0, "turbines": 0, "newest_minutes": None}
    block = later(deployed, *options)[1].split("blocked  p4.gate_data_route")[1]
    assert "found no telemetry in the last 60 minutes" in block and "only behind" in block


def test_the_lakehouse_probe_finds_its_driver_in_the_folder_it_is_given(tmp_path):
    """The probe itself, run by Node.js against a stand-in for the driver. Until 26 November 2026 only its hand-over was
    tested, with a canned answer, and it looked for the driver beside itself, where no deployment of the runner has one."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not on this computer")
    app = tmp_path / ".deploy" / "x1y" / "app" / "windfarm-twin"
    driver = app / "node_modules" / "mssql"                       # where npm puts it for a workspace: at the app's root
    driver.mkdir(parents=True)
    (app / "packages" / "functions").mkdir(parents=True)
    (driver / "package.json").write_text('{"name": "mssql", "version": "0.0.0", "main": "index.js"}')
    (driver / "index.js").write_text(
        "class ConnectionPool { constructor(c) { this.c = c; } async connect() {} async close() {}\n"
        "  request() { return { query: async () => ({ recordset: [{ Rows: 7548, Turbines: 12, Newest: new Date(Date.now() - 120000) }] }) }; } }\n"
        "module.exports = { ConnectionPool };\n")
    probe = str(ROOT / "app" / "probe-lakehouse-route.mjs")
    base = {"PATH": os.environ["PATH"], "SQL_SERVER": "x.datawarehouse.fabric.microsoft.com", "SQL_DATABASE": "WindFarmLH", "SQL_TOKEN": "tok-secret-123"}

    def ask(**more):
        run = subprocess.run([node, probe], env={**base, **more}, capture_output=True, text=True, timeout=60)
        assert "tok-secret-123" not in run.stdout + run.stderr
        return run.returncode, json.loads(run.stdout.strip().splitlines()[-1])

    code, seen = ask(APP_DIR=str(app))
    assert code == 0 and seen["rows"] == 7548 and seen["turbines"] == 12 and 1.5 <= seen["newest_minutes"] <= 2.5, seen
    code, seen = ask(APP_DIR=str(tmp_path / "nowhere"))
    assert code == 2 and "mssql" in seen["error"] and str(tmp_path / "nowhere") in seen["error"]
    # By hand the app is beside the probe; here there is none. And where the workbench of app/ was installed (npm install
    # there, for the tests of the page), Node.js finds the workbench's own driver from the same place.
    if not (ROOT / "app" / "windfarm-twin").exists() and not (ROOT / "app" / "node_modules" / "mssql").exists():
        code, seen = ask()
        assert code == 2 and "app/windfarm-twin" in seen["error"]


# ------------------------------------------------------------------------------------------ Phases 5b and 5c
# 26 November 2026, 22:42, with Phases 1 to 4 complete under the runner: "yes please change the scope to include 5b and c".
PHASE5 = "--enable-phase5-isolated-simulator"


def test_a_script_named_for_the_operator_carries_the_settings_of_this_deployment():
    """The rule by itself: the deployment's settings file goes in front of every script of the repository a line names,
    once, and nowhere else."""
    put = lambda text: core.by_hand(text, ".deploy/3x9/demo.env")       # noqa: E731
    assert put("Switching it on is yours: bash infra/08-create-command-path.sh") == \
        "Switching it on is yours: ENV_FILE=.deploy/3x9/demo.env bash infra/08-create-command-path.sh"
    assert put("(bash infra/vm.sh status) and bash app/create-principal.sh --show") == \
        "(ENV_FILE=.deploy/3x9/demo.env bash infra/vm.sh status) and ENV_FILE=.deploy/3x9/demo.env bash app/create-principal.sh --show"
    # a line that says which settings already is left as it is: the hand-over to Azure Cloud Shell names a file there
    cloud_shell = 'cd fabric-windfarm-digital-twin-v3 && ENV_FILE="$HOME/demo.env" bash infra/04-deploy-iot-operations.sh'
    assert put(cloud_shell) == cloud_shell and put(put("bash infra/vm.sh start")) == put("bash infra/vm.sh start")
    # another setting in front stays in front, and the line is still one command
    assert put("COMMAND_DATAFLOW_MODE=Disabled bash infra/08-create-command-path.sh") == \
        "COMMAND_DATAFLOW_MODE=Disabled ENV_FILE=.deploy/3x9/demo.env bash infra/08-create-command-path.sh"
    # what runs on the VM is found there by the script that reaches the VM, and what is no script of the repository is left alone
    assert put("bash infra/vm.sh ssh bash ./edge/scripts/simctl.sh status") == \
        "ENV_FILE=.deploy/3x9/demo.env bash infra/vm.sh ssh bash ./edge/scripts/simctl.sh status"
    for other in ("python3 tools/deploy.py status", "infra/04-deploy-iot-operations.sh (az iot ops init, create)", "bash ./edge/scripts/05-deploy-simulator.sh",
                  "a rehash infra/x.sh", "docs/13-deployment-guide-phase5b.md", ""):
        assert put(other) == other


def test_every_script_line_the_runner_prints_names_this_deployment_and_leaves_no_word_to_fill_in(deployed):
    """27 November 2026: a plan tried out with --new had started a second deployment, which held nothing, and made it the
    current one of the folder. A script started by hand goes by the current one, and the runner's lines named scripts
    without saying whose settings. They say it now, with the path as it is."""
    options = ("--allow-preview", "data-agent-sdk", *AGENT, PHASE5)
    started_agent(deployed, *options)
    text = later(deployed, *options, confirm=["p5a.isolation"])[1]
    settings = f"ENV_FILE=.deploy/{deployed.suffix}/demo.env"
    assert "blocked  p5b.agent" in text
    assert f"{settings} bash infra/09-remediation-agent.sh\n" in text and f"To see what it sees: {settings} bash infra/09-remediation-agent.sh --show" in text
    assert f"Switching it on is yours: {settings} bash infra/08-create-command-path.sh" in text
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert f"{settings} bash infra/08-create-command-path.sh" in plan
    for shown in (text, plan):
        # no script of the repository without the settings, and nothing in angle brackets or capitals to replace
        assert not re.search(r"(?<!demo\.env )bash (infra|app)/", shown), re.search(r".{60}(?<!demo\.env )bash (infra|app)/.{40}", shown, re.S)[0]
        assert "<this deployment" not in shown and "ENV_FILE=<" not in shown and "demo.env>" not in shown
        assert f"{settings} {settings}" not in shown


def started_agent(bench, *options):
    """Phases 1 to 4 with the operations agent of Phase 3 set up as a person leaves it: a playbook of three rules, started."""
    world = bench.world
    portal_agent(bench)
    later(bench, *options, confirm=SETTINGS34)
    agent = world.find(world.workspaces[0]["id"], "OperationsAgent", "WindFarmGearboxWatch")
    world.agents[agent["id"]].update(playbook={"RuleDefinitions": {"a": {}, "b": {}, "c": {}}}, shouldRun=True)
    return world.agents[agent["id"]]


def test_phases_5b_and_5c_are_not_there_unless_asked_for_by_their_own_option(deployed):
    plain = deployed.run("plan", ROLES, "--up-to", "phase4")[1]
    only_5a = deployed.run("plan", ROLES, "--up-to", "phase4", PHASE5A)[1]
    whole = deployed.run("plan", ROLES, "--up-to", "phase4", PHASE5)[1]
    assert "p5a." not in plain and "p5b." not in plain and "p5c." not in plain
    assert "p5a.isolation" in only_5a and "p5b." not in only_5a and "p5c." not in only_5a
    assert all(step in whole for step in ("p5a.isolation", "p5a.command_path", "p5b.decision_table", "p5c.command_log", "p5c.notebook", "p5b.agent", "p5.show"))
    line = whole.split("To carry this plan out:")[1]
    assert PHASE5 in line and PHASE5A not in line
    # the option is part of what was approved: a plan without it is another plan
    assert re.search(r"^Plan (\w+)$", plain, re.M)[1] != re.search(r"^Plan (\w+)$", whole, re.M)[1]


def test_phases_5b_and_5c_are_provisioned_and_nothing_is_sent_and_the_agents_new_setup_stays_a_persons(deployed):
    import operations_agent
    import remediation_spec
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    options = ("--allow-preview", "data-agent-sdk", *AGENT, PHASE5)
    made = started_agent(deployed, *options)
    code, text = later(deployed, *options)
    assert code == core.EXIT_BLOCKED and "blocked  p5a.isolation" in text and "GearboxDecisionLive" not in world.kql["tables"]
    code, text = later(deployed, *options, confirm=["p5a.isolation"])
    # everything that sends nothing: the path switched off, the two tables and the function, the two notebooks imported
    assert world.dataflows["fabric-to-windfarm-control"]["properties"]["mode"] == "Disabled"
    assert {"GearboxDecisionLive", "EdgeCommands"} <= world.kql["tables"] and "CommandLog" in world.kql["functions"]
    assert all(f"done     {step}" in text for step in ("p5a.command_path", "p5a.notebook", "p5b.decision_table", "p5c.command_log", "p5c.notebook")), text[-2500:]
    assert "done     p5a.notebook: 1 notebook imported" in text and "1 notebooks" not in text
    twelve, thirteen = world.find(ws, "Notebook", "12_send_edge_command"), world.find(ws, "Notebook", "13_command_center")
    assert twelve and thirteen and twelve["id"] not in world.jobs and thirteen["id"] not in world.jobs
    # and stops at what changes the agent: a person's, with the steps by hand and what the runner read
    block = text.split("blocked  p5b.agent")[1]
    assert code == core.EXIT_BLOCKED and "The instructions are those of Phase 3" in block and "There is no action named 'Curtail turbine'" in block
    assert "phase5b-agent-setup.txt" in block and 'the part headed "By hand"' in block
    # the block says what comes first, and which part only the portal does
    assert block.index("A. The instructions and the action") < block.index("B. In the portal, always: Generate playbook")
    assert made["configuration"]["instructions"] and "Curtail turbine" not in json.dumps(made)        # the runner changed nothing of the agent
    # the person: instructions and action, then the playbook, then the start
    made["configuration"]["instructions"] = remediation_spec.setup_text() + "\r\n"
    made["configuration"]["actions"] = {"act-1": operations_agent.action_object(twelve["id"], ws, "act-1")}
    made.update(playbook={}, shouldRun=False)
    text = later(deployed, *options)[1]
    assert "blocked  p5b.agent" in text and "the Phase 5b instructions and the action, and no playbook yet" in text
    # the look of Phase 3 does not call its finished step undone while the agent is stopped for its change
    assert "blocked  p3.operations_agent" not in text and "done     p3.operations_agent: operations agent WindFarmGearboxWatch: changed, or being changed, to its Phase 5b setup" in text
    # 26 November 2026, on a tenant: under that block the report said "a playbook and a started agent". It is read now
    assert "its definition shows no playbook and an agent that is not started, so it delivers nothing to Teams now (p5b.agent says what is missing)" in text
    assert "a started agent" not in text
    made["playbook"] = {"RuleDefinitions": {"one": {}}, "OntologyDefinitions": {}}
    text = later(deployed, *options)[1]
    assert "a playbook with 1 rule, and is not started" in text
    assert "its definition shows a playbook and an agent that is not started" in text and "a started agent" not in text
    made["shouldRun"] = True
    writes = list(world.writes)
    code, text = later(deployed, *options)
    assert code == 0, text[-1500:]
    assert "done     p5b.agent: operations agent WindFarmGearboxWatch: the Phase 5b instructions, the action 'Curtail turbine' on notebook 12_send_edge_command, a playbook with 1 rule, started" in text
    assert "optional p5.show" in text and "provisioned   yes" in text
    assert "its definition shows a playbook and a started agent, which is not proof that it delivers to Teams" in text
    # provisioned is not demo-ready: the path is switched off, and switching it on is a person's
    assert "demo-ready    no" in text and "Phase 5: the command path is switched off, as the runner made it" in text
    assert world.writes == writes                              # a finished Phase 5 applied again changes nothing
    # nothing was sent, switched on or injected on the way, and the agent's script was not started
    assert world.dataflows["fabric-to-windfarm-control"]["properties"]["mode"] == "Disabled"
    assert not any(word in call for call in world.shell_calls for word in ("inject", "simctl", "mqtt", "09-remediation-agent", "rehearse"))
    assert twelve["id"] not in world.jobs and thirteen["id"] not in world.jobs
    # a person switches the path on: the report says so, and still claims nothing about commands
    world.dataflows["fabric-to-windfarm-control"]["properties"]["mode"] = "Enabled"
    text = later(deployed, *options)[1]
    assert "Phase 5: the command path is switched on, by a person" in text and "the command path is switched off" not in text
    world.dataflows["fabric-to-windfarm-control"]["properties"]["mode"] = "Disabled"
    # without the option, the plan of Phases 1 to 4 looks at the same agent as Phase 3 does: a playbook, started
    assert "p3.operations_agent: operations agent WindFarmGearboxWatch: a playbook with 1 rule, started" in later(deployed, *options[:-1])[1].replace("done     ", "")
    # a notebook 12 imported again has another ID: the action no longer runs this workspace's notebook, and that is seen
    made["configuration"]["actions"]["act-1"]["connection"]["jobArtifactId"] = "another-notebook"
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert "The action names item another-notebook of this workspace, which is not the notebook 12_send_edge_command as it is there now" in plan
    assert "apply once more" not in plan
    # 27 November 2026: the action had been added in the portal and named a notebook of another workspace
    made["configuration"]["actions"]["act-1"]["connection"].update(jobArtifactId="another-item", jobWorkspaceId="another-workspace")
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert "The action runs an item of another workspace (workspace another-workspace, item another-item)" in plan
    assert "a command it sends would go to that workspace's edge" in plan and "choosing this workspace first" in plan
    made["configuration"]["actions"]["act-1"]["connection"].update(jobArtifactId=twelve["id"], jobWorkspaceId=ws)
    # a definition Fabric does not give out is said as all that is known, never as done
    world.agent_unreadable = True
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert re.search(r"p5b\.agent\s+NOT CHECKED", plan) and "not proof that it has its Phase 5b setup" in plan
    text = later(deployed, *options)[1]             # and the report claims neither a playbook nor a start
    assert "the operations agent: its definition could not be read just now" in text and "a started agent" not in text


def test_an_agent_stopped_before_phase_5_was_applied_is_told_the_two_ways_on(deployed):
    """27 November 2026: the agent was stopped in the portal to give it the action of Phase 5b, before the apply of Phase 5
    had run. The action needs notebook 12, which that apply imports; and the apply could not get there, because the stopped
    agent made the step of Phase 3 read as undone. Plan and apply went round three times."""
    import remediation_spec
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    without = ("--allow-preview", "data-agent-sdk", *AGENT)
    made = started_agent(deployed, *without)
    assert later(deployed, *without)[0] == 0
    options = (*without, PHASE5)
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    # the plan of Phase 5 says when the agent's change has its time, and where the action's notebook is chosen
    assert "its time is when an apply has stopped at this step" in plan and "Leave the agent as it is until then" in plan
    assert "choose this deployment's workspace first" in plan
    made["shouldRun"] = False                               # the person stops it, too early
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert re.search(r"p3\.operations_agent\s+DRIFT", plan)
    assert "If you stopped it to change it for Phase 5b: put the Phase 5b instructions in first" in plan and "or start it again" in plan
    assert not world.find(ws, "Notebook", "12_send_edge_command")
    # the first way on: the Phase 5b instructions, with the agent still stopped. No drift, and the apply imports notebook 12
    made["configuration"]["instructions"] = remediation_spec.setup_text()
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert not re.search(r"p3\.operations_agent\s+DRIFT", plan) and "changed, or being changed, to its Phase 5b setup" in plan
    code, text = later(deployed, *options, confirm=["p5a.isolation"])
    assert code == core.EXIT_BLOCKED and "blocked  p5b.agent" in text and world.find(ws, "Notebook", "12_send_edge_command")
    assert "There is no action named 'Curtail turbine'" in text


def test_the_lakehouse_an_ontology_brings_with_it_is_the_demos_and_another_one_is_not(deployed):
    """26 November 2026: notebook 11 built the ontology, Fabric made a Lakehouse for it, and the next apply stopped at the
    workspace: 'holds items this demo does not create'."""
    world, ws = deployed.world, deployed.world.workspaces[0]["id"]
    options = ("--allow-preview", "data-agent-sdk", "--allow-preview", "ontology", *AGENT)
    started_agent(deployed, *options)
    code, text = later(deployed, *options)
    assert world.find(ws, "Ontology", "WindFarmOntology") and world.find(ws, "Lakehouse", "WindFarmOntology_lh_0123456789abcdef0123456789abcdef")
    assert "done     p3.ontology" in text
    code, text = later(deployed, *options)          # the apply after it: nothing in the workspace is a stranger
    assert "holds items this demo does not create" not in text and "done     p1.workspace" in text, text[-1200:]
    # a Lakehouse somebody named a little like it is still not the demo's
    stray = world.add_item(ws, "Lakehouse", "WindFarmOntology_lh_notes")
    code, text = later(deployed, *options)
    assert code == core.EXIT_BLOCKED and "holds items this demo does not create" in text and "WindFarmOntology_lh_notes" in text
    assert "WindFarmOntology_lh_0123456789abcdef0123456789abcdef" not in text.split("holds items this demo does not create")[1].split("What to do")[0]
    world.items[ws].remove(stray)


# --------------------------------------------------------------- the third issue: three amends to the runner
def _through_phase_4(deployed, *options):
    """Phases 2 to 4 to the end, with the person's part of the operations agent done between two applies."""
    world = deployed.world
    portal_agent(deployed)
    code, text = later(deployed, *options, confirm=SETTINGS34)
    agent = world.find(world.workspaces[0]["id"], "OperationsAgent", "WindFarmGearboxWatch")
    world.agents[agent["id"]].update(playbook={"RuleDefinitions": [{}]}, shouldRun=True)
    code, text = later(deployed, *options)
    assert code == 0 and "done     p4.gate_data_route" in text, text[-1500:]
    return text


def test_a_finished_notebook_run_is_never_missing_from_the_checkpoint(bench, monkeypatch):
    """The end of a run used to be written in two steps: the run taken off the list of what is under way, then noted as
    done. A process that ended between the two left a checkpoint that knew neither, and the next apply looks only for
    runs under way: it would have started the notebook a second time. Every write of the checkpoint is looked at here."""
    seen, save = [], core.State.save

    def watched(self):
        save(self)
        seen.append(json.loads(json.dumps(self.data)))
    monkeypatch.setattr(core.State, "save", watched)
    code, text = bench.apply(ROLES, "--regenerate-history", "2026-12-01", confirm=[SETTINGS])
    assert code == 0, text
    for step, notebook in (("p1.history", "02_generate_history"), ("p1.reference_tables", "01_load_reference_data")):
        started = next(n for n, state in enumerate(seen) if (state["pending"].get(step) or {}).get("job", {}).get("id"))
        for n, state in enumerate(seen[started:], started):
            under_way = bool((state["pending"].get(step) or {}).get("job"))
            written = f"job:{notebook}" in (state["steps"].get(step, {}).get("evidence") or {})
            assert under_way != written, f"write {n} of the checkpoint: {step} is {'both' if under_way else 'neither'} under way and done"
    # The label of a regeneration is in the write that records the run: a run without its label would be regenerated again.
    first = next(state for state in seen if "job:02_generate_history" in (state["steps"].get("p1.history", {}).get("evidence") or {}))
    assert first["steps"]["p1.history"]["evidence"]["regenerated"] == "2026-12-01" and "p1.history" not in first["pending"]
    assert bench.world.writes.count("POST job 02_generate_history") == 1
    # One call, one write: what was under way goes and what it left comes, together.
    state = core.State(bench.root / ".deploy" / bench.suffix, core.Redactor())
    state.set_pending("p9.example", "job", {"id": "job-1"})
    writes = len(seen)
    state.settle("p9.example", "job", **{"job:nb": {"id": "job-1", "status": "Completed"}, "label": "x"})
    assert len(seen) == writes + 1 and "p9.example" not in seen[-1]["pending"]
    assert seen[-1]["steps"]["p9.example"]["evidence"] == {"job:nb": {"id": "job-1", "status": "Completed"}, "label": "x"}


def test_a_run_that_failed_is_over_and_the_next_apply_starts_another(deployed):
    world = deployed.world
    state_file = deployed.root / ".deploy" / deployed.suffix / "state.json"
    state = json.loads(state_file.read_text())
    del state["steps"]["p1.history"]
    state_file.write_text(json.dumps(state))
    world.failing_notebooks.add("02_generate_history")
    code, text = deployed.apply(ROLES)
    assert code == core.EXIT_FAILED and "The run of 02_generate_history ended as Failed" in text
    assert "p1.history" not in deployed.state["pending"] and "evidence" not in deployed.state["steps"]["p1.history"]
    world.failing_notebooks.discard("02_generate_history")
    assert deployed.apply(ROLES)[0] == 0 and world.writes.count("POST job 02_generate_history") == 3


def test_a_new_build_of_the_app_is_deployed_and_not_only_built(deployed):
    """Until the third issue the step was complete as soon as an item of the app's name existed. After an issue that
    changed the app the runner rebuilt the app's folder and left the workspace with the old build, while the readiness
    report said that apply would deploy it."""
    world, options = deployed.world, ("--allow-preview", "data-agent-sdk", *AGENT)
    text = _through_phase_4(deployed, *options)
    stamp = deployed.root / "app/overlay/packages/functions/src/build.ts"
    build = re.search(r"'([0-9a-f]{12})'", stamp.read_text())[1]
    assert deployed.state["steps"]["p4.deploy"]["evidence"]["deployed_build"] == build
    assert f"({', '.join(APP_KINDS)}), build {build} (deployed by the runner)" in deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    ups, secrets, principal_runs = len(world.ups), list(world.made_secrets), len([c for c in world.shell_calls if "create-principal.sh" in c])
    assert ups == 2
    # The next issue changes the app.
    stamp.write_text(stamp.read_text().replace(build, "abcdef012345"))
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert re.search(r"p4\.scaffold\s+DRIFT", plan) and re.search(r"p4\.deploy\s+DRIFT", plan)
    assert f"the workspace holds build {build} (deployed by the runner); the repository is at abcdef012345" in plan
    code, text = later(deployed, *options)
    assert code == 0 and "done     p4.scaffold" in text and "build abcdef012345 (deployed by the runner)" in text, text[-1500:]
    # One deployment more, after the wait every deployment of the app keeps. No new secret, and no second deployment for one.
    assert len(world.ups) == ups + 1 and world.made_secrets == secrets
    assert len([c for c in world.shell_calls if "create-principal.sh" in c]) == principal_runs
    assert "an app's functions are not deployed twice within two minutes" in text.split("running  p4.deploy")[1]
    assert "running  p4.deploy_secrets" not in text and "running  p4.eventhouse_principal" not in text
    assert deployed.state["steps"]["p4.deploy"]["evidence"]["deployed_build"] == "abcdef012345"
    # The readiness report asks for a reading of the new build, and a second apply deploys nothing.
    assert "--app-check abcdef012345,eventhouse,SECONDS" in text
    assert later(deployed, *options)[0] == 0 and len(world.ups) == ups + 1


def test_after_an_update_of_the_repository_status_names_the_plan_to_make_and_asks_for_no_check_of_the_old_build(deployed, monkeypatch):
    """An issue that changes the runner and the app, copied over the folder of a deployment that stands: the approval of
    the last plan is void, the workspace holds the build before, and the first question is which line to run."""
    options = ("--allow-preview", "data-agent-sdk", *AGENT)
    _through_phase_4(deployed, *options)
    me, old_plan = deployed.suffix, deployed.state["last_plan"]
    stamp = deployed.root / "app/overlay/packages/functions/src/build.ts"
    build = re.search(r"'([0-9a-f]{12})'", stamp.read_text())[1]
    writes = list(deployed.world.writes)
    text = deployed.run("status")[1]
    assert "The runner's own files have changed" not in text and f"--app-check {build},eventhouse,SECONDS" in text
    # the update: another runner (its digest is what a plan records), and another build of the app
    real = core.file_digest
    monkeypatch.setattr(cli, "file_digest", lambda root, relative: "another-runner" if relative == "tools/deployer" else real(root, relative))
    stamp.write_text(stamp.read_text().replace(build, "abcdef012345"))
    text = deployed.run("status")[1]
    plan_line = f"python3 tools/deploy.py plan --deployment {me} --up-to phase4 --approve-role-changes --allow-preview data-agent-sdk --allow-preview operations-agent"
    assert f"The runner's own files have changed since the last plan, {old_plan}: an update of the repository." in text
    assert text.rstrip().endswith("Run this plan, read it, and run the apply line it prints as it stands:\n  " + plan_line)
    # no apply line with the approval that no longer holds, and no connection check asked of a build that is not deployed
    assert f"--approve {old_plan}" not in text and "--app-check" not in text
    assert f"the twin: the runner deployed build {build}, and the repository is now at abcdef012345: an update changed the app." in text
    assert "its apply deploys the new build" in text and deployed.world.writes == writes
    # the same when status is asked about less than the last plan covered: the plan to make is still the last one's
    text = deployed.run("status", "--up-to", "phase1")[1]
    assert text.rstrip().endswith("  " + plan_line)
    # that plan shows the new build as drift, and its apply deploys it
    plan = deployed.run(*plan_line.split()[2:])[1]
    assert re.search(r"p4\.deploy\s+DRIFT", plan)
    code, text = later(deployed, *options)
    assert code == 0 and deployed.state["steps"]["p4.deploy"]["evidence"]["deployed_build"] == "abcdef012345"
    assert "--app-check abcdef012345,eventhouse,SECONDS" in text and "an update changed the app" not in text


def test_a_deployment_that_failed_leaves_the_old_build_on_record(deployed):
    world, options = deployed.world, ("--allow-preview", "data-agent-sdk", *AGENT)
    _through_phase_4(deployed, *options)
    stamp = deployed.root / "app/overlay/packages/functions/src/build.ts"
    build = re.search(r"'([0-9a-f]{12})'", stamp.read_text())[1]
    stamp.write_text(stamp.read_text().replace(build, "abcdef012345"))
    world.rayfin_signed_in = False
    code, text = later(deployed, *options)
    assert code == core.EXIT_BLOCKED and "The app's tool is not signed in" in text
    assert deployed.state["steps"]["p4.deploy"]["evidence"]["deployed_build"] == build      # the folder is new, the workspace is not
    world.rayfin_signed_in = True
    code, text = later(deployed, *options)
    assert code == 0 and deployed.state["steps"]["p4.deploy"]["evidence"]["deployed_build"] == "abcdef012345"


def test_an_app_the_runner_did_not_deploy_is_known_by_its_connection_check_and_by_nothing_else(deployed):
    world, options = deployed.world, ("--allow-preview", "data-agent-sdk", *AGENT)
    _through_phase_4(deployed, *options)
    build = deployed.state["steps"]["p4.deploy"]["evidence"]["deployed_build"]
    state_file = deployed.root / ".deploy" / deployed.suffix / "state.json"
    state = json.loads(state_file.read_text())
    del state["steps"]["p4.deploy"]["evidence"]["deployed_build"]          # as if a person had run `npx rayfin up`
    state_file.write_text(json.dumps(state))
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    # Nothing says which build the workspace holds: said, and not assumed to be the repository's.
    assert "Which build it holds is not recorded: the twin's connection check says" in plan and not re.search(r"p4\.deploy\s+DRIFT", plan)
    ups = len(world.ups)
    # The check names the repository's build: that is what the workspace holds.
    code, text = later(deployed, *options, "--app-check", f"{build},eventhouse,40")
    assert code == 0 and len(world.ups) == ups
    assert f"build {build} (read off its connection check at " in deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    # The check names another build. The apply is still the plan that was approved, keeps the check, and stops at the step:
    # what it found is not what the plan said. The next plan shows it, and its apply deploys.
    code, text = later(deployed, *options, "--app-check", "000000000000,eventhouse,40")
    assert code == core.EXIT_REFUSED and "You approved plan" not in text
    assert "p4.deploy was complete, and now: the workspace holds build 000000000000 (read off its connection check at " in text
    assert deployed.state["app_check"]["build"] == "000000000000" and len(world.ups) == ups
    plan = deployed.run("plan", ROLES, "--up-to", "phase4", *options)[1]
    assert re.search(r"p4\.deploy\s+DRIFT", plan) and f"the repository is at {build}" in plan
    code, text = later(deployed, *options)
    assert code == 0 and len(world.ups) == ups + 1 and f"build {build} (deployed by the runner)" in text
    assert f"named build 000000000000, and the runner deployed build {build}" in text


def test_a_reading_of_the_connection_check_counts_for_twelve_hours(deployed):
    """The check is a person's look at one moment. The build may be the same a week later; the connection need not be."""
    options = ("--allow-preview", "data-agent-sdk", *AGENT)
    text = _through_phase_4(deployed, *options)
    build = re.search(r"--app-check ([0-9a-f]{12}),eventhouse,SECONDS", text)[1]
    code, text = later(deployed, *options, "--app-check", f"{build},eventhouse,40", "--confirm", "p3.agent_message")
    assert code == 0 and "demo-ready    yes" in text and deployed.state["app_check"]["epoch"] == deployed.wall[0]
    deployed.wall[0] += ready.APP_CHECK_VALID_SECONDS - 60
    assert "demo-ready    yes" in deployed.run("status", "--up-to", "phase4")[1]
    deployed.wall[0] += 3600
    text = deployed.run("status", "--up-to", "phase4")[1]
    assert "provisioned   yes" in text and "demo-ready    no" in text
    assert "the twin: its connection check was read 13 hours ago, at " in text and "a reading counts for 12 hours" in text
    assert f"--app-check {build},eventhouse,SECONDS" in text and "it shows the connection of that moment, not of this one" in text
    # The same from an apply; a new reading makes the twin ready again, and is kept with its own time.
    assert "demo-ready    no" in later(deployed, *options)[1]
    code, text = later(deployed, *options, "--app-check", f"{build},eventhouse,55")
    assert code == 0 and "demo-ready    yes" in text and "newest reading 55 s old" in text
    # A record that does not say when it was read is not taken for a fresh one.
    state_file = deployed.root / ".deploy" / deployed.suffix / "state.json"
    state = json.loads(state_file.read_text())
    del state["app_check"]["epoch"]
    state_file.write_text(json.dumps(state))
    text = deployed.run("status", "--up-to", "phase4")[1]
    assert "demo-ready    no" in text and "does not say when it was read" in text
    assert ready.APP_CHECK_VALID_SECONDS == core.KEEP_SECONDS == 12 * 3600
