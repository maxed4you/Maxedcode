import { Service, inject, signal } from '@angular/core';
import { WindowMemory } from '../window-memory/window-memory';

/** How the window is laid out now: the sidebar folded into a column of buttons, the settings dialog open. */
@Service()
export class Layout {
  private readonly memory = inject(WindowMemory);

  /** The sidebar folded into a narrow column of buttons (remembered). */
  readonly rail = signal(this.memory.get('rail', false));
  readonly settingsOpen = signal(false);

  setRail(folded: boolean): void {
    this.rail.set(folded);
    this.memory.set('rail', folded);
  }
}
