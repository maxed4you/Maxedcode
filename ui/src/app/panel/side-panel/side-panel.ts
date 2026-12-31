import { Component, ElementRef, afterRenderEffect, inject, viewChild } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Icon } from '../../shared/icon/icon';
import { ResizeHandle } from '../../shared/resize-handle/resize-handle';
import { BrowserView } from '../browser-view/browser-view';
import { ChangesView } from '../changes-view/changes-view';
import { START_PAGE } from '../constants/start-page';
import { FileExplorer } from '../file-explorer/file-explorer';
import { FilePreview } from '../file-preview/file-preview';
import { PanelTabKind } from '../interfaces/panel-tab';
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
  protected readonly startPage = START_PAGE;
  protected readonly icons = TAB_ICONS;

  private readonly tabBar = viewChild.required<ElementRef<HTMLElement>>('tabBar');

  constructor() {
    // the shown tab is in sight, however many there are
    afterRenderEffect(() => {
      this.panel.active();
      this.panel.tabs();
      this.tabBar().nativeElement.querySelector('.on')?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
    });
  }

  /** The mouse wheel goes along the tabs (the strip shows no scroll bar). */
  protected scrollTabs(event: WheelEvent): void {
    if (!event.deltaX) this.tabBar().nativeElement.scrollLeft += event.deltaY;
  }

  /** At most two thirds of the window. */
  protected readonly widest = () => Math.round(innerWidth * 0.66);
}
