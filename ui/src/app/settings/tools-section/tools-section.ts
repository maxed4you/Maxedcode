import { Component, computed, inject, linkedSignal } from '@angular/core';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { FolderCli } from '../../cli/folder-cli';
import { CliEntry } from '../../cli/interfaces/cli-entry';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Panel } from '../../panel/panel';
import { Icon } from '../../shared/icon/icon';
import { DesktopControl } from '../desktop-control/desktop-control';
import { FilesNote } from '../files-note/files-note';
import { OtherAgents } from '../other-agents/other-agents';
import { SectionHead } from '../section-head/section-head';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';
import { SettingsTabs } from '../settings-tabs/settings-tabs';
import { splitCommand } from '../split-command';
import { Language } from '../../language/language';

/** The lists of this section: their tab, the texts.csv keys of its name and hint, whether "/" calls a row. */
const LISTS = [
  { key: 'skills', headKey: 'skillsHead', hintKey: 'skillsSub', slash: true },
  { key: 'commands', headKey: 'commandsHead', hintKey: 'commandsSub', slash: true },
  { key: 'agents', headKey: 'agentsHead', hintKey: 'agentsSub', slash: false },
  { key: 'outside', headKey: 'outsideAgents', hintKey: 'extAgentsSub', slash: false },
  { key: 'desktop', headKey: 'computerHead', hintKey: 'computerAsk', slash: false },
  { key: 'tools', headKey: 'toolsHead', hintKey: 'toolsSub', slash: false },
];

const LONGEST_LINE = 160;

/**
 * Settings -> Tools: the folder's skills, custom commands, subagents, the other agents open on this computer, the
 * control of its windows (Windows only) and the built-in tools, a tab each. A row with a file opens it.
 */
@Component({
  imports: [DesktopControl, FilesNote, Icon, LanguagePipe, OtherAgents, SectionHead, SettingsGroup, SettingsItem, SettingsTabs],
  selector: 'mx-tools-section',
  styleUrl: './tools-section.scss',
  templateUrl: './tools-section.html',
})
export class ToolsSection {
  private readonly language = inject(Language);
  private readonly layout = inject(Layout);
  private readonly panel = inject(Panel);
  private readonly agentSettings = inject(AgentSettings);
  protected readonly folderCli = inject(FolderCli);

  protected readonly lists = computed(() => {
    const data = this.folderCli.data();
    const entries: Record<string, CliEntry[]> = {
      skills: data?.skills ?? [],
      commands: data?.commands ?? [],
      agents: data?.agents ?? [],
      outside: [],
      desktop: [],
      tools: data?.tools ?? [],
    };
    const desktop = !!this.agentSettings.answer()?.desktop;
    return LISTS.filter(({ key }) => desktop || key !== 'desktop').map((list) => ({ ...list, entries: entries[list.key] }));
  });
  protected readonly tabs = computed(() =>
    this.lists().map(({ key, headKey, entries }) => ({ key, label: splitCommand(this.language.text(headKey)).name, count: entries.length })),
  );
  /** The tab shown: the one asked for, else the first. */
  protected readonly shown = linkedSignal(() => this.layout.settingsTab() || LISTS[0].key);
  protected readonly list = computed(() => this.lists().find((list) => list.key === this.shown()) ?? this.lists()[0]);

  protected rowName(entry: CliEntry, slash: boolean): string {
    return (slash ? '/' : '') + entry.name;
  }

  protected rowLine(entry: CliEntry): string {
    return (entry.description || '').slice(0, LONGEST_LINE);
  }

  protected open(entry: CliEntry): void {
    if (!entry.path) return;
    this.layout.settingsOpen.set(false);
    void this.panel.openPath(entry.path);
  }
}
