import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import type { LiveState } from '../overlay/packages/frontend/src/twin/data/contract';
import { sampleRequested } from '../overlay/packages/frontend/src/twin/data/provider';
import { SAMPLE_ALARMS, createSampleProvider } from '../overlay/packages/frontend/src/twin/data/sampleProvider';
import { compass, siteFigures } from '../overlay/packages/frontend/src/twin/data/figures';
import { ALARM_OIL_TEMP, ALARM_VIBRATION, EARLY_OIL_TEMP, SITE, gearboxWatch, groundAt, installedPart, partNumber, powerCurve, spareStock, sparesFor, sparesSummary } from '../overlay/packages/frontend/src/twin/data/site';
import { PARTS, gearboxCondition } from '../overlay/packages/frontend/src/twin/data/components';
import { VERTICAL_SCALE, elevationAt, heightAt } from '../overlay/packages/frontend/src/twin/scene/terrain';
import { downwind, yawFor } from '../overlay/packages/frontend/src/twin/scene/turbine';

const here = new URL('.', import.meta.url).pathname;

/** A CSV file as objects. Cells in double quotes may hold commas. */
function readCsv(file: string): Record<string, string>[] {
  const cells = (line: string): string[] => [...line.matchAll(/("([^"]*)"|[^,]*)(,|$)/g)].slice(0, -1).map((m) => m[2] ?? m[1]);
  const lines = readFileSync(file, 'utf8').trim().split(/\r?\n/);
  const columns = cells(lines[0]);
  return lines.slice(1).map((line) => Object.fromEntries(cells(line).map((cell, i) => [columns[i], cell])));
}

describe('the contract', () => {
  it('is the same file in the frontend and in the functions', () => {
    const frontend = readFileSync(`${here}../overlay/packages/frontend/src/twin/data/contract.ts`, 'utf8');
    const functions = readFileSync(`${here}../overlay/packages/functions/src/contract.ts`, 'utf8');
    expect(frontend).toBe(functions);
    expect(frontend).not.toMatch(/^import /m);
  });
});

describe('the site data', () => {
  it('holds twelve turbines of the model, three places and the roads', () => {
    expect(SITE.turbines.map((t) => t.id)).toEqual(Array.from({ length: 12 }, (_, i) => `WT-${String(i + 1).padStart(2, '0')}`));
    expect(SITE.infrastructure.map((p) => p.type).sort()).toEqual(['Building', 'MetMast', 'Substation']);
    expect(SITE.roads.length).toBeGreaterThan(10);
    expect(SITE.turbineModel.ratedPowerKw * SITE.turbines.length).toBeCloseTo(SITE.site.capacityMw * 1000, 0);
  });

  it('puts every turbine on the ground of the heightmap', () => {
    for (const t of SITE.turbines) expect(Math.abs(groundAt(t.x, t.y) - t.elevationM)).toBeLessThan(1);
  });

  it('has a power curve from cut-in to rated power', () => {
    const m = SITE.turbineModel;
    expect(powerCurve(m.cutInWindSpeed - 0.1)).toBe(0);
    expect(powerCurve(m.ratedWindSpeed)).toBe(m.ratedPowerKw);
    expect(powerCurve(m.cutOutWindSpeed)).toBe(0);
    expect(powerCurve(8)).toBeGreaterThan(powerCurve(7));
  });

  it('marks the gearbox from the early warning of the operations agent on, and never calls a reading an alarm', () => {
    expect(gearboxWatch(2.0, 60)).toBe(0);
    expect(gearboxWatch(4.0, 60)).toBe(1);
    expect(gearboxWatch(2.0, 72)).toBe(1);
    // At and above the controller's limits the readings still say "watch": the controller decides on the alarm.
    expect(gearboxWatch(ALARM_VIBRATION, 60)).toBe(1);
    expect(gearboxWatch(5.94, 60)).toBe(1); // the highest single reading of a fault of severity 0.2 in the simulator
    expect(gearboxWatch(2.0, ALARM_OIL_TEMP)).toBe(1);
  });
});

describe('the parts of a turbine', () => {
  const components = readCsv(`${here}../../data/reference/components.csv`);
  const spares = readCsv(`${here}../../data/reference/spare_parts.csv`);

  it('are those of the reference data: every component of every turbine, with its maker, part number and serial number', () => {
    expect(components.length).toBe(SITE.turbines.length * PARTS.length);
    for (const row of components) {
      expect(installedPart(row.turbineId, row.componentCode), row.componentId).toEqual({ maker: row.manufacturer, model: row.model, serial: row.serialNumber });
    }
    for (const turbine of SITE.turbines) {
      expect(Object.keys(SITE.components[turbine.id]).sort(), turbine.id).toEqual(PARTS.map((p) => p.key).sort());
    }
    // A serial number names one component: two turbines never share one.
    expect(new Set(components.map((c) => c.serialNumber)).size).toBe(components.length);
  });

  it('carry on their label the part number and the serial number, and nothing for a part the data does not have', () => {
    const gearbox = components.find((c) => c.componentId === 'WT-07-GBX')!;
    expect(partNumber('WT-07', 'GBX')).toBe(`${gearbox.model} · S/N ${gearbox.serialNumber}`);
    expect(partNumber('WT-07', 'XYZ')).toBe('');
    expect(partNumber('WT-99', 'GBX')).toBe('');
    expect(installedPart('WT-99', 'GBX')).toBeNull();
    for (const turbine of SITE.turbines) for (const part of PARTS) expect(partNumber(turbine.id, part.key), `${turbine.id} ${part.key}`).toMatch(/^\S+ · S\/N [A-Z]{3}\d+$/);
  });

  it('have the spare parts of the stores by kind of component, with the stock and the time to get one', () => {
    expect(Object.values(SITE.spares).flat().length).toBe(spares.length);
    for (const row of spares) {
      const spare = sparesFor(row.componentCode).find((s) => s.id === row.partId);
      expect(spare, row.partId).toEqual({ id: row.partId, name: row.description, onHand: Number(row.quantityOnHand), leadDays: Number(row.leadTimeDays) });
    }
    // Every kind the stores list is a kind the turbines have; a kind they list nothing for has an empty list.
    for (const code of Object.keys(SITE.spares)) expect(PARTS.map((p) => p.key) as string[], code).toContain(code);
    expect(sparesFor('TWR')).toEqual([]);
    expect(sparesFor('XYZ')).toEqual([]);
  });

  it('say of a spare part what a planner asks first: is one there, and how long does one take', () => {
    expect(spareStock({ id: 'SP-GBX-FLT-10', name: 'Gearbox oil filter element 10 micron', onHand: 14, leadDays: 3 })).toBe('14 on hand · 3 d to get');
    expect(spareStock({ id: 'SP-GBX-UNIT', name: 'Gearbox, complete exchange unit', onHand: 0, leadDays: 140 })).toBe('none on hand · 140 d to get');
    const gearbox = sparesFor('GBX');
    const out = gearbox.filter((s) => s.onHand === 0).length;
    expect(out).toBeGreaterThan(0);
    expect(sparesSummary(gearbox)).toBe(`${gearbox.length} spare parts listed, ${out} not on hand`);
    expect(sparesSummary(sparesFor('GEN'))).toBe(`${sparesFor('GEN').length} spare parts listed, all on hand`);
    expect(sparesSummary([gearbox[0]])).toMatch(/^1 spare part listed/);
  });

  it('are shown where a turbine is opened: on the label of each component and in the list of the panel', () => {
    const twin = `${here}../overlay/packages/frontend/src/twin/`;
    const engine = readFileSync(`${twin}scene/SceneEngine.ts`, 'utf8');
    expect(engine).toContain('number.textContent = partNumber(turbineId, part.key);');
    const panels = readFileSync(`${twin}ui/panels.tsx`, 'utf8');
    expect(panels).toContain('installedPart(turbineId, c.key)');
    expect(panels).toContain('{installed.model} · S/N {installed.serial}');
    expect(panels).toContain('Made by {installed.maker}.');
    expect(panels).toContain('sparesSummary(spares)');
    expect(panels).toContain('{s.id} · {spareStock(s)}');
    // The label in the scene and the line in the panel write the numbers the same way.
    expect(partNumber('WT-07', 'GBX')).toBe(`${installedPart('WT-07', 'GBX')!.model} · S/N ${installedPart('WT-07', 'GBX')!.serial}`);
  });
});

describe('the figures of the site', () => {
  it('are the power, the turbines that deliver, the wind and the limits of one set of values', async () => {
    const state = await createSampleProvider(() => Date.UTC(2026, 10, 21, 18, 0, 0)).getLiveState();
    const figures = siteFigures(state);
    expect(figures.reporting).toBe(12);
    expect(figures.producing).toBe(state.turbines.filter((t) => t.activePower > 1).length);
    expect(figures.powerMw).toBeCloseTo(state.turbines.reduce((sum, t) => sum + t.activePower, 0) / 1000, 9);
    expect(figures.wind).toEqual(state.weather);
    expect(figures.limited).toBe(0);
    // Without the met mast: the average over the turbines. Without the command log: no count of limits, not a zero.
    const bare = siteFigures({ ...state, weather: null, commands: null });
    expect(bare.wind!.windSpeed).toBeCloseTo(state.turbines.reduce((sum, t) => sum + t.windSpeed, 0) / 12, 9);
    expect(bare.limited).toBeNull();
    expect(siteFigures(null)).toEqual({ producing: 0, powerMw: 0, wind: null, reporting: 0, limited: null });
    expect(siteFigures({ ...state, turbines: [], weather: null }).wind).toBeNull();
  });

  it('count a turbine once that several limits hold, and only limits that are in force', async () => {
    const state = await createSampleProvider(() => Date.UTC(2026, 10, 21, 18, 0, 0)).getLiveState();
    const command = (turbineId: string, status: string, name = 'curtail') => ({ requestId: `${turbineId}-${status}`, turbineId, command: name, status, at: '', requestedBy: '', origin: 'cloud' as const, limitKw: 1260, percent: 30, endsAt: '', confirmedAt: '', evidence: '', endedAt: '', endedBy: '', error: '' });
    const commands = [command('WT-03', 'in force'), { ...command('WT-03', 'in force'), requestId: 'again' }, command('WT-04', 'ended'), command('WT-05', 'in force', 'stop'), command('WT-06', 'in force')];
    expect(siteFigures({ ...state, commands }).limited).toBe(2);
  });

  it('name a direction by the point of the compass it is nearest to', () => {
    expect([0, 22.5, 45, 90, 180, 202.5, 270, 337.5, 360].map(compass)).toEqual(['N', 'NNE', 'NE', 'E', 'S', 'SSW', 'W', 'NNW', 'N']);
    expect(compass(-90)).toBe('W');
    expect(compass(11)).toBe('N');
    expect(compass(12)).toBe('NNE');
    expect(compass(725)).toBe('N');
  });
});

describe('the ground', () => {
  it('is level around a turbine and at the height of its base', () => {
    for (const t of SITE.turbines) {
      const base = heightAt(t.x, t.y);
      expect(base).toBeCloseTo((groundAt(t.x, t.y) - SITE.terrain.minElevationM) * VERTICAL_SCALE, 5);
      for (const [dx, dy] of [[25, 0], [0, -25], [-18, 18]]) expect(Math.abs(heightAt(t.x + dx, t.y + dy) - base)).toBeLessThan(0.01);
    }
  });

  it('joins the site to the country around it without a step', () => {
    const half = SITE.terrain.sizeM / 2;
    for (const y of [-2000, 0, 1500]) expect(Math.abs(elevationAt(half + 1, y) - elevationAt(half - 1, y))).toBeLessThan(1.5);
  });
});

describe('directions', () => {
  it('turns a nacelle to face the wind', () => {
    // A nacelle looks along +z of its group. Turned for wind from the north it must look north, which is -z.
    const facing = (deg: number) => ({ x: Math.sin(yawFor(deg)), z: Math.cos(yawFor(deg)) });
    expect(facing(0).z).toBeCloseTo(-1);
    expect(facing(90).x).toBeCloseTo(1);
    expect(facing(180).z).toBeCloseTo(1);
  });

  it('blows the streaks away from where the wind comes from', () => {
    expect(downwind(0).z).toBeCloseTo(1); // from the north, to the south
    expect(downwind(270).x).toBeCloseTo(1); // from the west, to the east
  });
});

describe('the sample data', () => {
  const start = Date.UTC(2026, 10, 21, 18, 0, 0);

  it('gives twelve running turbines with plausible values, the same for the same time', async () => {
    const a = await createSampleProvider(() => start).getLiveState();
    const b = await createSampleProvider(() => start).getLiveState();
    expect(a).toEqual(b);
    expect(a.source).toBe('sample');
    expect(a.turbines).toHaveLength(12);
    for (const t of a.turbines) {
      expect(t.activePower).toBeGreaterThanOrEqual(0);
      expect(t.activePower).toBeLessThanOrEqual(SITE.turbineModel.ratedPowerKw * 1.03);
      expect(t.rotorSpeed).toBeLessThanOrEqual(SITE.turbineModel.ratedRotorRpm);
      expect(t.gearboxVibration).toBeLessThan(ALARM_VIBRATION);
    }
    expect(a.alarms).toEqual([]);
  });

  it('shows the three standing conditions', async () => {
    const state = await createSampleProvider(() => start).getLiveState();
    const by = (id: string) => state.turbines.find((t) => t.id === id)!;
    expect(by('WT-05').yawError).toBeGreaterThan(6);
    expect(by('WT-07').gearboxVibration - by('WT-06').gearboxVibration).toBeGreaterThan(0.5);
    expect(Math.abs(by('WT-05').windDirection - by('WT-05').nacelleDirection)).toBeGreaterThan(6);
  });

  it('gives every signal the twin shows a value in the range of the edge simulator', async () => {
    const state = await createSampleProvider(() => start).getLiveState();
    for (const t of state.turbines) {
      expect(t.gearboxOilPressure).toBeGreaterThan(2.8);
      expect(t.gearboxOilPressure).toBeLessThan(3.4);
      expect(t.hydraulicPressure).toBeGreaterThan(182);
      expect(t.hydraulicPressure).toBeLessThan(190);
      expect(t.gearboxOilTemp).toBeLessThan(EARLY_OIL_TEMP);
      expect(t.gearboxBearingTemp).toBeGreaterThan(t.gearboxOilTemp);
      expect(t.generatorWindingTemp).toBeGreaterThan(t.generatorBearingTemp);
      for (const warm of [t.generatorBearingTemp, t.mainBearingTemp, t.transformerTemp]) expect(warm).toBeGreaterThan(t.ambientTemp + 5);
      expect(t.generatorWindingTemp).toBeLessThan(125); // the level of the first generator alarm
      expect(t.towerVibration).toBeLessThan(2.5); // the level of the tower alarm
    }
  });

  it('raises the gearbox alarms as the alarm catalogue of the reference data defines them', () => {
    const rows = readCsv(`${here}../../data/reference/alarm_codes.csv`);
    const catalogue = new Map(rows.map((row) => [row.alarmCode, row]));
    expect(SAMPLE_ALARMS.length).toBe(5);
    expect(Number(catalogue.get('GBX-VIB-HIGH')!.threshold)).toBe(ALARM_VIBRATION);
    expect(Number(catalogue.get('GBX-OIL-TEMP-HIGH')!.threshold)).toBe(ALARM_OIL_TEMP);
    for (const alarm of SAMPLE_ALARMS) {
      const row = catalogue.get(alarm.code);
      expect(row, alarm.code).toBeDefined();
      expect(row!.component).toBe('gearbox');
      expect(row!.severity).toBe(alarm.severity);
      expect(Number(row!.threshold)).toBe(alarm.threshold);
      expect(row!.unit).toBe(alarm.unit);
      expect(row!.signal).toBe(alarm.signal === 'oil' ? 'gearboxOilTemp' : 'gearboxVibration');
      expect(row!.sopId).toBe('SOP-GBX-001');
      expect(row!.description).toBe(alarm.description);
      expect(row!.controllerAction).toBe(alarm.derateTo < 1 ? `derate to ${alarm.derateTo * 100}%` : alarm.code.endsWith('-TRIP') ? 'stop turbine' : '');
      expect(alarm.clearBelow).toBeLessThan(alarm.threshold);
    }
  });

  it('runs a gearbox fault through the alarms, the derate, the trip and the restart', async () => {
    const rated = SITE.turbineModel.ratedPowerKw;
    const turbine = (s: LiveState) => s.turbines.find((t) => t.id === 'WT-03')!;
    const codes = (s: LiveState) => s.alarms.map((a) => a.code).sort();
    // A time of day with wind enough for the limit of the derate to hold the turbine back.
    let windy = start;
    for (;;) {
      const moments = await Promise.all([0, 120, 225].map((after) => createSampleProvider(() => windy + after * 1000).getLiveState()));
      if (moments.every((m) => turbine(m).activePower > rated * 0.6)) break;
      windy += 600_000;
      expect(windy - start).toBeLessThan(86_400_000);
    }
    let now = windy;
    const provider = createSampleProvider(() => now);
    provider.injectFault?.('WT-03');
    const at = async (seconds: number): Promise<LiveState> => {
      now = windy + seconds * 1000;
      return provider.getLiveState();
    };

    const early = await at(30);
    expect(turbine(early).state).toBe('RUNNING');
    expect(gearboxCondition(turbine(early), early.alarms)).toBe(1);
    expect(early.alarms).toEqual([]);

    const warned = await at(50);
    expect(turbine(warned).state).toBe('RUNNING');
    expect(turbine(warned).gearboxVibration).toBeGreaterThan(ALARM_VIBRATION);
    expect(codes(warned)).toEqual(['GBX-VIB-HIGH']);
    expect(warned.alarms[0].severity).toBe('warning');
    expect(gearboxCondition(turbine(warned), warned.alarms)).toBe(2); // red while it runs: the controller has an alarm
    expect(gearboxCondition(turbine(warned), [])).toBe(1); // the same readings without the alarm are amber

    const derated = await at(120);
    expect(turbine(derated).state).toBe('DERATED');
    expect(turbine(derated).gearboxVibration).toBeGreaterThan(8);
    expect(turbine(derated).powerSetpoint).toBeCloseTo(rated * 0.3, 6);
    expect(turbine(derated).activePower).toBeLessThanOrEqual(rated * 0.3 * 1.02);
    expect(turbine(derated).activePower).toBeGreaterThan(rated * 0.3 * 0.98);
    expect(turbine(derated).pitchAngle).toBeGreaterThan(5);
    expect(codes(derated)).toEqual(['GBX-OIL-TEMP-CRIT', 'GBX-OIL-TEMP-HIGH', 'GBX-VIB-CRIT', 'GBX-VIB-HIGH']);
    expect(derated.alarms.every((a) => a.turbineId === 'WT-03' && a.component === 'gearbox')).toBe(true);
    // Newest first, and each alarm carries the value that raised it.
    expect(derated.alarms.map((a) => a.raisedAt)).toEqual([...derated.alarms.map((a) => a.raisedAt)].sort().reverse());
    for (const a of derated.alarms) expect(a.value!).toBeGreaterThanOrEqual(a.threshold!);

    const tripped = await at(170);
    expect(turbine(tripped).state).toBe('FAULT');
    expect(turbine(tripped).activePower).toBe(0);
    expect(turbine(tripped).rotorSpeed).toBe(0);
    expect(turbine(tripped).gearboxVibration).toBeLessThan(1); // a gearbox that stands does not vibrate
    expect(turbine(tripped).gearboxOilTemp).toBeGreaterThan(88);
    expect(turbine(tripped).generatorWindingTemp).toBeGreaterThan(turbine(tripped).ambientTemp + 20); // still warm
    expect(codes(tripped)).toEqual(['GBX-OIL-TEMP-CRIT', 'GBX-OIL-TEMP-HIGH', 'GBX-OIL-TEMP-TRIP']);
    expect(gearboxCondition(turbine(tripped), tripped.alarms)).toBe(2); // red by the oil alarms alone

    const restarted = await at(225);
    expect(turbine(restarted).state).toBe('RUNNING');
    expect(turbine(restarted).activePower).toBeGreaterThan(rated * 0.6);
    expect(codes(restarted)).toEqual(['GBX-OIL-TEMP-HIGH']);

    const over = await at(320);
    expect(turbine(over).state).toBe('RUNNING');
    expect(over.alarms).toEqual([]);
    expect(over.turbines.filter((t) => t.state !== 'RUNNING')).toEqual([]);
  });

  it('changes no value by more than a step when the turbine trips or restarts, except what the stop itself changes', async () => {
    let now = start;
    const provider = createSampleProvider(() => now);
    provider.injectFault?.('WT-03');
    const at = async (seconds: number) => {
      now = start + seconds * 1000;
      return (await provider.getLiveState()).turbines.find((t) => t.id === 'WT-03')!;
    };
    for (const moment of [150, 215]) {
      const before = await at(moment - 0.5);
      const after = await at(moment + 0.5);
      for (const key of ['gearboxOilTemp', 'generatorWindingTemp', 'generatorBearingTemp', 'mainBearingTemp', 'transformerTemp'] as const) {
        expect(Math.abs(after[key] - before[key]), `${key} at ${moment} s`).toBeLessThan(2.5);
      }
    }
  });

  it('gives a trend of one point a minute', async () => {
    const trend = await createSampleProvider(() => start).getTrend('WT-07', 60);
    expect(trend).toHaveLength(61);
    expect(new Date(trend[1].t).getTime() - new Date(trend[0].t).getTime()).toBe(60000);
    expect(await createSampleProvider(() => start).getTrend('WT-99', 60)).toEqual([]);
  });
});

describe('the sample switch', () => {
  it('reads ?sample from the address', () => {
    expect(sampleRequested('?sample')).toBe(true);
    expect(sampleRequested('?sample=1')).toBe(true);
    expect(sampleRequested('?sample=0')).toBe(false);
    expect(sampleRequested('')).toBe(false);
  });
});

describe('what a function returned', () => {
  it('takes the object the Rayfin client has already parsed', async () => {
    const { fromFunction } = await import('../overlay/packages/frontend/src/twin/data/functionResult');
    const steps = [{ step: 'Token for the Fabric API', ok: true, detail: 'supplied by the host' }];
    expect(fromFunction(steps, 'getDiagnostics')).toBe(steps);
    expect(fromFunction({ source: 'fabric' }, 'getLiveState')).toEqual({ source: 'fabric' });
  });
  it('parses JSON text, for a client that hands the text over', async () => {
    const { fromFunction } = await import('../overlay/packages/frontend/src/twin/data/functionResult');
    expect(fromFunction('[{"step":"a","ok":false,"detail":"b"}]', 'getDiagnostics')).toEqual([{ step: 'a', ok: false, detail: 'b' }]);
  });
  it('says what it got when that is neither', async () => {
    const { fromFunction } = await import('../overlay/packages/frontend/src/twin/data/functionResult');
    expect(() => fromFunction('Service Unavailable', 'askAgent')).toThrow(/did not return JSON. It returned: Service Unavailable/);
    expect(() => fromFunction(undefined, 'getLiveState')).toThrow(/returned nothing/);
    expect(() => fromFunction(42, 'getLiveState')).toThrow(/returned 42/);
  });
});
