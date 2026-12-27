import { computed, signal } from '@angular/core';
import { HelperStep } from './interfaces/helper-step';

/**
 * A helper's timeline (a subagent or the browser helper at work under its step): each of its steps with what it did
 * and its reasoning. The turn sends "child" lines: "step 3 · browser click → thinking" (an act) or { step, think }.
 */
export class HelperLog {
  readonly steps = signal<HelperStep[]>([]);
  /** The latest step's number, for the timeline's head. */
  readonly lastStep = computed(() => this.steps().at(-1)?.step ?? 0);

  /** The reasoning of a step. */
  addThink(step: number | string, text: string): void {
    this.update(step, (entry) => ({ ...entry, think: String(text ?? '').trim() }));
  }

  /** A line of what the helper did: "step 3 · browser click → thinking". */
  addAct(line: string): void {
    const found = String(line ?? '').match(/^step (\d+)\s*[·:-]?\s*([\s\S]*)$/);
    const act = (found ? found[2] : String(line ?? '')).replace(/\s*→\s*thinking$/, '').trim();
    this.update(found ? found[1] : 0, (entry) =>
      act && act !== 'thinking' && !entry.acts.includes(act) ? { ...entry, acts: [...entry.acts, act] } : entry,
    );
  }

  toggle(step: number): void {
    this.update(step, (entry) => ({ ...entry, open: !entry.open }));
  }

  /** Changes one step (made when it is new; step 0 means the latest one). */
  private update(step: number | string, change: (entry: HelperStep) => HelperStep): void {
    this.steps.update((all) => {
      const number = Number(step) || all.at(-1)?.step || 1;
      const known = all.find((entry) => entry.step === number);
      const entry = change(known ?? { step: number, acts: [], think: '', open: false });
      const rest = all.filter((other) => other.step !== number);
      return [...rest, entry].sort((a, b) => a.step - b.step);
    });
  }
}
