import { Component, ElementRef, computed, effect, inject, input, output, signal, untracked, viewChild } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { InlineRename } from '../../shared/inline-rename/inline-rename';
import { FileLevel } from '../file-level/file-level';
import { Panel } from '../panel';
import { pathParts } from '../path-parts';
import { PlacesView } from '../places-view/places-view';
import { ExplorerState } from './explorer-state';

/**
 * A small file explorer: a path bar (click a part to go there, the empty part to type a path), back / forward / up,
 * a filter, hidden files on demand, new file or folder; folders open in place (a double click goes into one), files
 * open in the preview. Above a drive is "This PC": the other drives. A right click has the rest; a row dragged into the
 * input becomes an @mention, its button puts it there too.
 */
@Component({
  selector: 'mx-file-explorer',
  imports: [FileLevel, Icon, InlineRename, LanguagePipe, PlacesView],
  providers: [ExplorerState],
  templateUrl: './file-explorer.html',
  styleUrl: './file-explorer.scss',
})
export class FileExplorer {
  protected readonly state = inject(ExplorerState);
  private readonly panel = inject(Panel);
  private readonly crumbs = viewChild<ElementRef<HTMLElement>>('crumbs');
  private readonly tree = viewChild.required<ElementRef<HTMLElement>>('tree');

  /** The folder it opens on. */
  readonly root = input.required<string>();
  /** It went to another folder: its tab is named after it, and opens there after a reload. */
  readonly moved = output<string>();

  protected readonly parts = computed(() => (this.state.folder() ? pathParts(this.state.folder()) : []));
  /** The path bar is a field to type a path into. */
  protected readonly typing = signal(false);
  /** How many rows the shown folder has. */
  protected readonly count = signal(0);
  private started = false;

  constructor() {
    effect(() => {
      const root = this.root();
      // its own move coming back as the tab's folder: the history stays
      untracked(() => {
        if (!this.started || root !== this.state.folder()) this.state.start(root);
        this.started = true;
      });
    });
    effect(() => {
      const folder = this.state.folder();
      untracked(() => {
        if (this.started && folder !== this.root()) this.moved.emit(folder);
      });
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

  /** Up and down go through the rows on the screen, whatever folder they are in; the other keys are the row's. */
  protected treeKey(event: KeyboardEvent): void {
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') {
      this.state.key(event);
      return;
    }
    const rows = [...this.tree().nativeElement.querySelectorAll<HTMLElement>('.row, .place')];
    const at = rows.indexOf(document.activeElement as HTMLElement);
    const next = at < 0 ? (event.key === 'ArrowDown' ? 0 : rows.length - 1) : at + (event.key === 'ArrowDown' ? 1 : -1);
    rows[next]?.focus();
    event.preventDefault();
  }

  /** A right click on the empty space under the rows. */
  protected emptyMenu(event: MouseEvent): void {
    if (event.target !== event.currentTarget) return;
    event.preventDefault();
    this.state.folderMenu(event.currentTarget as HTMLElement);
  }
}
