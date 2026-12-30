import { Component, ElementRef, computed, effect, inject, signal, untracked, viewChild } from '@angular/core';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { Language } from '../../language/language';
import { WindowSettings } from '../../window-settings/window-settings';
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
import { SETTINGS_PARTS } from '../constants/settings-sections';
import { GeneralSection } from '../general-section/general-section';
import { HooksSection } from '../hooks-section/hooks-section';
import { LaunchSection } from '../launch-section/launch-section';
import { McpSection } from '../mcp-section/mcp-section';
import { MemorySection } from '../memory-section/memory-section';
import { PermsSection } from '../perms-section/perms-section';
import { SettingsFound } from '../settings-found/settings-found';
import { SettingsHome } from '../settings-home/settings-home';
import { ToolsSection } from '../tools-section/tools-section';
import { VoiceSection } from '../voice-section/voice-section';

/**
 * The settings, over the whole window: the sections and a search on the left, on the right the map of them all or the
 * section picked. Every change is kept at once: there is nothing to save. Esc goes back to the chat.
 */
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
    SettingsFound,
    SettingsHome,
    ToolsSection,
    VoiceSection,
  ],
  templateUrl: './settings-dialog.html',
  styleUrl: './settings-dialog.scss',
  host: { '(document:keydown.escape)': 'closeOnEscape($event)' },
})
export class SettingsDialog {
  protected readonly layout = inject(Layout);
  private readonly menus = inject(Menus);

  protected readonly parts = SETTINGS_PARTS;
  protected readonly found = viewChild(SettingsFound);
  private readonly body = viewChild<ElementRef<HTMLElement>>('body');
  /** The words typed into the search; while there are any, what they find is shown. */
  protected readonly words = signal('');
  /** Where the user is, for the line at the top: the part's and the section's texts.csv keys. */
  protected readonly here = computed(() => {
    for (const part of SETTINGS_PARTS) {
      const section = part.sections.find((one) => one.key === this.layout.settingsSection());
      if (section) return { part: part.textKey, section: section.textKey };
    }
    return null;
  });

  private readonly openChats = inject(OpenChats);
  private readonly projects = inject(Projects);
  private readonly folderCli = inject(FolderCli);
  private readonly agentSettings = inject(AgentSettings);
  private readonly windowSettings = inject(WindowSettings);
  private readonly language = inject(Language);

  constructor() {
    // opened, and every other section picked: the files of configs/ are read again, so a change made by hand (or
    // by the agent) shows at once
    effect(() => {
      if (!this.layout.settingsOpen()) return;
      this.layout.settingsSection();
      untracked(() => {
        this.words.set('');
        this.body()?.nativeElement.scrollTo?.({ top: 0 });
        this.readFilesAgain();
      });
    });
  }

  private readFilesAgain(): void {
    void this.folderCli.load(this.openChats.current().cwd() || this.projects.folder(), true);
    this.agentSettings.load().catch(() => undefined);
    this.windowSettings.load().catch(() => undefined);
    this.language.use(this.language.code()).catch(() => undefined);
  }

  protected closeOnEscape(event: Event): void {
    // a dialog over the settings has taken the key (the CDK marks it), or a menu will
    if (!this.layout.settingsOpen() || event.defaultPrevented || this.menus.current()) return; // the innermost first: a menu over the dialog closes before it
    if (this.words()) this.words.set('');
    else this.close();
  }

  protected show(section: string): void {
    this.words.set('');
    this.layout.openSettings(section);
  }

  /** Back to the chat. A field being typed in is left first: that is when it is saved. */
  protected close(): void {
    (document.activeElement as HTMLElement | null)?.blur?.();
    this.layout.settingsOpen.set(false);
  }
}
