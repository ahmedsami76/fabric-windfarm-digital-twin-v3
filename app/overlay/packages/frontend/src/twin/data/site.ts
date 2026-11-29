/**
 * The site as the twin draws it: turbines, buildings, roads and terrain, in metres in the site's own
 * frame (x to the east, y to the north). The data is `assets/site-data.ts`, which
 * `tools/build-twin-assets.py` of the repository makes from `data/reference`.
 */
import { SITE_DATA_JSON } from '../assets/site-data';

export interface SiteTurbine {
  id: string;
  name: string;
  x: number;
  y: number;
  elevationM: number;
  string: string;
}

export interface SitePlace {
  id: string;
  name: string;
  type: string;
  x: number;
  y: number;
  elevationM: number;
}

export interface SiteRoad {
  id: string;
  type: string;
  points: number[][];
}

export interface TurbineModel {
  model: string;
  ratedPowerKw: number;
  rotorDiameterM: number;
  hubHeightM: number;
  cutInWindSpeed: number;
  ratedWindSpeed: number;
  cutOutWindSpeed: number;
  ratedRotorRpm: number;
}

/** A component as it is installed in one turbine (`ref_components`): who made it, its part number, its serial number. */
export interface InstalledPart {
  maker: string;
  model: string;
  serial: string;
}

/** A spare part of the stores (`ref_spare_parts`). The stock is the reference data's figure, not a live count. */
export interface SparePart {
  id: string;
  name: string;
  onHand: number;
  leadDays: number;
}

export interface Site {
  site: {
    id: string;
    name: string;
    operator: string;
    capacityMw: number;
    timezone: string;
    prevailingWindDirectionDeg: number;
    ppaPriceUsdPerMwh: number;
    /** The text the operations agent is set up to pass as the requester of its action's commands. */
    agentRequester: string;
  };
  turbineModel: TurbineModel;
  turbines: SiteTurbine[];
  /** By turbine, then by component code. */
  components: Record<string, Record<string, InstalledPart>>;
  /** By component code. A kind of component the stores hold nothing for has no entry. */
  spares: Record<string, SparePart[]>;
  infrastructure: SitePlace[];
  roads: SiteRoad[];
  /** `source` and `credit`: whose heights these are when the ground is a real place's; null for the invented ground. */
  terrain: { grid: number; sizeM: number; minElevationM: number; maxElevationM: number; source: string | null; credit: string | null; elevationsDm: number[][] };
}

export const SITE = JSON.parse(SITE_DATA_JSON) as Site;

/** The component of that kind in that turbine, or null when the reference data has none. */
export function installedPart(turbineId: string, code: string): InstalledPart | null {
  return SITE.components[turbineId]?.[code] ?? null;
}

/** The part number and the serial number as a component's label shows them: `FD-3P-97 · S/N GBX94214382`. */
export function partNumber(turbineId: string, code: string): string {
  const part = installedPart(turbineId, code);
  return part ? `${part.model} · S/N ${part.serial}` : '';
}

/** The spare parts the stores hold for a kind of component, as the reference data lists them. */
export function sparesFor(code: string): SparePart[] {
  return SITE.spares[code] ?? [];
}

/** The stock of a spare part in a few words: how many are on hand, and how long a new one takes. */
export function spareStock(spare: SparePart): string {
  return `${spare.onHand === 0 ? 'none' : spare.onHand} on hand · ${spare.leadDays} d to get`;
}

/** The spare parts of one kind of component in a few words: how many the stores list, and how many of them they are out of. */
export function sparesSummary(spares: SparePart[]): string {
  const out = spares.filter((s) => s.onHand === 0).length;
  const listed = `${spares.length} spare part${spares.length === 1 ? '' : 's'} listed`;
  return out === 0 ? `${listed}, all on hand` : `${listed}, ${out} not on hand`;
}

/**
 * Thresholds on the gearbox signals. The early warning at 4.0 mm/s and 72 °C is the one the operations
 * agent of Phase 3 watches (`tools/agent_spec.py`). The alarm levels, 5.5 mm/s and 78 °C, are those at
 * which the turbine controller raises its first alarm on each signal (`data/reference/alarm_codes.csv`).
 */
export const EARLY_VIBRATION = 4.0;
export const ALARM_VIBRATION = 5.5;
export const EARLY_OIL_TEMP = 72.0;
export const ALARM_OIL_TEMP = 78.0;

/**
 * Yaw error, in degrees either way, from which the twin marks the yaw system. This one is the twin's
 * own: the turbine controller has no alarm on the yaw error, and a nacelle that stands this far off
 * the wind for long is what a miscalibrated wind vane looks like.
 */
export const WATCH_YAW_ERROR = 6.0;

/** Elevation in metres above sea level at a position, by bilinear interpolation of the grid. */
export function groundAt(x: number, y: number): number {
  const { grid, sizeM, elevationsDm } = SITE.terrain;
  const step = sizeM / (grid - 1);
  const col = Math.min(Math.max((x + sizeM / 2) / step, 0), grid - 1 - 1e-9);
  const row = Math.min(Math.max((y + sizeM / 2) / step, 0), grid - 1 - 1e-9);
  const c = Math.floor(col);
  const r = Math.floor(row);
  const fc = col - c;
  const fr = row - r;
  const south = elevationsDm[r][c] * (1 - fc) + elevationsDm[r][c + 1] * fc;
  const north = elevationsDm[r + 1][c] * (1 - fc) + elevationsDm[r + 1][c + 1] * fc;
  return (south * (1 - fr) + north * fr) / 10;
}

/** Power in kW the turbine model gives at a wind speed: a cubic rise from cut-in to rated power. */
export function powerCurve(windSpeed: number): number {
  const m = SITE.turbineModel;
  if (windSpeed < m.cutInWindSpeed || windSpeed >= m.cutOutWindSpeed) return 0;
  if (windSpeed >= m.ratedWindSpeed) return m.ratedPowerKw;
  const share = (windSpeed ** 3 - m.cutInWindSpeed ** 3) / (m.ratedWindSpeed ** 3 - m.cutInWindSpeed ** 3);
  return m.ratedPowerKw * share;
}

/** The air density the power curve is stated for, in kg/m3. */
export const STANDARD_AIR_DENSITY = 1.225;

/**
 * Possible power in kW: what the turbine model delivers in the wind a turbine has, by the power curve, at
 * the air density of the moment. Thin air moves the curve to higher wind speeds and does not lower rated
 * power. This is the rule of the simulator and of the history (`simulator/windfarm_sim/turbine.py`), and
 * "possible power" as `docs/04-use-cases-and-data-audit.md` defines it for the report and the agents.
 */
export function possiblePower(windSpeed: number, airDensity: number = STANDARD_AIR_DENSITY): number {
  if (windSpeed > SITE.turbineModel.cutOutWindSpeed) return 0;
  const density = airDensity > 0 ? airDensity : STANDARD_AIR_DENSITY;
  return powerCurve(windSpeed * Math.cbrt(density / STANDARD_AIR_DENSITY));
}

/**
 * Whether the gearbox readings of a turbine are worth watching: 1 from the early warning on, 0 below it.
 *
 * The readings alone never say "alarm". The turbine controller compares a short average with its limit
 * and, for vibration, waits 15 seconds before it raises one, so a single reading of 5.6 mm/s is no alarm.
 * A small fault at a fresh wind produces such readings every minute or so; a twin that turned red on
 * each of them would flicker and would contradict its own alarm list. Red comes from the alarms of the
 * controller: `gearboxCondition` in `components.ts`.
 */
export function gearboxWatch(vibration: number, oilTemp: number): 0 | 1 {
  return vibration >= EARLY_VIBRATION || oilTemp >= EARLY_OIL_TEMP ? 1 : 0;
}
