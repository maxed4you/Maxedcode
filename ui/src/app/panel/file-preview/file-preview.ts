import { Component, DestroyRef, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { MarkdownView } from '../../chat/markdown/markdown-view/markdown-view';
import { ToChat } from '../../chat/composer/to-chat';
import { sizeText } from '../../chat/message/size-text';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { errorText } from '../../server/error-text';
import { ServerApi } from '../../server/server-api';
import { fileUrl } from '../../server/file-url';
import { Icon } from '../../shared/icon/icon';
import { FileAnswer } from '../interfaces/file-answer';
import { PathInfo } from '../interfaces/path-info';
import { Panel } from '../panel';
import { parentFolder } from '../path-parts';

const MARKDOWN_FILE = /\.(md|markdown)$/i;
const PICTURE_FILE = /\.(png|jpe?g|gif|webp|bmp|ico|svg)$/i;
/** How often a shown file is checked for changes on disk, ms. */
const LOOK_AGAIN = 2000;

/**
 * A file in the panel: text with line numbers, a markdown file drawn (or its source), a picture, or only the size of
 * another binary file. The file, or lines selected in it (QuoteButton), go into the chat's message. While it is shown it reloads when the file changes on disk (the agent edits it).
 */
@Component({
  selector: 'mx-file-preview',
  imports: [Icon, LanguagePipe, MarkdownView],
  templateUrl: './file-preview.html',
  styleUrl: './file-preview.scss',
})
export class FilePreview {
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);

  protected readonly toChat = inject(ToChat);
  protected readonly panel = inject(Panel);

  readonly path = input.required<string>();
  /** It is the tab shown now (it is checked for changes only then). */
  readonly shown = input(false);

  protected readonly file = signal<FileAnswer | null>(null);
  protected readonly folder = computed(() => parentFolder(this.path()));
  protected readonly isMarkdown = computed(() => MARKDOWN_FILE.test(this.path()));
  /** A markdown file is drawn; false shows its source. */
  protected readonly drawn = signal(true);
  protected readonly picture = computed(() => {
    const file = this.file();
    return file?.binary && PICTURE_FILE.test(this.path()) ? fileUrl(this.path()) + '&m=' + file.mtime : '';
  });
  protected readonly lineNumbers = computed(() => {
    const count = (this.file()?.text ?? '').split('\n').length;
    return Array.from({ length: count }, (_, index) => index + 1).join('\n');
  });
  protected readonly sizeShown = computed(() => sizeText(this.file()?.size, this.language));

  constructor() {
    effect(() => {
      const path = this.path();
      void untracked(() => this.load(path));
    });
    const timer = setInterval(() => {
      if (this.shown() && !document.hidden) void this.reloadWhenChanged();
    }, LOOK_AGAIN);
    inject(DestroyRef).onDestroy(() => clearInterval(timer));
  }

  protected async load(path = this.path()): Promise<void> {
    const file = await this.server
      .get<FileAnswer>('/api/file?path=' + encodeURIComponent(path))
      .catch((error: unknown): FileAnswer => ({ error: errorText(error) }));
    if (file.text !== undefined) file.text = file.text.replace(/\r\n/g, '\n');
    this.file.set(file);
  }

  /** In the system's own program for such files. */
  protected openOutside(): void {
    this.server.post('/api/fs', { do: 'start', path: this.path() }).catch(() => undefined);
  }

  private async reloadWhenChanged(): Promise<void> {
    const before = this.file()?.mtime;
    const info = await this.server.get<PathInfo>('/api/mtime?path=' + encodeURIComponent(this.path())).catch(() => null);
    if (info?.mtime && before && info.mtime !== before) void this.load();
  }
}
