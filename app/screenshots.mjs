// Opens the standalone preview in a headless browser and saves pictures of it, so that a change to the
// scene can be looked at. Needs Playwright and a Chrome or Chromium:
//   npm install --no-save playwright && npm run preview && npm run screenshots
// Environment: BROWSER_CHANNEL (default chrome), PLAYWRIGHT_MODULE (path of the module, if it is not
// installed here), SHOTS (output folder, default ./screenshots).
import { mkdir } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ?? 'playwright');
const out = path.resolve(process.env.SHOTS ?? path.join(here, 'screenshots'));
await mkdir(out, { recursive: true });

const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL ?? 'chrome',
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
const problems = [];
page.on('console', (m) => m.type() === 'error' && problems.push(m.text()));
page.on('pageerror', (e) => problems.push(String(e)));

// `?fullquality` stops the twin from lowering its picture quality, which it would do on a software renderer.
await page.goto(`${pathToFileURL(path.join(here, 'preview', 'windfarm-twin-preview.html')).href}?fullquality`);
await page.waitForFunction(() => window.__twin !== undefined, undefined, { timeout: 60000 });
await page.evaluate(() => window.__twin.ready);
const shot = async (name, waitMs) => {
  await page.waitForTimeout(waitMs);
  await page.screenshot({ path: path.join(out, `${name}.png`) });
  console.log(`saved ${name}.png`);
};

await shot('1-site', 9000);
// From the view of the whole site every turbine's label is a marker: filled with the colour of its state, its
// power hidden, and no word on a turbine that runs freely.
const markers = await page.evaluate(() => ({
  far: window.__twin.markers.length,
  // The power's text has the colour of the state; a marker is filled with that colour.
  filled: [...document.querySelectorAll(".twin-label[data-far='true']")].filter((n) => getComputedStyle(n).backgroundColor === getComputedStyle(n.querySelector('span')).color).length,
  glass: [...document.querySelectorAll(".twin-label[data-far='true']")].filter((n) => getComputedStyle(n).backgroundColor.startsWith('rgba(12, 19, 27')).length,
  powerShown: [...document.querySelectorAll(".twin-label[data-far='true'] span")].filter((n) => getComputedStyle(n).display !== 'none').length,
  words: [...document.querySelectorAll(".twin-label[data-far='true'] em")].map((n) => n.textContent).filter(Boolean),
  scales: [...new Set([...document.querySelectorAll(".twin-label[data-far='true']")].map((n) => /scale\(([\d.]+)\)/.exec(n.style.transform)?.[1]))],
}));
// Clicks go without waiting for the page to settle: a software renderer keeps it busy for seconds.
await page.click('.twin-fleet li:nth-child(7) button', { noWaitAfter: true }); // WT-07, the turbine with the warm gearbox
await shot('2-turbine', 9000);
// Near, a label is what it was: the name and the power. The selected turbine's own label is never a marker.
const near = await page.evaluate(() => {
  const own = [...document.querySelectorAll('.twin-label.selected')][0];
  return { far: own?.dataset.far ?? '', power: own ? getComputedStyle(own.querySelector('span')).display !== 'none' && /MW/.test(own.querySelector('span').textContent) : false };
});
// The turbine taken apart. Its parts move by the frame, and a software renderer takes its time over a frame.
await page.click('.twin-open', { noWaitAfter: true });
await page.waitForSelector('.twin-labels.parts-shown', { timeout: 120000 });
await page.click('.twin-chat header button', { noWaitAfter: true }); // without the chat the parts get the page
await shot('3-components', 16000);
// The part number and the serial number of each component: on its label in the scene and in the list of the panel.
const numbers = await page.evaluate(() => ({
  labels: [...document.querySelectorAll('.twin-part')].map((n) => `${n.dataset.part}=${n.querySelector('small')?.textContent ?? ''}`),
  rows: [...document.querySelectorAll('.twin-partinfo summary')].map((n) => n.textContent),
  open: document.querySelectorAll('.twin-partinfo[open]').length,
}));
// The spare parts of the gearbox, opened as a visitor would open them.
await page.click('.twin-parts > li:nth-child(5) .twin-partinfo summary', { noWaitAfter: true });
await shot('3b-spares', 3000);
const spareLines = await page.evaluate(() => ({
  said: document.querySelector('.twin-parts > li:nth-child(5) .twin-partinfo p')?.textContent ?? '',
  lines: [...document.querySelectorAll('.twin-parts > li:nth-child(5) .twin-partinfo li')].map((n) => n.textContent),
}));
await page.click('.twin-parts > li:nth-child(5) .twin-partinfo summary', { noWaitAfter: true });
await page.evaluate(() => {
  window.__preview.provider.injectFault('WT-07');
  window.__preview.advance(108); // the fault at its height: derated, four alarms on the gearbox
});
await shot('4-components-fault', 12000);
const parts = await page.evaluate(() => ({
  labels: [...document.querySelectorAll('.twin-part')].map((n) => `${n.dataset.part}:${n.dataset.level}`),
  rows: document.querySelectorAll('.twin-parts > li').length,
  opened: window.__twin.openedTurbine,
}));
await page.click('.twin-chat-toggle', { noWaitAfter: true });
await page.click('.twin-open', { noWaitAfter: true });
await page.waitForFunction(() => document.querySelectorAll('.twin-part').length === 0, undefined, { timeout: 120000 });
await shot('5-fault', 9000);
await page.click('.twin-whole', { noWaitAfter: true }); // whole site
await shot('6-site-with-fault', 9000);
// The marker of the turbine with the fault says what it does in a word and carries the ring of the gearbox alarm.
const faultMarker = await page.evaluate(() => {
  const node = [...document.querySelectorAll('.twin-label')].find((n) => n.querySelector('b')?.textContent === 'WT-07');
  return { far: node?.dataset.far ?? '', word: node?.querySelector('em')?.textContent ?? '', gearbox: node?.dataset.gearbox ?? '', ring: node ? getComputedStyle(node).boxShadow : '' };
});
// A limit on WT-03, as the operations agent sets one after an approval: the panel of the turbine says who asked.
await page.click('.twin-fleet li:nth-child(3) button', { noWaitAfter: true });
await page.evaluate(() => {
  window.__preview.advance(window.__preview.secondsToWind(11.2)); // a wind in which the limit holds the power down
  window.__preview.provider.limitTurbine('WT-03');
  window.__preview.advance(40); // the telemetry shows the limit and the power has come down
});
await page.waitForSelector('.twin-limit.command', { timeout: 120000 });
await shot('7-limit', 9000);
const limit = await page.evaluate(() => ({
  card: document.querySelector('.twin-limit')?.textContent ?? '',
  own: document.querySelectorAll('.twin-turbine .twin-commands li').length,
  kpi: [...document.querySelectorAll('.twin-kpi')].map((n) => n.textContent).find((t) => t.startsWith('Limited by command')) ?? '',
  // The controller's note about the limit is listed for the turbine. It is no alarm: not counted, no red mark.
  // The gearbox fault of the pictures before may still be active on WT-07, so the count is compared with the
  // list beside it and not with a fixed number.
  note: [...document.querySelectorAll('.twin-turbine .twin-alarms li.info')].map((n) => n.textContent).join(' | '),
  alarmsKpi: [...document.querySelectorAll('.twin-kpi')].map((n) => n.textContent).find((t) => t.startsWith('Active alarms')) ?? '',
  listed: [...document.querySelectorAll('.twin-alarmfeed .twin-alarms li')].map((n) => (n.classList.contains('info') ? 'note' : 'alarm')),
  redMarks: [...document.querySelectorAll('.twin-fleet .badge.alarm')].reduce((sum, n) => sum + Number(n.textContent), 0),
  redOnLimited: document.querySelectorAll('.twin-fleet li:nth-child(3) .badge.alarm').length,
}));
await page.click('.twin-whole', { noWaitAfter: true }); // whole site
await page.click('.twin-tabs button:nth-child(2)', { noWaitAfter: true }); // the commands beside the alarms
await page.waitForSelector('.twin-alarmfeed .twin-commands li', { timeout: 120000 });
await shot('8-commands', 9000);
const feed = await page.evaluate(() => [...document.querySelectorAll('.twin-alarmfeed .twin-commands li')].map((n) => n.textContent));

// Possible power against delivered power: an average of the last minutes of readings, shown once a minute of
// them is behind it. Moving the clock ahead, above, emptied that minute. It fills on the browser's clock.
await page.click('.twin-fleet li:nth-child(3) button', { noWaitAfter: true }); // WT-03, which the command still limits
await page.waitForFunction(() => /\d/.test(document.querySelector('.twin-possible-kpi b')?.textContent ?? '') && document.querySelector('.twin-possible b') !== null, undefined, { timeout: 300000 });
await shot('9-possible', 3000);
const possible = await page.evaluate(() => ({
  kpi: document.querySelector('.twin-possible-kpi')?.textContent ?? '',
  line: document.querySelector('.twin-possible')?.textContent ?? '',
  cause: document.querySelector('.twin-possible')?.className ?? '',
}));

// The guided tour. It starts at the whole site, goes on by itself, takes the keys of a clicker, visits one turbine,
// opens it, points at one component, waits when somebody takes the camera, and ends on Esc.
const tourState = () => page.evaluate(() => ({
  bar: document.querySelector('.twin-tour header span')?.textContent ?? '',
  title: document.querySelector('.twin-tour header b')?.textContent ?? '',
  text: document.querySelector('.twin-tour p')?.textContent ?? '',
  focus: document.querySelector('.twin-root')?.dataset.tourFocus ?? '',
  selected: document.querySelector('.twin-turbine h2')?.textContent ?? '',
  opened: window.__twin.openedTurbine,
  hot: [...document.querySelectorAll('.twin-part.hot')].map((n) => n.dataset.part).join(','),
  chat: document.querySelector('.twin-chat') !== null,
  onTour: document.querySelector('.twin-root')?.classList.contains('on-tour') ?? false,
}));
const step = (n) => page.waitForFunction((want) => (document.querySelector('.twin-tour header span')?.textContent ?? '').startsWith(`Tour · ${want} of 9`), n, { timeout: 180000 });
// A stop lasts about thirteen seconds, and a picture can take as long here: the tour is told to wait for each.
const hold = () => page.click('.twin-tour footer button:nth-child(2)', { noWaitAfter: true });
const chatBefore = await page.evaluate(() => document.querySelector('.twin-chat') !== null);
const asked = await page.evaluate(() => document.querySelectorAll('.twin-message').length);
await page.click('.twin-tour-start', { noWaitAfter: true });
await step(1);
const tour = { first: await tourState() };
await shot('10-tour-site', 6000);
await step(2); // nobody pressed anything: the time of the first stop ran out
tour.second = await tourState();
await page.keyboard.press('ArrowRight');
await step(3);
tour.third = await tourState();
await hold();
await shot('11-tour-markers', 5000);
await page.keyboard.press('PageDown'); // what a clicker sends
await step(4);
await page.waitForSelector('.twin-turbine', { timeout: 120000 });
tour.turbine = await tourState();
await hold();
await shot('12-tour-turbine', 7000);
await page.keyboard.press('ArrowRight');
await step(5);
await hold();
await page.waitForSelector('.twin-labels.parts-shown', { timeout: 180000 });
tour.inside = await tourState();
await shot('13-tour-inside', 9000);
await page.keyboard.press('ArrowRight');
await step(6);
await page.waitForSelector('.twin-part.hot', { timeout: 120000 });
tour.part = await tourState();
tour.partOpen = await page.evaluate(() => [...document.querySelectorAll('.twin-partinfo[open]')].length);
// Somebody takes the camera: the tour waits where it is, and goes on from the same stop when told to.
const canvas = await page.evaluate(() => {
  const r = document.querySelector('.twin-canvas').getBoundingClientRect();
  return { x: r.left + r.width * 0.5, y: r.top + r.height * 0.13 }; // the sky over the parts: no label and no panel there
});
await page.mouse.move(canvas.x, canvas.y);
await page.mouse.down();
await page.mouse.move(canvas.x + 60, canvas.y + 10, { steps: 4 });
await page.mouse.up();
await page.waitForFunction(() => (document.querySelector('.twin-tour header span')?.textContent ?? '').includes('waiting'), undefined, { timeout: 60000 });
tour.waiting = await tourState();
await shot('14-tour-part', 2000);
await page.waitForTimeout(17000); // longer than the stop lasts: a tour that waits stays where it is
tour.stillWaiting = await tourState();
await page.keyboard.press('ArrowLeft'); // back one stop, which also ends the waiting
await step(5);
tour.back = await tourState();
await page.keyboard.press('ArrowRight');
await page.keyboard.press('ArrowRight');
await step(7);
await hold();
await page.waitForFunction(() => document.querySelectorAll('.twin-part').length === 0, undefined, { timeout: 180000 });
tour.alarms = await tourState();
await shot('15-tour-alarms', 6000);
await page.keyboard.press('ArrowRight');
await step(8);
tour.chat = await tourState();
await hold();
await shot('16-tour-chat', 5000);
await page.keyboard.press('Escape');
await page.waitForFunction(() => document.querySelector('.twin-tour') === null, undefined, { timeout: 60000 });
tour.after = await tourState();
tour.chatBefore = chatBefore;
tour.asked = (await page.evaluate(() => document.querySelectorAll('.twin-message').length)) - asked;

const counts = await page.evaluate(() => ({
  labels: document.querySelectorAll('.twin-label').length,
  fleet: document.querySelectorAll('.twin-fleet li').length,
  canvas: document.querySelector('.twin-canvas')?.width ?? 0,
}));
await browser.close();
console.log(JSON.stringify({ ...counts, parts, limit, feed, possible, markers, near, numbers, spareLines, faultMarker, tour, problems }));
const partsRight = parts.labels.length === 11 && parts.rows === 11 && parts.opened === 'WT-07' && parts.labels.includes('GBX:2');
const listedAlarms = limit.listed.filter((kind) => kind === 'alarm').length;
// The card says who asked in the sender's words, where an approval is recorded and never that there was one, and
// calls the limit confirmed because the simulated turbine's reading changed after the command.
const cardRight = limit.card.includes('Limited: 1,260 kW') && limit.card.includes('Asked by operations agent WindFarmGearboxWatch (simulated)')
  && limit.card.includes("Approval: recorded in Teams and in the agent's activity, not in this record") && !/approved/i.test(limit.card)
  && limit.card.includes('Confirmed by the telemetry');
const limitRight = cardRight && limit.own === 1 && limit.kpi.includes('1of 12')
  && limit.note.includes('POWER-CURTAILED') && limit.redOnLimited === 0 && limit.listed.includes('note')
  && limit.alarmsKpi === `Active alarms${listedAlarms}` && limit.redMarks === listedAlarms
  && !limit.listed.join(' ').includes('note alarm') // what is wrong comes first
  && feed.length === 1 && feed[0].includes('WT-03') && feed[0].includes('in force');
// The limited turbine is named with what the limit costs, and the site's figure counts it.
const possibleRight = /Below possible\d/.test(possible.kpi) && possible.kpi.includes(' MW') && possible.kpi.includes('an hour')
  && possible.line.includes('MW below') && possible.line.includes('limited by a command') && possible.cause.includes('limit')
  // both figures of the line are averages of the same minutes, and the line says so (27 November 2026)
  && /delivered \d\.\d\d MW/.test(possible.line) && possible.line.includes('5 min averages');
// Markers: all twelve from the whole site, none of them the dark glass of a near label, none showing its power,
// none with a word while all run, all at one size. Near: the selected turbine keeps its label with the power.
const markersRight = markers.far === 12 && markers.filled === 12 && markers.glass === 0 && markers.powerShown === 0 && markers.words.length === 0
  && markers.scales.length === 1 && Number(markers.scales[0]) === 1 && near.far === 'false' && near.power
  && faultMarker.far === 'true' && ['derated', 'fault'].includes(faultMarker.word) && faultMarker.gearbox === 'alarm' && faultMarker.ring !== 'none';
// Part numbers: eleven labels and eleven rows, the gearbox of WT-07 with the number of the reference data, and its
// spare parts with the one the stores do not have.
const numbersRight = numbers.labels.length === 11 && numbers.labels.every((l) => / · S\/N [A-Z]{3}\d+$/.test(l))
  && numbers.labels.includes('GBX=FD-3P-97 · S/N GBX94214382') && numbers.rows.length === 11 && numbers.open === 0
  && numbers.rows.includes('FD-3P-97 · S/N GBX94214382!') // the mark: the stores are out of one of its spare parts
  && spareLines.said === 'Made by Fabrikam Drivetrain. 7 spare parts listed, 1 not on hand:' && spareLines.lines.length === 7
  && spareLines.lines.includes('Gearbox, complete exchange unitSP-GBX-UNIT · none on hand · 140 d to get');
// The tour: the route, the camera's subjects, the waiting, and that it asked the agent nothing.
const subject = tour.turbine.title;
const tourRight = tour.first.bar === 'Tour · 1 of 9' && tour.first.onTour && tour.first.selected === '' && !tour.first.chat
  && tour.second.focus === 'top' && /^Now \d+\.\d MW from \d+ of 12 turbines/.test(tour.second.text)
  && tour.third.focus === 'fleet' && tour.third.text.includes('From here each turbine is a marker')
  && /^WT-\d\d$/.test(subject) && tour.turbine.selected === subject && tour.turbine.focus === 'turbine' && tour.turbine.opened === null
  && tour.inside.opened === subject && tour.inside.title === `${subject}, taken apart` && tour.inside.hot === ''
  && tour.partOpen === 1 // the tour holds the line of its component open
  && tour.part.opened === subject && tour.part.hot.length === 3 && tour.part.title.endsWith(` of ${subject}`) && tour.part.text.includes('serial number')
  && tour.waiting.bar.includes('6 of 9') && tour.stillWaiting.bar === tour.waiting.bar
  && tour.back.bar.startsWith('Tour · 5 of 9') && tour.back.hot === ''
  && tour.alarms.focus === 'alarms' && tour.alarms.selected === '' && tour.alarms.opened === null
  && tour.chat.focus === 'chat' && tour.chat.chat && tour.chat.text.includes('The tour asks nothing')
  && !tour.after.onTour && tour.after.bar === '' && tour.after.chat === tour.chatBefore && tour.asked === 0;
if (problems.length > 0 || counts.labels !== 15 || counts.fleet !== 12 || counts.canvas === 0 || !partsRight || !limitRight || !possibleRight || !markersRight || !numbersRight || !tourRight) {
  console.log(JSON.stringify({ partsRight, limitRight, possibleRight, markersRight, numbersRight, tourRight }));
  process.exit(1);
}
