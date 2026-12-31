import { Service, inject, signal } from '@angular/core';
import { ToChat } from '../../chat/composer/to-chat';
import { Language } from '../../language/language';
import { errorText } from '../../server/error-text';
import { ServerApi } from '../../server/server-api';
import { copyText } from '../../shared/clipboard';
import { SEPARATOR } from '../../shared/menu/constants/separator';
import { MenuEntry } from '../../shared/menu/interfaces/menu-entry';
import { Menus } from '../../shared/menu/menus';
import { Toasts } from '../../shared/toast/toasts';
import { WindowMemory } from '../../window-memory/window-memory';
import { FileItem } from '../interfaces/file-item';
import { FileSort } from '../interfaces/file-sort';
import { NewItem } from '../interfaces/new-item';
import { PathInfo } from '../interfaces/path-info';
import { Panel } from '../panel';
import { parentFolder, samePath } from '../path-parts';
import { ModalService } from '../../shared/modal/modal';

/**
 * One file explorer of the panel: the folder it shows, its history, the filter, the row chosen, the folders opened
 * in place, and what can be done with a file (the menu, rename, delete, new file or folder). The explorer and each
 * level of its tree share it (the explorer provides its own).
 */
@Service()
export class ExplorerState {
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);
  private readonly modal = inject(ModalService);
  private readonly toasts = inject(Toasts);
  private readonly menus = inject(Menus);
  private readonly panel = inject(Panel);
  private readonly toChat = inject(ToChat);
  private readonly memory = inject(WindowMemory);
  private history: string[] = [];
  private position = -1;

  /** The folder the explorer was opened on (the server lists only inside it or below). */
  readonly root = signal('');
  /** '' is the "This PC" page: the drives and the user's own folders. */
  readonly folder = signal('');
  readonly canGoBack = signal(false);
  readonly canGoForward = signal(false);
  /** Only the rows of the shown folder whose name has this (lower case). */
  readonly filter = signal('');
  /** Dot files and service folders are shown too (remembered). */
  readonly hidden = signal(this.memory.get('fsHidden', false));
  /** The rows' order (remembered); folders come first in each. */
  readonly sort = signal(this.memory.get<FileSort>('fsSort', 'name'));
  readonly selected = signal<FileItem | null>(null);
  /** Folders opened in place (lower case paths): a reload keeps them open. */
  readonly opened = signal(new Set<string>());
  /** The path of the row whose name is being changed. */
  readonly renaming = signal('');
  readonly creating = signal<NewItem | null>(null);
  /** Grows when the folders should be read again. */
  readonly reloads = signal(0);

  start(root: string): void {
    this.root.set(root);
    this.go(root);
  }

  /** Shows another folder (keepHistory: back / forward, the history stays as it is). */
  go(folder: string, keepHistory = false): void {
    if (!keepHistory) {
      this.history = [...this.history.slice(0, this.position + 1), folder].slice(-50);
      this.position = this.history.length - 1;
    }
    this.folder.set(folder);
    this.filter.set('');
    this.opened.set(new Set());
    this.selected.set(null);
    this.canGoBack.set(this.position > 0);
    this.canGoForward.set(this.position < this.history.length - 1);
  }

  back(): void {
    if (this.position > 0) this.go(this.history[--this.position], true);
  }

  forward(): void {
    if (this.position < this.history.length - 1) this.go(this.history[++this.position], true);
  }

  up(): void {
    if (this.folder()) this.go(parentFolder(this.folder())); // over a drive: "This PC"
  }

  reload(): void {
    this.reloads.update((n) => n + 1);
  }

  toggleHidden(): void {
    this.hidden.update((shown) => !shown);
    this.memory.set('fsHidden', this.hidden());
  }

  sortMenu(anchor: HTMLElement): void {
    const labels: Record<FileSort, string> = { name: 'sortName', time: 'fsSortTime', size: 'fsSortSize' };
    this.menus.show(
      anchor,
      (Object.keys(labels) as FileSort[]).map((sort) => ({
        label: this.language.text(labels[sort]),
        checked: this.sort() === sort,
        run: () => {
          this.sort.set(sort);
          this.memory.set('fsSort', sort);
        },
      })),
      { align: 'right' },
    );
  }

  /** A path typed into the path bar: a folder is shown, a file opens in the preview. */
  async goTo(typed: string): Promise<void> {
    const path = typed.trim().replace(/^"|"$/g, '');
    if (!path || samePath(path, this.folder())) return;
    const info = await this.server.get<PathInfo>('/api/mtime?path=' + encodeURIComponent(path)).catch(() => null);
    if (info?.dir) this.go(path);
    else if (info?.mtime) this.panel.openFile(path);
    else this.toasts.show(this.language.text('notFound') + ': ' + path);
  }

  /** A click on a row: a folder opens or closes in place, a file opens in the preview. */
  choose(item: FileItem): void {
    this.selected.set(item);
    if (!item.dir) {
      this.panel.openFile(item.path, true);
      return;
    }
    const key = item.path.toLowerCase();
    const opened = new Set(this.opened());
    if (opened.has(key)) opened.delete(key);
    else opened.add(key);
    this.opened.set(opened);
  }

  /** A double click: into a folder, or a file opens in the system's own program. */
  enter(item: FileItem): void {
    if (item.dir) this.go(item.path);
    else void this.act({ do: 'start', path: item.path });
  }

  isOpen(item: FileItem): boolean {
    return this.opened().has(item.path.toLowerCase());
  }

  /** The menu of a row (a right click). */
  itemMenu(anchor: HTMLElement, item: FileItem): void {
    this.selected.set(item);
    const t = (key: string) => this.language.text(key);
    const folder = item.dir ? item.path : parentFolder(item.path);
    const entries: (MenuEntry | false)[] = [
      item.dir
        ? { label: t('fsOpenHere'), icon: 'folderOpen', run: () => this.go(item.path) }
        : { label: t('fsPreview'), icon: 'file', run: () => this.panel.openFile(item.path) },
      { label: t('fsOpenWith'), icon: 'external', run: () => this.act({ do: 'start', path: item.path }) },
      { label: t('fsReveal'), icon: 'folderOut', run: () => this.act({ do: 'reveal', path: item.path }) },
      { label: t('newTerm'), icon: 'terminal', run: () => this.panel.openTerminal(folder) },
      SEPARATOR,
      { label: t('fsToChat'), icon: 'toChat', run: () => this.addToChat(item) },
      { label: t('copyAnyPath'), icon: 'copy', run: () => this.copy(item.path) },
      SEPARATOR,
      { label: t('fsNewFile'), icon: 'filePlus', run: () => this.create('touch', folder) },
      { label: t('fsNewFolder'), icon: 'folderPlus', run: () => this.create('mkdir', folder) },
      { label: t('rename'), value: 'F2', icon: 'pencil', run: () => this.renaming.set(item.path) },
      { label: t('fsDelete'), value: 'Del', icon: 'trash', danger: true, run: () => this.remove(item) },
    ];
    this.menus.show(anchor, entries, { align: 'below' });
  }

  /** The menu of the folder's empty space. */
  folderMenu(anchor: HTMLElement): void {
    const t = (key: string) => this.language.text(key);
    const folder = this.folder();
    this.menus.show(
      anchor,
      [
        { label: t('fsNewFile'), icon: 'filePlus', run: () => this.create('touch', folder) },
        { label: t('fsNewFolder'), icon: 'folderPlus', run: () => this.create('mkdir', folder) },
        SEPARATOR,
        { label: t('newTerm'), icon: 'terminal', run: () => this.panel.openTerminal(folder) },
        { label: t('fsToChat'), icon: 'toChat', run: () => this.toChat.path(folder, true) },
        { label: t('fsReveal'), icon: 'folderOut', run: () => this.revealFolder() },
        { label: t('copyPath'), icon: 'copy', run: () => this.copy(folder) },
      ],
      { align: 'below' },
    );
  }

  revealFolder(): void {
    this.server.post('/api/open', { path: this.folder(), app: 'explorer' }).catch(() => undefined);
  }

  /** A row was dragged: the input takes it as a mention, the panel's text as the path. */
  dragStart(event: DragEvent, item: FileItem): void {
    event.dataTransfer?.setData('text/x-path', item.path);
    event.dataTransfer?.setData('text/plain', item.path);
  }

  /** Asks for a new file's or folder's name at the top of its folder (opened first when it is not shown). */
  create(kind: NewItem['kind'], folder: string): void {
    if (!samePath(folder, this.folder()) && !this.opened().has(folder.toLowerCase())) this.go(folder);
    this.creating.set({ kind, folder });
  }

  async finishCreate(name: string): Promise<void> {
    const creating = this.creating();
    this.creating.set(null);
    if (!creating || !name.trim()) return;
    const made = await this.act({ do: creating.kind, path: creating.folder, name: name.trim() });
    if (made?.path && creating.kind === 'touch') this.panel.openFile(made.path);
  }

  async finishRename(item: FileItem, name: string): Promise<void> {
    this.renaming.set('');
    if (name.trim() && name.trim() !== item.name) await this.act({ do: 'rename', path: item.path, name: name.trim() });
  }

  async remove(item: FileItem): Promise<void> {
    const ok = await this.modal.confirm({ content: this.language.text('fsDeleteAsk') + '\n' + item.path, confirmLabel: this.language.text('modal.delete'), danger: true });
    if (ok) await this.act({ do: 'delete', path: item.path });
  }

  /** The keys: F2 renames the chosen row, Delete deletes it, Enter opens it, right and left open and close a folder;
   * Backspace goes up. */
  key(event: KeyboardEvent): void {
    const item = this.selected();
    if (event.key === 'Backspace') this.up();
    else if (!item) return;
    else if ((event.key === 'ArrowRight' || event.key === 'ArrowLeft') && item.dir) {
      if (this.isOpen(item) !== (event.key === 'ArrowRight')) this.choose(item);
    } else if (event.key === 'F2') this.renaming.set(item.path);
    else if (event.key === 'Delete') void this.remove(item);
    else if (event.key === 'Enter') this.choose(item);
    else return;
    event.preventDefault();
  }

  /** The row goes into the open chat's input. */
  addToChat(item: FileItem): void {
    this.toChat.path(item.path, item.dir);
  }

  private async copy(text: string): Promise<void> {
    if (await copyText(text)) this.toasts.show(this.language.text('copied'));
  }

  /** POST /api/fs; a failure is told, and the folders are read again either way. */
  private async act(body: Record<string, string>): Promise<{ path?: string } | null> {
    const answer = await this.server
      .post<{ path?: string; error?: string }>('/api/fs', body)
      .catch((error: unknown) => ({ path: undefined, error: errorText(error) }));
    if (answer.error) this.toasts.show(this.language.text('opFailed') + ': ' + answer.error);
    this.reload();
    return answer.error ? null : answer;
  }
}
