import { Component, computed, inject, input, model, signal } from '@angular/core';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { Layout } from '../../../layout/layout';
import { Projects } from '../../../projects/projects';
import { ServerApi } from '../../../server/server-api';
import { copyText } from '../../../shared/clipboard';
import { Icon } from '../../../shared/icon/icon';
import { MenuEntry } from '../../../shared/menu/interfaces/menu-entry';
import { Menus } from '../../../shared/menu/menus';
import { Toasts } from '../../../shared/toast/toasts';
import { ChatSession } from '../../session/chat-session';
import { chatMarkdown } from '../../session/chat-markdown';
import { ChatSessions } from '../../session/chat-sessions';

/** The programs that can open a folder, with their icon in the "Open in" menu. */
const APP_ICONS: Record<string, string> = { explorer: 'folderColor', gitbash: 'terminal', terminal: 'terminal' };

/**
 * The open chat's head: its title and folder, the chat / trace switch, the "open the folder in" button with its
 * menu of programs, the chat's menu (rename, export, copy the path, archive, delete) and the side panel's button.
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
  protected readonly layout = inject(Layout);

  readonly session = input.required<ChatSession>();
  readonly view = model<'chat' | 'trace'>('chat');

  /** The programs found on this PC that can open a folder (GET /api/apps), asked once. */
  private readonly apps = signal<string[]>([]);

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
      { label: this.language.text('openFolder'), icon: 'folderColor', run: () => this.openFolder() },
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
    if (!chat) return;
    const entries: MenuEntry[] = [
      { label: this.language.text('rename'), icon: 'pencil', run: () => this.rename() },
      { label: this.language.text('exportChat'), icon: 'download', run: () => this.exportChat() },
      { label: this.language.text('copyPath'), icon: 'copy', run: () => this.copyPath() },
      {
        label: this.language.text(chat.archived ? 'unarchive' : 'archive'),
        icon: 'archive',
        run: () => this.chatSessions.archive(chat, !chat.archived).catch((error) => this.failed(error)),
      },
      '-',
      {
        label: this.language.text('deleteChat'),
        icon: 'trash',
        danger: true,
        run: () => this.chatSessions.remove(chat).catch((error) => this.failed(error)),
      },
    ];
    this.menus.show(anchor, entries, { align: 'right' });
  }

  private rename(): void {
    const chat = this.chatSessions.summaryOf(this.session());
    const title = chat && prompt(this.language.text('rename'), this.session().title());
    if (chat && title?.trim()) this.chatSessions.rename(chat, title.trim()).catch((error) => this.failed(error));
  }

  private exportChat(): void {
    const session = this.session();
    const text = chatMarkdown(session.title(), session.items, this.language.text('you'));
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([text], { type: 'text/markdown' }));
    link.download = (session.title() || 'chat').replace(/[\\/:*?"<>|]+/g, '_').slice(0, 60) + '.md';
    link.click();
    URL.revokeObjectURL(link.href);
  }

  private async copyPath(): Promise<void> {
    if (await copyText(this.folder())) this.toasts.show(this.language.text('copied'));
  }

  private failed(error: unknown): void {
    this.toasts.show(this.language.text('opFailed') + ': ' + String((error as Error).message ?? error));
  }
}
