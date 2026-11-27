"""The rules of the KQL function CommandLog (fabric/kql/07-command-log.kql), written a second time in Python.

The tests cannot run KQL, so the function itself is only read by the two checkers in tools/. What can
be tested here is whether its rules are right for the simulator: whether a reading taken after a command
shows that command, and whether a limit is called ended when it is. test_command_log.py runs these rules
on the simulator's own messages and compares the words and numbers of the two texts.
A change to the function is a change here, and the other way round.

What the rules may say, and no more:
- A reading confirms a command when it was taken after the command and before the next command of the
  same kind for that turbine, and shows what the command asked for. A reading taken at or after the
  next command shows that one.
- Evidence says what such a reading proves. `changed`: the last reading before the command did not show
  it, so the turbine followed. `already so`: it did, so the reading proves nothing about this command.
  `no reading before`: there was nothing to compare with.
- EndedBy says how the end of a limit is known: the edge took a later limit or a release, a reading shows
  the setpoint above the limit, or the limit's own time is over, with or without a reading since.
"""
from __future__ import annotations

WAIT_S = 300.0          # let wait = 5m
TOLERANCE_KW = 1.0      # PowerSetpoint <= LimitKw + 1.0
STOPPED = ("STOPPED", "MAINTENANCE")
STATUSES = ("refused", "taken by the edge, not yet seen in telemetry", "taken by the edge, never seen in telemetry",
            "replaced before a reading showed it", "in force", "ended", "confirmed")
EVIDENCE = ("changed", "already so", "no reading before")
ENDED_BY = ("later command", "reading", "its time", "its time, no reading since")
FAMILY = {"curtail": "limit", "release": "limit", "stop": "run", "start": "run"}


def family(command: str) -> str:
    """The commands that undo or replace each other: a limit and its release, a stop and a start."""
    return FAMILY.get(command, command)


def shows(command: dict, reading: dict) -> bool:
    """Does this reading show the command? The case() of the function, branch for branch."""
    name = command["Command"]
    if name == "curtail":
        return reading["PowerSetpoint"] <= command["LimitKw"] + TOLERANCE_KW
    if name == "release":
        return reading["State"] != "CURTAILED"
    if name == "stop":
        return reading["State"] in STOPPED
    if name == "start":
        return reading["State"] not in STOPPED
    return reading["State"] != "FAULT"


def command_log(commands: list[dict], readings: list[dict], now: float) -> list[dict]:
    """One row for each command, with ConfirmedAt, Evidence, EndedAt, EndedBy and Status. Times are seconds.

    A message that arrived twice (the path delivers at least once) is one command: the first line of the
    function keeps one row for each turbine, request, command and time.
    """
    once = {(c["TurbineId"], c["RequestId"], c["Command"], c["Timestamp"]): c for c in commands}
    commands = list(once.values())
    out = []
    for command in commands:
        mine = sorted((r for r in readings if r["TurbineId"] == command["TurbineId"]), key=lambda r: r["ReadingAt"])
        at, ok, seq, name = command["Timestamp"], command["Ok"], command.get("Seq", 0), command["Command"]
        # The next command of the same kind that the edge took for this turbine. Two in the same second are
        # told apart by the running number of the message.
        later = [c["Timestamp"] for c in commands
                 if c["Ok"] and c["TurbineId"] == command["TurbineId"] and family(c["Command"]) == family(name)
                 and (c["Timestamp"] > at or (c["Timestamp"] == at and c.get("Seq", 0) > seq))]
        next_at = min(later) if ok and later else None
        before = [r for r in mine if at - WAIT_S <= r["ReadingAt"] <= at]
        already = shows(command, before[-1]) if ok and before else None
        confirmed = next((r["ReadingAt"] for r in mine if ok and at < r["ReadingAt"] <= at + WAIT_S
                          and (next_at is None or r["ReadingAt"] < next_at) and shows(command, r)), None)
        evidence = "" if confirmed is None else "no reading before" if already is None else "already so" if already else "changed"
        ended, ended_by = None, ""
        if ok and name == "curtail":
            lifted = None
            if confirmed is not None:
                lifted = next((r["ReadingAt"] for r in mine
                               if r["ReadingAt"] > confirmed and r["PowerSetpoint"] > command["LimitKw"] + TOLERANCE_KW), None)
            replaced = next_at
            ends = command.get("EndsAt")
            over = ends if ends is not None and ends <= now else None
            times = [t for t in (lifted, replaced, over) if t is not None]
            ended = min(times) if times else None
            newest = mine[-1]["ReadingAt"] if mine else None
            if ended is not None:
                ended_by = ("later command" if replaced is not None and replaced == ended
                            else "reading" if lifted is not None and lifted == ended
                            else "its time" if newest is not None and newest >= ended
                            else "its time, no reading since")
        if not ok:
            status = "refused"
        elif name == "curtail" and ended is not None:
            status = "ended"
        elif confirmed is None and next_at is not None:
            status = "replaced before a reading showed it"
        elif confirmed is None and at > now - WAIT_S:
            status = "taken by the edge, not yet seen in telemetry"
        elif confirmed is None:
            status = "taken by the edge, never seen in telemetry"
        elif name == "curtail":
            status = "in force"
        else:
            status = "confirmed"
        out.append({**command, "ConfirmedAt": confirmed, "Evidence": evidence, "EndedAt": ended, "EndedBy": ended_by, "Status": status,
                    "EdgeToTelemetrySeconds": None if confirmed is None or evidence == "already so" else round(confirmed - at)})
    return out
