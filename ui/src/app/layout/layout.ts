import { Service, inject, signal } from '@angular/core';
import { WindowMemory } from '../window-memory/window-memory';

/** How the window is laid out now: the sidebar folded into a column of buttons, the settings dialog open. */
@Service()
export class Layout {
  private readonly memory = inject(WindowMemory);

  /** The sidebar folded into a narrow column of buttons (remembered). */
  readonly rail = signal(this.memory.get('rail', false));
  readonly settingsOpen = signal(false);
  /** The side panel on the right (files, terminal, browser) is open (remembered). */
  readonly panelOpen = signal(this.memory.get('panelOpen', false));
  /** The settings section to show (general, chat, conn, cli ...). */
  readonly settingsSection = signal('general');

  /** Opens the settings at a section. */
  openSettings(section = 'general'): void {
    this.settingsSection.set(section);
    this.settingsOpen.set(true);
  }

  togglePanel(): void {
    this.setPanel(!this.panelOpen());
  }

  setPanel(open: boolean): void {
    this.panelOpen.set(open);
    this.memory.set('panelOpen', open);
  }

  setRail(folded: boolean): void {
    this.rail.set(folded);
    this.memory.set('rail', folded);
  }
}
