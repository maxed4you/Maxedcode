import { Service, inject, signal } from '@angular/core';
import { OpenChats } from '../chat/session/open-chats';
import { TurnListeners } from '../chat/session/turn-listeners';
import { Language } from '../language/language';
import { Layout } from '../layout/layout';
import { Projects } from '../projects/projects';
import { ServerApi } from '../server/server-api';
import { Toasts } from '../shared/toast/toasts';
import { WindowMemory } from '../window-memory/window-memory';
import { fileName } from '../chat/message/message-format';
import { browserAddress } from './browser-address';
import { START_PAGE } from './constants/start-page';
import { PanelTab, PanelTabKind } from './interfaces/panel-tab';
import { PathInfo } from './interfaces/path-info';
import { samePath } from './path-parts';

/** The tabs kept over a reload of the window: what they show is found again from their target. */
const KEPT_KINDS: PanelTabKind[] = ['files', 'file', 'browser'];

/**
 * The side panel on the right: its tabs (files of a folder, a file, a terminal, a web page, the chat's changes) and
 * the one shown. Its tabs and the chosen one are remembered; terminals still running on the server come back too.
 */
@Service()
export class Panel {
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);
  private readonly layout = inject(Layout);
  private readonly memory = inject(WindowMemory);
  private readonly openChats = inject(OpenChats);
  private readonly projects = inject(Projects);
  private count = 0;
  private terminals = 0;

  readonly tabs = signal<PanelTab[]>([]);
  /** The id of the tab shown, or START_PAGE. */
  readonly active = signal(START_PAGE);
  /** Grows when a turn ends: the file trees read their folders again (the agent may have changed them). */
  readonly filesChanged = signal(0);

  constructor() {
    inject(TurnListeners).add((session, line) => {
      if (line.type === '_end') this.filesChanged.update((n) => n + 1);
    });
  }

  /** The tabs of the last time, and the terminals the server still runs. */
  async restore(): Promise<void> {
    const kept = this.memory.get<PanelTab[]>('panelTabs', []).filter((tab) => tab.id && KEPT_KINDS.includes(tab.kind));
    const terminals = await this.server.get<{ id: string; cwd: string }[]>('/api/pty-list').catch(() => []);
    const back = terminals.map((terminal) => this.terminalTab(terminal.cwd, undefined, terminal.id));
    // new ids go on after the numbers of the kept ones ("browser:7")
    this.count = Math.max(this.count, ...kept.map((tab) => Number(tab.id.split(':').pop()) || 0));
    this.tabs.set([...kept, ...back]);
    const active = this.memory.get('panelActive', START_PAGE);
    this.active.set(this.tabs().some((tab) => tab.id === active) ? active : START_PAGE);
  }

  /** The folder of the chat shown: the panel's files and terminals start there. */
  chatFolder(): string {
    return this.openChats.current().cwd() || this.projects.folder() || this.projects.workspace();
  }

  show(id: string): void {
    this.active.set(id);
    this.keep();
  }

  close(...ids: string[]): void {
    const tabs = this.tabs();
    const at = tabs.findIndex((tab) => tab.id === this.active());
    const stays = (tab: PanelTab) => !ids.includes(tab.id);
    this.tabs.set(tabs.filter(stays));
    // the shown tab closed: the next one that stays, else the one before it
    if (ids.includes(this.active())) this.active.set((tabs.slice(at).find(stays) ?? tabs.slice(0, at).filter(stays).pop())?.id ?? START_PAGE);
    this.keep();
  }

  /** The next tab (1) or the one before (-1), around the ends; the start page is the first. */
  step(by: 1 | -1): void {
    const ids = [START_PAGE, ...this.tabs().map((tab) => tab.id)];
    this.show(ids[(ids.indexOf(this.active()) + by + ids.length) % ids.length]);
  }

  /** A tab's label changed (a web page's title, a terminal's folder). */
  rename(id: string, label: string, target?: string): void {
    this.tabs.update((tabs) => tabs.map((tab) => (tab.id === id ? { ...tab, label, target: target ?? tab.target } : tab)));
    this.keep();
  }

  openFiles(folder = this.chatFolder()): void {
    const there = this.tabs().find((tab) => tab.kind === 'files' && samePath(tab.target, folder));
    this.open(there ?? { id: this.newId('files'), kind: 'files', label: this.filesLabel(folder), target: folder });
  }

  /** The explorer of a tab went to another folder. */
  filesMoved(id: string, folder: string): void {
    this.rename(id, this.filesLabel(folder), folder);
  }

  /** `passing`: a look at a file from the explorer, in the place of the one looked at before. */
  openFile(path: string, passing = false): void {
    const id = 'file:' + path.toLowerCase();
    if (passing && !this.tabs().some((tab) => tab.id === id)) {
      const before = this.tabs().findIndex((tab) => tab.passing);
      if (before >= 0) this.tabs.update((tabs) => tabs.filter((_, n) => n !== before));
    }
    this.open({ id, kind: 'file', label: fileName(path), target: path, passing });
  }

  /** The tab stays when the next file is looked at. */
  keepTab(id: string): void {
    this.tabs.update((tabs) => tabs.map((tab) => (tab.id === id && tab.passing ? { ...tab, passing: false } : tab)));
    this.keep();
  }

  /** A path the chat mentioned: a folder opens as a file tree, a file in the preview. */
  async openPath(path: string): Promise<void> {
    const info = await this.server.get<PathInfo>('/api/mtime?path=' + encodeURIComponent(path)).catch(() => null);
    if (!info || info.mtime === null) {
      this.toasts.show(this.language.text('notFound') + ': ' + path);
      return;
    }
    if (info.dir) this.openFiles(path);
    else this.openFile(path);
  }

  openTerminal(folder = this.chatFolder(), command?: string): void {
    this.open(this.terminalTab(folder, command));
  }

  /** A command of the chat (a code block, a command that was not run): typed into a new terminal. */
  runInTerminal(command: string): void {
    this.openTerminal(this.chatFolder(), command);
  }

  openBrowser(address = ''): void {
    const page = address ? browserAddress(address, location.origin) : null;
    const label = page && 'title' in page ? page.title : this.language.text('browser');
    this.open({ id: this.newId('browser'), kind: 'browser', label, target: address });
  }

  openChanges(): void {
    this.open({ id: 'changes', kind: 'changes', label: this.language.text('changes'), target: '' });
  }

  /** Shows a tab, adding it when it is not there yet, and opens the panel. */
  private open(tab: PanelTab): void {
    if (!this.tabs().some((have) => have.id === tab.id)) this.tabs.update((tabs) => [...tabs, tab]);
    this.active.set(tab.id);
    this.layout.setPanel(true);
    this.keep();
  }

  /** The folder's name; a drive's letter; "This PC" above them. */
  private filesLabel(folder: string): string {
    return folder ? fileName(folder) || folder : this.language.text('fsThisPc');
  }

  private terminalTab(folder: string, command?: string, terminalId?: string): PanelTab {
    this.terminals += 1;
    const id = this.newId('terminal');
    const label = this.language.text('terminal') + ' ' + this.terminals;
    return { id, kind: 'terminal', label, target: folder, command, terminalId };
  }

  private newId(kind: PanelTabKind): string {
    this.count += 1;
    return kind + ':' + this.count;
  }

  private keep(): void {
    const kept = this.tabs().filter((tab) => KEPT_KINDS.includes(tab.kind));
    this.memory.set('panelTabs', kept.map(({ id, kind, label, target, passing }) => ({ id, kind, label, target, passing })));
    this.memory.set('panelActive', this.active());
  }
}
