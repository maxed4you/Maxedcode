import { Component, DestroyRef, ElementRef, afterNextRender, afterRenderEffect, inject, viewChild } from '@angular/core';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Icon } from '../../shared/icon/icon';
import { SEPARATOR } from '../../shared/menu/constants/separator';
import { Menus } from '../../shared/menu/menus';
import { ResizeHandle } from '../../shared/resize-handle/resize-handle';
import { BrowserView } from '../browser-view/browser-view';
import { ChangesView } from '../changes-view/changes-view';
import { START_PAGE } from '../constants/start-page';
import { FileExplorer } from '../file-explorer/file-explorer';
import { FilePreview } from '../file-preview/file-preview';
import { PanelTab, PanelTabKind } from '../interfaces/panel-tab';
import { Panel } from '../panel';
import { PanelStart } from '../panel-start/panel-start';
import { TerminalView } from '../terminal-view/terminal-view';

/** The icon of each kind of tab. */
const TAB_ICONS: Record<PanelTabKind, string> = {
  files: 'folder',
  file: 'file',
  terminal: 'terminal',
  browser: 'globe',
  changes: 'pencil',
};

/**
 * The panel on the right: its tabs and the one shown. A tab that is not shown stays on the page, hidden, and so
 * does the whole panel when it is closed: a terminal keeps its screen and a web page does not load again.
 */
@Component({
  selector: 'mx-side-panel',
  imports: [BrowserView, ChangesView, FileExplorer, FilePreview, Icon, LanguagePipe, PanelStart, ResizeHandle, TerminalView],
  templateUrl: './side-panel.html',
  styleUrl: './side-panel.scss',
  host: { '[class.closed]': '!layout.panelOpen()' },
})
export class SidePanel {
  protected readonly panel = inject(Panel);
  protected readonly layout = inject(Layout);
  private readonly menus = inject(Menus);
  private readonly language = inject(Language);
  protected readonly startPage = START_PAGE;
  protected readonly icons = TAB_ICONS;

  private readonly tabBar = viewChild.required<ElementRef<HTMLElement>>('tabBar');

  constructor() {
    const destroyed = inject(DestroyRef);
    // the shown tab is in sight, however many there are
    afterRenderEffect(() => {
      this.panel.active();
      this.panel.tabs();
      this.showActiveTab();
    });
    // also when the panel opens or gets narrower
    afterNextRender(() => {
      const watch = new ResizeObserver(() => this.showActiveTab());
      watch.observe(this.tabBar().nativeElement);
      destroyed.onDestroy(() => watch.disconnect());
    });
  }

  private showActiveTab(): void {
    this.tabBar().nativeElement.querySelector('.on')?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
  }

  /** The mouse wheel goes along the tabs (the strip shows no scroll bar). */
  protected scrollTabs(event: WheelEvent): void {
    if (!event.deltaX) this.tabBar().nativeElement.scrollLeft += event.deltaY;
  }

  /** The right button on a tab: close it, or many at once. */
  protected tabMenu(event: Event, button: HTMLElement, tab: PanelTab): void {
    event.preventDefault();
    const t = (key: string) => this.language.text(key);
    const ids = this.panel.tabs().map((each) => each.id);
    const others = ids.filter((id) => id !== tab.id);
    const after = ids.slice(ids.indexOf(tab.id) + 1);
    this.menus.show(
      button,
      [
        { label: t('closeTab'), value: 'Ctrl+Alt+W', run: () => this.panel.close(tab.id) },
        others.length > 0 && { label: t('panel.closeOthers'), run: () => this.panel.close(...others) },
        after.length > 0 && { label: t('panel.closeRight'), run: () => this.panel.close(...after) },
        others.length > 0 && { label: t('panel.closeAll'), run: () => this.panel.close(...ids) },
      ],
      { align: 'below' },
    );
  }

  /** Every tab by its whole name: the way to one that is out of sight. */
  protected allTabsMenu(button: HTMLElement): void {
    const tabs = this.panel.tabs();
    this.menus.show(
      button,
      [
        ...tabs.map((tab) => ({
          label: tab.label,
          icon: TAB_ICONS[tab.kind],
          title: tab.target,
          checked: tab.id === this.panel.active(),
          run: () => this.panel.show(tab.id),
        })),
        SEPARATOR,
        { label: this.language.text('panel.closeAll'), run: () => this.panel.close(...tabs.map((tab) => tab.id)) },
      ],
      { align: 'right' },
    );
  }

  /** At most two thirds of the window. */
  protected readonly widest = () => Math.round(innerWidth * 0.66);
}
