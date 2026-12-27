import { Component, computed, inject, linkedSignal, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { FolderCli } from '../../cli/folder-cli';
import { CliEntry } from '../../cli/interfaces/cli-entry';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Panel } from '../../panel/panel';
import { Icon } from '../../shared/icon/icon';
import { FilesNote } from '../files-note/files-note';
import { SectionHead } from '../section-head/section-head';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';
import { splitCommand } from '../split-command';
import { Language } from '../../language/language';

/** The four lists of this section: which list of /api/cli, the texts.csv keys of its tab and hint. */
const LISTS = [
  { key: 'skills', headKey: 'skillsHead', hintKey: 'skillsSub', slash: true },
  { key: 'commands', headKey: 'commandsHead', hintKey: 'commandsSub', slash: true },
  { key: 'agents', headKey: 'agentsHead', hintKey: 'agentsSub', slash: false },
  { key: 'tools', headKey: 'toolsHead', hintKey: 'toolsSub', slash: false },
] as const;

/** Ready-made outside agents: the message goes in through {message}. */
const PRESETS = [
  { label: 'Claude Code', name: 'claude', command: 'claude -p {message}' },
  { label: 'Codex', name: 'codex', command: 'codex exec {message}' },
  { label: 'Gemini CLI', name: 'gemini', command: 'gemini -p {message}' },
];

const LONGEST_LINE = 160;

/**
 * Settings -> Tools: the folder's skills, custom commands, subagents and the built-in tools, a tab each. A row
 * with a file opens it; an outside subagent (a program such as Claude Code) can be added and removed here.
 */
@Component({
  imports: [FilesNote, FormField, Icon, LanguagePipe, SectionHead, SettingsGroup, SettingsItem],
  selector: 'mx-tools-section',
  styleUrl: './tools-section.scss',
  templateUrl: './tools-section.html',
})
export class ToolsSection {
  private readonly language = inject(Language);
  private readonly layout = inject(Layout);
  private readonly panel = inject(Panel);
  protected readonly folderCli = inject(FolderCli);

  protected readonly presets = PRESETS;
  protected readonly shown = signal<(typeof LISTS)[number]['key']>('skills');
  protected readonly tabs = computed(() => {
    const data = this.folderCli.data();
    return LISTS.map((list) => ({
      ...list,
      name: splitCommand(this.language.text(list.headKey)).name,
      entries: data ? data[list.key] : [],
    }));
  });
  protected readonly tab = computed(() => this.tabs().find((tab) => tab.key === this.shown())!);

  /** The outside agent being added. */
  protected readonly newAgent = signal({ name: '', command: '' });
  protected readonly agentForm = form(this.newAgent);
  /** The outside agents' limits, as saved until changed here. */
  protected readonly limits = linkedSignal(() => {
    const data = this.folderCli.data();
    return { timeout: String(data?.agent_timeout ?? ''), longest: String(data?.agent_out ?? '') };
  });
  protected readonly limitsForm = form(this.limits);

  protected rowName(entry: CliEntry, slash: boolean): string {
    return (slash ? '/' : '') + entry.name;
  }

  protected rowLine(entry: CliEntry): string {
    return (entry.description || entry.command || '').slice(0, LONGEST_LINE);
  }

  protected open(entry: CliEntry): void {
    if (!entry.path) return;
    this.layout.settingsOpen.set(false);
    void this.panel.openPath(entry.path);
  }

  protected removeAgent(name: string): void {
    void this.folderCli.act({ do: 'agent-remove', name });
  }

  protected async addAgent(name = this.newAgent().name.trim(), command = this.newAgent().command.trim()): Promise<void> {
    if (name && command && (await this.folderCli.act({ do: 'agent-add', name, command }))) {
      this.newAgent.set({ name: '', command: '' });
    }
  }

  protected saveLimits(): void {
    void this.folderCli.act({ do: 'agent-limits', timeout: this.limits().timeout.trim(), out: this.limits().longest.trim() });
  }
}
