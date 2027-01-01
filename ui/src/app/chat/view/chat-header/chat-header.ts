import { Component, computed, effect, inject, input, model, signal, untracked } from '@angular/core';
import { SERVER_KINDS } from '../../../agent-settings/constants/server-kinds';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { Layout } from '../../../layout/layout';
import { chatChanges } from '../../../panel/chat-changes';
import { Panel } from '../../../panel/panel';
import { Projects } from '../../../projects/projects';
import { ServerApi } from '../../../server/server-api';
import { copyText } from '../../../shared/clipboard';
import { Icon } from '../../../shared/icon/icon';
import { MenuEntry } from '../../../shared/menu/interfaces/menu-entry';
import { Menus } from '../../../shared/menu/menus';
import { Toasts } from '../../../shared/toast/toasts';
import { ChatSession } from '../../session/chat-session';
import { downloadChat } from '../../session/download-chat';
import { ChatSessions } from '../../session/chat-sessions';
import { WindowSettings } from '../../../window-settings/window-settings';

/** The programs that can open a folder, with their icon in the "Open in" menu. */
const APP_ICONS: Record<string, string> = { explorer: 'folderOut', gitbash: 'terminal', terminal: 'terminal' };

/**
 * The open chat's head: its title and folder, the chat / trace switch, the "open the folder in" button with its
 * menu of programs, the chat's menu (rename, export, copy the path, the model server's console, archive, delete) and the side panel's button.
 */
@Component({
  selector: 'mx-chat-header',
  imports: [Icon, LanguagePipe],
  templateUrl: './chat-header.html',
  styleUrl: './chat-header.scss',
})
export class ChatHeader {
  private readonly language = inject(Language);
  private readonly projects = inject(Projects);
  private readonly server = inject(ServerApi);
  private readonly menus = inject(Menus);
  private readonly toasts = inject(Toasts);
  private readonly chatSessions = inject(ChatSessions);
  private readonly settings = inject(WindowSettings);
  private readonly agentSettings = inject(AgentSettings);
  protected readonly layout = inject(Layout);
  protected readonly panel = inject(Panel);

  readonly session = input.required<ChatSession>();
  readonly view = model<'chat' | 'trace'>('chat');

  constructor() {
    // the trace view turned off while it was shown: back to the chat
    effect(() => {
      if (!this.showViews() && untracked(this.view) === 'trace') this.view.set('chat');
    });
  }

  /** The programs found on this PC that can open a folder (GET /api/apps), asked once. */
  private readonly apps = signal<string[]>([]);

  /** Settings -> Chat, "Show the trajectory": the chat / trace switch. */
  /** What the chat's edits changed so far: a button opens them in the panel. */
  protected readonly changes = computed(() => {
    const files = chatChanges(this.session().entries());
    return {
      files: files.length,
      added: files.reduce((sum, file) => sum + file.added, 0),
      removed: files.reduce((sum, file) => sum + file.removed, 0),
    };
  });
  protected readonly showViews = computed(() => this.settings.get('trace', true));

  protected readonly folder = computed(() => this.session().cwd() || this.projects.folder() || this.projects.workspace());
  protected readonly folderName = computed(() => this.projects.shortName(this.folder()));

  protected openFolder(): void {
    this.server.post('/api/open', { path: this.folder(), app: 'explorer' }).catch(() => undefined);
  }

  /** Where the chat works: the full path, open it, copy it. */
  protected folderMenu(anchor: HTMLElement): void {
    const folder = this.folder();
    this.menus.show(anchor, [
      { heading: this.language.text('chatWorksIn') },
      { label: folder, icon: 'folder', title: folder, run: () => this.openFolder() },
      '-',
      { label: this.language.text('openFolder'), icon: 'folderOut', run: () => this.openFolder() },
      { label: this.language.text('copyPath'), icon: 'copy', run: () => this.copyPath() },
    ]);
  }

  protected async openInMenu(anchor: HTMLElement): Promise<void> {
    if (!this.apps().length) this.apps.set(await this.server.get<string[]>('/api/apps').catch(() => ['explorer']));
    this.menus.show(
      anchor,
      this.apps().map((app) => ({
        label: this.language.has('apps.' + app) ? this.language.text('apps.' + app) : app,
        icon: APP_ICONS[app] ?? 'file',
        run: () => this.server.post('/api/open', { path: this.folder(), app }).catch(() => undefined),
      })),
      { align: 'right' },
    );
  }

  protected moreMenu(anchor: HTMLElement): void {
    const chat = this.chatSessions.summaryOf(this.session());
    if (!chat) {
      this.menus.show(anchor, this.consoleEntry(), { align: 'right' });
      return;
    }
    const entries: (MenuEntry | false)[] = [
      { label: this.language.text('rename'), icon: 'pencil', run: () => this.rename() },
      { label: this.language.text('exportChat'), icon: 'download', run: () => this.exportChat() },
      { label: this.language.text('copyPath'), icon: 'copy', run: () => this.copyPath() },
      ...this.consoleEntry(),
      !chat.ghost && {
        label: this.language.text(chat.archived ? 'unarchive' : 'archive'),
        icon: 'archive',
        run: () => this.chatSessions.archive(chat, !chat.archived).catch((error) => this.failed(error)),
      },
      '-',
      {
        label: this.language.text(chat.ghost ? 'ghostClose' : 'deleteChat'),
        icon: chat.ghost ? 'ghost' : 'trash',
        danger: true,
        run: () => this.chatSessions.remove(chat).catch((error) => this.failed(error)),
      },
    ];
    this.menus.show(anchor, entries, { align: 'right' });
  }

  /** The page of the model server in use (Strata, Basalt, llama.cpp ...) in the browser, while it runs. A cloud has none. */
  protected consoleEntry(): MenuEntry[] {
    const server = this.agentSettings.modelServer();
    if (!server?.online || !server.local) return [];
    const page = this.agentSettings.address().replace(/\/v1$/, '/');
    const open = () => window.open(page, '_blank', 'noopener,noreferrer');
    const name = SERVER_KINDS[server.kind] || this.language.text('localServer');
    return [{ label: this.language.text('modelConsole', { server: name }), sub: page, icon: 'external', run: open }];
  }

  private rename(): void {
    void this.chatSessions.askNewName(this.session());
  }

  private exportChat(): void {
    downloadChat(this.session(), this.language.text('you'));
  }

  private async copyPath(): Promise<void> {
    if (await copyText(this.folder())) this.toasts.show(this.language.text('copied'));
  }

  private failed(error: unknown): void {
    this.toasts.show(this.language.text('opFailed') + ': ' + String((error as Error).message ?? error));
  }
}
