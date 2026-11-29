/**
 * The caption of the guided tour: where the tour is, what is on the screen, and the way on. The tour itself,
 * its stops and its words, is `data/tour.ts`; the page (`TwinApp.tsx`) moves the camera.
 */
import type { TourStop } from '../data/tour';

interface TourBarProps {
  stop: TourStop;
  step: number;
  count: number;
  paused: boolean;
  /** The tour starts again after its last stop. */
  loop: boolean;
  /** Changes whenever the stop is shown anew, so that the line that shows its time starts again. */
  shown: number;
  onBack: () => void;
  onNext: () => void;
  onPause: () => void;
  onResume: () => void;
  onLoop: () => void;
  onEnd: () => void;
}

export function TourBar({ stop, step, count, paused, loop, shown, onBack, onNext, onPause, onResume, onLoop, onEnd }: TourBarProps) {
  const last = step === count - 1;
  return (
    <section className={paused ? 'twin-panel twin-tour paused' : 'twin-panel twin-tour'} aria-label="Guided tour">
      <header>
        <span>
          Tour · {step + 1} of {count}
          {paused ? ' · waiting' : ''}
        </span>
        <b aria-live="polite">{stop.title}</b>
      </header>
      <p>{stop.text}</p>
      <footer>
        <button type="button" className="twin-button" onClick={onBack} disabled={step === 0} title="The stop before (left arrow)">
          Back
        </button>
        <button type="button" className="twin-button" onClick={paused ? onResume : onPause} title={paused ? 'Go back to this stop and go on (space bar)' : 'Wait at this stop (space bar)'}>
          {paused ? 'Go on' : 'Wait'}
        </button>
        <button type="button" className="twin-button" onClick={onNext} title={last ? (loop ? 'From the first stop again (right arrow)' : 'End the tour (right arrow)') : 'The next stop (right arrow)'}>
          {last ? (loop ? 'Again' : 'Finish') : 'Next'}
        </button>
        <i className="time" aria-hidden="true">
          <i key={`${step}-${shown}`} style={{ animationDuration: `${stop.seconds}s` }} />
        </i>
        <button type="button" className={loop ? 'twin-button on' : 'twin-button'} aria-pressed={loop} onClick={onLoop} title="Start again after the last stop, until the tour is ended">
          Repeat
        </button>
        <button type="button" className="twin-button" onClick={onEnd} title="End the tour (Esc)">
          End
        </button>
      </footer>
    </section>
  );
}
