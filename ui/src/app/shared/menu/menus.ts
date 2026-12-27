import { Service, signal } from '@angular/core';
import { MenuEntry } from './interfaces/menu-entry';
import { MenuOptions, OpenMenu } from './interfaces/menu-options';

/** Menus that open over the window: menus.show(button, entries). One at a time; MenuHost draws it. */
@Service()
export class Menus {
  private closedAt = { anchor: null as HTMLElement | null, time: 0 };

  /** The menu shown now, or null. */
  readonly current = signal<OpenMenu | null>(null);

  /** Opens a menu at an element. Entries that are null or false are left out (a row only some cases have). */
  show(anchor: HTMLElement, entries: (MenuEntry | null | false)[], options: MenuOptions = {}): void {
    // a click on the button whose menu was just closed by that very click only closes it (a menu of the input,
    // shown again on every key, is never such a click)
    if (!options.keyboard && this.closedAt.anchor === anchor && Date.now() - this.closedAt.time < 700) {
      this.closedAt = { anchor: null, time: 0 };
      return;
    }
    const shown = entries.filter((entry): entry is MenuEntry => !!entry);
    this.current.set(shown.length ? { anchor, entries: shown, options } : null);
  }

  close(): void {
    const open = this.current();
    if (open) this.closedAt = { anchor: open.anchor, time: Date.now() };
    this.current.set(null);
  }
}
