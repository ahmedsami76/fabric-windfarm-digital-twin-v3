/**
 * What the twin says about commands: who limited a turbine, since when and until when, and whether the
 * plant followed. The facts come from the edge's command log (`CommandEntry`, Phase 5c) and from the
 * power setpoint in the telemetry. This file only turns them into words; it sends nothing.
 *
 * The words say what is known and no more. "Confirmed by the telemetry" needs a reading that differs from
 * the one before the command. Who asked is the sender's own text. And the end of a limit that no reading
 * has shown is called that.
 */
import type { Alarm, CommandEntry, TurbineLive } from './contract';
import { SITE } from './site';

const NOT_YET = 'taken by the edge, not yet seen in telemetry';
/** How the log names the end of a limit whose time is over while no reading has arrived since. */
const SILENT_END = 'its time, no reading since';

const kw = (value: number): string => Math.round(value).toLocaleString('en-US');

/**
 * The limit a command holds on a turbine now, if the log has one: the newest curtailment that is in
 * force, or that the edge has just taken and the telemetry does not show yet.
 */
export function limitInForce(commands: CommandEntry[] | null, turbineId: string): CommandEntry | null {
  const mine = (commands ?? []).filter((c) => c.turbineId === turbineId && c.command === 'curtail' && (c.status === 'in force' || c.status === NOT_YET));
  return mine.reduce<CommandEntry | null>((newest, c) => (newest === null || c.at > newest.at ? c : newest), null);
}

/** Who asked for a command, in words: what the sender wrote into it. */
export function askedBy(entry: CommandEntry): string {
  if (entry.requestedBy) return entry.requestedBy;
  return entry.origin === 'edge' ? 'someone at the edge, with the simulator tool' : 'a sender that gave no name';
}

/**
 * Is this a command of the operations agent's action? Told by the text the agent is set up to pass as the
 * requester (`tools/remediation_spec.py`, carried into the site data). It is a text: any sender could
 * write it. So it decides which line the card adds, and proves nothing.
 */
export function byTheAgent(entry: CommandEntry): boolean {
  return entry.origin === 'cloud' && entry.requestedBy.startsWith(SITE.site.agentRequester);
}

/** Where the approval of a proposal of the agent is recorded. The command does not carry it. */
export const APPROVAL_LINE = "Approval: recorded in Teams and in the agent's activity, not in this record";

/** The lines of a card that say who asked. For a command of the agent, also where its approval is found. */
export function askedLines(entry: CommandEntry): string[] {
  return byTheAgent(entry) ? [`Asked by ${askedBy(entry)}`, APPROVAL_LINE] : [`Asked by ${askedBy(entry)}`];
}

/** A command in a few words: what it asked of the turbine. */
export function commandWords(entry: CommandEntry): string {
  switch (entry.command) {
    case 'curtail':
      return entry.percent !== null && entry.limitKw !== null ? `Limit to ${Math.round(entry.percent)} % · ${kw(entry.limitKw)} kW` : 'Limit';
    case 'release':
      return 'Limit lifted';
    case 'stop':
      return 'Stop';
    case 'start':
      return 'Start';
    case 'reset':
      return 'Reset';
    default:
      return entry.command;
  }
}

/** How serious a status is for the eye: 0 settled, 1 still open, 2 refused or lost. */
export function statusLevel(status: string): 0 | 1 | 2 {
  if (status === 'refused' || status.includes('never seen')) return 2;
  if (status === 'in force' || status === NOT_YET) return 1;
  return 0;
}

/**
 * The status of a line with what stands behind it. `in force` and `confirmed` rest on a reading; when the
 * turbine already read so before the command, that reading proves nothing about this command. `ended`
 * says how the end is known.
 */
export function statusWords(entry: CommandEntry): string {
  if ((entry.status === 'in force' || entry.status === 'confirmed') && entry.evidence === 'already so') return `${entry.status}, already so before`;
  if (entry.status === 'ended') {
    switch (entry.endedBy) {
      case 'later command':
        return 'ended by a later command';
      case 'reading':
        return 'ended, seen in a reading';
      case 'its time':
        return 'ended by its time';
      case SILENT_END:
        return 'ended by its time, no reading since';
      default:
        return 'ended';
    }
  }
  return entry.status;
}

export interface LimitView {
  /** What the turbine may produce now, in kW and as a share of rated power. */
  limitKw: number;
  percent: number;
  /** The command behind it, when the log has one. */
  entry: CommandEntry | null;
  /**
   * `command`      a command set the limit and the telemetry shows it.
   * `pending`      the edge took a command; the telemetry does not show it yet.
   * `controller`   the turbine controller holds the turbine down by itself: a derate on an alarm.
   * `overdue`      the last reading shows the limit of a command whose time is over, and none has arrived since.
   * `unexplained`  a limit is set and the log has no line for it.
   * `unknown`      a limit is set and the log cannot be read on this route.
   */
  kind: 'command' | 'pending' | 'controller' | 'overdue' | 'unexplained' | 'unknown';
}

/**
 * What holds a turbine below its rated power, or null when nothing does. The setpoint in the telemetry is
 * the lower of two things: what the turbine controller allows by itself and what a command asked for.
 */
export function limitOf(turbine: TurbineLive | undefined, commands: CommandEntry[] | null, ratedKw: number, alarms: Alarm[] = []): LimitView | null {
  if (!turbine) return null;
  const entry = limitInForce(commands, turbine.id);
  const setpoint = turbine.powerSetpoint;
  const limited = setpoint < ratedKw - 1;
  if (!limited) {
    // Nothing shows in the telemetry. A command the edge has just taken is still worth a line.
    if (entry && entry.status === NOT_YET && entry.limitKw !== null) {
      return { limitKw: entry.limitKw, percent: (entry.limitKw / ratedKw) * 100, entry, kind: 'pending' };
    }
    return null;
  }
  const view = { limitKw: setpoint, percent: (setpoint / ratedKw) * 100 };
  if (entry && entry.limitKw !== null && setpoint >= entry.limitKw - 1) {
    return { ...view, entry, kind: entry.status === NOT_YET ? 'pending' : 'command' };
  }
  // Lower than any command asked for: the controller's own doing. A command's limit may hold besides.
  // The state alone does not always tell: a derated turbine that stands for lack of wind reads IDLE.
  const derated = turbine.state === 'DERATED' || alarms.some((a) => a.turbineId === turbine.id && /derated/i.test(a.description));
  if (derated || entry) return { ...view, entry, kind: 'controller' };
  // The log has the line, and calls it ended by its time with no reading since: the edge has been silent
  // from before the limit's end, and the reading on this page is from before it too. Saying "the log has
  // no line for it" would be wrong; what is missing is a newer reading.
  const silent = (commands ?? [])
    .filter((c) => c.turbineId === turbine.id && c.command === 'curtail' && c.status === 'ended' && c.endedBy === SILENT_END && c.limitKw !== null && Math.abs(setpoint - c.limitKw) <= 1)
    .reduce<CommandEntry | null>((newest, c) => (newest === null || c.at > newest.at ? c : newest), null);
  if (silent) return { ...view, entry: silent, kind: 'overdue' };
  return { ...view, entry: null, kind: commands === null ? 'unknown' : 'unexplained' };
}

const minutesText = (ms: number): string => {
  const minutes = Math.max(0, Math.round(ms / 60_000));
  return minutes >= 120 ? `${Math.round(minutes / 60)} h` : minutes === 1 ? '1 min' : `${minutes} min`;
};

const secondsBetween = (from: string, to: string): number | null => {
  const ms = new Date(to).getTime() - new Date(from).getTime();
  return Number.isFinite(ms) ? Math.max(0, Math.round(ms / 1000)) : null;
};

/**
 * What the reading behind a limit proves, in a line. Only a reading that differs from the one before the
 * command shows that the turbine followed it; the time between the two is then the turbine's answer.
 */
export function shownLine(entry: CommandEntry): string {
  if (entry.evidence === 'changed') {
    const seconds = secondsBetween(entry.at, entry.confirmedAt);
    return seconds === null ? 'Confirmed by the telemetry' : `Confirmed by the telemetry ${seconds} s after the edge took the command`;
  }
  if (entry.evidence === 'already so') return 'The turbine already read at or below this limit before the command, so the telemetry cannot show that it followed. The edge took the command.';
  if (entry.evidence === 'no reading before') return 'The telemetry shows the limit. There is no reading from before the command to compare it with.';
  return 'The telemetry shows the limit.';
}

/**
 * What the state a turbine reports adds to a limit a command holds. A turbine reads Curtailed when a
 * command is what holds it down, and Derated when its own controller does on one of its alarms; when
 * both hold, it reads Derated. So the state alone does not say whether a command is in force, and on
 * 27 November 2026 a limit that was in force beside a derate was taken for one that had not arrived.
 */
export function stateLines(entry: CommandEntry, state?: string): string[] {
  if (state === 'DERATED') {
    return ['The turbine reads Derated, not Curtailed: its own controller holds it at or below this level too, on one of its alarms. It reads Curtailed once the controller lets go while this limit still holds.'];
  }
  if (state === 'CURTAILED' && entry.evidence === 'already so') {
    return ['It reads Curtailed now, which a turbine does when a command is what holds it down.'];
  }
  return [];
}

/**
 * The limit of a turbine in words: a heading and the lines under it. `clock` turns a time into the
 * text the page shows; `route` is where the live values come from, for the case that the log is missing.
 * With the turbine's power, a limit the wind does not reach is said to be one; with its state, a limit
 * that holds beside the controller's own is told from one that holds alone.
 */
export function limitText(view: LimitView, now: number, clock: (iso: string) => string, route: string, activePowerKw?: number, state?: string): { title: string; lines: string[] } {
  const heading = view.kind === 'pending' ? 'Limit on its way' : view.kind === 'overdue' ? 'Limit in the last reading' : 'Limited';
  const title = `${heading}: ${kw(view.limitKw)} kW · ${Math.round(view.percent)} % of rated`;
  const entry = view.entry;
  const until = (e: CommandEntry): string => {
    if (!e.endsAt) return 'until it is released';
    const left = new Date(e.endsAt).getTime() - now;
    return Number.isFinite(left) && left > 0 ? `ends ${clock(e.endsAt)}, in ${minutesText(left)}` : `its time ended ${clock(e.endsAt)}`;
  };
  if (view.kind === 'command' && entry) {
    return {
      title,
      lines: [
        ...askedLines(entry),
        `Since ${clock(entry.at)} · ${until(entry)}`,
        shownLine(entry),
        ...stateLines(entry, state),
        // In a weak wind the turbine gives less than the limit anyway: the limit holds and changes nothing.
        ...(activePowerKw !== undefined && activePowerKw < view.limitKw * 0.93 ? ['The wind gives less than the limit right now, so the power is not held down.'] : []),
      ],
    };
  }
  if (view.kind === 'pending' && entry) {
    return { title, lines: [...askedLines(entry), `The edge took the command at ${clock(entry.at)}. The telemetry does not show it yet.`] };
  }
  if (view.kind === 'overdue' && entry) {
    return {
      title,
      lines: [
        ...askedLines(entry),
        `Its time ended ${clock(entry.endsAt)}. No reading has arrived since, so this page cannot show the limit lifted: its newest reading is from before that.`,
      ],
    };
  }
  if (view.kind === 'controller') {
    const lines = ['By the turbine controller itself: it lowers the power while one of its alarms is active.'];
    if (entry && entry.limitKw !== null) lines.push(`A limit of ${kw(entry.limitKw)} kW asked by ${askedBy(entry)} also holds, ${until(entry)}.`);
    return { title, lines };
  }
  if (view.kind === 'unexplained') {
    return { title, lines: ['A limit is set, and the command log has no line for it: it was set before the log existed, or more than 24 hours ago.'] };
  }
  return {
    title,
    lines: [
      route === 'lakehouse'
        ? 'A limit is set. Who asked for it is in the command log, which is read on the Eventhouse route only.'
        : 'A limit is set. Who asked for it is not known here: this KQL database has no command log (Phase 5c).',
    ],
  };
}

/** One command as it was sent: a command to all turbines is one group with twelve lines. */
export interface CommandGroup {
  key: string;
  first: CommandEntry;
  turbines: string[];
  /** The status all lines share, with what stands behind it, or a count of each. */
  status: string;
  level: 0 | 1 | 2;
}

/** The commands as they were sent, newest first. */
export function groupCommands(commands: CommandEntry[]): CommandGroup[] {
  const groups = new Map<string, CommandEntry[]>();
  for (const c of commands) {
    // Commands given at the edge may carry no identifier: then each line stands for itself.
    const key = c.requestId ? `${c.requestId}|${c.command}` : `${c.at}|${c.turbineId}|${c.command}`;
    groups.set(key, [...(groups.get(key) ?? []), c]);
  }
  return [...groups.entries()]
    .map(([key, lines]) => {
      const counts = new Map<string, number>();
      for (const line of lines) counts.set(statusWords(line), (counts.get(statusWords(line)) ?? 0) + 1);
      const status = counts.size === 1 ? statusWords(lines[0]) : [...counts.entries()].map(([s, n]) => `${s} on ${n}`).join(', ');
      const level = Math.max(...lines.map((line) => statusLevel(line.status))) as 0 | 1 | 2;
      return { key, first: lines[0], turbines: lines.map((line) => line.turbineId).sort(), status, level };
    })
    .sort((a, b) => (a.first.at < b.first.at ? 1 : a.first.at > b.first.at ? -1 : 0));
}

/** The turbines of a group in words. */
export function groupTarget(group: CommandGroup, turbinesOnSite: number): string {
  if (group.turbines.length >= turbinesOnSite) return `All ${turbinesOnSite} turbines`;
  if (group.turbines.length > 3) return `${group.turbines.length} turbines`;
  return group.turbines.map((id) => (id.startsWith('WT-') ? id : 'No turbine')).join(', ');
}
