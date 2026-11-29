# The wind farm twin (Phase 4)

A Fabric app, built with Rayfin, that shows Northwind Ridge in 3D on live data and lets you ask the data agent questions. The deployment guide is [docs/11-deployment-guide-phase4.md](../docs/11-deployment-guide-phase4.md).

To look at it right now, without Fabric and without installing anything, open `preview/windfarm-twin-preview.html` in a browser. It runs on simulated values. Select a turbine, then **Exploded view** to take it apart, **Simulate a gearbox fault**, and **Simulate an approved limit** to see how the twin shows a command (Phase 5c).

![The twin: the whole site](../docs/images/phase4-twin-site.jpg)

![A turbine taken apart into its components, the gearbox red with four alarms](../docs/images/phase4-twin-components.jpg)

## What is in this folder

| Path | What it is |
|---|---|
| `preview/windfarm-twin-preview.html` | The twin with its sample data in one file. No server, no network |
| `create-app.sh` | Creates the app in `windfarm-twin/`: Microsoft's template at a pinned version, its functions pack, the files of `overlay/`, three.js and the SQL driver. Run again after an update: it keeps the app and brings it up to date |
| `create-principal.sh` | Sets up, shows or removes the service principal the twin reads the Eventhouse as (real-time values). Optional |
| `overlay/packages/frontend/src/App.tsx` | Replaces the welcome screen of the template with the twin |
| `overlay/packages/frontend/src/twin/` | The twin: `scene/` (Three.js; `exploded.ts` is the inside of a turbine), `ui/` (panels and chat), `data/` (where the values come from; `components.ts` says which values and alarms belong to which component) |
| `overlay/packages/functions/src/` | The seven functions that run in Fabric as the identity of the app: `function_app.ts` registers them, `live.ts` has the queries of both routes, `principal.ts` the service principal, `sql.ts` the Lakehouse, `agent.ts` the data agent |
| `test/`, `package.json`, `build-preview.mjs`, `screenshots.mjs` | The workbench: tests of the code above, the preview build, pictures of the preview |
| `windfarm-twin/` | The app itself. It appears when you run `create-app.sh`; commit it with the rest |

The repository holds the overlay and not the whole app because the rest is Microsoft's template, which changes with every release of Rayfin. The script takes it from the scaffolder at the version the overlay was checked against (2.0.1).

## How the twin gets its values

```text
browser: React + Three.js              Fabric app: functions (TypeScript)          Fabric
  Eventhouse route, seconds old (needs create-principal.sh)
  TwinApp ── every 5 s ──────────────► getLiveState ── KQL, as a service principal ► KQL database WindFarmEH
  turbine panel ─────────────────────► getTurbineTrend ── KQL ───────────────────► KQL database WindFarmEH
  connection check ──────────────────► getDiagnostics
  Lakehouse route, minutes old (needs nothing)
  TwinApp ── every 30 s ─────────────► getLiveStateLakehouse ── T-SQL, as the owner ► Lakehouse WindFarmLH (shortcut tables)
  turbine panel ─────────────────────► getTurbineTrendLakehouse ── T-SQL ─────────► Lakehouse WindFarmLH
  connection check ──────────────────► getDiagnosticsLakehouse
  chat ──────────────────────────────► askAgent ── Model Context Protocol ───────► data agent WindFarmDataAgent
```

- A Fabric app cannot read an Eventhouse directly: Fabric gives it no token the Eventhouse accepts. Hence the two routes. The page (`data/routes.ts`) uses the Eventhouse route when it answers and the Lakehouse route otherwise, tries the Eventhouse again every two minutes, and says in its badge which one it is on.
- Each route has functions of its own, because Fabric refuses every call of a function when it cannot serve something that function declares. What one route needs can then never stop the other.
- No token and no secret reaches the browser. The functions get a token for the Fabric API and one for SQL from the platform; the service principal gets its own from Microsoft Entra ID with the secret stored in the app.
- A function never throws: it returns its result or `{ "error": … }` with the reason, which the page shows.
- The functions find the workspace, the KQL database, the Lakehouse and the data agent by name (`functions/src/config.ts`). No identifier is configured.
- `?sample` at the end of the app's address shows the simulation instead: useful when the edge VM is off.
- The twin shows commands and sends none. The command log (`CommandLog(24h)` of the KQL database, Phase 5c) is a fourth query of the Eventhouse route, read at most once in 15 seconds. On a database without it, and on the Lakehouse route, the twin works as before and shows no commands.
- `?fullquality` keeps the full picture. Without it the twin lowers its picture quality by itself when frames take longer than 55 ms, which happens on a computer without a graphics card and over a remote desktop.

## What the picture means

| You see | It means |
|---|---|
| A rotor turning | The reported rotor speed, in real time: 12 rpm is one turn in five seconds |
| A nacelle turned away from its neighbours | Its reported direction. WT-05 stands about 9 degrees off: its wind vane is not calibrated |
| Blades turned edge-on to the wind | The turbine is not producing: stopped, idle, in maintenance or in fault |
| Ring on the ground | The state, from the turbine controller: green running, amber derated, blue curtailed or maintenance, violet stopped for high wind, grey idle, paused or stopped, red and pulsing fault |
| Halo on the ground, the wide disc around the ring | The condition of the gearbox, in the same two colours as the nacelle: amber for the early warning, red when the controller has an alarm on the gearbox. It shows on any turbine in trouble, selected or not. A turbine that still runs with a gearbox alarm has a green ring in a red halo. With the gearbox in order the halo shows only around a selected turbine, in the colour of the state |
| Nacelle amber | A gearbox reading past 4.0 mm/s of vibration or 72 °C of oil temperature: the early warning the operations agent of Phase 3 watches. Also a single reading above the controller's own limits (5.5 mm/s, 78 °C) for which the controller has raised no alarm: it compares a short average with its limit and, for vibration, waits 15 seconds |
| Nacelle red | The turbine controller has a warning or critical alarm on the gearbox, and the alarm list shows it. Red never comes from a reading alone, so the picture cannot contradict the alarm list |
| White strokes in the air | The wind at the met mast: direction, and longer and faster with more wind |
| A turbine's label, near | Its name and its power, or what it is doing when it delivers none |
| A turbine's label, from far away: a marker | From about 2.4 km on, which includes the view of the whole site, the label keeps its size and is filled with the colour of the state. A turbine that is not running freely says so in a word (`limited`, `derated`, `fault`, `stopped`, `high wind`, `idle`, `paused`, `maintenance`, `no data`); one that runs freely says nothing. A ring around the marker is the gearbox: amber for the early warning, red for an alarm. See [Markers](#markers) |
| A blue card under a turbine's power | Something holds the turbine below its rated power. With the command log of Phase 5c the card says who asked for the limit, since when, until when, and what the telemetry shows of it: "Confirmed by the telemetry" only when a reading changed after the command, and for a turbine that already read at or below the limit, that the telemetry cannot show that it followed. Who asked is the sender's own text; for a command of the operations agent the card adds where the approval is recorded, in Teams and in the agent's activity, and never that there was one. A dashed grey card, **Limit in the last reading**, means that a limit's time is over and no reading has arrived since. Amber: the turbine controller holds it down by itself, on an alarm. Grey: a limit is set and nothing says who asked |
| **Below possible** in the top bar | How much of the possible power the site does not deliver, in percent, in megawatts and in dollars an hour. See [Possible power](#possible-power) |
| **Possible in this wind**, under a turbine's power | The same for one turbine: the possible power, then `delivered … MW`, what is missing in megawatts, percent and dollars an hour, and the reason when there is one: limited by a command, held down by the controller, stopped, or below its power curve. The line ends `5 min averages`: both of its figures are averages, while the large figure above it is the newest reading |
| **Limited by command** in the top bar | How many turbines a command holds below rated power, from the same log. Not shown when the log cannot be read |
| The tab **Commands** beside the alarms | The commands of the last 24 hours as the edge logged them: limits, stops, resets, with who asked and what became of each, and what stands behind it: `ended by its time`, `ended by a later command`, `in force, already so before`. A command to all twelve turbines is one line |

Two things are not to scale, on purpose: heights of the ground are drawn 2.5 times taller, and turbines 1.8 times larger. Positions are true.

## Possible power

Possible power is what a turbine would deliver in the wind it has, by the manufacturer's power curve at the air density of the moment: the definition the report and the agents use for history ([../docs/04-use-cases-and-data-audit.md](../docs/04-use-cases-and-data-audit.md)). The twin sets it against the power delivered and states the difference in dollars an hour at the contract price of the site, `ppaPriceUsdPerMwh` in `data/reference/site.json`.

![The top bar says 5.9 percent below possible, 2.88 MW and 111 dollars an hour; the panel of WT-03, which a command limits to 30 percent, says possible 3.58 MW, delivered 1.25 MW, 2.32 MW below, 89 dollars an hour, limited by a command, 5 min averages](../docs/images/twin-possible-power.jpg)

The picture is of the preview, on its simulated values.

- **An average of five minutes, shown after one.** A single reading cannot say it. The wind at a turbine changes by a tenth within seconds, power follows the cube of the wind, and the rotor follows the wind some seconds late, so possible power from one reading can be a third off the power of the same moment on a turbine in perfect order. The page averages the readings of the last five minutes, each with the possible power of its own wind, and shows a figure once a minute of readings is behind it. It keeps those readings itself; nothing more is asked of Fabric.
- **Why a turbine is below.** A limit (a command, or the controller on an alarm), a stop (fault, maintenance, paused, stopped), or its curve: a turbine that runs freely and delivers 3 percent or more below possible. WT-05, whose wind vane is off, and WT-09, whose blades are eroded, are the two the data was written with. A turbine that waits for wind, or stands for too much of it, counts no loss.
- **The site** adds the gaps turbine by turbine. A turbine that delivers a little more than its curve for a few minutes does not pay for another that stands.
- **Not on the Lakehouse route.** There a new reading of a turbine arrives every few minutes, and five minutes hold one or two. The page then says that the figure needs the live route.

`data/performance.ts` is the calculation, and `test/performance.spec.ts` its tests: the curve against `data/reference/power_curve.csv` row by row, the price against `site.json`, and the window of readings.

## The ground

The ground is the site's heightmap, 129 by 129 heights over six kilometres, drawn two and a half times as high as it is. As delivered it is an invented ridge. `python3 tools/real-terrain.py` puts the site on the ground of a real place ([../docs/18-real-terrain.md](../docs/18-real-terrain.md)); the twin's site data is built again by that tool, the list of turbines then names whose heights they are, and the tour says in its first caption that the wind farm on them is invented. The view of the whole site is worked out from where the turbines stand (`twin/scene/views.ts`): from the south-west and from above, aimed at their middle, and far enough that every label is a marker. For the delivered site that is the view it always had.

## Markers

Near a turbine, its label is small: the name and the power. That label used to shrink with the distance, and in the view of the whole site twelve of them were a row of specks. Since version 3.0.5 a label further than about 2.4 km from the camera is a marker (`twin/data/markers.ts`): it keeps its size, takes the colour of the turbine's state as its fill, drops the power, and adds one word for a turbine that is not running freely. The colour is never alone: the word says the same. The list of turbines on the left still has every turbine's power.

The change happens 200 m either side of that distance, further out on the way out and nearer on the way in, so a label does not flip while the camera drifts. The label of a selected turbine is always the near one: the camera stands about 800 m from it.

## The guided tour

**Tour**, at the right of the top bar, walks through the twin by itself: nine stops in a little under two minutes, each with a caption at the foot of the page that says what is on the screen, in the figures of that moment.

| Stop | The page shows | The caption says |
|---|---|---|
| 1 | The whole site | How many turbines of what size, and where the values come from: the Eventhouse, the Lakehouse's copy, or sample values |
| 2 | The top bar, outlined | The power, the turbines that deliver, the wind, and what is below possible in percent and in dollars an hour |
| 3 | The list of turbines, outlined | What the markers mean, and what they say right now |
| 4 | One turbine, with its panel | Why the tour stops at this one, and what it is doing |
| 5 | That turbine taken apart | The components, their values and their part numbers |
| 6 | One component of it, marked, with its line in the panel opened | Maker, part number, serial number, its values, and the spare parts of the stores |
| 7 | The whole site, the alarms outlined | The active alarms and the command log |
| 8 | The chat, opened | What a question goes to. **The tour asks nothing** |
| 9 | The whole site | That the scene is yours again |

The turbine of stops 4 to 6 is the one with the most to tell when the tour starts: one with a gearbox alarm; else one with any alarm or stopped by a fault; else one whose gearbox is past the early warning; else one that a command or its controller holds down; else the one that delivers the most. The component of stop 6 is the one in the worst condition, and the gearbox when nothing is wrong.

**The way through it.**

| To | Do |
|---|---|
| Go on, go back | **Next** and **Back**, or the right and left arrow keys, or Page Down and Page Up, which is what a presenter's clicker sends |
| Hold the tour at a stop | **Wait**, or the space bar. **Go on** returns the camera to the stop and starts its time again |
| Take over | Drag the scene, turn the wheel, select a turbine, open the chat: the tour waits at once, and what you chose stays on the screen |
| Have it start again after the last stop | **Repeat**. For a screen that nobody attends |
| End it | **End**, **End tour** in the top bar, or Esc. What is on the screen stays; the chat goes back to how it was |

`?tour` in the address starts a tour with the first values, and `?tour=loop` starts one that repeats; with `?sample` in front (`?sample&tour=loop`) the same on sample values. Not tried on a tenant: whether the address keeps these words through the sign-in. The button does not need them.

**What a tour does not do.** It sends no question to the data agent, starts no fault and sends no command; a test reads the code for that (`app/test/tour.spec.ts`). It selects one turbine, and the panel of a selected turbine reads that turbine's trend, as it does for a click. So a tour that repeats for hours asks Fabric for what the open page asks anyway, the live values every five seconds, plus one trend a round.

## The exploded view

Select a turbine, then **Exploded view: take the turbine apart** in its panel. The cover of the nacelle lifts off and turns to glass, the rotor stops with one blade upright, and the turbine comes apart into eleven components, each with a label and a line to its part. **Put the turbine back together**, the Esc key or another turbine closes it, and the camera goes back to where it stood. Dragging and scrolling work as before, and you can go much closer than in the view of the whole turbine. With the chat hidden the parts get more of the page.

The eleven are the component types of the reference data (`ref_components`), under the same names, so each part on the page is one the data agent and the ontology know.

| Component | Live values | What marks it |
|---|---|---|
| Blade set | None: no signal of the telemetry belongs to the blades | An alarm on `blades` |
| Pitch system | Pitch angle | An alarm on `pitch system` |
| Rotor hub | Rotor speed | Nothing in the alarm catalogue names it |
| Main bearing | Temperature | Nothing in the alarm catalogue names it |
| Gearbox | Vibration, oil temperature, bearing temperature, oil pressure | An alarm on `gearbox`. Amber before any alarm: 4.0 mm/s or 72 °C |
| Generator | Winding and bearing temperature | An alarm on `generator` |
| Converter | Active power | An alarm on `converter` |
| Transformer | Temperature | Nothing in the alarm catalogue names it |
| Hydraulic unit | Pressure | An alarm on `hydraulic system` |
| Yaw system | Yaw error | An alarm on `yaw system`. Amber when the yaw error is over 6° |
| Tower | Vibration | An alarm on `tower` |

- **Green**: no alarm on the component. **Amber**: a value past a level worth watching. **Red**: a warning or critical alarm of the turbine controller is active on it (`ActiveAlarms()`), or the gearbox is at the level of its first alarm. Alarms of severity `info`, such as a cable untwist, mark nothing.
- An alarm belongs to a component by the component name it carries, which is the `component` column of the alarm catalogue. Alarms of the controller, the grid and SCADA belong to none.
- The 6° of the yaw error is the twin's own level. The controller has no alarm on the yaw error.
- The label shows the first two values and, under them, the part number and the serial number of the component that is installed in this turbine, for example `FD-3P-97 · S/N GBX94214382`. The list in the turbine panel shows all values and the codes of the active alarms, and the same two numbers.
- Selecting that line of numbers in the list opens it: who made the part, and the spare parts the stores list for that kind of component, each with how many are on hand and how many days a new one takes. An amber `!` after the numbers says that the stores are out of one of them. For the gearbox that is the complete exchange unit: none on hand, 140 days.
- Part numbers and spare parts are the reference data the app was built with (`data/reference/components.csv` and `spare_parts.csv`, the tables `ref_components` and `ref_spare_parts` of the Lakehouse), so a number on the page is one the data agent knows. The stock is the figure of that file, not a count of today: the app does not read the stores.
- Pointing at a part marks its row in the list, and pointing at a row marks the part.
- The speech bubble at the end of a row sends a question about that component to the data agent, for example `What stops and work orders has the gearbox of WT-07 had?`.

What it is not: the machinery is a drawing of a common layout (main bearing, a three-stage gearbox and the generator in line on a bedplate, converter and transformer at the back, a hydraulic unit beside the main shaft, the yaw ring on the tower). It is not the model of a real machine, and its sizes are estimates. While a turbine is open its rotor stands still on the page; the values on the labels stay live.

## The simulation

The preview, and the app with `?sample`, run on a simulation inside the page (`data/sampleProvider.ts`). It gives each signal the level the edge simulator gives it and keeps the three standing conditions of the data: WT-05 yawed, WT-07 with a warm gearbox, WT-09 with eroded blades. **Simulate a gearbox fault** takes one turbine through the gearbox alarms of the alarm catalogue in five minutes:

| Seconds | What happens |
|---|---|
| 26 | Vibration passes 4.0 mm/s, the early warning: nacelle amber, and the gearbox amber in the exploded view |
| 42 | `GBX-VIB-HIGH` (5.5 mm/s, warning): nacelle and gearbox red |
| 62 | `GBX-OIL-TEMP-HIGH` (78 °C, warning) |
| 68 | `GBX-VIB-CRIT` (8.0 mm/s, critical): the turbine is derated to 30% of rated power and pitches its blades out |
| 104 | `GBX-OIL-TEMP-CRIT` (88 °C, critical): four active alarms |
| 150 | `GBX-OIL-TEMP-TRIP` (96 °C): the turbine stops, state `FAULT`, blades feathered |
| 215 | Restart. The alarms clear as the oil cools, the last at 235 |
| 300 | Vibration and oil temperature are back to normal |

Codes, levels, severities and what the controller does are those of `data/reference/alarm_codes.csv`, and a test compares them. The times are invented: the edge simulator takes minutes over the same sequence ([02-demo-runbook.md](../docs/02-demo-runbook.md)).

## The workbench

```bash
cd app
npm install          # with npm 10.9.9 this stopped with an error here; npm 12 worked, and so does npm 10.9.9 with --no-package-lock --legacy-peer-deps
npm test             # 148 tests: site data, simulation, components, the opened turbine, possible power, both routes, the functions against stand-ins for Fabric
npm run typecheck
npm run preview      # rebuilds preview/windfarm-twin-preview.html
npm install --no-save playwright && npm run screenshots   # nine pictures of the preview, needs Chrome; the last one waits a minute for the possible power to settle
```

The tests run the function code against stand-ins: a pretend Fabric API, a pretend Eventhouse, and the reference server of the Model Context Protocol SDK in the place of the data agent. They show that the code does what it should with the answers it expects. They cannot show that Fabric gives those answers; the connection check in the app does that after deployment.
