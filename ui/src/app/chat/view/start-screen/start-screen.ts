import { Component, computed, inject } from '@angular/core';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { Chats } from '../../../chats/chats';
import { Dialogs } from '../../../desktop/dialogs';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { sameFolder } from '../../../projects/paths';
import { Projects } from '../../../projects/projects';
import { Badge } from '../../../shared/badge/badge';
import { Ghost } from '../../../shared/ghost/ghost';
import { Icon } from '../../../shared/icon/icon';
import { MenuEntry } from '../../../shared/menu/interfaces/menu-entry';
import { Menus } from '../../../shared/menu/menus';
import { ChatSessions } from '../../session/chat-sessions';
import { OpenChats } from '../../session/open-chats';
import { StartScene } from '../start-scene/start-scene';

const MOST_FOLDERS = 12;

/** A new chat's start screen above the input: the name, and the project the chat will work in (a click changes it). */
@Component({
  selector: 'mx-start-screen',
  imports: [Badge, Ghost, Icon, LanguagePipe, StartScene],
  templateUrl: './start-screen.html',
  styleUrl: './start-screen.scss',
})
export class StartScreen {
  private readonly projects = inject(Projects);
  private readonly chats = inject(Chats);
  private readonly menus = inject(Menus);
  private readonly language = inject(Language);
  private readonly dialogs = inject(Dialogs);
  private readonly chatSessions = inject(ChatSessions);

  private readonly session = inject(OpenChats).current;
  private readonly agentSettings = inject(AgentSettings);

  /** A temporary chat: the ghost in place of the name, and what is kept of it and what is not. */
  protected readonly ghost = computed(() => this.session().ghost);
  protected readonly folder = computed(
    () => (this.ghost() ? this.session().cwd() : '') || this.projects.folder() || this.projects.workspace(),
  );
  protected readonly inProject = computed(() => !sameFolder(this.folder(), this.projects.workspace()));
  /** The model runs on another computer: what it is sent is no longer only here. */
  protected readonly elsewhere = computed(() => {
    const server = this.agentSettings.modelServer();
    return !!server?.online && !server.local;
  });
  protected readonly projectName = computed(() => this.projects.displayName(this.projects.projectOf(this.folder())));

  protected folderMenu(anchor: HTMLElement): void {
    const folders = this.projects.projectsOf(this.chats.saved(), false, this.projects.sortByName()).slice(0, MOST_FOLDERS);
    const entries: MenuEntry[] = folders.map((folder) => ({
      label: this.projects.displayName(folder, folders),
      sub: folder,
      title: folder,
      icon: 'folder',
      checked: sameFolder(folder, this.projects.projectOf(this.folder())),
      run: () => this.chatSessions.startIn(folder),
    }));
    entries.push('-', { label: this.language.text('chooseFolder'), icon: 'folderPlus', run: () => this.pickFolder() });
    this.menus.show(anchor, entries, { align: 'below' });
  }

  private async pickFolder(): Promise<void> {
    const picked = await this.dialogs.pickFolder(this.folder(), this.language.text('addFolder'));
    if (picked) this.chatSessions.startIn(picked);
  }
}
