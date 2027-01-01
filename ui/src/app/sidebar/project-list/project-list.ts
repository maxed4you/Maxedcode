import { Component, computed, inject, input, signal } from '@angular/core';
import { ChatHit } from '../../chats/interfaces/chat-hit';
import { ChatSummary } from '../../chats/interfaces/chat-summary';
import { Chats } from '../../chats/chats';
import { MarkedPartsPipe } from '../../chats/marked-parts-pipe';
import { ChatSessions } from '../../chat/session/chat-sessions';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { folderKey, sameFolder } from '../../projects/paths';
import { ChatGroup } from '../../projects/interfaces/chat-group';
import { Projects } from '../../projects/projects';
import { copyText } from '../../shared/clipboard';
import { Icon } from '../../shared/icon/icon';
import { InlineRename } from '../../shared/inline-rename/inline-rename';
import { MenuEntry } from '../../shared/menu/interfaces/menu-entry';
import { SEPARATOR } from '../../shared/menu/constants/separator';
import { Menus } from '../../shared/menu/menus';
import { Toasts } from '../../shared/toast/toasts';
import { ChatRow } from '../chat-row/chat-row';

const PROJECTS_SHOWN = 12;
const CHATS_SHOWN = 10;

/** One project as the list shows it. */
interface ProjectView {
  folder: string;
  key: string;
  name: string;
  open: boolean;
  groups: { group: ChatGroup; open: boolean; chats: ChatSummary[] }[];
  /** The chats in none of the project's folders that are shown, and how many more there are. */
  chats: ChatSummary[];
  more: number;
}

/**
 * The projects and their chats in the sidebar: a click opens or closes a project; inside it, the user's folders of
 * chats come first, then the chats in no folder (the newest ten, "More N" for the rest). While searching, every
 * project with a matching chat is open, and chats whose text holds the words follow below.
 */
@Component({
  selector: 'mx-project-list',
  imports: [ChatRow, Icon, InlineRename, LanguagePipe, MarkedPartsPipe],
  templateUrl: './project-list.html',
  styleUrl: './project-list.scss',
})
export class ProjectList {
  private readonly chats = inject(Chats);
  private readonly chatSessions = inject(ChatSessions);
  private readonly projects = inject(Projects);
  private readonly language = inject(Language);
  private readonly menus = inject(Menus);
  private readonly toasts = inject(Toasts);

  /** Words typed into the search field (lower or upper case). */
  readonly filter = input('');
  /** Chats found by their text for those words. */
  readonly hits = input<ChatHit[]>([]);
  readonly showArchived = input(false);

  /** Opened or closed by the user: folder key (or "g:<group id>") -> open. */
  private readonly opened = signal<Record<string, boolean>>({});
  private readonly showAllChats = signal<Record<string, boolean>>({});
  protected readonly showAllProjects = signal(false);
  /** The project (folder key) or folder ("g:<id>") whose name is being typed. */
  protected readonly renaming = signal<string | null>(null);
  protected readonly creatingProject = signal(false);
  protected readonly dropTarget = signal<string | null>(null);

  private readonly words = computed(() => this.filter().trim().toLowerCase());
  private readonly allProjects = computed(() =>
    this.projects.projectsOf(this.chats.saved(), this.showArchived(), this.projects.sortByName()),
  );

  protected readonly rows = computed<ProjectView[]>(() => {
    const words = this.words();
    const all = this.allProjects();
    const shown = this.showAllProjects() || words ? all : all.slice(0, PROJECTS_SHOWN);
    const byName = this.projects.sortByName();
    return shown
      .map((folder) => this.projectView(folder, all, words, byName))
      .filter((view): view is ProjectView => view !== null);
  });

  /** Chats found by their text that the list does not show already (by their name). */
  protected readonly hitsShown = computed(() => {
    if (!this.words()) return [];
    const listed = new Set(
      this.rows().flatMap((row) => [...row.chats, ...row.groups.flatMap((g) => g.chats)].map((chat) => chat.id)),
    );
    return this.hits()
      .filter((hit) => !listed.has(hit.id))
      .map((hit) => ({ hit, chat: this.chats.list().find((chat) => chat.id === hit.id) }))
      .filter((found): found is { hit: ChatHit; chat: ChatSummary } => !!found.chat);
  });

  protected readonly hiddenProjects = computed(() =>
    this.words() || this.showAllProjects() ? 0 : Math.max(0, this.allProjects().length - PROJECTS_SHOWN),
  );

  /** A new project: its name is typed at the top of the list. */
  startNewProject(): void {
    this.creatingProject.set(true);
  }

  protected toggle(key: string, open: boolean): void {
    this.opened.update((all) => ({ ...all, [key]: !open }));
  }

  protected showMoreChats(key: string): void {
    this.showAllChats.update((all) => ({ ...all, [key]: true }));
  }

  protected newChatIn(folder: string): void {
    this.projects.setFolder(folder);
    this.chatSessions.startNew();
  }

  protected openChat(chat: ChatSummary): void {
    void this.chatSessions.open(chat);
  }

  protected createProject(name: string): void {
    this.projects
      .create(name)
      .then((folder) => this.newChatIn(folder))
      .catch((error) => this.toasts.show(this.language.text('opFailed') + ': ' + (error as Error).message));
  }

  protected renameProject(folder: string, name: string): void {
    this.projects.rename(folder, name);
  }

  protected renameGroup(folder: string, group: ChatGroup, name: string): void {
    this.projects.renameGroup(folder, group, name);
  }

  // ---------- menus ----------

  protected showProjectMenu(folder: string, button: HTMLElement): void {
    const t = (key: string) => this.language.text(key);
    const isChatsFolder = sameFolder(folder, this.projects.workspace());
    const hasOwnName = !!this.projects.names()[folderKey(folder)];
    this.menus.show(
      button,
      [
        { label: t('newChat'), icon: 'plusCircle', run: () => this.newChatIn(folder) },
        { label: t('newGroupIn'), icon: 'folderPlus', run: () => this.addGroup(folder) },
        { label: t('renameProject'), icon: 'pencil', run: () => this.renaming.set(folderKey(folder)) },
        hasOwnName && { label: t('resetName'), icon: 'refresh', run: () => this.projects.rename(folder, '') },
        SEPARATOR,
        { label: t('openFolder'), icon: 'folderOut', run: () => this.projects.openInFileManager(folder) },
        { label: t('copyPath'), icon: 'copy', run: () => this.copyPath(folder) },
        !isChatsFolder && SEPARATOR,
        !isChatsFolder && { label: t('hideFolder'), icon: 'x', run: () => this.projects.hide(folder) },
      ],
      { align: 'right' },
    );
  }

  protected showGroupMenu(folder: string, group: ChatGroup, button: HTMLElement): void {
    const t = (key: string) => this.language.text(key);
    this.menus.show(
      button,
      [
        { label: t('rename'), icon: 'pencil', run: () => this.renaming.set('g:' + group.id) },
        SEPARATOR,
        { label: t('groupDelete'), icon: 'trash', danger: true, run: () => this.projects.deleteGroup(folder, group) },
      ],
      { align: 'right' },
    );
  }

  protected showMoveMenu(chat: ChatSummary, button: HTMLElement): void {
    const t = (key: string) => this.language.text(key);
    const project = this.projects.projectOf(chat.cwd);
    const current = this.projects.groupOf(project, chat.id);
    const entries: MenuEntry[] = [
      { heading: t('moveTo') },
      { label: t('noGroup'), icon: 'list', checked: !current, run: () => this.projects.moveChat(chat.id, '') },
      ...this.projects.groupsOf(project).map((group) => ({
        label: group.name,
        icon: 'folder',
        checked: current?.id === group.id,
        run: () => this.projects.moveChat(chat.id, group.id),
      })),
      SEPARATOR,
      { label: t('newGroup'), icon: 'folderPlus', run: () => this.addGroup(project, chat.id) },
    ];
    this.menus.show(button, entries, { align: 'right' });
  }

  // ---------- a chat dragged onto its project or one of its folders ----------

  protected allowDrop(event: DragEvent, target: string): void {
    if (!event.dataTransfer?.types.includes('text/x-chat')) return; // files from the system: the window's own drop
    event.preventDefault();
    this.dropTarget.set(target);
  }

  protected dropChat(event: DragEvent, folder: string, groupId: string): void {
    this.dropTarget.set(null);
    const id = event.dataTransfer?.getData('text/x-chat');
    if (!id) return;
    event.preventDefault();
    const chat = this.chats.list().find((c) => c.id === id);
    if (!chat) return;
    // the chat's folder on the disk does not change, so it stays in its own project
    if (!sameFolder(this.projects.projectOf(chat.cwd), folder)) {
      this.toasts.show(this.language.text('moveSameProject'));
      return;
    }
    this.projects.moveChat(id, groupId);
  }

  private addGroup(folder: string, chatId?: string): void {
    const group = this.projects.addGroup(folder, chatId);
    this.opened.update((all) => ({ ...all, [folderKey(folder)]: true, ['g:' + group.id]: true }));
    this.renaming.set('g:' + group.id);
  }

  private copyPath(folder: string): void {
    void copyText(folder).then((ok) => ok && this.toasts.show(this.language.text('copied')));
  }

  private projectView(folder: string, all: string[], words: string, byName: boolean): ProjectView | null {
    const key = folderKey(folder);
    const chats = this.chats
      .saved()
      .filter((chat) => sameFolder(this.projects.projectOf(chat.cwd), folder))
      .filter((chat) => !chat.archived || this.showArchived())
      .filter((chat) => !words || chat.title.toLowerCase().includes(words));
    if (words && !chats.length) return null;
    if (byName) chats.sort((a, b) => a.title.localeCompare(b.title));
    const openChat = this.chats.saved().find((chat) => chat.id === this.chats.openId());
    const current = sameFolder(folder, this.projects.projectOf(openChat?.cwd ?? this.projects.folder()));
    const open = words ? true : (this.opened()[key] ?? current);
    const groups = this.projects
      .groupsOf(folder)
      .map((group) => ({
        group,
        open: words ? true : !!this.opened()['g:' + group.id],
        chats: chats.filter((chat) => this.projects.groupOfChat()[chat.id] === group.id),
      }))
      .filter((view) => !words || view.chats.length);
    const loose = chats.filter((chat) => !this.projects.groupOf(folder, chat.id));
    const limit = this.showAllChats()[key] || words ? loose.length : CHATS_SHOWN;
    return {
      folder,
      key,
      name: this.projects.displayName(folder, all),
      open,
      groups,
      chats: loose.slice(0, limit),
      more: Math.max(0, loose.length - limit),
    };
  }
}
