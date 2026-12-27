import { Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { sizeText } from '../../chat/message/size-text';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { ServerApi } from '../../server/server-api';
import { Icon } from '../../shared/icon/icon';
import { InlineRename } from '../../shared/inline-rename/inline-rename';
import { ExplorerState } from '../file-explorer/explorer-state';
import { fileTime } from '../file-time';
import { FileItem } from '../interfaces/file-item';
import { samePath } from '../path-parts';

/**
 * One folder's rows in the explorer's tree; a folder opened in place shows its own level under its row. The level
 * reads its folder again when the explorer asks (a turn ended, a file was made or deleted, hidden files shown).
 */
@Component({
  selector: 'mx-file-level',
  imports: [FileLevel, Icon, InlineRename, LanguagePipe],
  templateUrl: './file-level.html',
  styleUrl: './file-level.scss',
})
export class FileLevel {
  protected readonly state = inject(ExplorerState);
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);

  readonly folder = input.required<string>();
  /** 0 for the folder the explorer shows; one more for each folder opened in place. */
  readonly depth = input.required<number>();
  /** How many rows it shows (told by the top level only). */
  readonly counted = output<number>();

  private readonly items = signal<FileItem[] | null>(null);
  /** The filter applies to the shown folder's own rows. */
  protected readonly rows = computed(() => {
    const filter = this.state.filter();
    const items = this.items() ?? [];
    return this.depth() > 0 || !filter ? items : items.filter((item) => item.name.toLowerCase().includes(filter));
  });
  protected readonly loaded = computed(() => this.items() !== null);
  protected readonly indent = computed(() => 6 + this.depth() * 16);
  /** A new file or folder is being named here. */
  protected readonly creatingHere = computed(() => {
    const creating = this.state.creating();
    return creating && samePath(creating.folder, this.folder()) ? creating : null;
  });

  constructor() {
    effect(() => {
      this.state.reloads();
      void this.load(this.folder(), this.state.hidden());
    });
    effect(() => {
      if (this.depth() === 0) this.counted.emit(this.rows().length);
    });
  }

  protected size(item: FileItem): string {
    return item.dir ? '' : sizeText(item.size, this.language);
  }

  protected time(item: FileItem): string {
    return fileTime(item.mtime, this.language.code());
  }

  protected menu(event: MouseEvent, item: FileItem): void {
    event.preventDefault();
    event.stopPropagation();
    this.state.itemMenu(event.currentTarget as HTMLElement, item);
  }

  private async load(folder: string, hidden: boolean): Promise<void> {
    const query = `root=${encodeURIComponent(this.state.root())}&path=${encodeURIComponent(folder)}${hidden ? '&hidden=1' : ''}`;
    const answer = await this.server.get<{ items: FileItem[] }>('/api/ls?' + query).catch(() => ({ items: [] }));
    if (folder === this.folder()) this.items.set(answer.items ?? []);
  }
}
