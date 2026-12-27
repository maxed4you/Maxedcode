import { MenuEntry, MenuHeading, MenuItem } from './interfaces/menu-entry';

export function isItem(entry: MenuEntry): entry is MenuItem {
  return typeof entry === 'object' && 'label' in entry;
}

export function isHeading(entry: MenuEntry): entry is MenuHeading {
  return typeof entry === 'object' && 'heading' in entry;
}
