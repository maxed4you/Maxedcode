import { Component, ElementRef, afterRenderEffect, computed, inject, signal, viewChild } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../icon/icon';
import { MenuEntry, MenuItem } from '../interfaces/menu-entry';
import { SEPARATOR } from '../constants/separator';
import { isHeading, isItem } from '../menu-rows';
import { Menus } from '../menus';

const ROWS_WITHOUT_SEARCH = 15;

/** Draws the menu Menus has open (one place in the window: the app shell) and its submenu. */
@Component({
  selector: 'mx-menu-host',
  imports: [Icon, LanguagePipe],
  templateUrl: './menu-host.html',
  styleUrl: './menu-host.scss',
  host: {
    '(document:mousedown)': 'closeOnClickOutside($event)',
    '(document:keydown)': 'useKey($event)',
    '(window:resize)': 'menus.close()',
    // a press that never reached the page (another program, the title bar) still closes the menu
    '(window:blur)': 'menus.close()',
  },
})
export class MenuHost {
  protected readonly menus = inject(Menus);
  private readonly menuBox = viewChild<ElementRef<HTMLElement>>('menu');
  private readonly submenuBox = viewChild<ElementRef<HTMLElement>>('submenu');

  protected readonly separator = SEPARATOR;
  protected readonly isItem = isItem;
  protected readonly isHeading = isHeading;
  protected readonly filter = signal('');
  protected readonly selected = signal(-1);
  protected readonly submenu = signal<{ row: HTMLElement; items: MenuItem[] } | null>(null);

  /** The rows to show: all, or those matching the search field of a long list. */
  protected readonly entries = computed<MenuEntry[]>(() => {
    const open = this.menus.current();
    const words = this.filter().trim().toLowerCase();
    if (!open) return [];
    if (!words) return open.entries;
    return open.entries.filter((entry) => isItem(entry) && entry.label.toLowerCase().includes(words));
  });
  protected readonly items = computed(() => this.entries().filter(isItem));
  protected readonly searchable = computed(() => (this.menus.current()?.entries.filter(isItem).length ?? 0) > ROWS_WITHOUT_SEARCH);
  protected readonly detail = computed(() => this.items()[this.selected()]?.detail ?? '');
  protected readonly hasDetails = computed(() => this.items().some((item) => item.detail));

  constructor() {
    afterRenderEffect(() => this.placeMenus());
  }

  protected pick(item: MenuItem, row: HTMLElement): void {
    if (item.submenu) {
      this.submenu.set({ row, items: item.submenu() });
      return;
    }
    this.closeAll();
    item.run?.();
  }

  protected highlight(item: MenuItem, row: HTMLElement): void {
    this.selected.set(this.items().indexOf(item));
    this.submenu.set(item.submenu ? { row, items: item.submenu() } : null);
  }

  protected pickFromSubmenu(item: MenuItem): void {
    this.closeAll();
    item.run?.();
  }

  protected closeOnClickOutside(event: MouseEvent): void {
    const target = event.target as Node;
    const inside = this.menuBox()?.nativeElement.contains(target) || this.submenuBox()?.nativeElement.contains(target);
    if (this.menus.current() && !inside) this.closeAll();
  }

  protected useKey(event: KeyboardEvent): void {
    const open = this.menus.current();
    if (!open) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      this.closeAll();
      return;
    }
    const count = this.items().length;
    if (!open.options.keyboard || !count) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      this.selected.update((n) => (n + (event.key === 'ArrowDown' ? 1 : -1) + count) % count);
    } else if ((event.key === 'Enter' || event.key === 'Tab') && this.selected() >= 0) {
      event.preventDefault();
      const item = this.items()[this.selected()];
      this.closeAll();
      item.run?.();
    }
  }

  private closeAll(): void {
    this.submenu.set(null);
    this.filter.set('');
    this.selected.set(-1);
    this.menus.close();
  }

  /** After drawing: the menu goes next to its button, never out of the window. */
  private placeMenus(): void {
    const open = this.menus.current();
    const menu = this.menuBox()?.nativeElement;
    if (open && menu) {
      if (open.options.keyboard && this.selected() < 0) this.selected.set(0);
      placeAt(menu, open.anchor.getBoundingClientRect(), open.options.align ?? 'auto');
    }
    const sub = this.submenu();
    const subBox = this.submenuBox()?.nativeElement;
    if (sub && subBox) placeBeside(subBox, sub.row.getBoundingClientRect());
  }
}

function placeAt(menu: HTMLElement, anchor: DOMRect, align: 'auto' | 'below' | 'right'): void {
  menu.style.maxHeight = '';
  const above = anchor.top - menu.offsetHeight - 6;
  const below = !(above > 8 && align !== 'below');
  menu.style.top = (below ? anchor.bottom + 6 : above) + 'px';
  // opened below: never past the bottom of the window, the list scrolls instead
  if (below) menu.style.maxHeight = Math.max(120, Math.min(menu.offsetHeight, innerHeight - anchor.bottom - 14)) + 'px';
  const left = align === 'right' ? anchor.right - menu.offsetWidth : anchor.left;
  menu.style.left = Math.max(8, Math.min(left, innerWidth - menu.offsetWidth - 8)) + 'px';
}

function placeBeside(menu: HTMLElement, row: DOMRect): void {
  menu.style.top = Math.max(8, Math.min(row.top - 6, innerHeight - menu.offsetHeight - 8)) + 'px';
  let left = row.right + 6;
  if (left + menu.offsetWidth > innerWidth - 8) left = row.left - menu.offsetWidth - 6;
  menu.style.left = left + 'px';
}
