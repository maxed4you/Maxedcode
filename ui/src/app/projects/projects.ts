import { Service, computed, inject, signal } from '@angular/core';
import { ChatSummary } from '../chats/interfaces/chat-summary';
import { Language } from '../language/language';
import { ServerApi } from '../server/server-api';
import { WindowMemory } from '../window-memory/window-memory';
import { WindowSettings } from '../window-settings/window-settings';
import { ChatGroup } from './interfaces/chat-group';
import { folderKey, lastName, parentFolder, sameFolder } from './paths';

/** What GET /api/info answers. */
interface FolderInfo {
  home: string;
  /** The folder where chats without a project live, each in a folder of its own. */
  workspace: string;
  /** Folders of older versions that are gone: the list forgets them. */
  gone: string[];
}

const MOST_FOLDERS = 20;

/**
 * The projects in the sidebar: the folders chats work in. A chat without a project works in its own folder inside
 * the shared chats folder (`workspace`); all of those are one project, "Chats without a project".
 *
 * Kept in app-config.json, so they can be edited by hand: "folders" (the list), "folderNames" (the user's own
 * names), "hiddenFolders", "chatFolders" (the user's folders of chats in each project) and "chatFolderOf" (which
 * folder each chat is in). The folder a new chat starts in is the window's own memory.
 */
@Service()
export class Projects {
  private readonly settings = inject(WindowSettings);
  private readonly memory = inject(WindowMemory);
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);

  readonly home = signal('');
  readonly workspace = signal('');
  /** The folder a new chat starts in. */
  readonly folder = signal(this.memory.get('folder', ''));

  readonly folders = computed(() => this.settings.get<string[]>('folders', []));
  readonly hidden = computed(() => this.settings.get<string[]>('hiddenFolders', []));
  readonly names = computed(() => this.settings.get<Record<string, string>>('folderNames', {}));
  readonly groups = computed(() => this.settings.get<Record<string, ChatGroup[]>>('chatFolders', {}));
  readonly groupOfChat = computed(() => this.settings.get<Record<string, string>>('chatFolderOf', {}));
  /** The list's order: by name, or the most recent first (the setting "sort"). */
  readonly sortByName = computed(() => this.settings.get<string>('sort', 'recent') === 'name');

  /** Asks the server where the home and the chats folder are (before the sidebar shows anything). */
  async load(): Promise<void> {
    const info = await this.server.get<FolderInfo>('/api/info');
    this.home.set(info.home);
    this.workspace.set(info.workspace);
    const gone = info.gone ?? [];
    if (gone.length) {
      void this.settings.set('folders', this.folders().filter((f) => !gone.some((g) => sameFolder(f, g))));
    }
    if (!this.folder() || sameFolder(this.folder(), info.home) || gone.some((g) => sameFolder(this.folder(), g))) {
      this.folder.set(info.workspace || info.home);
    }
  }

  /** Another folder for the chats without a project (Settings -> General). */
  async changeWorkspace(folder: string): Promise<void> {
    const answer = await this.server.post<{ workspace?: string; error?: string }>('/api/workspace', { path: folder });
    if (!answer.workspace) throw new Error(answer.error || '?');
    if (sameFolder(this.folder(), this.workspace())) this.setFolder(answer.workspace);
    this.workspace.set(answer.workspace);
  }

  /** A new chat starts in this folder; it is shown again if it was hidden and goes first in the list. */
  setFolder(folder: string): void {
    const chosen = folder || this.home();
    this.folder.set(chosen);
    this.memory.set('folder', chosen);
    if (this.hidden().includes(folderKey(chosen))) {
      void this.settings.set('hiddenFolders', this.hidden().filter((key) => key !== folderKey(chosen)));
    }
    if (!this.folders().some((f) => sameFolder(f, chosen))) {
      void this.settings.set('folders', [chosen, ...this.folders()].slice(0, MOST_FOLDERS));
    }
  }

  /** A chat without a project works in its own folder inside the chats folder. */
  isOwnFolder(folder: string): boolean {
    return !!(this.workspace() && folder && sameFolder(parentFolder(folder), this.workspace()));
  }

  /** The project a chat's folder belongs to: the chats folder for a chat without a project. */
  projectOf(folder: string): string {
    return this.isOwnFolder(folder) ? this.workspace() : folder;
  }

  /** The projects to list: the chats folder first, the current one, the saved ones, and those of the chats. */
  projectsOf(chats: ChatSummary[], showArchived: boolean, byName: boolean): string[] {
    const listed: string[] = [];
    const add = (folder: string) => {
      const key = folderKey(folder);
      const hidden = this.hidden().includes(key) && !sameFolder(folder, this.folder());
      if (folder && !hidden && !listed.some((f) => folderKey(f) === key)) listed.push(folder);
    };
    add(this.workspace());
    if (this.folder()) add(this.projectOf(this.folder()));
    this.folders().forEach(add);
    chats.filter((chat) => !chat.archived || showArchived).forEach((chat) => add(this.projectOf(chat.cwd)));
    if (byName) listed.sort((a, b) => this.shortName(a).localeCompare(this.shortName(b)));
    return listed;
  }

  /** A project's name in the list: the user's own, else the folder's name with its parent when two are alike. */
  displayName(folder: string, all: string[] = []): string {
    const own = this.names()[folderKey(folder)];
    if (own) return own;
    const name = this.shortName(folder);
    const alike = all.filter((f) => this.shortName(f) === name).length > 1;
    const parent = lastName(parentFolder(folder));
    return alike && parent ? `${name} · ${parent}` : name;
  }

  /** "Chats without a project", "own folder" or the folder's last name. */
  shortName(folder: string): string {
    if (this.workspace() && sameFolder(folder, this.workspace())) return this.language.text('noProject');
    if (this.isOwnFolder(folder)) return this.language.text('chatOwnFolder');
    return lastName(folder);
  }

  rename(folder: string, name: string): void {
    const names = { ...this.names() };
    if (name && name !== this.shortName(folder)) names[folderKey(folder)] = name;
    else delete names[folderKey(folder)];
    void this.settings.set('folderNames', names);
  }

  hide(folder: string): void {
    void this.settings.set('hiddenFolders', [...this.hidden(), folderKey(folder)]);
    void this.settings.set('folders', this.folders().filter((f) => !sameFolder(f, folder)));
  }

  // ---------- the user's folders of chats inside a project ----------

  groupsOf(project: string): ChatGroup[] {
    return this.groups()[folderKey(project)] ?? [];
  }

  /** The folder a chat was put in, if it still exists in its project. */
  groupOf(project: string, chatId: string): ChatGroup | null {
    const id = this.groupOfChat()[chatId];
    return this.groupsOf(project).find((group) => group.id === id) ?? null;
  }

  /** A new folder in a project (with a chat in it, when given). -> the folder. */
  addGroup(project: string, chatId?: string): ChatGroup {
    const group = { id: 'g' + Date.now().toString(36), name: this.language.text('newGroup') };
    void this.settings.set('chatFolders', { ...this.groups(), [folderKey(project)]: [...this.groupsOf(project), group] });
    if (chatId) this.moveChat(chatId, group.id);
    return group;
  }

  renameGroup(project: string, group: ChatGroup, name: string): void {
    const renamed = this.groupsOf(project).map((g) => (g.id === group.id ? { ...g, name } : g));
    void this.settings.set('chatFolders', { ...this.groups(), [folderKey(project)]: renamed });
  }

  /** Deletes a folder of chats: its chats stay, outside any folder. */
  deleteGroup(project: string, group: ChatGroup): void {
    const groups = { ...this.groups() };
    const left = this.groupsOf(project).filter((g) => g.id !== group.id);
    if (left.length) groups[folderKey(project)] = left;
    else delete groups[folderKey(project)];
    void this.settings.set('chatFolders', groups);
    const chats = Object.fromEntries(Object.entries(this.groupOfChat()).filter(([, id]) => id !== group.id));
    void this.settings.set('chatFolderOf', chats);
  }

  /** Puts a chat into a folder of its project ('' takes it out of any folder). */
  moveChat(chatId: string, groupId: string): void {
    const chats = { ...this.groupOfChat() };
    if (groupId) chats[chatId] = groupId;
    else delete chats[chatId];
    void this.settings.set('chatFolderOf', chats);
  }

  /** A new empty project folder in ~/.maxedcode/projects. -> its path. */
  async create(name: string): Promise<string> {
    const made = await this.server.post<{ path?: string; error?: string }>('/api/new-project', { name });
    if (!made.path) throw new Error(made.error || 'no path');
    return made.path;
  }

  /** Opens a folder in the system's file manager (or the app picked). */
  openInFileManager(folder: string): void {
    this.server.post('/api/open', { path: folder, app: 'explorer' }).catch(() => undefined);
  }
}
