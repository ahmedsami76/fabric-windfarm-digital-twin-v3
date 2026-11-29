"""Phase 4, the Fabric app: what can be checked from Python. The code of the app has its own tests in app/test."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OVERLAY = REPO / "app" / "overlay" / "packages"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_twin_site_data_is_current():
    """The site the twin draws is made from data/reference; the generated module must match it."""
    tool = _load("build_twin_assets", REPO / "tools" / "build-twin-assets.py")
    data = tool.build()
    assert len(data["turbines"]) == 12
    assert len(data["terrain"]["elevationsDm"]) == data["terrain"]["grid"] == 129
    text = tool.OUT.read_text(encoding="utf-8")
    assert '"turbines":[{"id":"WT-01"' in text
    import json
    assert json.dumps(data, separators=(",", ":")).replace("\\", "\\\\").replace("'", "\\'") in text


def test_twin_parts_are_the_reference_data_and_a_file_that_does_not_fit_stops_the_build(tmp_path, monkeypatch):
    """The part numbers and spare parts the twin shows come from components.csv and spare_parts.csv, row for row.
    A component of a turbine the site does not have, a turbine that lacks a kind of component, and a spare part
    for a kind no turbine has are refused: the page would show a part that the Lakehouse does not know."""
    import csv
    import shutil

    import pytest
    tool = _load("build_twin_assets", REPO / "tools" / "build-twin-assets.py")
    data = tool.build()
    with (tool.REF / "components.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert sum(len(of) for of in data["components"].values()) == len(rows) == 12 * 11
    for row in rows:
        assert data["components"][row["turbineId"]][row["componentCode"]] == {
            "maker": row["manufacturer"], "model": row["model"], "serial": row["serialNumber"]}
    with (tool.REF / "spare_parts.csv").open(encoding="utf-8", newline="") as handle:
        spares = list(csv.DictReader(handle))
    assert sum(len(of) for of in data["spares"].values()) == len(spares)
    for row in spares:
        assert {"id": row["partId"], "name": row["description"], "onHand": int(row["quantityOnHand"]),
                "leadDays": int(row["leadTimeDays"])} in data["spares"][row["componentCode"]]

    reference = tool.REF

    def with_changed(name: str, change) -> None:
        ref = tmp_path / name.replace(".", "_") / str(len(list(tmp_path.iterdir())))
        shutil.copytree(reference, ref)
        lines = (ref / name).read_text(encoding="utf-8").splitlines()
        (ref / name).write_text("\n".join(change(lines)) + "\n", encoding="utf-8")
        monkeypatch.setattr(tool, "REF", ref)

    with_changed("components.csv", lambda lines: lines + [lines[1].replace("WT-01", "WT-99")])
    with pytest.raises(SystemExit, match="WT-99, which the site does not have"):
        tool.build()
    with_changed("components.csv", lambda lines: [line for line in lines if not line.startswith("WT-05-GBX,")])
    with pytest.raises(SystemExit, match="WT-05 lacks .*GBX"):
        tool.build()
    with_changed("spare_parts.csv", lambda lines: lines + ["SP-XYZ-1,A part for nothing,XYZ,1,1,5,10,OM-01"])
    with pytest.raises(SystemExit, match="SP-XYZ-1 is for XYZ, which no turbine has"):
        tool.build()


def test_contract_is_the_same_on_both_sides():
    frontend = (OVERLAY / "frontend" / "src" / "twin" / "data" / "contract.ts").read_text(encoding="utf-8")
    functions = (OVERLAY / "functions" / "src" / "contract.ts").read_text(encoding="utf-8")
    assert frontend == functions


def test_function_types_list_exactly_the_registered_functions():
    """types.ts is written by hand in the form Rayfin generates; it must name the functions that exist."""
    app = (OVERLAY / "functions" / "src" / "function_app.ts").read_text(encoding="utf-8")
    types = (OVERLAY / "functions" / "src" / "types.ts").read_text(encoding="utf-8")
    registered = re.findall(r"udf\.func\(\s*'(\w+)'", app)
    assert registered == [
        "getLiveState", "getTurbineTrend", "getDiagnostics",                               # the Eventhouse route
        "getLiveStateLakehouse", "getTurbineTrendLakehouse", "getDiagnosticsLakehouse",    # the Lakehouse route
        "askAgent",
    ]
    assert re.findall(r"^  (\w+): \{$", types, flags=re.M) == registered
    assert "ctx.getToken(" not in app and "getSecret(" not in app  # the deprecated calls


def test_no_function_declares_what_the_platform_refuses():
    """A custom audience made every call of the function fail at the first deployment (obstacle E), and
    the SQL audience belongs to the Lakehouse functions alone, so that it cannot stop the others."""
    app = (OVERLAY / "functions" / "src" / "function_app.ts").read_text(encoding="utf-8")
    declared = dict(re.findall(r"udf\.func\(\s*'(\w+)',.*?RayfinContext<NoTables, ([^>]*)>", app, flags=re.S))
    assert len(declared) == 7
    for name, audiences in declared.items():
        assert "https://" not in audiences and "api://" not in audiences, name
        wants_sql = name.endswith("Lakehouse")
        assert audiences == ("AudienceType.Fabric | AudienceType.Sql" if wants_sql else "AudienceType.Fabric"), name


def test_twin_sql_is_checked():
    """The T-SQL of the Lakehouse route: names, syntax and meaning (tools/check-twin-sql.py)."""
    import subprocess
    import sys
    result = subprocess.run([sys.executable, str(REPO / "tools" / "check-twin-sql.py")], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "all checks passed" in result.stdout or result.stdout.startswith("SKIP")


def test_functions_use_names_of_the_earlier_phases():
    config = (OVERLAY / "functions" / "src" / "config.ts").read_text(encoding="utf-8")
    spec = _load("agent_spec", REPO / "tools" / "agent_spec.py")
    assert f"DATA_AGENT_NAME = '{spec.DATA_AGENT}'" in config
    assert "KQL_DATABASE_NAME = 'WindFarmEH'" in config
    assert "WORKSPACE_NAME = 'WindFarmDigitalTwin'" in config
    site = (OVERLAY / "frontend" / "src" / "twin" / "data" / "site.ts").read_text(encoding="utf-8")
    assert f"EARLY_VIBRATION = {spec.EARLY_VIBRATION}" in site
    assert f"ALARM_VIBRATION = {spec.ALARM_VIBRATION}" in site
    assert f"EARLY_OIL_TEMP = {spec.EARLY_OIL_TEMP}" in site


def test_app_queries_use_columns_that_exist():
    """Every column the app asks the KQL database for is a column of the table it asks."""
    tables = (REPO / "fabric" / "kql" / "01-tables.kql").read_text(encoding="utf-8")
    views = (REPO / "fabric" / "kql" / "02-update-policies.kql").read_text(encoding="utf-8")
    live = (OVERLAY / "functions" / "src" / "live.ts").read_text(encoding="utf-8")

    def columns(table: str) -> set[str]:
        definition = re.search(rf"\.create-merge table {table} \(([^)]*)\)", tables).group(1)
        return {part.split(":")[0].strip() for part in definition.split(",")}

    # One list of columns serves the KQL and the T-SQL query of the turbines.
    listed = re.search(r"TELEMETRY_COLUMNS = \[(.*?)\] as const;", live, flags=re.S).group(1)
    asked = set(re.findall(r"'(\w+)'", listed))
    assert len(asked) == 20 and asked <= columns("TurbineTelemetry")
    assert live.count("${TELEMETRY_COLUMNS.join(', ')}") == 3  # arg_max in KQL; inner and outer SELECT in T-SQL
    weather = re.search(r"WEATHER_QUERY = `(.*?)`;", live, flags=re.S).group(1)
    asked = re.search(r"arg_max\(Timestamp, ([^)]*)\)", weather).group(1)
    assert {c.strip() for c in asked.split(",")} <= columns("WeatherObservations")
    assert "ActiveAlarms()" in views
    body = re.search(r"ActiveAlarms\(\) \{(.*?)\n\}", views, flags=re.S).group(1)
    projected = re.findall(r"^\s*\| project (.*)$", body, flags=re.M)[-1]  # the last one shapes the result
    produced = {part.split("=")[0].strip() for part in projected.split(",")}
    for column in re.findall(r"row\.(\w+)", re.search(r"export function toAlarm.*?\n}\n", live, flags=re.S).group(0)):
        assert column in produced, column
    for column in re.findall(r"row\.(\w+)", re.search(r"export function toTurbine.*?\n}\n", live, flags=re.S).group(0)):
        assert column in columns("TurbineTelemetry"), column


def test_create_app_pins_the_version_the_guide_names():
    script = (REPO / "app" / "create-app.sh").read_text(encoding="utf-8")
    version = re.search(r'RAYFIN_VERSION="\$\{RAYFIN_VERSION:-([\d.]+)\}"', script).group(1)
    guide = (REPO / "docs" / "11-deployment-guide-phase4.md").read_text(encoding="utf-8")
    assert f"Rayfin {version}" in guide
    three = re.search(r'THREE_VERSION="([\d.]+)"', script).group(1)
    assert f'"three": "{three}"' in (REPO / "app" / "package.json").read_text(encoding="utf-8")
