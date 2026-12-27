import { MenuEntry } from './menu-entry';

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
