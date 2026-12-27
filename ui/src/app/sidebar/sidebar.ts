import { Component, ElementRef, inject, signal, viewChild } from '@angular/core';
import { ChatHit } from '../chats/interfaces/chat-hit';
import { ChatSessions } from '../chat/session/chat-sessions';
import { Chats } from '../chats/chats';
import { Desktop } from '../desktop/desktop';
import { Language } from '../language/language';
import { LanguagePipe } from '../language/language-pipe';
import { Layout } from '../layout/layout';
import { Projects } from '../projects/projects';
import { ServerApi } from '../server/server-api';
import { Icon } from '../shared/icon/icon';
import { SEPARATOR } from '../shared/menu/constants/separator';
import { Menus } from '../shared/menu/menus';
import { ResizeHandle } from '../shared/resize-handle/resize-handle';
import { WindowSettings } from '../window-settings/window-settings';
import { ProjectList } from './project-list';

const SEARCH_DELAY = 250;

/**
 * The left column: a new chat, the projects with their chats, search and sort, the settings. Folded ("rail"), it
 * is a narrow column of buttons.
 */
@Component({
  selector: 'mx-sidebar',
  imports: [Icon, LanguagePipe, ProjectList, ResizeHandle],
  templateUrl: './sidebar.html',
  styleUrl: './sidebar.scss',
})
export class Sidebar {
  private readonly chats = inject(Chats);
  private readonly chatSessions = inject(ChatSessions);
  private readonly projects = inject(Projects);
  private readonly settings = inject(WindowSettings);
  private readonly language = inject(Language);
  private readonly menus = inject(Menus);
  private readonly desktop = inject(Desktop);
  private readonly server = inject(ServerApi);
  protected readonly layout = inject(Layout);

  private readonly searchField = viewChild<ElementRef<HTMLInputElement>>('search');
  private readonly projectList = viewChild.required(ProjectList);
  private searchTimer: ReturnType<typeof setTimeout> | undefined;

  protected readonly searching = signal(false);
  protected readonly filter = signal('');
  protected readonly hits = signal<ChatHit[]>([]);
  protected readonly showArchived = signal(false);
  protected readonly widest = 420;

  protected newChat(): void {
    this.chatSessions.startNew();
  }

  /** Shows the search field (or hides it, when it is shown and has the focus). */
  toggleSearch(): void {
    this.layout.setRail(false);
    const field = this.searchField()?.nativeElement;
    if (this.searching() && field && document.activeElement === field) {
      this.clearSearch();
      return;
    }
    this.searching.set(true);
    setTimeout(() => this.searchField()?.nativeElement.focus());
  }

  protected searchFor(words: string): void {
    this.filter.set(words);
    clearTimeout(this.searchTimer);
    const query = words.trim();
    if (query.length < 2) {
      this.hits.set([]);
      return;
    }
    this.searchTimer = setTimeout(async () => {
      const hits = await this.chats.search(query).catch(() => []);
      if (this.filter().trim() === query) this.hits.set(hits);
    }, SEARCH_DELAY);
  }

  protected clearSearch(): void {
    this.filter.set('');
    this.hits.set([]);
    this.searching.set(false);
  }

  protected showSortMenu(button: HTMLElement): void {
    const t = (key: string) => this.language.text(key);
    const byName = this.projects.sortByName();
    this.menus.show(
      button,
      [
        { label: t('sortRecent'), checked: !byName, run: () => this.settings.set('sort', 'recent') },
        { label: t('sortName'), checked: byName, run: () => this.settings.set('sort', 'name') },
        SEPARATOR,
        {
          label: t('showArchived'),
          icon: 'archive',
          checked: this.showArchived(),
          run: () => this.showArchived.update((shown) => !shown),
        },
      ],
      { align: 'below' },
    );
  }

  protected showAddProjectMenu(button: HTMLElement): void {
    const t = (key: string) => this.language.text(key);
    this.menus.show(
      button,
      [
        {
          label: t('newProject'),
          sub: t('newProjectSub'),
          icon: 'folderPlus',
          run: () => {
            this.layout.setRail(false);
            this.projectList().startNewProject();
          },
        },
        { label: t('openProject'), sub: t('openProjectSub'), icon: 'folderOpen', run: () => this.openProject() },
      ],
      { align: 'right' },
    );
  }

  /** An existing folder becomes a project: the system's folder dialog, then a new chat in it. */
  private async openProject(): Promise<void> {
    const start = this.projects.folder();
    const title = this.language.text('addFolder');
    const picked = this.desktop.available
      ? await this.desktop.pickFolder(start, title)
      : (await this.server.post<{ path: string | null }>('/api/pick-folder', { start, title })).path;
    if (!picked) return;
    this.projects.setFolder(picked);
    this.chatSessions.startNew();
  }
}
