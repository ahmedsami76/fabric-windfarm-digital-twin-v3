"""The by-hand edition, fabric-windfarm-digital-twin-v3-manual, is made from this repository by
tools/make-manual-edition.py. These tests make it from the files as they are now, so that a change to a guide
which the script's rules do not know is seen here and not when the edition is next delivered."""
from __future__ import annotations

import importlib.util
import py_compile
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
NOT_SOURCE = ("__pycache__", ".pytest_cache", "node_modules", ".deploy", ".git", "demo.env", "screenshots")


def _tool():
    spec = importlib.util.spec_from_file_location("make_manual_edition", REPO / "tools" / "make-manual-edition.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """A clean copy of the repository, and the edition made from it."""
    tool = _tool()
    base = tmp_path_factory.mktemp("edition")
    source = base / tool.SOURCE_NAME
    shutil.copytree(REPO, source, ignore=shutil.ignore_patterns(*NOT_SOURCE))
    code = tool.main(["make-manual-edition.py", str(source), str(base / "out"), "DATE=a date", "PYTEST=1", "SCENARIOS=2", "APP=3", "CHECKED=checked"])
    assert code == 0
    return tool, source, base / "out" / tool.NAME


def _files(root: Path) -> set[str]:
    return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}


def test_the_edition_is_the_repository_without_the_runner(made):
    tool, source, edition = made
    for name in tool.LEFT_OUT:
        assert not (edition / name).exists(), name
    gone = _files(source) - _files(edition)
    assert all(any(name == left or name.startswith(left + "/") for left in tool.LEFT_OUT) for name in gone), sorted(gone)[:5]
    assert _files(edition) - _files(source) == {"tools/redactor.py"}
    # Everything but the guides the rules change, the three documents written for the edition and one import is the same file.
    differing = {name for name in _files(edition) & _files(source) if (edition / name).read_bytes() != (source / name).read_bytes()}
    assert set(tool.WRITTEN_FOR_THE_EDITION) <= differing
    assert "tools/ontology_definitions.py" in differing
    assert all(name.endswith(".md") or name == "tools/ontology_definitions.py" for name in differing), sorted(differing)
    scripts = [name for name in _files(edition) if name.endswith((".sh", ".kql", ".ipynb", ".csv", ".ts", ".tsx"))]
    assert len(scripts) > 80 and not differing & set(scripts)


def test_no_guide_of_the_edition_speaks_of_the_runner_or_points_at_a_file_that_is_not_there(made):
    tool, _source, edition = made
    for path in sorted(edition.rglob("*.md")):
        name = path.relative_to(edition).as_posix()
        text = path.read_text(encoding="utf-8")
        assert "@@" not in text, name
        if name in tool.WRITTEN_FOR_THE_EDITION:
            continue                      # they say what the edition leaves out, by name
        assert not [line[:90] for line in text.split("\n") if tool.RUNNER.search(line)], name
    readme = (edition / "README.md").read_text(encoding="utf-8")
    assert "by-hand edition" in readme and "1 tests" in readme
    # Every row of every table has the cells of its header: a sentence taken out must not take a cell with it. The
    # first version of the edition lost the row that says what ran on a tenant, all but its last sentence.
    lines, header, tables = readme.split("\n"), 0, 0
    for at, line in enumerate(lines):
        if not line.startswith("|"):
            header = 0
        elif header:
            assert line.count("|") == header, line[:120]
        elif at + 1 < len(lines) and set(lines[at + 1]) <= set("|-: ") and lines[at + 1].startswith("|-"):
            header, tables = line.count("|"), tables + 1
    assert tables >= 3
    assert "| What has changed since then (" in readme and "ran on a tenant on 27 November 2026" in readme
    for link in ("docs/00-quick-start.md", "docs/15-deployment-runner.md", "docs/16-first-deployment.md", "docs/17-phase5-rehearsal.md"):
        assert f"]({link})" not in readme


def test_the_borrowed_class_is_the_runners_word_for_word_and_the_tools_still_load(made):
    _tool_, source, edition = made
    core = (source / "tools" / "deployer" / "core.py").read_text(encoding="utf-8")
    redactor = (edition / "tools" / "redactor.py").read_text(encoding="utf-8")
    body = redactor[redactor.index("class Redactor"):].rstrip("\n")
    assert body in core
    for name in ("tools/redactor.py", "tools/ontology_definitions.py"):
        py_compile.compile(str(edition / name), doraise=True)
    assert "from redactor import Redactor" in (edition / "tools" / "ontology_definitions.py").read_text(encoding="utf-8")


def test_a_source_the_script_does_not_know_stops_it(made, tmp_path):
    """A new sentence about the runner in a guide, a list of what is left out that names a file which is gone, a folder
    that is not a clean copy, and a place that is taken: each ends the script with its reason, and no edition is left behind
    that says something else than the source."""
    tool, source, _edition = made
    copy = tmp_path / tool.SOURCE_NAME
    shutil.copytree(source, copy)
    guide = copy / "docs" / "10-deployment-guide-phase3-agents.md"
    guide = guide if guide.is_file() else sorted((copy / "docs").glob("1*-deployment-guide-*.md"))[0]
    guide.write_text(guide.read_text(encoding="utf-8") + "\nA new line: run `python3 tools/deploy.py status` to see it.\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="runner"):
        tool.main(["x", str(copy), str(tmp_path / "a")])

    shutil.rmtree(copy)
    shutil.copytree(source, copy)
    (copy / "docs" / "17-phase5-rehearsal.md").unlink()
    with pytest.raises(SystemExit, match="17-phase5-rehearsal.md is not in the source"):
        tool.main(["x", str(copy), str(tmp_path / "b")])

    shutil.rmtree(copy)
    shutil.copytree(source, copy)
    (copy / ".deploy" / "abc").mkdir(parents=True)
    with pytest.raises(SystemExit, match="clean copy"):
        tool.main(["x", str(copy), str(tmp_path / "c")])

    shutil.rmtree(copy / ".deploy")
    (tmp_path / "d" / tool.NAME).mkdir(parents=True)
    with pytest.raises(SystemExit, match="exists"):
        tool.main(["x", str(copy), str(tmp_path / "d")])
    with pytest.raises(SystemExit, match="usage"):
        tool.main(["x", str(copy)])
    with pytest.raises(SystemExit, match="not a value"):
        tool.main(["x", str(copy), str(tmp_path / "e"), "COLOUR=red"])
