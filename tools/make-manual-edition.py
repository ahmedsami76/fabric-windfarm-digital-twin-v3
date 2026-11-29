#!/usr/bin/env python3
"""Makes the by-hand edition of this repository: the same phases, guides, scripts, data and tests, without the
deployment runner. The edition is the repository fabric-windfarm-digital-twin-v3-manual.

    python3 tools/make-manual-edition.py SOURCE_TREE OUTPUT_PARENT [key=value ...]

SOURCE_TREE is a clean copy of this repository: the unpacked archive, with no deployment folder, no installed
packages and no caches in it. The edition is written to OUTPUT_PARENT/<NAME>, which must not exist yet. Nothing in the
source is changed, and nothing is asked of Azure or Fabric. key=value pairs fill the edition's README and log with the
date and with the counts of the checks that were run in the edition's folder (DATE, PYTEST, SCENARIOS, APP, CHECKED,
and EARLIER_ROWS for the log's rows of earlier versions); without them the places stay marked @@KEY@@.

What the edition is: every file of the source, byte for byte, except
  - the runner, its documents, its notebook, its generators and its tests, which are left out;
  - the guides, where the sentences about the runner are taken out by the rules below;
  - README.md, docs/06-lineage.md and docs/validation-log.md, which are written for the edition;
  - tools/ontology_definitions.py, which borrowed one class from the runner and gets it as a file of its own.
The scripts are the source's own files. Where one of them names tools/deploy.py or .deploy/, that is the runner of the
automated repository; without it those paths are never taken.

Every rule is checked: a rule that no longer matches, and a sentence about the runner that no rule covers, stop the
script. So a change to the source that this script does not know cannot pass silently into the edition.
"""
from __future__ import annotations

import ast
import os
import re
import shutil
import sys
from pathlib import Path

NAME = "fabric-windfarm-digital-twin-v3-manual"
SOURCE_NAME = "fabric-windfarm-digital-twin-v3"

LEFT_OUT = (
    "tools/deploy.py", "tools/deployer", "tools/build-runner-docs.py", "tools/build-deploy-gate.py",
    "fabric/notebooks/90_deployment_gate.ipynb", "app/probe-lakehouse-route.mjs",
    "docs/00-quick-start.md", "docs/15-deployment-runner.md", "docs/16-first-deployment.md", "docs/17-phase5-rehearsal.md",
    "simulator/tests/test_deploy_runner.py", "simulator/tests/deploy_fakes.py",
    "tools/make-manual-edition.py", "simulator/tests/test_manual_edition.py",
)
WRITTEN_FOR_THE_EDITION = ("README.md", "docs/06-lineage.md", "docs/validation-log.md")

# What a sentence about the runner looks like. After the rules, no line of a guide may match it.
RUNNER = re.compile(r"deploy\.py|tools/deployer|15-deployment-runner|16-first-deployment|17-phase5-rehearsal|00-quick-start"
                    r"|\bthe runner\b|\bdeployment runner\b|90_deployment_gate|--allow-preview|--deployment\b|\.deploy/")

# file -> rules. ("drop", start): the one line that starts so is left out. ("sub", old, new): the text is replaced, once.
# ("section", heading): the section of that heading is left out, up to the next heading of its level.
# After them, in any line that still matches RUNNER, the sentences that match are left out ("sentences": how many lines
# that may be, so that a new one is noticed).
RULES: dict[str, list[tuple]] = {
    "docs/00-architecture.md": [
        ("sub", re.compile(r"\*\*How it is deployed\.\*\* By hand from the guides, or by `tools/deploy\.py`.*?\n"),
         "**How it is deployed.** By hand, from the guides, phase by phase.\n"),
        ("drop", "**This repository, with the runner.**"),
    ],
    "docs/03-roadmap.md": [
        ("drop", "**The deployment runner (25 November 2026).**"),
        ("sentences", 2),
    ],
    "docs/09-deployment-guide-phase3.md": [
        ("drop", "**With the deployment runner**"),
        ("sentences", 3),
    ],
    "docs/18-real-terrain.md": [
        ("drop", "- **In a folder that holds a deployment of the runner"),
    ],
    "docs/12-deployment-guide-phase5a.md": [
        ("sub", ", and see [17-phase5-rehearsal.md](17-phase5-rehearsal.md) if it happens every time",
         ", and see Block 5 of `fabric/kql/07-command-log.kql` if it happens every time"),
        ("sentences", 1),
    ],
    "docs/13-deployment-guide-phase5b.md": [
        ("drop", "- **In a deployment made with `tools/deploy.py`: the apply first.**"),
        ("sub", "`bash infra/09-remediation-agent.sh --show` and the runner's step `p5b.agent` both say which workspace",
         "`bash infra/09-remediation-agent.sh --show` says which workspace"),
        ("sub", "A deployment made by the runner has it switched off (`Disabled`), and nothing in Teams",
         "When it is switched off (`Disabled`), nothing in Teams"),
        ("sentences", 1),
    ],
    "docs/14-deployment-guide-phase5c.md": [
        ("drop", "- **One checklist for the whole of Phase 5**"),
        ("drop", "A deployment made by `tools/deploy.py` from this version of the repository has this simulator"),
        ("sub", "The command path is switched off, which is how the runner leaves it", "The command path is switched off"),
    ],
    "docs/troubleshooting.md": [
        ("section", "## With the deployment runner"),
        ("sub", " A deployment made by the runner has it `Disabled` until you switch it on, and neither Teams nor the run of notebook 12 says so:",
         " When it reads `Disabled`, neither Teams nor the run of notebook 12 says so:"),
    ],
}

SHOW = bool(os.environ.get("SHOW"))      # print what the sentence rule leaves out, and do not hold it to its counts


def need(holds: object, message: str) -> None:
    """Stop with the reason when something is not as this script knows it. Not an assert: those can be switched off."""
    if not holds:
        raise SystemExit(f"make-manual-edition: {message}")

SENTENCE = re.compile(r"(?<=[.!?])\)?\s+(?=[A-Z`(\[*])")


def without_runner_sentences(line: str) -> str:
    """The line without its sentences that speak of the runner. A table row or a list item keeps its frame."""
    lead = re.match(r"^(\s*(?:[-*]|\d+\.)\s+|\|\s*)?", line).group(0)
    body = line[len(lead):]
    kept = [part for part in SENTENCE.split(body) if not RUNNER.search(part)]
    return (lead + " ".join(kept)).rstrip()


def apply_rules(name: str, text: str) -> str:
    sentences_allowed = 0
    for rule in RULES.get(name, []):
        kind = rule[0]
        if kind == "drop":
            lines = text.split("\n")
            hits = [i for i, line in enumerate(lines) if line.startswith(rule[1])]
            need(len(hits) == 1, f"{name}: {len(hits)} lines start with {rule[1]!r}")
            # the empty line after a dropped paragraph goes with it; a list item leaves its list as it is
            del lines[hits[0]:hits[0] + (2 if not rule[1].startswith("- ") and hits[0] + 1 < len(lines) and not lines[hits[0] + 1].strip() else 1)]
            text = "\n".join(lines)
        elif kind == "sub":
            old, new = rule[1], rule[2]
            if isinstance(old, re.Pattern):
                need(len(old.findall(text)) == 1, f"{name}: {len(old.findall(text))} matches for {old.pattern[:60]!r}")
                text = old.sub(lambda _m: new, text)
            else:
                need(text.count(old) == 1, f"{name}: {text.count(old)} matches for {old[:60]!r}")
                text = text.replace(old, new)
        elif kind == "section":
            level = rule[1].split(" ", 1)[0]
            start = text.index("\n" + rule[1] + "\n") + 1
            following = re.search(rf"\n{re.escape(level)} ", text[start + len(rule[1]):])
            end = start + len(rule[1]) + following.start() + 1 if following else len(text)
            text = text[:start] + text[end:]
        elif kind == "sentences":
            sentences_allowed = rule[1]
    lines, touched = text.split("\n"), 0
    for i, line in enumerate(lines):
        if RUNNER.search(line):
            lines[i] = without_runner_sentences(line)
            touched += 1
            if SHOW:
                gone = [part for part in SENTENCE.split(line) if RUNNER.search(part)]
                print(f"  {name}: left out of a line of {len(line)} characters: {[g[:230] for g in gone]}; {len(lines[i])} characters stay")
            need(lines[i].strip() and lines[i].strip() not in ("|", "-"), f"{name}: nothing is left of the line {line[:90]!r}")
    need(SHOW or touched == sentences_allowed, f"{name}: {touched} lines had sentences about the runner taken out, {sentences_allowed} were expected: read them with SHOW=1, then add a rule or change the count")
    text = "\n".join(lines)
    left = [line[:110] for line in text.split("\n") if RUNNER.search(line)]
    need(not left, f"{name}: still speaks of the runner: {left}")
    return text


# ------------------------------------------------------------------------------------------------ README
EDITION = """## This edition

`{name}`, version {version}: the by-hand edition of `{source}`. It holds every phase of the demo and the guides to deploy each of them by hand, step by step, with a check after every step. It is made from version {version} of that repository by a script, and differs from it in one thing: **it has no deployment runner**. `tools/deploy.py`, the documents and the notebook that belong to it, and its tests are not here. Everything else is the same: the scripts, the simulator, the data, the KQL, the notebooks, the agents' definitions, the twin.

Use this edition to deploy from the guides, phase by phase, and to see what each step does. Use `{source}` to have the supported steps carried out for you, with a plan to approve first.

You fill in one settings file, `config/demo.env`, copied from `config/demo.env.example`, and every script reads it. Step 0 of the Phase 1 guide says how.

The scripts are that repository's own files, unchanged. A few of their comments and messages name `tools/deploy.py` or a folder `.deploy/`: that is the runner. Without it those paths are never taken, and nothing has to be done about them.

"""

STATUS = """## Status

**Version {version}, of {date}.** [docs/06-lineage.md](docs/06-lineage.md) says where this edition comes from and what has run on a tenant.

| Part | State |
|---|---|
| Phases 1 to 5, by hand from the guides | Deployed on a tenant between 19 and 25 November 2026, with the first repository of this line. What each phase's guide says was seen, reported or not run still holds for those steps |
| What has changed since then (possible power in the twin; what the edge asks of a command from Fabric; what the command log and the twin's card may claim; the scripts' handling of a call that gets no answer) | The same files ran on a tenant on 27 November 2026 in a deployment made with the runner of `{source}`, version 3.0.3: the scripts, the notebooks, the KQL, simulator 1.3.0 and the twin. What that repository changed afterwards is tested offline only. Its log has the record |
| The twin's guided tour, its markers, and the part numbers and spare parts of the components (version 3.0.5) | Tested, and looked at in the preview on sample values. Not deployed |
| The site on real ground (version 3.0.6): `tools/real-terrain.py`, [docs/18-real-terrain.md](docs/18-real-terrain.md) | Tested against a stand-in for the elevation service; its request was tried against the real service on 28 November 2026. The tool itself has not run against the service. The delivered site is the invented one |
| The automated tests | `python -m pytest` in `simulator/`: {pytest} tests. `bash tools/script-tests/run.sh`: {scenarios} scenarios of the shell scripts against stand-in commands, under mawk and GNU awk |
| The twin's own tests | `npm test` in `app/`: {app} tests of the page's and the functions' code. A picture script opens the preview in a browser, takes its pictures and checks what they show |
| The log of this edition | [docs/validation-log.md](docs/validation-log.md): which version it was made from, what was left out, what was checked in its own folder |

"""


def readme(text: str, version: str, values: dict) -> str:
    def section(heading: str) -> tuple[int, int]:
        start = text.index(f"\n{heading}\n") + 1
        following = text.find("\n## ", start + len(heading))
        return start, (following + 1 if following >= 0 else len(text))

    fill = dict(name=NAME, source=SOURCE_NAME, version=version, date=values.get("DATE", "@@DATE@@"),
                pytest=values.get("PYTEST", "@@PYTEST@@"), scenarios=values.get("SCENARIOS", "@@SCENARIOS@@"), app=values.get("APP", "@@APP@@"))
    a, b = section("## This repository")
    text = text[:a] + EDITION.format(**fill) + text[b:]
    a, b = section("## Status")
    text = text[:a] + STATUS.format(**fill) + text[b:]
    # the paragraph under the status table that points at the architecture's own account stays; rows and lines that
    # point at what is not here go
    lines = []
    for line in text.split("\n"):
        if any(f"docs/{gone}" in line for gone in ("00-quick-start.md", "15-deployment-runner.md", "16-first-deployment.md", "17-phase5-rehearsal.md")):
            need(line.startswith("| ["), f"README: a line outside the table of documents points at a document that is not here: {line[:100]!r}")
            continue
        lines.append(line)
    text = "\n".join(lines)
    subs = (
        ("| [docs/06-lineage.md](docs/06-lineage.md) | Where this repository comes from, what ran on a tenant with the repositories before it, and where their records are |",
         "| [docs/06-lineage.md](docs/06-lineage.md) | Where this edition comes from, what differs from the repository it is made from, and what ran on a tenant |"),
        ("| [docs/validation-log.md](docs/validation-log.md) | The log of this repository |",
         "| [docs/validation-log.md](docs/validation-log.md) | The log of this edition |"),
        ("| `config/` | `demo.env.example`, the template of the one settings file all scripts read. A deployment by hand copies it to `config/demo.env`; the runner makes a copy for each of its deployments under `.deploy/` |",
         "| `config/` | `demo.env.example`, the template of the one settings file all scripts read: copy it to `config/demo.env` and fill it in |"),
    )
    for old, new in subs:
        need(text.count(old) == 1, f"README: {text.count(old)} matches for {old[:70]!r}")
        text = text.replace(old, new)
    count = re.compile(r"(python -m pytest +# )\d+ tests")
    need(len(count.findall(text)) == 1, "README: the line with the count of the Python tests was not found once")
    text = count.sub(lambda m: f"{m.group(1)}{fill['pytest']} tests", text)
    # What this script wrote for the edition names the runner on purpose: what the edition is made from, what its
    # scripts' comments mean, when to use the other repository, and what ran on a tenant with it.
    written = ("`fabric-windfarm", "The scripts are that repository's", "Use this edition", "| What has changed since then")
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if RUNNER.search(line) and not line.startswith(written):
            lines[i] = without_runner_sentences(line)
            # A row of a table must stay a row: a sentence taken out may not take a cell with it.
            need(lines[i].count("|") == line.count("|"), f"README: a row lost a cell with a sentence about the runner: {line[:90]!r}")
    text = "\n".join(lines)
    left = [line[:110] for line in text.split("\n") if RUNNER.search(line) and not line.startswith(written)]
    need(not left, f"README: still speaks of the runner: {left}")
    return text


# ------------------------------------------------------------------------------------------------ lineage and log
LINEAGE = """# Where this edition comes from

`{name}` is the by-hand edition of `{source}`. It is made from version {version} of that repository by {script}, and it is the fourth of a line:

| Repository | What it is | State |
|---|---|---|
| `fabric-windfarm-digital-twin`, archive `fabric-windfarm-digital-twin-v1.zip` | Every phase, deployed by hand from the guides. Built and run on a tenant between 19 and 25 November 2026 | Sealed on 25 November 2026 |
| `fabric-windfarm-digital-twin-auto`, archive `fabric-windfarm-digital-twin-auto-24.zip` | The same, with the deployment runner. Built between 25 and 27 November 2026 and used for one whole deployment on a tenant | Sealed on 27 November 2026 |
| `{source}` | The repository in work: the runner, and what has been added since 27 November 2026 | In work |
| `{name}` | This one: that repository without the runner, for deploying by hand | Made again from every version of it |

Nothing is developed here. A change is made in `{source}`, and this edition is made again from it.

## What differs from the repository it is made from

**Left out**, {left_out} files: the deployment runner (`tools/deploy.py` and the folder `tools/deployer/`); its documents (the quick start, the runner's document, the first deployment, the Phase 5 rehearsal); the notebook it measures a deployment with (`90_deployment_gate`) and the probe of the twin's Lakehouse route it runs from the workstation; the generators of those; and the runner's tests with the pretend Azure and Fabric they run against.

**Written for this edition:** `README.md`, this document, and [validation-log.md](validation-log.md).

**Changed by rule:** in {changed} guides the sentences about the runner are taken out: {changed_names}. `tools/ontology_definitions.py` borrowed the class that takes secrets out of text from the runner; here that class is the file `tools/redactor.py`, with the same text.

**The same, byte for byte:** everything else, {same} files. That includes every script. A few comments and messages in the scripts name `tools/deploy.py` or a folder `.deploy/`; without the runner those paths are never taken.

## What ran on a tenant

Every phase was deployed on a tenant by hand between 19 and 25 November 2026, with the first repository of this line. The guides of each phase say, step by step, what was seen, what was reported and what was not run; the table below is the summary that the repository this edition is made from keeps.

On 27 November 2026 the same scripts, notebooks, KQL files and twin ran on a tenant again, in a deployment made with the runner of `{source}` version 3.0.3: Phases 1 to 4 and the provisioning of Phase 5, and that evening the operations agent's proposal, an approval in Teams, the command at the edge (simulator 1.3.0) and the card in the twin. The record of that run, and of everything changed after it, is `docs/validation-log.md` of that repository. This edition itself has not been deployed.

{evidence}

## Where the records are

| Record | In |
|---|---|
| `docs/phase1-validation-log.md` to `docs/phase5-validation-log.md`: the obstacles of the deployments by hand, phase by phase, and what was changed for each | both sealed repositories |
| `docs/validation-log.md`: the findings since 27 November 2026, the run of that day stop by stop, and the file list of every issue | `{source}` |
| `docs/06-upgrade-from-first-delivery.md`: bringing a deployment of the first delivery (19 November 2026) up to the second | both sealed repositories |

Where a guide here speaks of a numbered obstacle or of an issue by its number, the reference is to those records.
"""

LOG = """# Validation log of this edition

`{name}` is made by a script from `{source}`; [06-lineage.md](06-lineage.md) says what differs. What was asked, decided and found is recorded where the work is done, in `docs/validation-log.md` of that repository. This log says, for every version of the edition, what it was made from and what was checked in the edition's own folder.

| Version | Made | From | Files | Checked in its own folder |
|---|---|---|---|---|
{rows}

**Not run:** this edition on a tenant. The phases were deployed by hand from these guides' earlier versions between 19 and 25 November 2026. Its notebooks, KQL files, simulator and most of its scripts are the files that ran on a tenant on 27 November 2026 in a deployment of `{source}`, version 3.0.3. What changed after that day is tested offline only: five scripts in 3.0.4, the twin in 3.0.4, 3.0.5 and 3.0.6, and in 3.0.6 the site generator, which can now build the site on the ground of a real place. The log of `{source}` names every file.

**Corrected.** Two things that version 3.0.4 of this edition said or failed to say, both found while 3.0.5 was made (findings 56 and 57 in the log of `{source}`). Its README lacked the row of the status table that says which files ran on a tenant on 27 November: the script had taken it out with the sentences about the runner, all but its last sentence. And this log said that the scripts and the twin of 3.0.4 were the files that ran on the tenant, when five scripts and the twin had changed after that run. Neither changed a file that is deployed.

**How a version is checked.** The script that makes the edition stops when a rule of its no longer fits the source, or when a guide would still speak of the runner. Then, in the edition's folder: the Python tests, the scenarios of the shell scripts under both awks, the check of the scripts, the generators, the links of the documents, and a search for anything that points at a file which is not here. The twin's own tests are run with the workbench installed.
"""


def evidence_table(lineage_source: str) -> str:
    """The table of what ran on a tenant, from the source's lineage document, without the rows about the runner."""
    start = lineage_source.index("| Part | State |")
    end = lineage_source.index("\n\n", start)
    rows = [row for row in lineage_source[start:end].split("\n") if not RUNNER.search(row) or row.startswith(("| Part", "|---"))]
    kept = []
    for row in rows:
        kept.append(row)
    need(len(kept) > 8, "the table of what ran on a tenant was not found whole")
    return "\n".join(kept)


def main(argv: list[str]) -> int:
    if len(argv) < 3 or any("=" not in pair for pair in argv[3:]):
        raise SystemExit("usage: python3 tools/make-manual-edition.py SOURCE_TREE OUTPUT_PARENT [KEY=value ...]")
    source, parent = Path(argv[1]).resolve(), Path(argv[2]).resolve()
    values = dict(pair.split("=", 1) for pair in argv[3:])
    out = parent / NAME
    unknown = sorted(set(values) - {"DATE", "PYTEST", "SCENARIOS", "APP", "CHECKED", "EARLIER_ROWS"})
    need(not unknown, f"not a value this script fills in: {unknown}")
    need((source / "tools" / "deploy.py").is_file() and (source / "VERSION").is_file(), f"{source} is not a copy of {SOURCE_NAME}")
    need(not out.exists(), f"{out} exists: remove it first")
    for junk in ("__pycache__", ".pytest_cache", "node_modules", ".deploy"):
        need(not list(source.rglob(junk)), f"{source} holds {junk}: make the edition from a clean copy")
    version = (source / "VERSION").read_text(encoding="utf-8").strip()
    for name in LEFT_OUT:
        need((source / name).exists(), f"{name} is not in the source: the list of what is left out is out of date")
    gone = {path.relative_to(source).as_posix() for name in LEFT_OUT for path in ([source / name] if (source / name).is_file() else (source / name).rglob("*")) if path.is_file()}
    shutil.copytree(source, out, ignore=lambda folder, names: [n for n in names if (Path(folder) / n).relative_to(source).as_posix() in LEFT_OUT])
    changed = []
    for name in RULES:
        text = (source / name).read_text(encoding="utf-8")
        (out / name).write_text(apply_rules(name, text), encoding="utf-8")
        changed.append(name)
    # every other guide: must not speak of the runner at all
    for path in sorted(out.rglob("*.md")):
        name = path.relative_to(out).as_posix()
        if name in RULES or name in WRITTEN_FOR_THE_EDITION:
            continue
        left = [line[:100] for line in path.read_text(encoding="utf-8").split("\n") if RUNNER.search(line)]
        need(not left, f"{name} speaks of the runner and has no rule: {left}")
    # the archive's and the folder's name in the guides
    renamed = 0
    for path in sorted(out.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        new = text.replace(f"{SOURCE_NAME}.zip", f"{NAME}.zip").replace(f"cd {SOURCE_NAME}\n", f"cd {NAME}\n")
        if new != text and path.relative_to(out).as_posix() not in WRITTEN_FOR_THE_EDITION:
            path.write_text(new, encoding="utf-8")
            renamed += 1
            if path.relative_to(out).as_posix() not in changed:
                changed.append(path.relative_to(out).as_posix())
    # the one class the ontology tool borrowed from the runner
    core = (source / "tools" / "deployer" / "core.py").read_text(encoding="utf-8")
    redactor = next(node for node in ast.parse(core).body if isinstance(node, ast.ClassDef) and node.name == "Redactor")
    (out / "tools" / "redactor.py").write_text(
        '"""Takes tokens, keys and connection strings out of text before it is shown or stored.\n\n'
        f'The class is the one the deployment runner of {SOURCE_NAME} has in tools/deployer/core.py, word for word. This\n'
        'edition has no runner, and tools/ontology_definitions.py needs the class."""\n'
        "from __future__ import annotations\n\nimport re\n\n\n" + ast.get_source_segment(core, redactor) + "\n", encoding="utf-8")
    tool = out / "tools" / "ontology_definitions.py"
    text = tool.read_text(encoding="utf-8")
    need(text.count("from deployer.core import Redactor  # noqa: E402") == 1, "tools/ontology_definitions.py no longer imports Redactor from the runner as it did")
    tool.write_text(text.replace("from deployer.core import Redactor  # noqa: E402", "from redactor import Redactor  # noqa: E402"), encoding="utf-8")
    # README, lineage, log
    (out / "README.md").write_text(readme((source / "README.md").read_text(encoding="utf-8"), version, values), encoding="utf-8")
    everything = sorted(path.relative_to(out).as_posix() for path in out.rglob("*") if path.is_file())
    differing = set(changed) | set(WRITTEN_FOR_THE_EDITION) | {"tools/redactor.py", "tools/ontology_definitions.py"}
    (out / "docs" / "06-lineage.md").write_text(LINEAGE.format(
        name=NAME, source=SOURCE_NAME, version=version, left_out=len(gone), changed=len(changed),
        script="its script `tools/make-manual-edition.py`",
        changed_names=", ".join(f"`{name}`" for name in sorted(changed)), same=len(everything) - len(differing),
        evidence=evidence_table((source / "docs" / "06-lineage.md").read_text(encoding="utf-8"))), encoding="utf-8")
    earlier = values.get("EARLIER_ROWS", "")
    row = (f"| {version} | {values.get('DATE', '@@DATE@@')} | `{SOURCE_NAME}` {version} | {len(everything)}; {len(gone)} of the source left out, "
           f"{len(differing) - 1} changed or written, 1 added (`tools/redactor.py`) | {values.get('CHECKED', '@@CHECKED@@')} |")
    (out / "docs" / "validation-log.md").write_text(LOG.format(name=NAME, source=SOURCE_NAME, rows=(earlier + "\n" if earlier else "") + row), encoding="utf-8")
    # nothing may point at what is not here
    for path in sorted(out.rglob("*")):
        if not path.is_file() or path.suffix in (".jpg", ".png", ".ipynb", ".html", ".json", ".csv", ".geojson", ".parquet"):
            continue
        name = path.relative_to(out).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for missing in ("tools/build-runner-docs.py", "tools/build-deploy-gate.py", "deploy_fakes", "test_deploy_runner", "probe-lakehouse-route",
                        "make-manual-edition", "test_manual_edition"):
            if missing == "make-manual-edition" and name == "docs/06-lineage.md":
                continue                      # the lineage says which script of the source made the edition
            need(missing not in text, f"{name} names {missing}, which is not in the edition")
    print(f"{NAME} {version}: {len(everything)} files; {len(gone)} of the source left out; {len(changed)} guides changed by rule "
          f"({renamed} of them for the archive's name); README, lineage and log written; tools/redactor.py added")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
