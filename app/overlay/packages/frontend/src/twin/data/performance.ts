/**
 * Possible power against delivered power, for each turbine and for the site, and what the difference is
 * worth at the contract price.
 *
 * One reading cannot say it. The wind at a turbine changes by a tenth within seconds, power follows the
 * cube of the wind, and the rotor follows the wind some seconds late: possible power worked out from one
 * reading can be a third off the power of the same moment, in either direction, on a turbine that is in
 * perfect order. So the readings of the last five minutes are averaged, each with the possible power of
 * its own wind, and a figure is shown only once a minute of readings is behind it. The page keeps these
 * readings itself, from what it is given every few seconds; nothing is asked of Fabric for them.
 *
 * On the Lakehouse route the page gets a new reading of a turbine every few minutes, not every few
 * seconds. Five minutes then hold one or two readings, and no figure is shown: that route is the delayed
 * one, and it cannot give this.
 */
import type { LiveState, TurbineState } from './contract';
import { SITE, possiblePower } from './site';

/** How far back the readings are averaged, in seconds. */
export const WINDOW_S = 300;
/** A figure is shown from this many seconds between the first and the last reading, */
export const SETTLED_SPAN_S = 60;
/** and from this many readings. */
export const SETTLED_READINGS = 8;
/** A turbine that runs freely and delivers this share less than possible is said to be below its curve. */
export const NOTABLE_SHARE = 0.03;

/**
 * Why a turbine delivers less than possible.
 * `limit`: a command or the controller holds it below what the wind gives. `stopped`: it does not produce
 * though the wind would let it. `curve`: it runs freely and converts the wind worse than its power curve
 * says. `none`: nothing worth naming.
 */
export type GapCause = 'none' | 'limit' | 'stopped' | 'curve';

export interface Performance {
  /** Averages over the readings of the window, in kW. */
  possibleKw: number;
  actualKw: number;
  /** Possible minus delivered, never below zero. */
  gapKw: number;
  /** The gap as a share of possible power, 0 to 1. */
  gapShare: number;
  /** The gap at the contract price, in US dollars an hour. */
  usdPerHour: number;
  /** False while too few readings are behind the figures to show them. */
  settled: boolean;
}

export interface TurbinePerformance extends Performance {
  id: string;
  cause: GapCause;
  /** The cause in words, for a line on the page. Empty when there is nothing to name. */
  causeText: string;
  readings: number;
  spanS: number;
}

export interface SitePerformance extends Performance {
  turbines: TurbinePerformance[];
  /** The turbine with the largest gap worth naming, or null. */
  largest: TurbinePerformance | null;
}

interface Reading {
  t: number;
  possibleKw: number;
  actualKw: number;
  kind: GapCause;
  state: TurbineState;
}

/** The wind is outside the range the turbine runs in: nothing is possible, whatever the curve says at the edge. */
const OUT_OF_WIND: ReadonlySet<TurbineState> = new Set<TurbineState>(['IDLE', 'STOPPED_HIGH_WIND']);
const HELD: ReadonlySet<TurbineState> = new Set<TurbineState>(['CURTAILED', 'DERATED']);
const DOWN: ReadonlySet<TurbineState> = new Set<TurbineState>(['FAULT', 'STOPPED', 'MAINTENANCE', 'PAUSED']);

const WORDS: Record<TurbineState, string> = {
  RUNNING: 'below its power curve',
  DERATED: 'held down by the controller',
  CURTAILED: 'limited by a command',
  IDLE: '',
  PAUSED: 'paused',
  STOPPED: 'stopped',
  STOPPED_HIGH_WIND: '',
  MAINTENANCE: 'in maintenance',
  FAULT: 'stopped by a fault',
  UNKNOWN: '',
};

function kindOf(state: TurbineState): GapCause {
  if (HELD.has(state)) return 'limit';
  if (DOWN.has(state)) return 'stopped';
  return state === 'RUNNING' ? 'curve' : 'none';
}

/** US dollars an hour that a gap in kW is worth at the site's contract price. */
export function usdPerHour(gapKw: number, priceUsdPerMwh: number = SITE.site.ppaPriceUsdPerMwh): number {
  return (Math.max(0, gapKw) / 1000) * priceUsdPerMwh;
}

/**
 * The readings of the last minutes, for each turbine. Give it every answer of the provider; it takes a
 * reading of a turbine once, by the time the turbine put on it.
 */
export class PerformanceWindow {
  private readonly readings = new Map<string, Reading[]>();

  add(live: LiveState): void {
    const density = live.weather?.airDensity;
    for (const turbine of live.turbines) {
      const t = new Date(turbine.timestamp).getTime();
      if (Number.isNaN(t)) continue;
      let list = this.readings.get(turbine.id);
      if (!list) {
        list = [];
        this.readings.set(turbine.id, list);
      }
      const last = list[list.length - 1];
      if (last && t === last.t) continue;
      // A clock that went back: another source, or a simulation that was started again. Begin anew.
      if (last && t < last.t) list.length = 0;
      const actualKw = Math.max(0, turbine.activePower);
      const possibleKw = OUT_OF_WIND.has(turbine.state) ? actualKw : possiblePower(turbine.windSpeed, density);
      list.push({ t, possibleKw, actualKw, kind: kindOf(turbine.state), state: turbine.state });
      while (list.length > 0 && t - list[0].t > WINDOW_S * 1000) list.shift();
    }
  }

  turbine(id: string): TurbinePerformance | null {
    const list = this.readings.get(id);
    if (!list || list.length === 0) return null;
    const n = list.length;
    const possibleKw = list.reduce((sum, r) => sum + r.possibleKw, 0) / n;
    const actualKw = list.reduce((sum, r) => sum + r.actualKw, 0) / n;
    const gapKw = Math.max(0, possibleKw - actualKw);
    const gapShare = possibleKw > 0 ? gapKw / possibleKw : 0;
    const spanS = (list[n - 1].t - list[0].t) / 1000;

    // The cause is the one that most of the missing power fell under, in the readings of the window: a
    // limit that ended two minutes ago still accounts for the gap of these five.
    const missing: Record<GapCause, number> = { none: 0, limit: 0, stopped: 0, curve: 0 };
    const words = new Map<GapCause, string>();
    for (const r of list) {
      missing[r.kind] += Math.max(0, r.possibleKw - r.actualKw);
      words.set(r.kind, WORDS[r.state]);
    }
    let cause: GapCause = 'none';
    for (const kind of ['limit', 'stopped', 'curve'] as const) if (missing[kind] > missing[cause]) cause = kind;
    if (cause === 'curve' && gapShare < NOTABLE_SHARE) cause = 'none';
    if (gapKw <= 0) cause = 'none';

    return {
      id,
      possibleKw,
      actualKw,
      gapKw,
      gapShare,
      usdPerHour: usdPerHour(gapKw),
      settled: n >= SETTLED_READINGS && spanS >= SETTLED_SPAN_S,
      cause,
      causeText: cause === 'none' ? '' : (words.get(cause) ?? ''),
      readings: n,
      spanS,
    };
  }

  /** The site: the sums over the turbines that report. Settled once every one of them is. */
  site(): SitePerformance | null {
    const turbines = [...this.readings.keys()]
      .sort()
      .map((id) => this.turbine(id))
      .filter((p): p is TurbinePerformance => p !== null);
    if (turbines.length === 0) return null;
    const possibleKw = turbines.reduce((sum, p) => sum + p.possibleKw, 0);
    const actualKw = turbines.reduce((sum, p) => sum + p.actualKw, 0);
    // The gaps are added, turbine by turbine: one that delivers a little more than its curve for a few
    // minutes does not pay for another that stands.
    const gapKw = turbines.reduce((sum, p) => sum + p.gapKw, 0);
    const named = turbines.filter((p) => p.cause !== 'none').sort((a, b) => b.gapKw - a.gapKw);
    return {
      possibleKw,
      actualKw,
      gapKw,
      gapShare: possibleKw > 0 ? gapKw / possibleKw : 0,
      usdPerHour: usdPerHour(gapKw),
      settled: turbines.every((p) => p.settled),
      turbines,
      largest: named[0] ?? null,
    };
  }
}

/** Dollars as the page writes them: whole dollars, with a separator from a thousand on. */
export function dollars(value: number): string {
  return `$${Math.round(value).toLocaleString('en-US')}`;
}

/** What "possible" means on this page, for the text under the pointer. */
export const POSSIBLE_HINT =
  `Possible power is what a turbine would deliver in the wind it has, by the manufacturer's power curve at the air density of the moment. ` +
  `Shown here: the average of the last ${WINDOW_S / 60} minutes of readings against the power delivered in the same minutes. ` +
  `Dollars are the missing power at the contract price of $${SITE.site.ppaPriceUsdPerMwh.toFixed(2)} a megawatt hour.`;
