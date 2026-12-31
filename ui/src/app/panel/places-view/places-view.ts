import { Component, computed, effect, inject, output, signal } from '@angular/core';
import { sizeText } from '../../chat/message/size-text';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { ServerApi } from '../../server/server-api';
import { Icon } from '../../shared/icon/icon';
import { ExplorerState } from '../file-explorer/explorer-state';
import { Drive, Places } from '../interfaces/places';
import { Panel } from '../panel';

const FOLDER_ICONS: Record<string, string> = { home: 'home', desktop: 'monitor', documents: 'file', downloads: 'download' };

/** The explorer's "This PC" page: every drive with its free space, the chat's folder and the user's own folders. */
@Component({
  imports: [Icon, LanguagePipe],
  selector: 'mx-places-view',
  styleUrl: './places-view.scss',
  templateUrl: './places-view.html',
})
export class PlacesView {
  protected readonly state = inject(ExplorerState);
  private readonly panel = inject(Panel);
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);

  /** How many rows it shows. */
  readonly counted = output<number>();

  private readonly places = signal<Places>({ drives: [], folders: [] });
  protected readonly drives = computed(() => this.places().drives);
  protected readonly folders = computed(() => [
    { key: 'chat', path: this.panel.chatFolder(), icon: 'chat' },
    ...this.places().folders.map((folder) => ({ ...folder, icon: FOLDER_ICONS[folder.key] ?? 'folder' })),
  ]);

  constructor() {
    effect(() => {
      this.state.reloads();
      void this.load();
    });
    effect(() => this.counted.emit(this.drives().length + this.folders().length));
  }

  /** "C:" and its name; a disk of macOS or Linux by its name, else its path. */
  protected driveName(drive: Drive): string {
    const letter = drive.path.match(/^[A-Za-z]:/)?.[0];
    return letter ? [drive.label, `(${letter})`].filter(Boolean).join(' ') : drive.label || drive.path;
  }

  /** How full it is, 0 to 100. */
  protected used(drive: Drive): number {
    return drive.total ? Math.round((1 - (drive.free ?? 0) / drive.total) * 100) : 0;
  }

  protected room(drive: Drive): string {
    if (!drive.total) return '';
    return this.language.text('fsFree', { free: sizeText(drive.free, this.language), total: sizeText(drive.total, this.language) });
  }

  private async load(): Promise<void> {
    this.places.set(await this.server.get<Places>('/api/places').catch(() => ({ drives: [], folders: [] })));
  }
}
