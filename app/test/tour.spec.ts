import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import { PARTS } from '../overlay/packages/frontend/src/twin/data/components';
import type { Alarm, LiveState, TurbineLive, TurbineState } from '../overlay/packages/frontend/src/twin/data/contract';
import { compass, siteFigures } from '../overlay/packages/frontend/src/twin/data/figures';
import { PerformanceWindow, type SitePerformance, dollars } from '../overlay/packages/frontend/src/twin/data/performance';
import { createSampleProvider } from '../overlay/packages/frontend/src/twin/data/sampleProvider';
import { EARLY_VIBRATION, SITE } from '../overlay/packages/frontend/src/twin/data/site';
import { LETTERS_A_SECOND, type TourStop, stepAfter, tourKey, tourRequested, tourStops, tourSubject } from '../overlay/packages/frontend/src/twin/data/tour';

const here = new URL('.', import.meta.url).pathname;
const twin = `${here}../overlay/packages/frontend/src/twin/`;
const start = Date.UTC(2026, 10, 21, 18, 0, 0);

/** A CSV file of the reference data as objects. Cells in double quotes may hold commas. */
function readCsv(file: string): Record<string, string>[] {
  const cells = (line: string): string[] => [...line.matchAll(/("([^"]*)"|[^,]*)(,|$)/g)].slice(0, -1).map((m) => m[2] ?? m[1]);
  const lines = readFileSync(`${here}../../data/reference/${file}`, 'utf8').trim().split(/\r?\n/);
  const columns = cells(lines[0]);
  return lines.slice(1).map((line) => Object.fromEntries(cells(line).map((cell, i) => [columns[i], cell])));
}

/** The sample site at a moment, as Fabric would have answered: twelve turbines running, no alarm. */
async function site(seconds = 0): Promise<LiveState> {
  const state = await createSampleProvider(() => start + seconds * 1000).getLiveState();
  return { ...state, source: 'fabric', route: 'eventhouse' };
}

/** The same site with every gearbox well below its early warning, so that only what a test sets stands out. */
async function quiet(): Promise<LiveState> {
  const state = await site();
  return { ...state, turbines: state.turbines.map((t) => ({ ...t, gearboxVibration: 2.0, gearboxOilTemp: 60, yawError: 1 })) };
}

const change = (state: LiveState, id: string, over: Partial<TurbineLive>): LiveState => ({ ...state, turbines: state.turbines.map((t) => (t.id === id ? { ...t, ...over } : t)) });

const alarm = (turbineId: string, over: Partial<Alarm> = {}): Alarm => ({
  id: `${turbineId}-${over.code ?? 'X'}`, turbineId, code: 'X', severity: 'warning', component: 'gearbox', description: 'Gearbox vibration high', raisedAt: new Date(start).toISOString(),
  value: null, threshold: null, unit: '', sopId: '', ...over,
});

const stopOf = (stops: TourStop[], key: TourStop['key']): TourStop => stops.find((s) => s.key === key) as TourStop;

/** Possible power settled at a gap: enough for the caption, which reads these fields only. */
const settled = (gapShare: number, usd: number): SitePerformance => ({ possibleKw: 20000, actualKw: 20000 * (1 - gapShare), gapKw: 20000 * gapShare, gapShare, usdPerHour: usd, settled: true, turbines: [], largest: null });

describe('the turbine a tour visits', () => {
  it('is the one that delivers the most when nothing is wrong, and the tour says so', async () => {
    const state = await quiet();
    const top = [...state.turbines].sort((a, b) => b.activePower - a.activePower)[0];
    const subject = tourSubject(state);
    expect(subject.turbineId).toBe(top.id);
    expect(subject.why).toBe('it delivers the most at the moment');
    expect(subject.part).toBe('GBX');
  });

  it('is rather one that is held down, rather one past the early warning, rather one with an alarm, and first of all one with a gearbox alarm', async () => {
    let state = await quiet();
    state = change(state, 'WT-09', { state: 'CURTAILED' });
    expect(tourSubject(state)).toMatchObject({ turbineId: 'WT-09', why: 'a command limits it' });
    state = change(state, 'WT-10', { state: 'DERATED' });
    expect(tourSubject(state).turbineId).toBe('WT-09'); // of two that are held down, the first of the site
    state = change(state, 'WT-04', { gearboxVibration: EARLY_VIBRATION + 0.5 });
    expect(tourSubject(state)).toMatchObject({ turbineId: 'WT-04', why: 'its gearbox is past the early warning', part: 'GBX' });
    state = { ...state, alarms: [alarm('WT-11', { code: 'GEN-WIND-TEMP-HIGH', component: 'generator' })] };
    expect(tourSubject(state)).toMatchObject({ turbineId: 'WT-11', why: 'its controller has an alarm', part: 'GEN' });
    state = { ...state, alarms: [...state.alarms, alarm('WT-12', { code: 'GBX-VIB-HIGH' })] };
    expect(tourSubject(state)).toMatchObject({ turbineId: 'WT-12', why: 'its controller has an alarm on the gearbox', part: 'GBX' });
    state = { ...state, alarms: [...state.alarms, alarm('WT-02', { code: 'GBX-OIL-TEMP-HIGH' })] };
    expect(tourSubject(state).turbineId).toBe('WT-02'); // of two with a gearbox alarm, the first of the site
  });

  it('is a turbine a fault has stopped before one that only runs warm', async () => {
    let state = await quiet();
    state = change(state, 'WT-04', { gearboxVibration: EARLY_VIBRATION + 0.5 });
    state = change(state, 'WT-08', { state: 'FAULT', activePower: 0 });
    expect(tourSubject(state)).toMatchObject({ turbineId: 'WT-08', why: 'a fault has stopped it' });
  });

  it('takes a note of the controller for what it is: a limit by a command is no alarm', async () => {
    let state = await quiet();
    state = change(state, 'WT-06', { gearboxVibration: EARLY_VIBRATION + 0.2 });
    state = change(state, 'WT-09', { state: 'CURTAILED' });
    state = { ...state, alarms: [alarm('WT-09', { code: 'POWER-CURTAILED', severity: 'info', component: 'controller' })] };
    expect(tourSubject(state).turbineId).toBe('WT-06');
  });

  it('points at the component in the worst condition, and at the gearbox when that is one of them', async () => {
    let state = await quiet();
    const top = [...state.turbines].sort((a, b) => b.activePower - a.activePower)[0].id;
    state = change(state, top, { yawError: 9 });
    expect(tourSubject(state)).toMatchObject({ turbineId: top, part: 'YAW' });
    state = change(state, top, { yawError: 9, gearboxVibration: EARLY_VIBRATION + 0.3 });
    expect(tourSubject(state)).toMatchObject({ turbineId: top, part: 'GBX' });
    state = { ...state, alarms: [alarm(top, { code: 'HYD-PRESS-LOW', component: 'hydraulic system' })] };
    expect(tourSubject(state)).toMatchObject({ turbineId: top, part: 'HYD' });
  });

  it('goes to the turbine with the gearbox fault when the sample site has one', async () => {
    let now = start;
    const provider = createSampleProvider(() => now);
    provider.injectFault?.('WT-07');
    now = start + 108_000; // the fault at its height
    const state = await provider.getLiveState();
    expect(state.alarms.some((a) => a.turbineId === 'WT-07' && a.component.startsWith('gearbox'))).toBe(true);
    expect(tourSubject(state)).toEqual({ turbineId: 'WT-07', part: 'GBX', why: 'its controller has an alarm on the gearbox' });
    const part = tourStops(tourSubject(state), state, null).find((s) => s.key === 'part')!;
    expect(part.text).toMatch(/The controller has an alarm on it: GBX-[A-Z-]+/);
  });

  it('is the first of the site when none has reported, and never one the site does not have', async () => {
    expect(tourSubject(null)).toMatchObject({ turbineId: 'WT-01', part: 'GBX' });
    const state = await quiet();
    expect(tourSubject({ ...state, turbines: [] }).why).toContain('no turbine has reported');
    const stranger = { ...state.turbines[0], id: 'WT-99', activePower: 99999 };
    expect(tourSubject({ ...state, turbines: [stranger, ...state.turbines] }).turbineId).not.toBe('WT-99');
  });
});

describe('the stops of a tour', () => {
  it('are the same route whatever the values are: the site, one turbine, its inside, one part, and the site again', async () => {
    const state = change(await quiet(), 'WT-04', { gearboxVibration: EARLY_VIBRATION + 0.5 });
    for (const [live, performance] of [[state, null], [null, null], [{ ...state, route: 'lakehouse' as const, commands: null }, settled(0.08, 96)]] as const) {
      const subject = tourSubject(live);
      const stops = tourStops(subject, live, performance);
      expect(stops.map((s) => s.key)).toEqual(['site', 'figures', 'markers', 'turbine', 'inside', 'part', 'alarms', 'chat', 'end']);
      expect(stops.map((s) => s.view.kind)).toEqual(['site', 'site', 'site', 'turbine', 'opened', 'opened', 'site', 'site', 'site']);
      expect(stops.map((s) => s.focus)).toEqual([null, 'top', 'fleet', 'turbine', null, 'turbine', 'alarms', 'chat', null]);
      expect(stopOf(stops, 'turbine').view).toEqual({ kind: 'turbine', turbineId: subject.turbineId });
      expect(stopOf(stops, 'inside').view).toEqual({ kind: 'opened', turbineId: subject.turbineId, part: null });
      expect(stopOf(stops, 'part').view).toEqual({ kind: 'opened', turbineId: subject.turbineId, part: subject.part });
      const total = stops.reduce((sum, s) => sum + s.seconds, 0);
      expect(total).toBeGreaterThan(90);
      expect(total).toBeLessThan(130);
    }
  });

  it('keep the time of each stop fixed, so that a figure that changes cannot start a stop again', async () => {
    const a = tourStops(tourSubject(await site()), await site(), null, false, 'USGS 3D Elevation Program (3DEP)').map((s) => s.seconds);
    const later = await site(7200);
    const b = tourStops(tourSubject(later), later, settled(0.2, 400), true).map((s) => s.seconds);
    expect(b).toEqual(a);
  });

  it('say where the values come from, each way they can come', async () => {
    const state = await quiet();
    const first = (live: LiveState | null): string => tourStops(tourSubject(live), live, null)[0].text;
    expect(first(state)).toContain(`${SITE.turbines.length} turbines of ${(SITE.turbineModel.ratedPowerKw / 1000).toFixed(1)} MW`);
    expect(first(state)).toContain(`${SITE.site.capacityMw.toFixed(1)} MW in all`);
    expect(first(state)).toContain('read from the Eventhouse every five seconds');
    expect(first({ ...state, route: 'lakehouse' })).toContain('copies of the tables in the Lakehouse, which are minutes behind');
    expect(first({ ...state, source: 'sample', route: 'sample' })).toContain('sample values');
    expect(first({ ...state, source: 'sample', route: 'sample' })).not.toContain('Eventhouse');
    expect(first(null)).toContain('No values have arrived yet');
    // On the ground of a real place the caption says whose heights they are, and that the wind farm is not real.
    const real = tourStops(tourSubject(state), state, null, false, 'USGS 3D Elevation Program (3DEP)')[0].text;
    expect(real).toContain('an invented wind farm on real ground, with the heights of the USGS 3D Elevation Program (3DEP)');
    expect(real).not.toContain('one ridge');
    expect(real).toContain('read from the Eventhouse every five seconds');
    expect(tourStops(tourSubject(state), state, null, false, null)[0].text).toContain('on one ridge');
    expect(tourStops(tourSubject(state), state, null)[0].title).toBe(SITE.site.name);
  });

  it('say the figures of the top bar, to the digit', async () => {
    const state = change(await quiet(), 'WT-03', { state: 'FAULT', activePower: 0 });
    const figures = siteFigures(state);
    const text = (live: LiveState | null, performance: SitePerformance | null): string => stopOf(tourStops(tourSubject(live), live, performance), 'figures').text;
    expect(figures.producing).toBe(11);
    expect(text(state, null)).toContain(`Now ${figures.powerMw.toFixed(1)} MW from 11 of 12 turbines`);
    expect(text(state, null)).toContain(`in a wind of ${figures.wind!.windSpeed.toFixed(1)} m/s from the ${compass(figures.wind!.windDirection)}`);
    expect(text(state, null)).toContain('it shows after a minute of readings');
    expect(text({ ...state, route: 'lakehouse' }, null)).toContain('it needs the live route');
    expect(text(state, settled(0.083, 1234))).toContain('8.3% is below possible');
    expect(text(state, settled(0.083, 1234))).toContain(`worth ${dollars(1234)} an hour`);
    expect(text(state, settled(0.001, 2))).toContain('Nothing is below possible');
    // Figures that are there and not yet settled, in the first minute of a page, are not said.
    const early = { ...settled(0.4, 900), settled: false };
    expect(text(state, early)).toContain('it shows after a minute of readings');
    expect(text(state, early)).not.toMatch(/40\.0%|\$900/);
    expect(text({ ...state, turbines: [] }, null)).toContain('No turbine has reported');
    expect(text(null, null)).toContain('No turbine has reported');
    // Without the met mast the wind is the average over the turbines, as in the bar.
    const noMast = { ...state, weather: null };
    expect(text(noMast, null)).toContain(`in a wind of ${siteFigures(noMast).wind!.windSpeed.toFixed(1)} m/s`);
  });

  it('say the figures the page worked out, with possible power from the readings it kept', async () => {
    const readings = new PerformanceWindow();
    let state = await site();
    for (let s = 0; s <= 120; s += 5) {
      state = await site(s);
      readings.add(state);
    }
    const performance = readings.site();
    if (!performance) throw new Error('the readings gave no figures');
    expect(performance.settled).toBe(true);
    const text = stopOf(tourStops(tourSubject(state), state, performance), 'figures').text;
    expect(text).toMatch(performance.gapShare < 0.005 ? /Nothing is below possible/ : new RegExp(`${(performance.gapShare * 100).toFixed(1).replace('.', '\\.')}% is below possible`));
  });

  it('name what the markers say, turbine by turbine', async () => {
    let state = await quiet();
    const text = (live: LiveState | null): string => stopOf(tourStops(tourSubject(live), live, null), 'markers').text;
    expect(text(state)).toContain('Now all 12 run freely.');
    state = change(state, 'WT-03', { state: 'FAULT', activePower: 0 });
    state = { ...state, alarms: [alarm('WT-03', { code: 'GBX-VIB-CRIT', severity: 'critical' })] };
    state = change(state, 'WT-07', { gearboxVibration: EARLY_VIBRATION + 0.4 });
    expect(text(state)).toContain('Now: WT-03 fault, gearbox alarm; WT-07 gearbox early warning.');
    state = change(state, 'WT-09', { state: 'CURTAILED' });
    state = change(state, 'WT-11', { state: 'STOPPED_HIGH_WIND' as TurbineState, activePower: 0 });
    expect(text(state)).toContain('Now: WT-03 fault, gearbox alarm; WT-07 gearbox early warning; WT-09 limited; and 1 more.');
    // A turbine that has not reported is grey on the screen and "no data" in the caption.
    expect(text({ ...state, alarms: [], turbines: state.turbines.filter((t) => t.id === 'WT-01') })).toContain('WT-02 no data');
    expect(text(null)).toContain('every marker is grey');
  });

  it('say of the visited turbine why it was chosen and what it does', async () => {
    let state = change(await quiet(), 'WT-09', { state: 'CURTAILED', activePower: 1260, windSpeed: 11.2 });
    let stops = tourStops(tourSubject(state), state, null);
    expect(stopOf(stops, 'turbine').title).toBe('WT-09');
    expect(stopOf(stops, 'turbine').text).toContain('The tour stops here because a command limits it. It is limited by a command, at 1.26 MW in a wind of 11.2 m/s.');
    expect(stopOf(stops, 'inside').title).toBe('WT-09, taken apart');
    expect(stopOf(stops, 'inside').text).toContain(`${PARTS.length} components`);
    state = change(state, 'WT-09', { state: 'FAULT', activePower: 0 });
    stops = tourStops(tourSubject(state), state, null);
    expect(stopOf(stops, 'turbine').text).toContain('because a fault has stopped it. It is stopped by a fault, at 0.00 MW');
    // The values can stop arriving while the tour stands at the turbine.
    expect(stopOf(tourStops(tourSubject(state), { ...state, turbines: [] }, null), 'turbine').text).toContain('It has sent no values');
  });

  it('give the part its numbers from the reference data, and the spare parts of its kind', async () => {
    const components = readCsv('components.csv');
    const spares = readCsv('spare_parts.csv');
    const state = change(await quiet(), 'WT-07', { gearboxVibration: 4.6, gearboxOilTemp: 74 });
    const stops = tourStops(tourSubject(state), state, null);
    const row = components.find((c) => c.turbineId === 'WT-07' && c.componentCode === 'GBX')!;
    const stop = stopOf(stops, 'part');
    expect(stop.title).toBe('Gearbox of WT-07');
    expect(stop.text).toContain(`${row.manufacturer} ${row.model}, serial number ${row.serialNumber}.`);
    expect(stop.text).toContain('Now 4.6 mm/s and oil 74 °C.');
    expect(stop.text).toContain('A value is past its early warning.');
    const mine = spares.filter((s) => s.componentCode === 'GBX');
    const missing = mine.filter((s) => s.quantityOnHand === '0');
    expect(missing.length).toBeGreaterThan(0);
    expect(stop.text).toContain(`The stores list ${mine.length} spare parts for it; ${missing[0].partId} is not on hand and takes ${missing[0].leadTimeDays} days.`);

    // An alarm names its code; a kind of part with everything on hand says so; one the stores have nothing for says that.
    const alarmed = { ...state, alarms: [alarm('WT-07', { code: 'GBX-VIB-HIGH' })] };
    expect(stopOf(tourStops(tourSubject(alarmed), alarmed, null), 'part').text).toContain('The controller has an alarm on it: GBX-VIB-HIGH.');
    const generator = { ...(await quiet()), alarms: [alarm('WT-05', { code: 'GEN-WIND-TEMP-HIGH', component: 'generator' })] };
    const gen = spares.filter((s) => s.componentCode === 'GEN');
    expect(gen.every((s) => s.quantityOnHand !== '0')).toBe(true);
    expect(stopOf(tourStops(tourSubject(generator), generator, null), 'part').text).toContain(`The stores list ${gen.length} spare parts for it, all on hand.`);
    const tower = { ...(await quiet()), alarms: [alarm('WT-05', { code: 'TWR-VIB-HIGH', component: 'tower' })] };
    expect(spares.some((s) => s.componentCode === 'TWR')).toBe(false);
    expect(stopOf(tourStops(tourSubject(tower), tower, null), 'part').text).toContain('The stores list no spare part for it.');
  });

  it('tell of the alarms and the commands what the panel at the lower left shows', async () => {
    const state = await quiet();
    const text = (live: LiveState): string => stopOf(tourStops(tourSubject(live), live, null), 'alarms').text;
    expect(text({ ...state, commands: [] })).toContain('No alarm is active');
    expect(text({ ...state, commands: [] })).toContain('none in the last 24 hours.');
    const two = { ...state, commands: [], alarms: [alarm('WT-03', { code: 'A' }), alarm('WT-03', { code: 'B' }), alarm('WT-07', { code: 'C' }), alarm('WT-09', { code: 'POWER-CURTAILED', severity: 'info' })] };
    expect(text(two)).toContain('3 alarms are active, on WT-03 and WT-07.');
    expect(text({ ...state, commands: [], alarms: [alarm('WT-03')] })).toContain('1 alarm is active, on WT-03.');
    expect(text({ ...state, commands: null })).toContain('This deployment has no command log');
    expect(text({ ...state, route: 'lakehouse', commands: null })).toContain('The command log is read on the live route only.');

    // A limit as the operations agent sets one: the sample site logs it as the edge would.
    let now = start;
    const provider = createSampleProvider(() => now);
    provider.limitTurbine?.('WT-03');
    now += 40_000;
    const limited = await provider.getLiveState();
    expect(limited.commands?.length).toBeGreaterThan(0);
    expect(text(limited)).toContain('1 command in the last 24 hours, 1 limit in force.');
  });

  it('say of the chat what is behind it, and that the tour asks nothing', async () => {
    const state = await quiet();
    const text = (live: LiveState): string => stopOf(tourStops(tourSubject(live), live, null), 'chat').text;
    expect(text(state)).toContain('Fabric data agent');
    expect(text(state)).toContain('The tour asks nothing');
    expect(text({ ...state, source: 'sample', route: 'sample' })).toContain('no agent is connected');
    expect(text({ ...state, source: 'sample', route: 'sample' })).toContain('The tour asks nothing');
  });

  it('say at the end that the tour begins again, when it does', async () => {
    const state = await quiet();
    const subject = tourSubject(state);
    expect(stopOf(tourStops(subject, state, null, true), 'end').text).toContain('starts again');
    expect(stopOf(tourStops(subject, state, null, false), 'end').text).not.toContain('starts again');
  });

  it('never say more than can be read in the time of the stop, on any day of the sample site', async () => {
    const lengths: number[] = [];
    let now = start;
    const provider = createSampleProvider(() => now);
    // A day in steps of twenty minutes, and the minutes of a gearbox fault and of a limit by command in steps of twenty seconds.
    const moments = [...Array.from({ length: 73 }, (_, i) => i * 1200), ...Array.from({ length: 30 }, (_, i) => 3600 + 20 + i * 20), ...Array.from({ length: 12 }, (_, i) => 18000 + 20 + i * 20)].sort((a, b) => a - b);
    let alarmsSeen = 0;
    for (const second of moments) {
      const minute = second / 60;
      now = start + second * 1000;
      if (second === 3600) provider.injectFault?.('WT-07');
      if (second === 18000) provider.limitTurbine?.('WT-03');
      const sample = await provider.getLiveState();
      alarmsSeen = Math.max(alarmsSeen, sample.alarms.length);
      // The longest things a caption can have to say: several turbines that are not running freely, and many alarms.
      const busy: LiveState = {
        ...change(change(change(change(sample, 'WT-11', { state: 'STOPPED_HIGH_WIND' }), 'WT-10', { state: 'MAINTENANCE' }), 'WT-02', { state: 'DERATED' }), 'WT-01', { state: 'CURTAILED' }),
        alarms: [...sample.alarms, alarm('WT-10', { code: 'GBX-OIL-TEMP-CRIT', severity: 'critical' }), alarm('WT-11', { code: 'GEN-WIND-TEMP-HIGH', component: 'generator' }), alarm('WT-12', { code: 'YAW-BRAKE-WEAR', component: 'yaw system' })],
      };
      for (const live of [sample, { ...sample, source: 'fabric' as const, route: 'eventhouse' as const }, { ...sample, source: 'fabric' as const, route: 'lakehouse' as const, commands: null }, busy]) {
        for (const performance of [null, settled(0.123, 123456)]) {
          for (const stop of [...tourStops(tourSubject(live), live, performance, true, null), ...tourStops(tourSubject(live), live, performance, true, 'USGS 3D Elevation Program (3DEP)')]) {
            expect(stop.text.length, `${stop.key} at minute ${minute}: ${stop.text}`).toBeLessThanOrEqual(stop.seconds * LETTERS_A_SECOND);
            expect(stop.text, stop.key).not.toMatch(/undefined|NaN|null| {2}|\.\.|,\./);
            expect(stop.text.trim(), stop.key).toBe(stop.text);
            expect(stop.title.length, stop.key).toBeGreaterThan(3);
            lengths.push(stop.text.length);
          }
        }
      }
    }
    expect(Math.max(...lengths)).toBeGreaterThan(200); // the check above looked at captions of a real length
    expect(alarmsSeen).toBeGreaterThanOrEqual(3); // and at the fault at its height
  });
});

describe('the way through a tour', () => {
  it('goes on to the next stop, ends after the last, and begins again when it repeats', () => {
    expect(stepAfter(0, 9, false)).toBe(1);
    expect(stepAfter(7, 9, false)).toBe(8);
    expect(stepAfter(8, 9, false)).toBeNull();
    expect(stepAfter(8, 9, true)).toBe(0);
    expect(stepAfter(3, 9, true)).toBe(4);
  });

  it('takes the keys of a clicker, and none while somebody types', () => {
    const free = { typing: false, onControl: false, modified: false };
    expect(tourKey('ArrowRight', free)).toBe('next');
    expect(tourKey('PageDown', free)).toBe('next');
    expect(tourKey('ArrowLeft', free)).toBe('back');
    expect(tourKey('PageUp', free)).toBe('back');
    expect(tourKey(' ', free)).toBe('pause');
    expect(tourKey('Escape', free)).toBe('end');
    expect(tourKey('a', free)).toBeNull();
    expect(tourKey('Enter', free)).toBeNull();
    for (const key of ['ArrowRight', 'ArrowLeft', ' ', 'Escape', 'PageDown']) {
      expect(tourKey(key, { ...free, typing: true }), key).toBeNull(); // the chat's field keeps its keys
      expect(tourKey(key, { ...free, modified: true }), key).toBeNull(); // Alt and the left arrow is the browser's "back"
    }
    // On a button the space bar presses the button; taken here too, it would act twice.
    expect(tourKey(' ', { ...free, onControl: true })).toBeNull();
    expect(tourKey('ArrowRight', { ...free, onControl: true })).toBe('next');
    expect(tourKey('Escape', { ...free, onControl: true })).toBe('end');
  });

  it('reads ?tour and ?tour=loop from the address', () => {
    expect(tourRequested('')).toBeNull();
    expect(tourRequested('?sample')).toBeNull();
    expect(tourRequested('?tour')).toBe('once');
    expect(tourRequested('?sample&tour=1')).toBe('once');
    expect(tourRequested('?tour=loop')).toBe('loop');
    expect(tourRequested('?tour=0')).toBeNull();
    expect(tourRequested('?tour=false')).toBeNull();
  });
});

describe('what a tour may do', () => {
  /** The part of the page's code that runs the tour. */
  const tourCode = (): string => {
    const page = readFileSync(`${twin}TwinApp.tsx`, 'utf8');
    const from = page.indexOf('// ---------------------------------------------------------------- the guided tour');
    const to = page.indexOf('/** A selection somebody made by hand');
    expect(from).toBeGreaterThan(0);
    expect(to).toBeGreaterThan(from);
    return page.slice(from, to);
  };

  it('asks the data agent nothing, starts no fault and sends no command', () => {
    for (const source of [readFileSync(`${twin}data/tour.ts`, 'utf8').replace(/\/\*\*[\s\S]*?\*\//g, ''), readFileSync(`${twin}ui/TourBar.tsx`, 'utf8'), tourCode()]) {
      expect(source).not.toMatch(/provider\b/);
      expect(source).not.toMatch(/\bask\(|setChatRequest|injectFault|limitTurbine|getTrend|fetch\(/);
    }
    // In the whole page a question is sent from one place, which a tour never reaches: it waits when somebody asks.
    const page = readFileSync(`${twin}TwinApp.tsx`, 'utf8');
    expect(page.match(/setChatRequest\(/g)).toHaveLength(1);
    expect(page).toMatch(/const ask = \(question: string\) => \{\s*pauseTour\(\);/);
  });

  it('waits when somebody takes the camera, a turbine or a panel', () => {
    const page = readFileSync(`${twin}TwinApp.tsx`, 'utf8');
    expect(page).toContain('onSelect={choose}');
    expect(page).not.toMatch(/onSelect=\{select\}/);
    expect(page).toContain('onTouch={pauseTour}');
    expect(page).toMatch(/onExplode=\{\(open\) => \{\s*pauseTour\(\);/);
    expect(page).toMatch(/onToggle=\{\(\) => \{\s*pauseTour\(\);/);
    expect(page).toContain('onClose={() => choose(null)}');
    const engine = readFileSync(`${twin}scene/SceneEngine.ts`, 'utf8');
    expect(engine).toMatch(/addEventListener\('start', \(\) => \{\s*this\.flight = undefined;\s*this\.callbacks\.onTouch\?\.\(\);/);
  });

  it('shows a stop by selecting and opening what a visitor would, and sends the camera after the selection', () => {
    const code = tourCode();
    expect(code).toMatch(/setSelected\(view\.kind === 'site' \? null : view\.turbineId\)/);
    expect(code).toMatch(/setOpened\(view\.kind === 'opened' \? view\.turbineId : null\)/);
    expect(code).toMatch(/setChatOpen\(stop\.focus === 'chat'\)/);
    // In the scene's wrapper the camera is the last effect: by then the engine has the selection of this render.
    const view = readFileSync(`${twin}TwinView.tsx`, 'utf8');
    const order = ['engineRef.current?.select(selected)', 'engineRef.current?.setExploded(', 'engineRef.current?.highlightPart(hotPart)', 'engineRef.current?.flyToView()'].map((call) => view.indexOf(call));
    expect(order.every((at) => at > 0)).toBe(true);
    expect([...order].sort((a, b) => a - b)).toEqual(order);
  });
});
