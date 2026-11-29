/**
 * What a turbine's label shows, by how far the camera is from it.
 *
 * Near, a label is the turbine's name and its power, small enough to leave the picture alone. From far
 * away that label shrank with the distance until twelve of them were a row of specks: the whole site was
 * in the picture and none of it could be read. Beyond `MARKER_FROM_M` a label is a marker: it keeps its
 * size, is filled with the colour of the turbine's state, and says in a word what is not running as it
 * should. The word is there because colour alone must not carry it.
 */
import type { TurbineState } from './contract';

/** From this distance on, in metres, a label is a marker. The view of the whole site is beyond it. */
export const MARKER_FROM_M = 2400;
/** Either side of that distance nothing changes, so that a label does not flip while the camera drifts. */
export const MARKER_HYSTERESIS_M = 200;

/** Whether a label at this distance is a marker, given what it was a moment ago. */
export function isMarker(distanceM: number, wasMarker: boolean): boolean {
  if (!Number.isFinite(distanceM)) return wasMarker;
  return wasMarker ? distanceM > MARKER_FROM_M - MARKER_HYSTERESIS_M : distanceM > MARKER_FROM_M + MARKER_HYSTERESIS_M;
}

/** The size of a label on the screen. A near label shrinks a little with the distance; a marker never does. */
export function labelScale(distanceM: number, marker: boolean): number {
  if (marker) return 1;
  return Math.min(1.08, Math.max(0.74, 1.12 - distanceM / 11000));
}

/**
 * The word a marker carries beside the turbine's name. Empty for a turbine that runs freely: twelve
 * markers that all say "running" would say nothing, and the one that says "fault" would be lost among them.
 */
export function markerWord(state: TurbineState | 'UNKNOWN' | undefined): string {
  switch (state) {
    case 'RUNNING': return '';
    case 'CURTAILED': return 'limited';
    case 'DERATED': return 'derated';
    case 'FAULT': return 'fault';
    case 'STOPPED': return 'stopped';
    case 'STOPPED_HIGH_WIND': return 'high wind';
    case 'IDLE': return 'idle';
    case 'PAUSED': return 'paused';
    case 'MAINTENANCE': return 'maintenance';
    default: return 'no data';
  }
}

/**
 * What a marker says about the gearbox, which the state does not: `watch` from the early warning on,
 * `alarm` when the turbine controller has a gearbox alarm. A turbine can run at full power with either.
 */
export function markerCondition(level: 0 | 1 | 2): '' | 'watch' | 'alarm' {
  return level === 2 ? 'alarm' : level === 1 ? 'watch' : '';
}
