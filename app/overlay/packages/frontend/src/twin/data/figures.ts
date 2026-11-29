/**
 * The figures of the site as the top bar shows them, worked out from one set of live values. The top bar and
 * the captions of the guided tour both read them here, so that a caption never says another number than the
 * bar above it.
 */
import type { LiveState } from './contract';

const COMPASS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];

/** A direction in degrees as one of the sixteen points of the compass. */
export const compass = (degrees: number): string => COMPASS[Math.round((((degrees % 360) + 360) % 360) / 22.5) % 16];

export interface SiteFigures {
  /** Turbines that deliver power now. */
  producing: number;
  /** The power of all turbines together, in MW. */
  powerMw: number;
  /** The wind at the met mast, or the average over the turbines when the mast has not reported. Null without either. */
  wind: { windSpeed: number; windDirection: number } | null;
  /** Turbines that have reported. */
  reporting: number;
  /** Turbines a command holds below rated power: the limits the edge's log calls "in force". Null when the log cannot be read. */
  limited: number | null;
}

export function siteFigures(live: LiveState | null): SiteFigures {
  const turbines = live?.turbines ?? [];
  const producing = turbines.filter((t) => t.activePower > 1).length;
  const powerMw = turbines.reduce((sum, t) => sum + t.activePower, 0) / 1000;
  const wind =
    live?.weather ?? (turbines.length ? { windSpeed: turbines.reduce((s, t) => s + t.windSpeed, 0) / turbines.length, windDirection: turbines[0].windDirection } : null);
  const limited = live?.commands ? new Set(live.commands.filter((c) => c.command === 'curtail' && c.status === 'in force').map((c) => c.turbineId)).size : null;
  return { producing, powerMw, wind, reporting: turbines.length, limited };
}
