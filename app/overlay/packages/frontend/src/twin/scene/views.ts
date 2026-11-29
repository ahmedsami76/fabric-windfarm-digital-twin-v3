/**
 * Where the camera stands for the views the twin has a name for, in metres of the scene (x to the east,
 * y up, z to the south). They are apart from the engine because other things are measured against them:
 * a turbine's label is a marker from the view of the whole site (`data/markers.ts`), and the guided tour
 * says so in a caption.
 *
 * The view of the whole site was made for the invented site: from the south-west, along the ridge, where
 * the rotors face the camera in the prevailing wind. On another ground (`tools/real-terrain.py`) the
 * turbines stand elsewhere, so the view is worked out from where they stand: the same direction and the
 * same angle, aimed at their middle, further back when they reach further, and far enough that every label
 * is a marker. For the invented site this gives the view it always had.
 */
import { MARKER_FROM_M, MARKER_HYSTERESIS_M } from '../data/markers';
import { SITE } from '../data/site';
import { heightAt } from './terrain';
import { BLADE_LENGTH, HUB_HEIGHT, TURBINE_SCALE } from './turbine';

export interface View {
  position: [number, number, number];
  target: [number, number, number];
}

/** How far the turbines of the invented site reach from their middle, in metres. */
const REACH_MADE_FOR = 2317.74;
/** Where the camera looks, from the middle of the turbines: a little to the west and south of it, and above their feet. */
const TARGET_FROM_MIDDLE = [-750, 89.3, 458.75] as const;
/** Where the camera stands, from where it looks. */
const CAMERA_FROM_TARGET = [-2450, 670, 3160] as const;

/** How high over the ground a turbine's label hangs: above the hub, clear of the blades. */
export const LABEL_ABOVE_GROUND = HUB_HEIGHT * TURBINE_SCALE + BLADE_LENGTH * 0.62 * TURBINE_SCALE;

/** Where the label of a turbine hangs in the scene. */
export function labelAt(turbine: { x: number; y: number }): [number, number, number] {
  return [turbine.x, heightAt(turbine.x, turbine.y) + LABEL_ABOVE_GROUND, -turbine.y];
}

/** The view of the whole site for turbines at these places. */
export function overviewOf(turbines: { x: number; y: number }[]): View {
  if (turbines.length === 0) return { position: [-3050, 960, 3500], target: [-600, 290, 340] };
  const cx = turbines.reduce((sum, t) => sum + t.x, 0) / turbines.length;
  const cy = turbines.reduce((sum, t) => sum + t.y, 0) / turbines.length;
  const feet = turbines.reduce((sum, t) => sum + heightAt(t.x, t.y), 0) / turbines.length;
  const reach = Math.max(...turbines.map((t) => Math.hypot(t.x - cx, t.y - cy)));
  const labels = turbines.map(labelAt);
  let scale = Math.max(1, reach / REACH_MADE_FOR);
  for (;;) {
    const target: View['target'] = [cx + TARGET_FROM_MIDDLE[0] * scale, feet + TARGET_FROM_MIDDLE[1], -cy + TARGET_FROM_MIDDLE[2] * scale];
    const position: View['position'] = [target[0] + CAMERA_FROM_TARGET[0] * scale, target[1] + CAMERA_FROM_TARGET[1] * scale, target[2] + CAMERA_FROM_TARGET[2] * scale];
    const nearest = Math.min(...labels.map((l) => Math.hypot(l[0] - position[0], l[1] - position[1], l[2] - position[2])));
    // Every label is to be a marker from here, with room to spare: the tour says that it is.
    if (nearest > MARKER_FROM_M + MARKER_HYSTERESIS_M + 150 || scale > 40) return { position, target };
    scale *= 1.05;
  }
}

/** The whole site as this build of the twin shows it. */
export const OVERVIEW: View = overviewOf(SITE.turbines);

/**
 * How far from the hub of a selected turbine the camera stands, in metres of the turbine as it is built.
 * In the scene the turbines are drawn larger (`TURBINE_SCALE` in `turbine.ts`), and so is this distance.
 */
export const SELECT_DISTANCE_M = 430;
