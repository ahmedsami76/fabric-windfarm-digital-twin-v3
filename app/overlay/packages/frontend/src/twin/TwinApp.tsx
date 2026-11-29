/**
 * The wind farm twin: the 3D scene with its panels. It asks the provider for new values every five
 * seconds and gives them to the scene and the panels.
 *
 * The guided tour runs from here too: `data/tour.ts` says where it stops and what it says, this file
 * turns a stop into a selection, an opened turbine and an open panel, and the scene flies to the place.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { TwinView } from './TwinView';
import { type PartKey, faultCount } from './data/components';
import type { LiveState } from './data/contract';
import { compass, siteFigures } from './data/figures';
import { NOTABLE_SHARE, POSSIBLE_HINT, PerformanceWindow, type SitePerformance, dollars } from './data/performance';
import { type Freshness, STOPPED_HINT, type TwinDataProvider, ageText, freshnessOf, pollDelay } from './data/provider';
import { SITE } from './data/site';
import { type TourKey, type TourStop, type TourSubject, stepAfter, tourKey, tourRequested, tourStops, tourSubject } from './data/tour';
import type { SceneEngine } from './scene/SceneEngine';
import './twin.css';
import { ChatPanel } from './ui/ChatPanel';
import { TourBar } from './ui/TourBar';
import { errorText } from './ui/format';
import { AlarmFeed, Diagnostics, FleetList, TurbinePanel } from './ui/panels';

/** A guided tour that is under way. */
interface TourRun {
  step: number;
  /** The turbine and the component this round visits, chosen from the values at its start. */
  subject: TourSubject;
  /** It waits: somebody asked it to, or took the camera or a panel. */
  paused: boolean;
  /** It starts again after its last stop. */
  loop: boolean;
  /** Counts each time a stop is shown, so that the time of the stop starts again. */
  shown: number;
}

function useNow(everyMs: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), everyMs);
    return () => window.clearInterval(timer);
  }, [everyMs]);
  return now;
}


export function TwinApp({ provider }: { provider: TwinDataProvider }) {
  const [live, setLive] = useState<LiveState | null>(null);
  /** Possible power against delivered power, from the readings of the last minutes. */
  const [performance, setPerformance] = useState<SitePerformance | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  /** The turbine that is shown taken apart. It closes when another turbine is selected. */
  const [opened, setOpened] = useState<string | null>(null);
  const [hotPart, setHotPart] = useState<PartKey | null>(null);
  const [chatOpen, setChatOpen] = useState(true);
  const [chatRequest, setChatRequest] = useState<{ key: number; question: string } | null>(null);
  const [checking, setChecking] = useState(false);
  const [tour, setTour] = useState<TourRun | null>(null);
  /** Changes when the tour arrives at a stop: the scene then flies to the place of that stop. */
  const [frameKey, setFrameKey] = useState(0);
  /** `?tour` or `?tour=loop` in the address: a tour that starts by itself with the first values. */
  const [wanted, setWanted] = useState(() => tourRequested());
  /** Whether the chat was open when the tour began: it is put back that way at the end. */
  const chatBefore = useRef(true);
  const engine = useRef<SceneEngine | null>(null);
  const now = useNow(1000);

  useEffect(() => {
    let stop = false;
    let timer = 0;
    const readings = new PerformanceWindow();
    setPerformance(null);
    const poll = async () => {
      let failed = false;
      let route: 'eventhouse' | 'lakehouse' | 'sample' | undefined;
      try {
        const state = await provider.getLiveState();
        if (stop) return;
        route = state.route;
        readings.add(state);
        setLive(state);
        setPerformance(readings.site());
        setError(null);
      } catch (e) {
        if (stop) return;
        failed = true;
        setError(errorText(e));
      }
      timer = window.setTimeout(poll, pollDelay(route, failed));
    };
    void poll();
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
  }, [provider]);

  const kpi = useMemo(() => siteFigures(live), [live]);

  const ageS = live?.asOf ? Math.max(0, Math.round((now - new Date(live.asOf).getTime()) / 1000)) : null;
  const freshness: Freshness = freshnessOf(live, ageS, error !== null);
  const badge: Record<Freshness, string> = {
    loading: 'Connecting…',
    live: `Live · ${ageS ?? 0} s ago`,
    delayed: `Lakehouse copy · ${ageText(ageS)} behind`,
    stale: `Stale · last value ${ageText(ageS)} ago`,
    silent: live?.route === 'lakehouse' ? 'No telemetry in the last hour' : 'No telemetry in the last 10 minutes',
    sample: 'Sample data',
    error: 'Not connected',
  };
  const badgeTitle =
    freshness === 'delayed'
      ? 'These values come from the copies of the tables in the Lakehouse, which are written every few minutes. Open the connection check to see why the Eventhouse is not used.'
      : freshness === 'stale' || freshness === 'silent'
        ? `${STOPPED_HINT} Select the badge for the connection check.`
        : 'Open the connection check';

  const select = useCallback((id: string | null) => {
    setSelected(id);
    setOpened((open) => (open === id ? open : null));
    setHotPart(null);
  }, []);
  const exploded = selected !== null && opened === selected;
  const tourOn = tour !== null;
  useEffect(() => {
    if (!exploded || tourOn) return undefined; // on a tour, Esc ends the tour and leaves the turbine as it is
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpened(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [exploded, tourOn]);

  // The chat and the tour's caption cover part of the scene: when either comes or goes, an opened turbine is
  // fitted to what is left.
  useEffect(() => {
    engine.current?.reframe();
  }, [chatOpen, tourOn]);

  // ---------------------------------------------------------------- the guided tour

  const stops = useMemo(() => (tour ? tourStops(tour.subject, live, performance, tour.loop) : []), [tour, live, performance]);
  /** Put a stop on the screen: what is selected, what is open, and the camera at its place. */
  const showStop = (stop: TourStop) => {
    const view = stop.view;
    setSelected(view.kind === 'site' ? null : view.turbineId);
    setOpened(view.kind === 'opened' ? view.turbineId : null);
    setHotPart(view.kind === 'opened' ? view.part : null);
    setChatOpen(stop.focus === 'chat');
    setFrameKey((key) => key + 1);
  };
  /** Start a round at its first stop. It visits the turbine that has the most to tell right now. */
  const startTour = (loop: boolean, shown = 1) => {
    const subject = tourSubject(live);
    if (!tour) chatBefore.current = chatOpen;
    setTour({ step: 0, subject, paused: false, loop, shown });
    showStop(tourStops(subject, live, performance, loop)[0]);
  };
  /** Go to a stop, or back to the one the tour waits at, and let its time start again. */
  const goTo = (step: number) => {
    if (!tour || !stops[step]) return;
    setTour({ ...tour, step, paused: false, shown: tour.shown + 1 });
    showStop(stops[step]);
  };
  /** End the tour where it is. What is on the screen stays; the chat goes back to how it was. */
  const endTour = () => {
    if (!tour) return;
    setTour(null);
    setHotPart(null);
    setChatOpen(chatBefore.current);
  };
  const nextStop = () => {
    if (!tour) return;
    const next = stepAfter(tour.step, stops.length, tour.loop);
    if (next === null) endTour();
    else if (next === 0) startTour(true, tour.shown + 1); // a new round looks at the site as it is by then
    else goTo(next);
  };
  /** The tour waits when somebody takes the camera, a turbine or a panel: what they chose stays on the screen. */
  const pauseTour = useCallback(() => setTour((run) => (run && !run.paused ? { ...run, paused: true } : run)), []);

  // The time of a stop. The timer calls whatever `nextStop` is by then: the values have moved on meanwhile.
  const keys = useRef<Record<TourKey, () => void>>({ next: () => undefined, back: () => undefined, pause: () => undefined, end: () => undefined });
  useEffect(() => {
    keys.current = {
      next: nextStop,
      back: () => goTo(Math.max(0, (tour?.step ?? 0) - 1)),
      pause: () => (tour?.paused ? goTo(tour.step) : pauseTour()),
      end: endTour,
    };
  });
  const step = tour?.step ?? -1;
  const waiting = tour?.paused ?? false;
  const shown = tour?.shown ?? 0;
  const seconds = stops[step]?.seconds ?? 0;
  useEffect(() => {
    if (step < 0 || waiting || seconds <= 0) return undefined;
    const timer = window.setTimeout(() => keys.current.next(), seconds * 1000);
    return () => window.clearTimeout(timer);
  }, [step, waiting, shown, seconds]);

  // The keys of a presenter's clicker, and Esc. Not while the connection check is open.
  useEffect(() => {
    if (!tourOn || checking) return undefined;
    const onKey = (event: KeyboardEvent) => {
      const target = event.target instanceof Element ? event.target : null;
      const action = tourKey(event.key, {
        typing: Boolean(target?.closest('input, textarea, select, [contenteditable="true"]')),
        onControl: Boolean(target?.closest('button, a')),
        modified: event.ctrlKey || event.altKey || event.metaKey,
      });
      if (!action) return;
      event.preventDefault();
      keys.current[action]();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [tourOn, checking]);

  // A tour asked for in the address starts with the first values, once.
  useEffect(() => {
    if (!live || !wanted) return;
    setWanted(null);
    startTour(wanted === 'loop');
    // Only the first values start it; what `startTour` reads is of that moment.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, wanted]);

  /** A selection somebody made by hand, in the scene or in a panel. */
  const choose = useCallback(
    (id: string | null) => {
      pauseTour();
      select(id);
    },
    [pauseTour, select]
  );

  const selectedLive = live?.turbines.find((t) => t.id === selected);
  // "Ends in 12 min" counts on the clock the times were written by. For Fabric that is the present; the
  // simulation has a clock of its own, which the preview can move ahead.
  const dataNow = live?.source === 'sample' && live.asOf ? new Date(live.asOf).getTime() : now;
  const ask = (question: string) => {
    pauseTour();
    setChatOpen(true);
    setChatRequest({ key: Date.now(), question });
  };
  const stop = tour ? stops[tour.step] : undefined;
  const rootClass = ['twin-root', selected ? 'has-selection' : '', exploded ? 'is-open' : '', chatOpen ? 'chat-open' : '', tour ? 'on-tour' : ''].filter(Boolean).join(' ');

  return (
    <div className={rootClass} data-tour-focus={stop?.focus ?? undefined}>
      <TwinView live={live} selected={selected} exploded={exploded} hotPart={hotPart} onPart={setHotPart} onSelect={choose} engineRef={engine} frameKey={frameKey} onTouch={pauseTour} />

      <header className="twin-panel twin-top">
        <div className="twin-title">
          <b>{SITE.site.name}</b>
          <span>
            {SITE.site.operator} · {SITE.turbines.length} × {(SITE.turbineModel.ratedPowerKw / 1000).toFixed(1)} MW
          </span>
        </div>
        <div className="twin-kpi">
          <span>Site power</span>
          <b>
            {live ? kpi.powerMw.toFixed(1) : '–'}
            <small>MW</small>
          </b>
          <i className="meter">
            <i style={{ width: `${Math.min(100, (kpi.powerMw / SITE.site.capacityMw) * 100)}%` }} />
          </i>
        </div>
        <div className="twin-kpi twin-possible-kpi" title={POSSIBLE_HINT}>
          <span>Below possible</span>
          <b className={performance?.settled && performance.gapShare >= NOTABLE_SHARE ? 'gap' : ''}>
            {performance?.settled ? (performance.gapShare * 100).toFixed(1) : '–'}
            <small>%</small>
          </b>
          <em>
            {performance?.settled
              ? `${(performance.gapKw / 1000).toFixed(2)} MW · ${dollars(performance.usdPerHour)} an hour · 5 min average`
              : live?.route === 'lakehouse'
                ? 'needs the live route'
                : 'after a minute of readings'}
          </em>
        </div>
        <div className="twin-kpi">
          <span>Wind at the met mast</span>
          <b>
            {kpi.wind ? kpi.wind.windSpeed.toFixed(1) : '–'}
            <small>m/s</small>
          </b>
          {kpi.wind ? (
            <em>
              <svg viewBox="-10 -10 20 20" width="14" height="14" style={{ transform: `rotate(${kpi.wind.windDirection + 180}deg)` }} aria-hidden="true">
                <path d="M0,-8 L5,6 L0,3 L-5,6 Z" fill="currentColor" />
              </svg>
              from {compass(kpi.wind.windDirection)}
            </em>
          ) : null}
        </div>
        <div className="twin-kpi">
          <span>Producing</span>
          <b>
            {live ? kpi.producing : '–'}
            <small>of {SITE.turbines.length}</small>
          </b>
        </div>
        <div className="twin-kpi">
          <span>Active alarms</span>
          <b className={live && faultCount(live.alarms) > 0 ? 'bad' : ''}>{live ? faultCount(live.alarms) : '–'}</b>
        </div>
        {kpi.limited !== null ? (
          <div className="twin-kpi" title="Turbines that a command holds below their rated power, from the command log of the edge">
            <span>Limited by command</span>
            <b className={kpi.limited > 0 ? 'limit' : ''}>
              {kpi.limited}
              <small>of {SITE.turbines.length}</small>
            </b>
          </div>
        ) : null}
        <div className="twin-spacer" />
        <button type="button" className={`twin-badge ${freshness}`} onClick={() => setChecking(true)} title={badgeTitle}>
          <i />
          {badge[freshness]}
        </button>
        <div className="twin-top-buttons">
          <button type="button" className="twin-button twin-whole" onClick={() => { choose(null); engine.current?.overview(); }}>
            Whole site
          </button>
          <button
            type="button"
            className={tour ? 'twin-button twin-tour-start on' : 'twin-button twin-tour-start'}
            aria-pressed={tourOn}
            disabled={!live}
            onClick={() => (tour ? endTour() : startTour(false))}
            title={live ? (tour ? 'End the guided tour (Esc)' : 'A guided tour of the twin: it moves the camera and says what is on the screen. It sends no question and no command.') : 'The tour starts when the first values have arrived'}
          >
            {tour ? 'End tour' : 'Tour'}
          </button>
        </div>
      </header>
      {tour && stop ? (
        <TourBar
          stop={stop}
          step={tour.step}
          count={stops.length}
          paused={tour.paused}
          loop={tour.loop}
          shown={tour.shown}
          onBack={() => keys.current.back()}
          onNext={() => keys.current.next()}
          onPause={pauseTour}
          onResume={() => goTo(tour.step)}
          onLoop={() => setTour({ ...tour, loop: !tour.loop })}
          onEnd={endTour}
        />
      ) : null}

      <FleetList live={live} selected={selected} onSelect={choose} />
      <AlarmFeed alarms={live?.alarms ?? []} commands={live?.commands ?? null} route={live?.route ?? ''} onSelect={choose} />
      {selected ? (
        <TurbinePanel
          key={selected}
          turbineId={selected}
          turbine={selectedLive}
          performance={performance?.turbines.find((p) => p.id === selected) ?? null}
          alarms={(live?.alarms ?? []).filter((a) => a.turbineId === selected)}
          commands={live?.commands ?? null}
          route={live?.route ?? ''}
          now={dataNow}
          provider={provider}
          exploded={exploded}
          onExplode={(open) => {
            pauseTour();
            setOpened(open ? selected : null);
          }}
          hotPart={hotPart}
          onHotPart={setHotPart}
          onClose={() => choose(null)}
          onAsk={ask}
          showPart={stop?.key === 'part' && stop.view.kind === 'opened' ? stop.view.part : null}
        />
      ) : null}
      <ChatPanel
        provider={provider}
        request={chatRequest}
        open={chatOpen}
        onToggle={() => {
          pauseTour();
          setChatOpen((o) => !o);
        }}
      />

      {error && freshness === 'error' ? (
        <button type="button" className="twin-toast" onClick={() => setChecking(true)}>
          The live values could not be read: {error} <u>Open the connection check</u>
        </button>
      ) : null}
      {checking ? <Diagnostics provider={provider} lastError={error} onClose={() => setChecking(false)} /> : null}
    </div>
  );
}
