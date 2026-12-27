import { Component, effect, inject, untracked } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Icon } from '../../shared/icon/icon';
import { Menus } from '../../shared/menu/menus';
import { OpenChats } from '../../chat/session/open-chats';
import { FolderCli } from '../../cli/folder-cli';
import { Projects } from '../../projects/projects';
import { AnswersSection } from '../answers-section/answers-section';
import { BrowserSection } from '../browser-section/browser-section';
import { ChatSection } from '../chat-section/chat-section';
import { CloudSection } from '../cloud-section/cloud-section';
import { ConnectionSection } from '../connection-section/connection-section';
import { SETTINGS_SECTIONS } from '../constants/settings-sections';
import { GeneralSection } from '../general-section/general-section';
import { HooksSection } from '../hooks-section/hooks-section';
import { LaunchSection } from '../launch-section/launch-section';
import { McpSection } from '../mcp-section/mcp-section';
import { MemorySection } from '../memory-section/memory-section';
import { PermsSection } from '../perms-section/perms-section';
import { ToolsSection } from '../tools-section/tools-section';
import { VoiceSection } from '../voice-section/voice-section';

/** The settings over the window: the sections on the left, the one picked on the right. Esc closes it. */
@Component({
  selector: 'mx-settings-dialog',
  imports: [
    AnswersSection,
    BrowserSection,
    ChatSection,
    CloudSection,
    ConnectionSection,
    GeneralSection,
    HooksSection,
    Icon,
    LanguagePipe,
    LaunchSection,
    McpSection,
    MemorySection,
    PermsSection,
    ToolsSection,
    VoiceSection,
  ],
  templateUrl: './settings-dialog.html',
  styleUrl: './settings-dialog.scss',
  host: { '(document:keydown.escape)': 'closeOnEscape()' },
})
export class SettingsDialog {
  protected readonly layout = inject(Layout);
  private readonly menus = inject(Menus);

  protected readonly sections = SETTINGS_SECTIONS;

  constructor() {
    const openChats = inject(OpenChats);
    const projects = inject(Projects);
    const folderCli = inject(FolderCli);
    // opened: the lists of the open chat's folder, read again (a file may have been edited by hand)
    effect(() => {
      if (!this.layout.settingsOpen()) return;
      void untracked(() => folderCli.load(openChats.current().cwd() || projects.folder(), true));
    });
  }

  protected closeOnEscape(): void {
    if (this.menus.current()) return; // the innermost first: a menu over the dialog closes before it
    this.layout.settingsOpen.set(false);
  }

  protected clickOutside(event: MouseEvent): void {
    if (event.target === event.currentTarget) this.layout.settingsOpen.set(false);
  }
}
