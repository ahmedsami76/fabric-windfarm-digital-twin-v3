/**
 * The guided tour: a fixed walk through the twin, with a caption at each stop, for showing it with no hand
 * on the mouse. It moves the camera, opens what a visitor would open, and says what is on the screen.
 *
 * What it must not do is as fixed as its route. It sends no question to the data agent, starts no fault and
 * sends no command: a tour that runs by itself on a screen in a hall must cost and change nothing beyond what
 * the open page reads anyway. Opening a turbine's panel reads that turbine's trend, as a click would.
 *
 * The captions are made from the values of the moment, so a caption never describes a site other than the one
 * behind it: the figures are those of the top bar (`figures.ts`), the words for a turbine those of its marker,
 * the part numbers those of the reference data. Everything here is plain data and words; the page
 * (`TwinApp.tsx`) turns a stop into a camera movement and open panels.
 */
import { groupCommands } from './commands';
import { PARTS, type PartKey, componentStatus, faultCount, gearboxCondition, isFault } from './components';
import type { LiveState, TurbineLive, TurbineState } from './contract';
import { compass, siteFigures } from './figures';
import { markerWord } from './markers';
import { type SitePerformance, dollars } from './performance';
import { SITE, installedPart, sparesFor } from './site';

/** What the scene shows at a stop. */
export type TourView =
  | { kind: 'site' }
  | { kind: 'turbine'; turbineId: string }
  | { kind: 'opened'; turbineId: string; part: PartKey | null };

/** The panel a stop is about, which the page outlines. */
export type TourFocus = 'top' | 'fleet' | 'turbine' | 'alarms' | 'chat' | null;

export interface TourStop {
  key: 'site' | 'figures' | 'markers' | 'turbine' | 'inside' | 'part' | 'alarms' | 'chat' | 'end';
  title: string;
  text: string;
  view: TourView;
  focus: TourFocus;
  /** How long the stop stays before the tour goes on. Fixed for each stop, whatever its caption says today. */
  seconds: number;
}

/** The turbine a tour visits and the component it points at, chosen when the tour starts. */
export interface TourSubject {
  turbineId: string;
  part: PartKey;
  /** Why this turbine, as the end of "The tour stops here because …". */
  why: string;
}

/** A caption is read while the picture moves: no more letters than this for each second of its stop. */
export const LETTERS_A_SECOND = 20;

const SECONDS: Record<TourStop['key'], number> = { site: 15, figures: 13, markers: 14, turbine: 13, inside: 13, part: 15, alarms: 13, chat: 12, end: 8 };

const DOING: Record<TurbineState, string> = {
  RUNNING: 'running freely',
  DERATED: 'held down by its controller',
  CURTAILED: 'limited by a command',
  IDLE: 'idle, the wind being below cut-in',
  PAUSED: 'paused',
  STOPPED: 'stopped',
  STOPPED_HIGH_WIND: 'stopped for high wind',
  MAINTENANCE: 'in maintenance',
  FAULT: 'stopped by a fault',
  UNKNOWN: 'not reporting',
};

const plural = (count: number, one: string, many: string = `${one}s`): string => `${count} ${count === 1 ? one : many}`;

/** A few names in a sentence: "WT-03", "WT-03 and WT-07", "WT-03, WT-07 and 2 more". */
function listed(names: string[], most = 3): string {
  if (names.length <= 1) return names.join('');
  if (names.length <= most) return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
  return `${names.slice(0, most - 1).join(', ')} and ${names.length - (most - 1)} more`;
}

/**
 * The turbine the tour visits: the one with the most to tell. A gearbox alarm comes first, because the gearbox
 * is what this twin watches; then any alarm; then the gearbox early warning; then a turbine that is held below
 * what the wind gives; and on a site where nothing is wrong, the turbine that delivers the most. Of two that
 * tell as much, the first in the site's order.
 */
export function tourSubject(live: LiveState | null): TourSubject {
  const alarms = live?.alarms ?? [];
  const byId = new Map<string, TurbineLive>((live?.turbines ?? []).map((t) => [t.id, t]));
  let best: { rank: number; power: number; id: string; why: string } | null = null;
  for (const spec of SITE.turbines) {
    const t = byId.get(spec.id);
    if (!t) continue;
    const gearbox = gearboxCondition(t, alarms);
    const faults = faultCount(alarms.filter((a) => a.turbineId === t.id));
    const [rank, why] =
      gearbox === 2
        ? [5, 'its controller has an alarm on the gearbox']
        : faults > 0 || t.state === 'FAULT'
          ? [4, t.state === 'FAULT' ? 'a fault has stopped it' : 'its controller has an alarm']
          : gearbox === 1
            ? [3, 'its gearbox is past the early warning']
            : t.state === 'CURTAILED'
              ? [2, 'a command limits it']
              : t.state === 'DERATED'
                ? [2, 'its controller holds it down']
                : [1, 'it delivers the most at the moment'];
    if (!best || rank > best.rank || (rank === best.rank && rank === 1 && t.activePower > best.power)) best = { rank, power: t.activePower, id: t.id, why };
  }
  if (!best) return { turbineId: SITE.turbines[0].id, part: 'GBX', why: 'it is the first of the site: no turbine has reported' };
  // The component to point at: the one in the worst condition, and of several the gearbox, then the order of the list.
  const status = componentStatus(byId.get(best.id) as TurbineLive, alarms);
  const worst = Math.max(...status.map((s) => s.level));
  const part = worst > 0 && status.find((s) => s.key === 'GBX')?.level !== worst ? (status.find((s) => s.level === worst)?.key ?? 'GBX') : 'GBX';
  return { turbineId: best.id, part, why: best.why };
}

function sourceLine(live: LiveState | null): string {
  if (!live) return 'No values have arrived yet.';
  if (live.source === 'sample') return 'These are sample values: a simulation inside the page, with nothing read from Fabric.';
  if (live.route === 'lakehouse') return 'The values come from the copies of the tables in the Lakehouse, which are minutes behind.';
  return 'The values are read from the Eventhouse every five seconds.';
}

function figuresLine(live: LiveState | null, performance: SitePerformance | null): string {
  const figures = siteFigures(live);
  if (!live || figures.reporting === 0) return 'No turbine has reported, so the bar shows no figures yet.';
  const count = SITE.turbines.length;
  const wind = figures.wind ? `, in a wind of ${figures.wind.windSpeed.toFixed(1)} m/s from the ${compass(figures.wind.windDirection)}` : '';
  const now = `Now ${figures.powerMw.toFixed(1)} MW from ${figures.producing} of ${count} turbines${wind}.`;
  if (!performance?.settled) {
    return `${now} "Below possible" sets the power delivered against what this wind would give by the power curve${live.route === 'lakehouse' ? '; it needs the live route.' : '; it shows after a minute of readings.'}`;
  }
  if (performance.gapShare < 0.005) return `${now} Nothing is below possible: the site delivers what this wind gives by the power curve.`;
  return `${now} ${(performance.gapShare * 100).toFixed(1)}% is below possible: what this wind would give by the power curve and is not delivered, worth ${dollars(performance.usdPerHour)} an hour.`;
}

/** What the markers say right now, turbine by turbine, for those that say anything. */
function markersLine(live: LiveState | null): string {
  if (!live || live.turbines.length === 0) return 'No turbine has reported, so every marker is grey.';
  const said: string[] = [];
  for (const spec of SITE.turbines) {
    const t = live.turbines.find((x) => x.id === spec.id);
    const word = markerWord(t?.state);
    const gearbox = t ? gearboxCondition(t, live.alarms) : 0;
    const ring = gearbox === 2 ? 'gearbox alarm' : gearbox === 1 ? 'gearbox early warning' : '';
    if (word || ring) said.push(`${spec.id} ${[word, ring].filter(Boolean).join(', ')}`);
  }
  if (said.length === 0) return `Now all ${SITE.turbines.length} run freely.`;
  return `Now: ${said.slice(0, 3).join('; ')}${said.length > 3 ? `; and ${said.length - 3} more` : ''}.`;
}

function turbineLine(subject: TourSubject, live: LiveState | null): string {
  const t = live?.turbines.find((x) => x.id === subject.turbineId);
  const doing = t ? `It is ${DOING[t.state] ?? DOING.UNKNOWN}, at ${(t.activePower / 1000).toFixed(2)} MW in a wind of ${t.windSpeed.toFixed(1)} m/s.` : 'It has sent no values in the last minutes.';
  return `The tour stops here because ${subject.why}. ${doing} The panel has its values, the last hour of power and of gearbox vibration, its alarms and the commands given to it.`;
}

function partLine(subject: TourSubject, live: LiveState | null): string {
  const installed = installedPart(subject.turbineId, subject.part);
  const made = installed ? `${installed.maker} ${installed.model}, serial number ${installed.serial}.` : 'The reference data has no part number for it.';
  const t = live?.turbines.find((x) => x.id === subject.turbineId);
  const status = t ? componentStatus(t, live?.alarms ?? []).find((s) => s.key === subject.part) : undefined;
  const values = status && status.values.length > 0 ? ` Now ${status.values.slice(0, 2).join(' and ')}.` : '';
  const condition = !status || status.level === 0 ? '' : status.level === 2 ? ` The controller has an alarm on it: ${status.alarms.slice(0, 2).join(', ')}.` : ' A value is past its early warning.';
  const spares = sparesFor(subject.part);
  const missing = spares.filter((s) => s.onHand === 0);
  const stores =
    spares.length === 0
      ? ' The stores list no spare part for it.'
      : missing.length === 0
        ? ` The stores list ${plural(spares.length, 'spare part')} for it, all on hand.`
        : ` The stores list ${plural(spares.length, 'spare part')} for it; ${missing[0].id} is not on hand and takes ${missing[0].leadDays} days.`;
  return `${made}${values}${condition}${stores}`;
}

function alarmsLine(live: LiveState | null): string {
  const faults = (live?.alarms ?? []).filter(isFault);
  const where = [...new Set(faults.map((a) => a.turbineId))];
  const alarms = faults.length === 0 ? 'No alarm is active: the turbine controllers report none.' : `${plural(faults.length, 'alarm is', 'alarms are')} active, on ${listed(where)}.`;
  const commands = live?.commands ?? null;
  if (commands === null) {
    return `${alarms} ${live?.route === 'lakehouse' ? 'The command log is read on the live route only.' : 'This deployment has no command log: Phase 5 of the demo adds it.'}`;
  }
  const groups = groupCommands(commands);
  const inForce = groups.filter((g) => g.first.command === 'curtail' && g.level === 1).length;
  const log =
    groups.length === 0
      ? 'none in the last 24 hours.'
      : `${plural(groups.length, 'command')} in the last 24 hours${inForce > 0 ? `, ${plural(inForce, 'limit')} in force` : ''}.`;
  return `${alarms} The second tab is the command log as the edge wrote it, with who asked and when the telemetry showed it: ${log}`;
}

function chatLine(live: LiveState | null): string {
  if (live?.source === 'sample') {
    return 'In a deployed twin a question in plain words goes to the Fabric data agent. On sample values no agent is connected: the answer only describes the simulated values. The tour asks nothing.';
  }
  return 'A question in plain words goes to the Fabric data agent: history from the Lakehouse, the present from the live tables. Half a minute is usual for an answer. The tour asks nothing; a question is yours to send.';
}

/**
 * The stops of a tour, in order, with their captions as the values of the moment make them. The route and
 * the times are the same for every call; only the words follow the values.
 */
export function tourStops(
  subject: TourSubject,
  live: LiveState | null,
  performance: SitePerformance | null,
  loop = false,
  /** Whose heights the ground has when it is a real place's; null for the invented ground. */
  ground: string | null = SITE.terrain.source ?? null
): TourStop[] {
  const id = subject.turbineId;
  const count = SITE.turbines.length;
  const rated = (SITE.turbineModel.ratedPowerKw / 1000).toFixed(1);
  const part = PARTS.find((p) => p.key === subject.part) ?? PARTS[0];
  const stop = (key: TourStop['key'], title: string, text: string, view: TourView, focus: TourFocus): TourStop => ({ key, title, text, view, focus, seconds: SECONDS[key] });
  return [
    stop(
      'site',
      SITE.site.name,
      ground
        ? `${count} turbines of ${rated} MW, ${SITE.site.capacityMw.toFixed(1)} MW in all: an invented wind farm on real ground, with the heights of the ${ground}. What moves is the data: each rotor turns as its turbine reports. ${sourceLine(live)}`
        : `${count} turbines of ${rated} MW on one ridge, ${SITE.site.capacityMw.toFixed(1)} MW in all. What moves is the data: each rotor turns at the speed its turbine reports, each nacelle faces where it reports. ${sourceLine(live)}`,
      { kind: 'site' },
      null
    ),
    stop('figures', 'The site in figures', figuresLine(live, performance), { kind: 'site' }, 'top'),
    stop(
      'markers',
      'Every turbine at a glance',
      `From here each turbine is a marker in the colour of its state. One that is not running freely says why in a word; a ring is its gearbox, amber for the early warning and red for an alarm. ${markersLine(live)}`,
      { kind: 'site' },
      'fleet'
    ),
    stop('turbine', id, turbineLine(subject, live), { kind: 'turbine', turbineId: id }, 'turbine'),
    stop(
      'inside',
      `${id}, taken apart`,
      `The same turbine, opened where it stands: ${PARTS.length} components, each with its live values and the colour of its condition. Under each name: its part number and serial number, from the reference data the Lakehouse and the data agent have too.`,
      { kind: 'opened', turbineId: id, part: null },
      null
    ),
    stop('part', `${part.name} of ${id}`, partLine(subject, live), { kind: 'opened', turbineId: id, part: part.key }, 'turbine'),
    stop('alarms', 'Alarms and commands', alarmsLine(live), { kind: 'site' }, 'alarms'),
    stop('chat', 'Ask the wind farm', chatLine(live), { kind: 'site' }, 'chat'),
    stop(
      'end',
      'End of the tour',
      `The scene is yours: select a turbine, drag to look around, scroll to come closer.${loop ? ' The tour starts again in a moment.' : ''}`,
      { kind: 'site' },
      null
    ),
  ];
}

/** The stop after this one: the next, the first again when the tour repeats, or null at its end. */
export function stepAfter(step: number, count: number, loop: boolean): number | null {
  if (step + 1 < count) return step + 1;
  return loop ? 0 : null;
}

export type TourKey = 'next' | 'back' | 'pause' | 'end';

/**
 * What a key does while a tour runs. Nothing while somebody types into a field or holds a modifier, and the
 * space bar nothing on a button, where it already presses the button. The arrow and page keys are what a
 * presenter's clicker sends.
 */
export function tourKey(key: string, where: { typing: boolean; onControl: boolean; modified: boolean }): TourKey | null {
  if (where.typing || where.modified) return null;
  if (key === 'Escape') return 'end';
  if (key === 'ArrowRight' || key === 'PageDown') return 'next';
  if (key === 'ArrowLeft' || key === 'PageUp') return 'back';
  if (key === ' ' || key === 'Spacebar') return where.onControl ? null : 'pause';
  return null;
}

/**
 * Whether the address of the page asks for a tour: `?tour` runs it once when the first values have arrived,
 * `?tour=loop` starts it again after its last stop until somebody ends it.
 */
export function tourRequested(search: string = window.location.search): 'once' | 'loop' | null {
  const value = new URLSearchParams(search).get('tour');
  if (value === null || value === '0' || value === 'false') return null;
  return value === 'loop' ? 'loop' : 'once';
}
