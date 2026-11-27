"""One operating command for the edge of the wind farm, and where to send it (Phase 5).

Notebook 12_send_edge_command carries a copy of this file; tools/build-phase5.py puts it there. The
code here needs nothing but the Python standard library, so the tests run it as it is: they hand the
command it builds to the simulator's own handler of the control topic.

The control topic of the simulator takes five commands and nothing else: curtail, release, stop,
start and reset. It cannot inject a fault or change the wind.

What the edge asks of a command from here, since simulator 1.3.0, and refuses otherwise: an identifier,
a turbine that is named, and the time it was written. It takes a command for two minutes after that
time and no longer, and it applies an identifier once: a second arrival is answered as the first was.
So an identifier is used for one decision. Sending the same command again after a failed send keeps
its identifier; a new decision, also the same one taken a second time, gets a new one.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone

COMMANDS = ("curtail", "release", "stop", "start", "reset")
TURBINE = re.compile(r"^WT-(0[1-9]|1[0-2])$")
DURATION = re.compile(r"^[1-9][0-9]{0,3}[smh]$")
# How a person or an agent may write a duration: 10m, 10 m, 10 min, 10 minutes, 90 seconds, 1 hour.
SPELLED_DURATION = re.compile(r"^([1-9][0-9]{0,3})\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours)$")
STOP_REASONS = ("operator", "maintenance")
STAMP = "%Y-%m-%dT%H:%M:%SZ"
# How long after it was written the edge may still take the command, in seconds. The edge has a limit
# of its own (CONTROL_MAX_AGE_S of the simulator, 120 by default) and goes by the shorter of the two.
VALID_FOR_S = 120
# What one run of notebook 12 may ask for, which is what the action of the operations agent may ask
# for. A limit below the floor is a stop in all but name, and the action is there to limit a turbine,
# not to stop one. A limit longer than the ceiling is no longer a measure until the inspection.
# Anything wider is a person's decision, sent from 13_command_center.
ACTION_MIN_PERCENT = 20
ACTION_MAX_DURATION_S = 4 * 3600


class CommandError(ValueError):
    """The command would not be accepted, or would do more than was asked for."""


def stamp(command, now=None, valid_for=VALID_FOR_S):
    """Write the time into a command: when it was written, and until when the edge may take it.

    build_command does this once. Call it again right before the command leaves: a command is checked
    first and sent later, and in between a notebook may install its libraries. The edge measures the
    age of a command from issuedAt, and one that looks older than two minutes on arrival is refused.
    The identifier stays as it is.
    """
    at = now or datetime.now(timezone.utc)
    command["issuedAt"] = at.strftime(STAMP)
    command["expiresAt"] = (at + timedelta(seconds=valid_for)).strftime(STAMP)
    return command


def duration_seconds(text):
    """The seconds of a duration as build_command accepts it: 90s, 10m, 1h."""
    text = str(text).strip().lower()
    return int(text[:-1]) * {"s": 1, "m": 60, "h": 3600}[text[-1]]


def within_action(command):
    """The command, if one run of notebook 12 may send it; CommandError otherwise.

    The values of that notebook are filled in by whoever starts it: a person, or the operations agent,
    which is a language model reading a table. The form of a value is checked by build_command; this
    checks its size.
    """
    if command["turbine"] == "all":
        raise CommandError("This notebook acts on one turbine at a time. For all twelve at once, send from 13_command_center.")
    if command["command"] == "curtail":
        if command["percent"] < ACTION_MIN_PERCENT:
            raise CommandError(f"percent is {command['percent']:g}; this notebook limits a turbine to {ACTION_MIN_PERCENT} percent or more. "
                               "A lower limit, or a stop, is a person's decision: send it from 13_command_center.")
        if duration_seconds(command["duration"]) > ACTION_MAX_DURATION_S:
            raise CommandError(f"duration is {command['duration']}; this notebook limits a turbine for at most "
                               f"{ACTION_MAX_DURATION_S // 3600} hours at a time. A longer limit is a person's decision: send it from 13_command_center.")
    return command


def build_command(command, turbine, percent=None, duration="", reason="", requested_by="", request_id=None, now=None):
    """The JSON object for the control topic, after checking every field.

    The simulator treats a missing turbine as "all twelve" when the command is given at the edge, and
    refuses it when it comes from here. Here a turbine is always required, and all of them only when
    the word `all` is written out.
    """
    name = str(command or "").strip().lower()
    if name not in COMMANDS:
        raise CommandError(f"'{command}' is not a command of the control topic. Use one of: {', '.join(COMMANDS)}.")
    target = str(turbine or "").strip()
    if target.lower() == "all":
        target = "all"
    else:
        target = target.upper()
        if not TURBINE.match(target):
            raise CommandError(f"'{turbine}' is not a turbine. Use WT-01 to WT-12, or the word all.")
    out = {"command": name, "requestId": request_id or uuid.uuid4().hex[:12], "turbine": target}

    text = str(duration or "").strip().lower()
    if text and name not in ("curtail", "stop"):
        raise CommandError(f"'{name}' takes no duration.")
    if text and not DURATION.match(text):
        raise CommandError(f"'{duration}' is not a duration. Write a number and s, m or h, for example 30m.")
    if name == "curtail":
        try:
            value = float(percent)
        except (TypeError, ValueError):
            raise CommandError("curtail needs percent: the share of rated power the turbine may still produce, 0 to 100.") from None
        if not 0 <= value <= 100:
            raise CommandError(f"percent is {value:g}; it must be between 0 and 100.")
        if not text:
            raise CommandError("curtail needs a duration here, for example 30m, so that a forgotten command ends by itself. To end it sooner, send release.")
        out["percent"] = value
    elif percent not in (None, ""):
        raise CommandError(f"'{name}' takes no percent.")
    if text:
        out["duration"] = text
    if name == "stop":
        why = str(reason or "operator").strip().lower()
        if why not in STOP_REASONS:
            raise CommandError(f"The reason of a stop is one of: {', '.join(STOP_REASONS)}.")
        out["reason"] = why
    elif reason:
        out["note"] = str(reason)[:200]
    if requested_by:
        out["requestedBy"] = str(requested_by)[:120]
    return stamp(out, now)


def as_flag(value, name="dry_run"):
    """True or False from a parameter that may arrive as text. The text "False" is not a true value."""
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no", ""):
        return False
    raise CommandError(f"{name} is '{value}'; write True or False.")


def from_parameters(command, turbine, percent=None, duration="", reason="", requested_by="", request_id=None, now=None):
    """The command for the values of the notebook's parameter cell, however they were written.

    Whoever fills that cell, a person, a pipeline or the operations agent, changes the values the
    command needs and leaves the others as they stand, and may write `Curtail`, `30%` or `10 minutes`.
    So the name is brought to lower case before anything is decided by it, a value the command does
    not take is left out, and a percentage or a duration is read in the forms people write them.
    Deciding by the name as it was typed dropped the duration of a `Stop`, which then had no end.
    """
    name = str(command or "").strip().lower()
    if name == "curtail" and isinstance(percent, str):
        percent = percent.strip().rstrip("%").strip()
    text = str(duration or "").strip().lower()
    spelled = SPELLED_DURATION.match(text)
    if spelled:
        text = spelled.group(1) + spelled.group(2)[0]
    return build_command(name, turbine, percent=percent if name == "curtail" else None,
                         duration=text if name in ("curtail", "stop") else "", reason=reason,
                         requested_by=requested_by, request_id=request_id, now=now)


def find_item(items, name):
    """The id of the item of that display name in the answer of a Fabric list call, or None."""
    return next((item.get("id") for item in items if item.get("displayName") == name), None)


def find_custom_endpoint(topology, kind):
    """The id of the custom endpoint among the `sources` or the `destinations` of an eventstream, or None."""
    return next((node.get("id") for node in topology.get(kind, []) if node.get("type") == "CustomEndpoint"), None)


def send_settings(connection):
    """What a sender needs from the connection of a custom endpoint source, checked for completeness."""
    namespace = connection.get("fullyQualifiedNamespace") or ""
    event_hub = connection.get("eventHubName") or ""
    secret = (connection.get("accessKeys") or {}).get("primaryConnectionString") or ""
    missing = [label for label, value in (("fullyQualifiedNamespace", namespace), ("eventHubName", event_hub), ("accessKeys.primaryConnectionString", secret)) if not value]
    if missing:
        raise CommandError("The connection of the eventstream's source lacks: " + ", ".join(missing) + ".")
    return {"namespace": namespace, "eventHub": event_hub, "connectionString": secret}


def payload(command):
    """The bytes that go on the wire: compact JSON, as the simulator's own tool writes it."""
    return json.dumps(command, separators=(",", ":")).encode("utf-8")
