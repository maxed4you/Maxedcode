import { Component, ElementRef, computed, effect, inject, input, signal, untracked, viewChild } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { InlineRename } from '../../shared/inline-rename/inline-rename';
import { FileLevel } from '../file-level/file-level';
import { Panel } from '../panel';
import { pathParts } from '../path-parts';
import { ExplorerState } from './explorer-state';

/**
 * A small file explorer: a path bar (click a part to go there, the empty part to type a path), back / forward / up,
 * a filter, hidden files on demand, new file or folder; folders open in place (a double click goes into one), files
 * open in the preview. A right click has the rest; a row dragged into the input becomes an @mention.
 */
@Component({
  selector: 'mx-file-explorer',
  imports: [FileLevel, Icon, InlineRename, LanguagePipe],
  providers: [ExplorerState],
  templateUrl: './file-explorer.html',
  styleUrl: './file-explorer.scss',
})
export class FileExplorer {
  protected readonly state = inject(ExplorerState);
  private readonly panel = inject(Panel);
  private readonly crumbs = viewChild<ElementRef<HTMLElement>>('crumbs');

  /** The folder it opens on. */
  readonly root = input.required<string>();

  protected readonly parts = computed(() => pathParts(this.state.folder()));
  /** The path bar is a field to type a path into. */
  protected readonly typing = signal(false);
  /** How many rows the shown folder has. */
  protected readonly count = signal(0);

  constructor() {
    effect(() => {
      const root = this.root();
      untracked(() => this.state.start(root));
    });
    // a turn ended: the agent may have changed the files
    effect(() => {
      if (this.panel.filesChanged()) untracked(() => this.state.reload());
    });
    // the path's end stays in sight: when the path changes, and when the bar gets its size (the tab was hidden)
    effect((onCleanup) => {
      this.parts();
      const crumbs = this.crumbs()?.nativeElement;
      if (!crumbs) return;
      const toEnd = () => (crumbs.scrollLeft = crumbs.scrollWidth);
      const watch = new ResizeObserver(toEnd);
      watch.observe(crumbs);
      setTimeout(toEnd);
      onCleanup(() => watch.disconnect());
    });
  }

  protected filterBy(event: Event): void {
    this.state.filter.set((event.target as HTMLInputElement).value.trim().toLowerCase());
  }

  /** A right click on the empty space under the rows. */
  protected emptyMenu(event: MouseEvent): void {
    if (event.target !== event.currentTarget) return;
    event.preventDefault();
    this.state.folderMenu(event.currentTarget as HTMLElement);
  }
}
