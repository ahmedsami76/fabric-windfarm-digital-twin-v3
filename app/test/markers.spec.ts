import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import type { TurbineState } from '../overlay/packages/frontend/src/twin/data/contract';
import { MARKER_FROM_M, MARKER_HYSTERESIS_M, isMarker, labelScale, markerCondition, markerWord } from '../overlay/packages/frontend/src/twin/data/markers';
import { SITE } from '../overlay/packages/frontend/src/twin/data/site';
import { BLADE_LENGTH, STATE_COLOR, TURBINE_SCALE } from '../overlay/packages/frontend/src/twin/scene/turbine';
import { OVERVIEW, SELECT_DISTANCE_M, labelAt, overviewOf } from '../overlay/packages/frontend/src/twin/scene/views';

const here = new URL('.', import.meta.url).pathname;
const twin = `${here}../overlay/packages/frontend/src/twin/`;
const STATES: TurbineState[] = ['RUNNING', 'DERATED', 'CURTAILED', 'IDLE', 'PAUSED', 'STOPPED', 'STOPPED_HIGH_WIND', 'MAINTENANCE', 'FAULT', 'UNKNOWN'];

const distance = (a: readonly number[], b: readonly number[]): number => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

describe('the markers', () => {
  it('turn a label into a marker beyond the distance, and back only well inside it', () => {
    expect(isMarker(MARKER_FROM_M + MARKER_HYSTERESIS_M + 1, false)).toBe(true);
    expect(isMarker(MARKER_FROM_M + MARKER_HYSTERESIS_M - 1, false)).toBe(false);
    expect(isMarker(MARKER_FROM_M - MARKER_HYSTERESIS_M + 1, true)).toBe(true);
    expect(isMarker(MARKER_FROM_M - MARKER_HYSTERESIS_M - 1, true)).toBe(false);
    // A camera that drifts about the distance flips nothing.
    let marker = false;
    const flips = [MARKER_FROM_M - 50, MARKER_FROM_M + 50, MARKER_FROM_M - 80, MARKER_FROM_M + 120, MARKER_FROM_M - 150].filter((d) => {
      const was = marker;
      marker = isMarker(d, marker);
      return was !== marker;
    });
    expect(flips).toEqual([]);
    expect(isMarker(Number.NaN, true)).toBe(true);
    expect(isMarker(Number.NaN, false)).toBe(false);
  });

  it('make a marker of every turbine in the view of the whole site, which is what the tour says there', () => {
    for (const turbine of SITE.turbines) {
      const away = distance(OVERVIEW.position, labelAt(turbine));
      expect(away, turbine.id).toBeGreaterThan(MARKER_FROM_M + MARKER_HYSTERESIS_M);
      expect(isMarker(away, false), turbine.id).toBe(true);
    }
  });

  it('look at the invented site from where they always did', () => {
    if (SITE.terrain.source) return; // on another ground the view is worked out for that ground; the next test holds it to its rule
    expect(OVERVIEW.position.map((v, i) => Math.abs(v - [-3050, 960, 3500][i])).every((d) => d < 1)).toBe(true);
    expect(OVERVIEW.target.map((v, i) => Math.abs(v - [-600, 290, 340][i])).every((d) => d < 1)).toBe(true);
  });

  it('are what every label is from the view of the whole site, wherever the turbines of a site stand', () => {
    const row = (x0: number, y0: number, dx: number, dy: number, n = 12) => Array.from({ length: n }, (_, i) => ({ x: x0 + i * dx, y: y0 + i * dy }));
    const layouts = {
      'near the camera, in the south-west corner': row(-2400, -2400, 160, 60),
      'in the north-east corner': row(700, 1500, 150, 80),
      'across the whole square': row(-2400, -2400, 436, 436),
      'one tight group': row(-200, -200, 40, 30),
      'a line from north to south': row(0, -2400, 0, 436),
      'one turbine': [{ x: 1200, y: -900 }],
      // A line that lies across the view: wider than the invented site, so the camera has to stand further back to see its ends.
      'a line across the view': row(-2400, 2400, 436, -436),
      // Eleven in a group and one far out towards where the camera stands: the camera has to step back for that one.
      'one far out towards the camera': [...row(900, 900, 15, 10, 11), { x: 975 - 2520 * (3200 / Math.hypot(3200, 3618.75)), y: 950 - 2520 * (3618.75 / Math.hypot(3200, 3618.75)) }],
    };
    const widest: Record<string, number> = {};
    for (const [name, turbines] of Object.entries(layouts)) {
      const view = overviewOf(turbines);
      for (const turbine of turbines) expect(distance(view.position, labelAt(turbine)), name).toBeGreaterThan(MARKER_FROM_M + MARKER_HYSTERESIS_M);
      // The same look as on the invented site: from the south-west, from above, at the turbines.
      expect(view.position[0], name).toBeLessThan(view.target[0]);
      expect(view.position[2], name).toBeGreaterThan(view.target[2]);
      expect(view.position[1], name).toBeGreaterThan(view.target[1] + 600);
      const cx = turbines.reduce((s, t) => s + t.x, 0) / turbines.length;
      const cz = -turbines.reduce((s, t) => s + t.y, 0) / turbines.length;
      expect(Math.hypot(view.target[0] - cx, view.target[2] - cz), name).toBeLessThan(0.45 * Math.hypot(view.position[0] - cx, view.position[2] - cz));
      // And all of them in the picture: none further to the side of where the camera looks than the picture is wide.
      const ahead = Math.atan2(view.target[0] - view.position[0], view.target[2] - view.position[2]);
      widest[name] = Math.max(...turbines.map((t) => {
        const to = Math.atan2(t.x - view.position[0], -t.y - view.position[2]);
        return Math.abs(((to - ahead + 3 * Math.PI) % (2 * Math.PI)) - Math.PI) * (180 / Math.PI);
      }));
      expect(widest[name], `${name}: ${JSON.stringify(widest)}`).toBeLessThan(32);
    }
    expect(overviewOf([]).position).toEqual([-3050, 960, 3500]);
  });

  it('leave a selected turbine its label with the power on it', () => {
    // The camera stands this far from the hub of a selected turbine; its label hangs a little above the hub.
    const away = SELECT_DISTANCE_M * TURBINE_SCALE + BLADE_LENGTH * TURBINE_SCALE;
    expect(away).toBeLessThan(MARKER_FROM_M - MARKER_HYSTERESIS_M);
    expect(isMarker(away, true)).toBe(false);
  });

  it('keep their size, while a near label shrinks a little with the distance', () => {
    for (const d of [MARKER_FROM_M, 4000, 9000, 20000]) expect(labelScale(d, true)).toBe(1);
    expect(labelScale(300, false)).toBeGreaterThan(labelScale(2000, false));
    for (const d of [0, 500, 2000, 9000, 50000]) {
      expect(labelScale(d, false)).toBeGreaterThanOrEqual(0.74);
      expect(labelScale(d, false)).toBeLessThanOrEqual(1.08);
    }
    // A label must not jump in size when it becomes a marker: the two are close at the distance of the change.
    expect(Math.abs(labelScale(MARKER_FROM_M, false) - labelScale(MARKER_FROM_M, true))).toBeLessThan(0.12);
  });

  it('say in a word what a turbine does that is not running freely, and nothing for one that is', () => {
    expect(markerWord('RUNNING')).toBe('');
    const words = STATES.filter((s) => s !== 'RUNNING').map((s) => markerWord(s));
    for (const word of words) {
      expect(word.length).toBeGreaterThan(2);
      expect(word.length).toBeLessThanOrEqual(11); // a marker is a name and a word, not a sentence
      expect(word).toBe(word.toLowerCase());
    }
    expect(new Set(words).size).toBe(words.length); // no two states share a word
    expect(markerWord('CURTAILED')).toBe('limited');
    expect(markerWord('FAULT')).toBe('fault');
    expect(markerWord(undefined)).toBe('no data');
    expect(markerWord('UNKNOWN')).toBe('no data');
    // Every state the contract knows has a colour to fill the marker with.
    for (const state of STATES) expect(STATE_COLOR[state], state).toMatch(/^#[0-9a-f]{6}$/i);
  });

  it('show the gearbox apart from the state: a ring from the early warning on', () => {
    expect(markerCondition(0)).toBe('');
    expect(markerCondition(1)).toBe('watch');
    expect(markerCondition(2)).toBe('alarm');
  });

  it('have their styles: filled with the colour of the state, the word shown, the power hidden, a ring for the gearbox', () => {
    const css = readFileSync(`${twin}twin.css`, 'utf8');
    const rule = (selector: string): string => {
      const at = css.indexOf(`${selector} {`);
      expect(at, selector).toBeGreaterThanOrEqual(0);
      return css.slice(at, css.indexOf('}', at));
    };
    expect(rule('.twin-label em')).toContain('display: none');
    expect(rule(".twin-label[data-far='true']")).toContain('background: var(--state)');
    expect(rule(".twin-label[data-far='true'] span")).toContain('display: none');
    expect(rule(".twin-label[data-far='true'] em")).toContain('display: inline');
    expect(rule(".twin-label[data-far='true'][data-gearbox='watch']")).toContain('var(--warn)');
    expect(rule(".twin-label[data-far='true'][data-gearbox='alarm']")).toContain('var(--bad)');
    // The engine writes what those rules read.
    const engine = readFileSync(`${twin}scene/SceneEngine.ts`, 'utf8');
    expect(engine).toContain("node.dataset.far = marker ? 'true' : 'false'");
    expect(engine).toContain('node.dataset.gearbox = markerCondition(target.level)');
    expect(engine).toContain('word.textContent = markerWord(');
  });
});
