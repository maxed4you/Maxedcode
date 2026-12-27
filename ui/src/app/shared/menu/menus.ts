import { Service, signal } from '@angular/core';

/** One row of a menu. `label` is a text already in the user's language (Language.text). */
export interface MenuItem {
  label: string;
  /** A second, smaller line under the label. */
  sub?: string;
  /** A value shown on the right ("32K"). */
  value?: string;
  /** An icon of icons.ts. */
  icon?: string;
  /** A check mark: the row is the current choice. */
  checked?: boolean;
  /** Red: the row deletes or stops something. */
  danger?: boolean;
  /** A tooltip. */
  title?: string;
  /** A longer description, shown in a box under the list while the row is highlighted. */
  detail?: string;
  /** The rows of a menu that opens beside this row. */
  submenu?: () => MenuItem[];
  run?: () => void;
}

/** A heading between rows. */
export interface MenuHeading {
  heading: string;
}

/** A line between rows. */
export const SEPARATOR = '-';

export type MenuEntry = MenuItem | MenuHeading | typeof SEPARATOR;

export interface MenuOptions {
  /** Where it opens: above the anchor when there is room ("auto"), below it, or right-aligned to it. */
  align?: 'auto' | 'below' | 'right';
  /** The first row is highlighted and the arrow keys move through the rows (a menu opened from the input). */
  keyboard?: boolean;
  /** An extra class on the menu. */
  cssClass?: string;
}

export interface OpenMenu {
  anchor: HTMLElement;
  entries: MenuEntry[];
  options: MenuOptions;
}

/** Menus that open over the window: menus.show(button, entries). One at a time; MenuHost draws it. */
@Service()
export class Menus {
  private closedAt = { anchor: null as HTMLElement | null, time: 0 };

  /** The menu shown now, or null. */
  readonly current = signal<OpenMenu | null>(null);

  /** Opens a menu at an element. Entries that are null or false are left out (a row only some cases have). */
  show(anchor: HTMLElement, entries: (MenuEntry | null | false)[], options: MenuOptions = {}): void {
    // a click on the button whose menu was just closed by that very click only closes it
    if (this.closedAt.anchor === anchor && Date.now() - this.closedAt.time < 700) {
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

export function isItem(entry: MenuEntry): entry is MenuItem {
  return typeof entry === 'object' && 'label' in entry;
}

export function isHeading(entry: MenuEntry): entry is MenuHeading {
  return typeof entry === 'object' && 'heading' in entry;
}
