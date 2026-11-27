"""What the edge asks of a command that comes from the cloud, since simulator 1.3.0.

A command on the control topic was written in Fabric, travelled through an eventstream and a data flow,
and arrives whenever that path delivers it: at least once, and after however long it waited. The edge
cannot know what happened on the way, so it holds such a command to four things, and refuses it otherwise:
it carries an identifier, it names its turbine, it says when it was written, and it is young. A second
arrival of an identifier changes nothing. A command given at the edge with simctl is held to none of this.

Each rule here was first seen missing: the twenty-fourth issue of the earlier repository took a request
written two hours before, applied one request twice, and limited twelve turbines for a message that
named none.
"""
from __future__ import annotations

import importlib.util
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import from_cloud, run, sender_time
from windfarm_sim.config import SimConfig
from windfarm_sim.engine import CONTROL_CLOCK_AHEAD_S, CONTROL_MEMORY_MAX, CONTROL_MEMORY_S, EDGE_ASSET_ID, Simulator

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


edge = _load("edge_command")
remediation = _load("remediation_spec")


def at(sim, ago: float = 0.0) -> datetime:
    return datetime.fromtimestamp(sim.epoch - ago, tz=timezone.utc)


def logged(sim) -> list[dict]:
    """The lines the edge adds to its command log in the next second."""
    return [m.payload for m in sim.step(1.0) if m.payload["messageType"] == "command"]


@pytest.fixture
def sim(make_sim):
    one = make_sim(wind=12.0)
    run(one, 120)
    return one


# ------------------------------------------------------------------------------------------------ the age
@pytest.mark.parametrize("ago, taken", [(0, True), (30, True), (119, True), (121, False), (7200, False)])
def test_a_command_from_the_cloud_is_taken_while_it_is_young(sim, ago, taken):
    ack = from_cloud(sim, "curtail", ago=ago, turbine="WT-03", percent=30, duration="60m")
    assert ack["ok"] is taken, ack
    lines = logged(sim)
    assert len(lines) == 1 and lines[0]["data"]["ok"] is taken and lines[0]["assetId"] == "WT-03"
    if taken:
        assert sim.turbines["WT-03"].setpoint_kw == pytest.approx(0.30 * 4200)
        assert sim.status()["control"] == {"maxAgeSeconds": 120, "repeatsIgnored": 0, "refusedTooOld": 0}
    else:
        # Refused means nothing was changed: no limit, and none that starts to count from the arrival.
        assert sim.turbines["WT-03"].setpoint_kw is None and sim.turbines["WT-03"].setpoint_until is None
        assert ack["error"].startswith("too old: the command was written") and f"{ago} s before it arrived" in ack["error"]
        assert "valid for 120 s" in ack["error"] and lines[0]["data"]["error"] == ack["error"]
        assert sim.status()["control"]["refusedTooOld"] == 1


def test_the_time_a_command_is_taken_for_is_a_setting(site, monkeypatch):
    def with_age(seconds):
        cfg = SimConfig(site_file=str(ROOT / "data" / "reference" / "site.json"), seed=7, wind_mean=12.0, spontaneous_events_per_hour=0.0,
                        wind_model="regime", standing_conditions=False, control_max_age_s=seconds)
        return Simulator(site, cfg, start_epoch=1_795_000_000.0)

    assert from_cloud(with_age(600), "curtail", ago=500, turbine="WT-03", percent=30)["ok"]
    assert not from_cloud(with_age(10), "curtail", ago=30, turbine="WT-03", percent=30)["ok"]
    # 0 refuses every command from the cloud: the path is then closed at the edge whatever the data flow does.
    assert not from_cloud(with_age(0), "curtail", ago=1, turbine="WT-03", percent=30)["ok"]
    monkeypatch.setenv("CONTROL_MAX_AGE_S", "45")
    assert SimConfig.from_env().control_max_age_s == 45.0
    monkeypatch.delenv("CONTROL_MAX_AGE_S")
    assert SimConfig.from_env().control_max_age_s == 120.0
    # Three places name the two minutes, and they agree: the simulator, its manifest on the edge, and the sender.
    manifest = (ROOT / "edge" / "k8s" / "simulator.yaml").read_text(encoding="utf-8")
    assert re.search(r'^  CONTROL_MAX_AGE_S: "(\d+)"$', manifest, re.M).group(1) == "120" == str(edge.VALID_FOR_S)


def test_expiresAt_shortens_the_time_and_never_lengthens_it(sim):
    def send(ago, expires_in, **more):
        return from_cloud(sim, "curtail", ago=ago, turbine="WT-03", percent=30, duration="10m",
                          expiresAt=sender_time(sim, -expires_in) if expires_in is not None else more.pop("raw"))

    assert send(10, 30)["ok"]
    shortened = send(30, -5)            # written 30 s ago, valid for 25 s: over for 5 s
    assert not shortened["ok"] and "valid for 25 s" in shortened["error"]
    lengthened = send(200, 3600)        # an expiry an hour ahead does not make a command of 200 s young
    assert not lengthened["ok"] and "valid for 120 s" in lengthened["error"]
    assert "never valid" in send(10, -10)["error"]              # expires at the moment it was written
    assert "is not a time" in send(10, None, raw="tomorrow")["error"]
    assert "names no time zone" in send(10, None, raw="2026-11-27T15:04:05")["error"]


def test_a_command_from_the_cloud_says_when_it_was_written(sim):
    def send(**more):
        return sim.handle_command({"command": "curtail", "turbine": "WT-03", "percent": 30, "requestId": f"w-{len(more)}-{sorted(more)}", **more}, channel="control")

    missing = send()
    assert not missing["ok"] and "says when it was written: issuedAt" in missing["error"]
    assert "is not a time" in send(issuedAt="yesterday")["error"]
    assert "names no time zone" in send(issuedAt="2026-11-18T10:00:00", note="x")["error"]
    # A sender whose clock is far ahead could give its commands any age it likes. A minute is clocks; an hour is not.
    assert send(issuedAt=sender_time(sim, -(CONTROL_CLOCK_AHEAD_S - 5)), note="a", reason="b")["ok"]
    ahead = send(issuedAt=sender_time(sim, -3600), a=1, b=2, c=3, d=4)
    assert not ahead["ok"] and "3600 s ahead of the edge's clock" in ahead["error"]
    # The forms a sender may write the same moment in.
    for n, form in enumerate(("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.000Z", "%Y-%m-%dT%H:%M:%S+00:00")):
        cmd = {"command": "release", "turbine": "WT-03", "requestId": f"form-{n}", "issuedAt": at(sim).strftime(form)}
        assert sim.handle_command(cmd, channel="control")["ok"], form


def test_running_live_the_age_is_measured_on_the_computers_clock(site, make_sim):
    cfg = SimConfig(site_file=str(ROOT / "data" / "reference" / "site.json"), seed=7, spontaneous_events_per_hour=0.0)
    import time
    assert Simulator(site, cfg)._wall is time.time
    # A simulator that could not keep up: its own clock is five minutes behind the computer's. A command written
    # 200 s ago looks 100 s ahead on the slow clock, and is too old on the right one.
    slow = make_sim(wind=12.0)
    run(slow, 60)
    real = slow.epoch + 300
    slow._wall = lambda: real
    cmd = {"command": "curtail", "turbine": "WT-03", "percent": 30, "requestId": "slow-1",
           "issuedAt": datetime.fromtimestamp(real - 200, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    ack = slow.handle_command(cmd, channel="control")
    assert not ack["ok"] and "written 200 s before it arrived" in ack["error"]


# ------------------------------------------------------------------------------------------- the repeat
def test_a_request_that_arrives_twice_is_applied_once(sim):
    cmd = {"command": "curtail", "turbine": "WT-03", "percent": 30, "duration": "10m", "requestId": "twice-1", "issuedAt": sender_time(sim)}
    first = sim.handle_command(dict(cmd), channel="control")
    until = sim.turbines["WT-03"].setpoint_until
    assert first["ok"] and "duplicate" not in first and len(logged(sim)) == 1
    run(sim, 45)
    second = sim.handle_command(dict(cmd), channel="control")
    # Answered as before, marked as a repeat; the end of the limit did not move; the log has no second line.
    assert second == {**first, "duplicate": True}
    assert sim.turbines["WT-03"].setpoint_until == until
    assert logged(sim) == [] and sim.status()["control"]["repeatsIgnored"] == 1
    # The same identifier with other content is still the same request: an identifier is used once.
    third = sim.handle_command({**cmd, "percent": 80, "turbine": "all"}, channel="control")
    assert third["duplicate"] and sim.turbines["WT-03"].setpoint_kw == pytest.approx(0.30 * 4200)
    assert sim.turbines["WT-04"].setpoint_kw is None and sim.status()["control"]["repeatsIgnored"] == 2


def test_a_release_between_two_arrivals_is_not_undone(sim):
    """The order that hurts: limit, release, and then the limit's second arrival."""
    limit = {"command": "curtail", "turbine": "WT-03", "percent": 30, "duration": "60m", "requestId": "order-1", "issuedAt": sender_time(sim)}
    assert sim.handle_command(dict(limit), channel="control")["ok"]
    run(sim, 20)
    assert from_cloud(sim, "release", turbine="WT-03")["ok"]
    run(sim, 20)
    assert sim.handle_command(dict(limit), channel="control")["duplicate"]
    run(sim, 30)
    assert sim.turbines["WT-03"].setpoint_kw is None and sim.turbines["WT-03"].state != "CURTAILED"


def test_a_refused_request_that_arrives_again_is_refused_once_in_the_log(sim):
    cmd = {"command": "curtail", "turbine": "WT-03", "percent": 30, "requestId": "old-1", "issuedAt": sender_time(sim, 500)}
    first = sim.handle_command(dict(cmd), channel="control")
    assert not first["ok"] and len(logged(sim)) == 1
    again = sim.handle_command(dict(cmd), channel="control")
    assert again == {**first, "duplicate": True} and logged(sim) == []
    assert sim.status()["control"] == {"maxAgeSeconds": 120, "repeatsIgnored": 1, "refusedTooOld": 1}


def test_the_memory_of_requests_is_bounded_and_a_restart_empties_it(sim, make_sim):
    for n in range(CONTROL_MEMORY_MAX + 50):
        from_cloud(sim, "reset", turbine="WT-01")
    assert len(sim._handled) == CONTROL_MEMORY_MAX
    # After a day the identifier is forgotten; the request is then far too old to be taken anyway.
    cmd = {"command": "curtail", "turbine": "WT-03", "percent": 30, "requestId": "day-1", "issuedAt": sender_time(sim)}
    assert sim.handle_command(dict(cmd), channel="control")["ok"]
    sim.t += CONTROL_MEMORY_S + 1
    from_cloud(sim, "reset", turbine="WT-01")
    assert "day-1" not in sim._handled
    late = sim.handle_command(dict(cmd), channel="control")
    assert not late["ok"] and "duplicate" not in late and late["error"].startswith("too old")
    # A simulator that starts again knows no request. What it lost with the restart, a limit, may be set again
    # by a second arrival, but only one that is still young: nothing older than two minutes acts after a restart.
    fresh = make_sim(wind=12.0)
    run(fresh, 30)
    young = {"command": "curtail", "turbine": "WT-03", "percent": 30, "requestId": "day-1", "issuedAt": sender_time(fresh, 60)}
    assert fresh.handle_command(young, channel="control")["ok"]
    assert not fresh.handle_command({**young, "requestId": "day-2", "issuedAt": sender_time(fresh, 600)}, channel="control")["ok"]


# ------------------------------------------------------------------------------- the turbine, the identifier
@pytest.mark.parametrize("turbine", ["missing", None, "", "  ", "*"])
@pytest.mark.parametrize("command", ["curtail", "stop"])
def test_a_command_from_the_cloud_names_its_turbine(sim, command, turbine):
    more = {"percent": 30} if command == "curtail" else {}
    if turbine != "missing":
        more["turbine"] = turbine
    ack = from_cloud(sim, command, **more)
    assert not ack["ok"] and "names its turbine: WT-01 to WT-12, or the word all" in ack["error"]
    assert all(t.setpoint_kw is None and not t.manual_stop for t in sim.turbines.values())
    lines = logged(sim)
    assert len(lines) == 1 and lines[0]["assetId"] == EDGE_ASSET_ID and lines[0]["data"]["turbinesInCommand"] == 0


def test_all_twelve_when_the_word_is_written_and_one_when_it_is_named(sim):
    assert sorted(from_cloud(sim, "curtail", turbine="all", percent=50, duration="5m")["result"]["curtailed"]) == sorted(sim.turbines)
    assert from_cloud(sim, "release", turbine="wt-03")["result"]["released"] == ["WT-03"]
    assert "unknown turbine 'WT-13'" in from_cloud(sim, "release", turbine="WT-13")["error"]


def test_a_command_from_the_cloud_carries_an_identifier(sim):
    for missing in ({}, {"requestId": ""}, {"requestId": None}, {"requestId": "   "}):
        ack = sim.handle_command({"command": "curtail", "turbine": "WT-03", "percent": 30, "issuedAt": sender_time(sim), **missing}, channel="control")
        assert not ack["ok"] and "carries a requestId" in ack["error"], missing
    assert sim.turbines["WT-03"].setpoint_kw is None and len(logged(sim)) == 4


# ----------------------------------------------------------------------------------------------- the edge
def test_a_command_given_at_the_edge_is_held_to_none_of_it(sim):
    """simctl is a person at the plant. Their commands have no sender's clock, and `release` without a turbine
    has always meant all of them."""
    assert sim.handle_command({"command": "curtail", "turbine": "WT-03", "percent": 30, "duration": "10m"}, channel="sim")["ok"]
    assert sim.handle_command({"command": "curtail", "turbine": "all", "percent": 60, "requestId": "edge-1", "issuedAt": sender_time(sim, 9999)}, channel="sim")["ok"]
    assert sorted(sim.handle_command({"command": "release"}, channel="sim")["result"]["released"]) == sorted(sim.turbines)
    # The same identifier twice at the edge is two commands, as it was: the tool makes a new one for every call.
    one = {"command": "curtail", "turbine": "WT-05", "percent": 40, "duration": "5m", "requestId": "edge-2"}
    first, _ = sim.handle_command(dict(one), channel="sim"), run(sim, 30)
    until = sim.turbines["WT-05"].setpoint_until
    second = sim.handle_command(dict(one), channel="sim")
    assert first["ok"] and second["ok"] and "duplicate" not in second and sim.turbines["WT-05"].setpoint_until == until + 30
    assert sim.status()["control"] == {"maxAgeSeconds": 120, "repeatsIgnored": 0, "refusedTooOld": 0}


def test_the_status_at_the_edge_says_what_the_control_topic_did(sim, capsys):
    from windfarm_sim import ctl
    from_cloud(sim, "curtail", ago=900, turbine="WT-03", percent=30)
    ctl._print_status(sim.status())
    assert ("Commands from the cloud: taken for 120 s after they were written. Since this start: 1 refused as too old, "
            "0 repeats ignored") in capsys.readouterr().out


# ---------------------------------------------------------------------------------------------- the sender
def test_what_the_sender_writes_is_what_the_edge_asks_for(sim):
    cmd = edge.build_command("curtail", "WT-03", percent=30, duration="60m", requested_by="ops@contoso.example", now=at(sim))
    assert len(cmd["requestId"]) == 12 and cmd["turbine"] == "WT-03"
    issued = datetime.strptime(cmd["issuedAt"], edge.STAMP)
    assert datetime.strptime(cmd["expiresAt"], edge.STAMP) - issued == timedelta(seconds=edge.VALID_FOR_S)
    assert sim.handle_command(cmd, channel="control")["ok"]


def test_a_command_is_stamped_again_as_it_leaves(sim):
    """A notebook checks the command, then installs two libraries, then sends. The first run in a session can
    spend more than two minutes between the check and the send."""
    checked = edge.build_command("curtail", "WT-03", percent=30, duration="60m", now=at(sim, 300))
    request = checked["requestId"]
    assert not sim.handle_command(dict(checked, requestId="unstamped"), channel="control")["ok"]
    leaving = edge.stamp(checked, now=at(sim))
    assert leaving is checked and leaving["requestId"] == request and leaving["issuedAt"] == sender_time(sim)
    assert sim.handle_command(leaving, channel="control")["ok"]
    # Both notebooks do so, inside the open connection and before the event is built.
    for name in ("12_send_edge_command", "13_command_center"):
        text = (ROOT / "fabric" / "notebooks" / f"{name}.ipynb").read_text(encoding="utf-8")
        opened, stamped, sent = text.index("producer.create_batch()"), text.index("EventData(payload(stamp(cmd)))"), text.index("producer.send_batch(batch)")
        assert opened < stamped < sent, name
        assert "EventData(payload(cmd))" not in text, name


# -------------------------------------------------------------------------------------- the action's size
@pytest.mark.parametrize("percent, duration, says", [
    (edge.ACTION_MIN_PERCENT, "4h", None), (30, "60m", None), (100, "240m", None), (30, "9999s", None),
    (19.9, "60m", "to 20 percent or more"), (0, "60m", "to 20 percent or more"),
    (30, "5h", "for at most 4 hours"), (30, "241m", "for at most 4 hours"), (30, "9999h", "for at most 4 hours"),
])
def test_one_run_of_notebook_12_asks_for_a_limit_of_a_sensible_size(percent, duration, says):
    cmd = edge.from_parameters("curtail", "WT-03", percent=percent, duration=duration)
    if says is None:
        assert edge.within_action(cmd) is cmd
    else:
        with pytest.raises(edge.CommandError, match=says):
            edge.within_action(cmd)


def test_the_action_limits_one_turbine_and_what_the_agent_is_told_fits(sim):
    with pytest.raises(edge.CommandError, match="one turbine at a time"):
        edge.within_action(edge.build_command("curtail", "all", percent=50, duration="5m"))
    # By hand the notebook may still send the other commands for one turbine; their size is not the action's business.
    stop = edge.build_command("stop", "WT-03", reason="maintenance")
    assert edge.within_action(stop) is stop
    # What the agent is told to pass is inside the bounds, and its texts name them.
    told = edge.from_parameters("curtail", "WT-03", percent=str(remediation.CURTAIL_PERCENT), duration=remediation.CURTAIL_DURATION, now=at(sim))
    assert edge.within_action(told) is told and sim.handle_command(told, channel="control")["ok"]
    described = dict(remediation.PARAMETERS)
    assert f"A number from {edge.ACTION_MIN_PERCENT} to 100." in described["percent"]
    assert f"at most {edge.ACTION_MAX_DURATION_S // 3600}h" in described["duration"]
    # Notebook 12 checks the size before anything is installed or sent, in the cell no caller can change.
    cells = (ROOT / "fabric" / "notebooks" / "12_send_edge_command.ipynb").read_text(encoding="utf-8")
    assert "cmd = within_action(from_parameters(command, turbine, percent=percent" in cells
