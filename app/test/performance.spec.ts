import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import type { LiveState, TurbineLive, TurbineState } from '../overlay/packages/frontend/src/twin/data/contract';
import {
  NOTABLE_SHARE,
  POSSIBLE_HINT,
  PerformanceWindow,
  SETTLED_READINGS,
  WINDOW_S,
  dollars,
  usdPerHour,
} from '../overlay/packages/frontend/src/twin/data/performance';
import { SAMPLE_AIR_DENSITY, createSampleProvider } from '../overlay/packages/frontend/src/twin/data/sampleProvider';
import { SITE, STANDARD_AIR_DENSITY, possiblePower, powerCurve } from '../overlay/packages/frontend/src/twin/data/site';

const here = new URL('.', import.meta.url).pathname;
const RATED = SITE.turbineModel.ratedPowerKw;
const PRICE = SITE.site.ppaPriceUsdPerMwh;
const START = Date.parse('2026-11-27T12:00:00Z');

/** One reading of one turbine, as the functions return it. Only what the calculation reads is filled in. */
function reading(id: string, seconds: number, windSpeed: number, activePower: number, state: TurbineState = 'RUNNING'): TurbineLive {
  return { id, timestamp: new Date(START + seconds * 1000).toISOString(), state, windSpeed, activePower } as TurbineLive;
}

function answer(turbines: TurbineLive[], airDensity: number | null = STANDARD_AIR_DENSITY): LiveState {
  return {
    source: 'fabric',
    route: 'eventhouse',
    asOf: turbines[0]?.timestamp ?? '',
    turbines,
    alarms: [],
    weather: airDensity === null ? null : { timestamp: '', windSpeed: 0, windDirection: 0, windGust: 0, ambientTemp: 0, airDensity },
    commands: null,
  };
}

/** `count` readings of one turbine, `every` seconds apart, from `from` on. */
function feed(window: PerformanceWindow, id: string, count: number, make: (i: number) => [number, number, TurbineState?], every = 5, from = 0): void {
  for (let i = 0; i < count; i += 1) {
    const [wind, power, state] = make(i);
    window.add(answer([reading(id, from + i * every, wind, power, state)]));
  }
}

describe('possible power', () => {
  it('is the reference power curve of the site, row by row', () => {
    const rows = readFileSync(`${here}../../data/reference/power_curve.csv`, 'utf8').trim().split(/\r?\n/).slice(1);
    expect(rows.length).toBe(61);
    for (const row of rows) {
      const [model, wind, power] = row.split(',');
      expect(model).toBe(SITE.turbineModel.model);
      // At the cut-out speed itself the simulator still produces and the app's curve already says zero.
      if (Number(wind) === SITE.turbineModel.cutOutWindSpeed) continue;
      expect(Math.abs(possiblePower(Number(wind)) - Number(power)), `at ${wind} m/s`).toBeLessThan(0.51);
    }
  });

  it('moves to higher wind speeds in thin air and keeps rated power', () => {
    const thin = 1.11;
    expect(possiblePower(8, thin)).toBeCloseTo(powerCurve(8 * Math.cbrt(thin / STANDARD_AIR_DENSITY)), 6);
    expect(possiblePower(8, thin)).toBeLessThan(possiblePower(8));
    expect(possiblePower(8, thin) / possiblePower(8)).toBeGreaterThan(0.88);
    expect(possiblePower(16, thin)).toBe(RATED);
    expect(possiblePower(SITE.turbineModel.cutOutWindSpeed + 0.5, thin)).toBe(0);
    expect(possiblePower(2, thin)).toBe(0);
  });

  it('takes the standard density when it is given none it can use', () => {
    expect(possiblePower(8, 0)).toBe(possiblePower(8));
    expect(possiblePower(8, Number.NaN)).toBe(possiblePower(8));
  });
});

describe('the price', () => {
  it("is the contract price of the site's reference data", () => {
    const site = JSON.parse(readFileSync(`${here}../../data/reference/site.json`, 'utf8')) as { ppaPriceUsdPerMwh: number };
    expect(PRICE).toBe(site.ppaPriceUsdPerMwh);
    expect(PRICE).toBeGreaterThan(0);
  });

  it('turns missing power into dollars an hour', () => {
    expect(usdPerHour(1000)).toBeCloseTo(PRICE, 9);
    expect(usdPerHour(2500, 40)).toBeCloseTo(100, 9);
    expect(usdPerHour(-300)).toBe(0);
    expect(dollars(68.6)).toBe('$69');
    expect(dollars(1234.5)).toBe('$1,235');
    expect(POSSIBLE_HINT).toContain(`$${PRICE.toFixed(2)} a megawatt hour`);
  });
});

describe('the readings of the last minutes', () => {
  it('shows no figure before a minute of readings is behind it', () => {
    const window = new PerformanceWindow();
    expect(window.site()).toBeNull();
    expect(window.turbine('WT-01')).toBeNull();
    feed(window, 'WT-01', 12, () => [8, possiblePower(8)]);
    expect(window.turbine('WT-01')?.settled).toBe(false); // 55 seconds
    feed(window, 'WT-01', 1, () => [8, possiblePower(8)], 5, 60);
    expect(window.turbine('WT-01')).toMatchObject({ settled: true, readings: 13, spanS: 60 });
    // a minute that holds too few readings is no better
    const sparse = new PerformanceWindow();
    feed(sparse, 'WT-01', SETTLED_READINGS - 1, () => [8, possiblePower(8)], 10);
    expect(sparse.turbine('WT-01')).toMatchObject({ settled: false, spanS: 60 });
  });

  it('averages each reading with the possible power of its own wind', () => {
    const window = new PerformanceWindow();
    // wind that swings between 7 and 9 m/s, and a turbine that delivers 95 percent of what each wind gives
    feed(window, 'WT-09', 24, (i) => {
      const wind = i % 2 === 0 ? 7 : 9;
      return [wind, possiblePower(wind) * 0.95];
    });
    const p = window.turbine('WT-09');
    expect(p?.possibleKw).toBeCloseTo((possiblePower(7) + possiblePower(9)) / 2, 6);
    expect(p?.gapShare).toBeCloseTo(0.05, 6);
    expect(p).toMatchObject({ settled: true, cause: 'curve', causeText: 'below its power curve' });
    expect(p?.usdPerHour).toBeCloseTo((p!.gapKw / 1000) * PRICE, 9);
    // possible power from the average wind would be another number: the curve is not a straight line
    expect(Math.abs(p!.possibleKw - possiblePower(8))).toBeGreaterThan(20);
  });

  it('names nothing for a turbine that is within a few percent of its curve', () => {
    const window = new PerformanceWindow();
    feed(window, 'WT-01', 20, () => [8, possiblePower(8) * (1 - NOTABLE_SHARE + 0.01)]);
    expect(window.turbine('WT-01')).toMatchObject({ cause: 'none', causeText: '' });
    expect(window.turbine('WT-01')?.gapKw).toBeGreaterThan(0);
    // and a turbine that delivers more than its curve for a while has no gap, not a negative one
    feed(window, 'WT-02', 20, () => [8, possiblePower(8) * 1.04]);
    expect(window.turbine('WT-02')).toMatchObject({ gapKw: 0, gapShare: 0, usdPerHour: 0, cause: 'none' });
  });

  it('takes a reading once, drops what is older than five minutes, and begins anew when the clock goes back', () => {
    const window = new PerformanceWindow();
    const same = answer([reading('WT-01', 0, 8, 1000)]);
    window.add(same);
    window.add(same);
    expect(window.turbine('WT-01')?.readings).toBe(1);
    feed(window, 'WT-01', 80, () => [8, 1000], 5, 5); // up to 400 seconds
    const p = window.turbine('WT-01');
    expect(p?.spanS).toBe(WINDOW_S);
    expect(p?.readings).toBe(WINDOW_S / 5 + 1);
    window.add(answer([reading('WT-01', 100, 8, 1000)])); // an earlier time: another source
    expect(window.turbine('WT-01')).toMatchObject({ readings: 1, settled: false });
    window.add(answer([{ ...reading('WT-01', 0, 8, 1000), timestamp: 'not a time' }]));
    expect(window.turbine('WT-01')?.readings).toBe(1);
  });

  it('says why power is missing: a limit, a stop, or the curve', () => {
    const window = new PerformanceWindow();
    feed(window, 'WT-07', 20, () => [14, RATED * 0.3, 'CURTAILED']);
    feed(window, 'WT-03', 20, () => [14, RATED * 0.6, 'DERATED']);
    feed(window, 'WT-02', 20, () => [9, -12, 'FAULT']);
    feed(window, 'WT-04', 20, () => [9, -12, 'MAINTENANCE']);
    expect(window.turbine('WT-07')).toMatchObject({ cause: 'limit', causeText: 'limited by a command' });
    expect(window.turbine('WT-07')?.gapKw).toBeCloseTo(RATED * 0.7, 6);
    expect(window.turbine('WT-07')?.usdPerHour).toBeCloseTo(((RATED * 0.7) / 1000) * PRICE, 6);
    expect(window.turbine('WT-03')).toMatchObject({ cause: 'limit', causeText: 'held down by the controller' });
    expect(window.turbine('WT-02')).toMatchObject({ cause: 'stopped', causeText: 'stopped by a fault', actualKw: 0 });
    expect(window.turbine('WT-02')?.gapShare).toBe(1);
    expect(window.turbine('WT-04')).toMatchObject({ cause: 'stopped', causeText: 'in maintenance' });
  });

  it('keeps naming a limit that ended a minute ago, as long as it accounts for most of the gap', () => {
    const window = new PerformanceWindow();
    feed(window, 'WT-07', 40, () => [14, RATED * 0.3, 'CURTAILED']);
    feed(window, 'WT-07', 12, () => [14, RATED, 'RUNNING'], 5, 200);
    expect(window.turbine('WT-07')).toMatchObject({ cause: 'limit', causeText: 'limited by a command' });
  });

  it('counts no loss when the wind is outside the range the turbine runs in', () => {
    const window = new PerformanceWindow();
    feed(window, 'WT-01', 20, () => [SITE.turbineModel.cutInWindSpeed + 0.4, -12, 'IDLE']);
    feed(window, 'WT-02', 20, () => [22, -12, 'STOPPED_HIGH_WIND']);
    for (const id of ['WT-01', 'WT-02']) expect(window.turbine(id)).toMatchObject({ possibleKw: 0, actualKw: 0, gapKw: 0, cause: 'none' });
  });

  it('uses the air density of the met mast, and the standard one when there is no observation', () => {
    const thin = new PerformanceWindow();
    const none = new PerformanceWindow();
    thin.add(answer([reading('WT-01', 0, 8, 0)], 1.11));
    none.add(answer([reading('WT-01', 0, 8, 0)], null));
    expect(thin.turbine('WT-01')?.possibleKw).toBeCloseTo(possiblePower(8, 1.11), 6);
    expect(none.turbine('WT-01')?.possibleKw).toBeCloseTo(possiblePower(8), 6);
  });
});

describe('the site', () => {
  it('adds the gaps turbine by turbine and names the largest', () => {
    const window = new PerformanceWindow();
    for (let i = 0; i < 20; i += 1) {
      window.add(
        answer([
          reading('WT-01', i * 5, 9, possiblePower(9) * 1.03), // a little above its curve
          reading('WT-05', i * 5, 9, possiblePower(9) * 0.95),
          reading('WT-07', i * 5, 9, possiblePower(9) * 0.3, 'CURTAILED'),
        ])
      );
    }
    const site = window.site();
    expect(site?.settled).toBe(true);
    expect(site?.possibleKw).toBeCloseTo(3 * possiblePower(9), 6);
    expect(site?.actualKw).toBeCloseTo(possiblePower(9) * (1.03 + 0.95 + 0.3), 6);
    // WT-01 does not pay for the two others
    expect(site?.gapKw).toBeCloseTo(possiblePower(9) * (0.05 + 0.7), 6);
    expect(site?.gapShare).toBeCloseTo((0.05 + 0.7) / 3, 6);
    expect(site?.usdPerHour).toBeCloseTo((site!.gapKw / 1000) * PRICE, 9);
    expect(site?.largest?.id).toBe('WT-07');
    expect(site?.turbines.map((p) => p.id)).toEqual(['WT-01', 'WT-05', 'WT-07']);
  });

  it('is not settled until every turbine that reports is', () => {
    const window = new PerformanceWindow();
    feed(window, 'WT-01', 20, () => [9, possiblePower(9)]);
    window.add(answer([reading('WT-02', 95, 9, possiblePower(9))]));
    expect(window.site()).toMatchObject({ settled: false, largest: null });
  });

  it('gives no figure from readings that come every few minutes, as on the Lakehouse route', () => {
    const window = new PerformanceWindow();
    feed(window, 'WT-01', 12, () => [9, possiblePower(9) * 0.5], 240);
    expect(window.turbine('WT-01')).toMatchObject({ settled: false, readings: 2 });
    expect(window.site()?.settled).toBe(false);
  });
});

describe('the simulation built into the page', () => {
  it('shows the two turbines that convert the wind worse, and then a limit in dollars', async () => {
    // A time of day with wind enough for a limit of 30 percent to hold a turbine back.
    let now = START;
    for (;;) {
      const state = await createSampleProvider(() => now).getLiveState();
      if (state.turbines.find((t) => t.id === 'WT-03')!.activePower > RATED * 0.6) break;
      now += 600_000;
      expect(now - START).toBeLessThan(86_400_000);
    }
    const provider = createSampleProvider(() => now);
    const window = new PerformanceWindow();
    const run = async (seconds: number) => {
      for (let s = 0; s < seconds; s += 5) {
        now += 5000;
        window.add(await provider.getLiveState());
      }
    };
    await run(180);
    const site = window.site()!;
    expect(site.settled).toBe(true);
    expect((await provider.getLiveState()).weather?.airDensity).toBe(SAMPLE_AIR_DENSITY);
    expect(SAMPLE_AIR_DENSITY).toBe(STANDARD_AIR_DENSITY);
    const below = site.turbines.filter((p) => p.cause === 'curve').map((p) => p.id);
    expect(below).toEqual(['WT-05', 'WT-09']);
    for (const id of below) {
      const share = window.turbine(id)!.gapShare;
      expect(share).toBeGreaterThan(0.03);
      expect(share).toBeLessThan(0.07);
    }
    expect(site.gapShare).toBeLessThan(0.02);

    provider.limitTurbine?.('WT-03');
    await run(240);
    const limited = window.turbine('WT-03')!;
    expect(limited).toMatchObject({ cause: 'limit', causeText: 'limited by a command' });
    expect(limited.usdPerHour).toBeGreaterThan(5);
    expect(window.site()!.largest?.id).toBe('WT-03');
  });
});
