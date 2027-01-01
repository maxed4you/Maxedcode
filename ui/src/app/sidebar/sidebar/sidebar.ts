import { Component, ElementRef, computed, effect, inject, signal, untracked, viewChild } from '@angular/core';
import { ChatHit } from '../../chats/interfaces/chat-hit';
import { ChatSessions } from '../../chat/session/chat-sessions';
import { OpenChats } from '../../chat/session/open-chats';
import { Chats } from '../../chats/chats';
import { Dialogs } from '../../desktop/dialogs';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Projects } from '../../projects/projects';
import { Badge } from '../../shared/badge/badge';
import { Icon } from '../../shared/icon/icon';
import { SEPARATOR } from '../../shared/menu/constants/separator';
import { Menus } from '../../shared/menu/menus';
import { ResizeHandle } from '../../shared/resize-handle/resize-handle';
import { Updates } from '../../update/updates';
import { WindowSettings } from '../../window-settings/window-settings';
import { GhostList } from '../ghost-list/ghost-list';
import { ProjectList } from '../project-list/project-list';

const SEARCH_DELAY = 250;

/**
 * The left column: a new chat, the projects with their chats, search and sort, the settings. Folded ("rail"), it
 * is a narrow column of buttons.
 */
@Component({
  selector: 'mx-sidebar',
  imports: [Badge, GhostList, Icon, LanguagePipe, ProjectList, ResizeHandle],
  templateUrl: './sidebar.html',
  styleUrl: './sidebar.scss',
})
export class Sidebar {
  private readonly chats = inject(Chats);
  private readonly chatSessions = inject(ChatSessions);
  private readonly openChats = inject(OpenChats);
  private readonly projects = inject(Projects);
  private readonly settings = inject(WindowSettings);
  private readonly language = inject(Language);
  private readonly menus = inject(Menus);
  private readonly dialogs = inject(Dialogs);
  protected readonly layout = inject(Layout);
  protected readonly updates = inject(Updates);

  private readonly searchField = viewChild<ElementRef<HTMLInputElement>>('search');
  private readonly projectList = viewChild.required(ProjectList);
  private searchTimer: ReturnType<typeof setTimeout> | undefined;

  protected readonly filter = signal('');
  protected readonly hits = signal<ChatHit[]>([]);
  protected readonly showArchived = signal(false);
  protected readonly widest = 420;
  /** A temporary chat without a message yet is shown: its button goes back to an ordinary one. */
  protected readonly onGhost = computed(() => !!this.openChats.current().ghost && this.openChats.current().isEmpty());

  constructor() {
    // a chat was picked: a sidebar that lies over it has done its work
    effect(() => {
      this.openChats.current();
      untracked(() => this.layout.closeSideOver());
    });
    // /search typed in the input: the search field opens with its words
    effect(() => {
      const request = this.layout.searchRequest();
      if (!request) return;
      untracked(() => {
        this.searchFor(request.words);
        setTimeout(() => this.searchField()?.nativeElement.focus());
      });
    });
  }

  protected newChat(): void {
    this.layout.closeSideOver();
    this.chatSessions.startNew();
  }

  protected toggleGhost(): void {
    this.layout.closeSideOver();
    void this.chatSessions.toggleGhost();
  }

  /** The search field takes the focus (the folded sidebar opens for it). */
  protected openSearch(): void {
    this.layout.setRail(false);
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
    const picked = await this.dialogs.pickFolder(this.projects.folder(), this.language.text('addFolder'));
    if (picked) this.chatSessions.startIn(picked);
  }
}
