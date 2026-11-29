"""The deployments of one folder.

Nothing is prepared before a run: there is no settings file to fill in. When a deployment is started, the runner
picks three random characters, makes every name from them, and keeps the settings of that deployment beside its
checkpoint:

    .deploy/<suffix>/demo.env      the settings: generated names, and what was chosen and looked up since
    .deploy/<suffix>/state.json    the checkpoint
    .deploy/current                the suffix of the deployment that commands work on

So one folder can hold many deployments, one after the other or side by side, in one tenant or in several. A new one
is started with `plan --new`; `--deployment SUFFIX` names one. An apply always names its deployment: it does not go
by .deploy/current, which another terminal may have moved. The scripts the runner starts are handed the settings
file by name (ENV_FILE); a script started by hand finds it through .deploy/current.

A deployment also belongs to the repository that started it, named in its settings (DEPLOYMENT_REPOSITORY). A folder
that holds a deployment another repository made is not worked in at all: every deployment here starts from nothing, and
what an earlier repository made is left to that repository. Nothing is taken over from one deployment into the next.

A deployment belongs to one subscription, written into its settings when it is started: the one --subscription names,
or the one the Azure CLI is on at that moment. From then on every call of the runner names that subscription itself.

config/demo.env belongs to a deployment made by hand, from the guides. The runner does not use it.
"""
from __future__ import annotations

from pathlib import Path

from . import names
from .core import Redactor, Refused, State


def home(root: Path) -> Path:
    return Path(root) / ".deploy"


def env_of(root: Path, suffix: str) -> Path:
    return home(root) / suffix / "demo.env"


def label(root: Path, suffix: str) -> str:
    return f".deploy/{suffix}/demo.env"


def ours(env_file: Path) -> bool:
    """Whether a settings file is of a deployment that this repository started."""
    return names.read_env(env_file).get(names.REPOSITORY_KEY) == names.REPOSITORY


def listed(root: Path) -> list[str]:
    """The suffixes of the deployments this folder holds, oldest first."""
    folders = [entry for entry in home(root).glob("*") if entry.is_dir() and names.valid_suffix(entry.name)
               and (entry / "demo.env").is_file() and ours(entry / "demo.env")]
    return [entry.name for entry in sorted(folders, key=lambda entry: (entry / "demo.env").stat().st_mtime)]


def foreign(root: Path) -> list[str]:
    """The deployments in this folder that this repository did not start, by the name of their folder. Their settings
    are read for the one line that says who made them, and for nothing else."""
    return sorted(entry.name for entry in home(root).glob("*")
                  if entry.is_dir() and (entry / "demo.env").is_file() and not ours(entry / "demo.env"))


def refuse_foreign(root: Path) -> None:
    """Stops before anything is chosen, read or written when the folder holds a deployment of another repository."""
    others = foreign(root)
    if others:
        raise Refused(
            f"This folder holds {'a deployment' if len(others) == 1 else 'deployments'} that this repository did not make: "
            f"{', '.join(others)} (under .deploy/). {'It belongs' if len(others) == 1 else 'They belong'} to the repository "
            f"{'it was' if len(others) == 1 else 'they were'} made with; nothing here reads, continues or changes "
            f"{'it' if len(others) == 1 else 'them'}. This repository ({names.REPOSITORY}) is used from a folder of its own: "
            "unpack it beside the other folder, not over it, and run the command there. (A deployment of this repository "
            f"whose settings lost the line {names.REPOSITORY_KEY} is read the same way: put the line back.) Nothing was changed.")


def current(root: Path) -> str:
    pointer = home(root) / "current"
    suffix = pointer.read_text(encoding="utf-8").strip() if pointer.is_file() else ""
    return suffix if suffix in listed(root) else ""


def set_current(root: Path, suffix: str) -> None:
    home(root).mkdir(parents=True, exist_ok=True)
    temporary = home(root) / "current.tmp"
    temporary.write_text(suffix + "\n", encoding="utf-8")
    temporary.replace(home(root) / "current")


def made(root: Path, suffix: str) -> dict:
    """What the checkpoint of a deployment says it has made: the target, with the IDs of group and workspace."""
    return State(home(root) / suffix, Redactor()).data["target"]


def describe(root: Path, suffix: str) -> str:
    settings, target = names.read_env(env_of(root, suffix)), made(root, suffix)
    steps = State(home(root) / suffix, Redactor()).data["steps"]
    complete = sum(1 for step in steps.values() if step.get("status") == "complete")
    # A plan with --new starts a deployment's record, and from then on the folder lists it and scripts started by hand
    # find it through .deploy/current. On 27 November 2026 one was started by a line tried out and never applied.
    what = (f"resource group {settings.get('RESOURCE_GROUP')} made, {complete} steps complete" if target.get("resource_group_id")
            else f"nothing made yet (a record on this computer only: remove the folder .deploy/{suffix} to forget it)")
    return f"{suffix}: subscription {settings.get('SUBSCRIPTION_ID') or 'not set'}; {what}"


def head(env_file: Path, suffix: str) -> None:
    """The template opens with how to copy it for a deployment by hand. A deployment's own file says what it is."""
    rows = env_file.read_text(encoding="utf-8").splitlines()
    first = next((number for number, row in enumerate(rows) if not row.startswith("#")), len(rows))
    rows[:first] = [f"# The settings of deployment {suffix}, kept by tools/deploy.py since the deployment was started.",
                    "# The runner keeps them up to date and hands this file to every script it starts (ENV_FILE). The generated",
                    "# names, the ones that end in the suffix, are not edited by hand. docs/15-deployment-runner.md, Deployments."]
    temporary = Path(str(env_file) + ".tmp")
    temporary.write_text("\n".join(rows) + "\n", encoding="utf-8")
    temporary.replace(env_file)


def start(root: Path, account: dict, say) -> str:
    """A new deployment: a suffix chosen now, the names made from it, its settings written. Changes nothing in Azure or Fabric.

    No region and no capacity are written: those are choices, settled by an option, the profile of the subscription,
    what the cloud shows, or a question (resolve.py). The template's region is the guides' and is not taken over."""
    taken = {entry.name for entry in home(root).glob("*")}
    suffix = names.new_suffix()
    while suffix in taken:
        suffix = names.new_suffix()
    values = {**names.generated(suffix), names.REPOSITORY_KEY: names.REPOSITORY, "SUBSCRIPTION_ID": account["id"],
              "FABRIC_CAPACITY_ID": "", "LOCATION": ""}
    env_of(root, suffix).parent.mkdir(parents=True, exist_ok=True)
    names.write_env(env_of(root, suffix), values, template=Path(root) / "config" / "demo.env.example")
    head(env_of(root, suffix), suffix)
    set_current(root, suffix)
    say(f"New deployment {suffix}: every name ends in -{suffix}, for subscription {account.get('name')} ({account['id']}). Its "
        f"settings are in {label(root, suffix)}. Nothing was changed in Azure or Fabric.")
    return suffix


def signed_in(az, subscription: str = "") -> dict:
    """The subscription a new deployment is for: the one named, or the one the Azure CLI is on now."""
    return az.json("account", "show", *(("--subscription", subscription) if subscription else ()))


def choose(args, root: Path, az, say) -> str:
    """The deployment this command works on. Starts one when the folder has none, or when asked to. Asks nothing."""
    root = Path(root)
    refuse_foreign(root)
    have, now = listed(root), current(root)
    reading_only = args.mode in ("apply", "status")
    known = "; ".join(describe(root, entry) for entry in have)
    if args.new and args.deployment:
        raise Refused("--new starts a deployment and --deployment names one that exists. Give one of them.")
    if args.new:
        if reading_only:
            raise Refused("--new goes with preflight or plan: a deployment starts with a plan.")
        return start(root, signed_in(az, args.subscription), say)
    if args.mode == "apply" and not args.deployment:
        # .deploy/current can be moved by a plan in another terminal between a plan and its apply.
        raise Refused("apply names its deployment: add --deployment SUFFIX, as in the line the plan printed. "
                      + ("This folder has: " + known if have else "This folder has no deployment yet: run plan first."))
    if args.deployment:
        if args.deployment not in have:
            raise Refused(f"This folder has no deployment {args.deployment}. " + ("It has: " + known if have else "It has none yet."))
        if args.mode != "apply":
            set_current(root, args.deployment)
        return args.deployment
    if not now and len(have) == 1:
        now = have[0]
        set_current(root, now)
    if not now:
        if have:
            raise Refused("This folder holds several deployments and none is the current one. Name one with --deployment: " + known)
        if reading_only:
            raise Refused("This folder has no deployment yet. Run plan first: it starts one, with names of its own.")
        return start(root, signed_in(az, args.subscription), say)
    return now


def check(root: Path, suffix: str) -> dict:
    """The settings of a deployment, read and held to their rule: generated names are not edited by hand."""
    from .steps import NEW_CAPACITY_BASE
    env_file = env_of(root, suffix)
    settings = names.read_env(env_file)
    if settings.get("DEPLOYMENT_SUFFIX") != suffix:
        raise Refused(f"{label(root, suffix)} says DEPLOYMENT_SUFFIX is '{settings.get('DEPLOYMENT_SUFFIX')}', and it is the file "
                      f"of deployment {suffix}. Put the line back.")
    expected = names.generated(suffix)
    if settings.get("FABRIC_WORKSPACE_ID"):
        del expected["FABRIC_WORKSPACE_NAME"]      # an existing workspace you chose: it keeps its name, and is held by its ID
    if settings.get("FABRIC_CAPACITY_NAME"):
        expected["FABRIC_CAPACITY_NAME"] = f"{NEW_CAPACITY_BASE}{suffix}"
    changed = [key for key, value in expected.items() if settings.get(key) != value]
    if changed:
        raise Refused(f"{label(root, suffix)}: {', '.join(changed)} no longer carry the suffix -{suffix}. The names of a "
                      "deployment are not edited by hand. Put them back, or start another deployment: python3 tools/deploy.py "
                      "plan --new")
    return settings


def owner_of_plan(root: Path, digest: str, besides: str) -> str:
    """The deployment whose last plan has this identifier, when it is not the current one."""
    for suffix in listed(root):
        if suffix != besides and State(home(root) / suffix, Redactor()).data.get("last_plan") == digest:
            return suffix
    return ""
