import { Component, computed, inject, linkedSignal, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { FolderCli } from '../../cli/folder-cli';
import { CliEntry } from '../../cli/interfaces/cli-entry';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Panel } from '../../panel/panel';
import { Icon } from '../../shared/icon/icon';
import { PickButton } from '../../shared/pick-button/pick-button';
import { Toasts } from '../../shared/toast/toasts';
import { FilesNote } from '../files-note/files-note';
import { numberOptions } from '../number-options';
import { SectionHead } from '../section-head/section-head';
import { SettingRow } from '../setting-row/setting-row';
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
  { key: 'tools', headKey: 'toolsHead', hintKey: 'toolsSub', slash: false },
];

/** Ready-made outside agents: the message goes in through {message}. */
const PRESETS = [
  { label: 'Claude Code', name: 'claude', command: 'claude -p {message}' },
  { label: 'Codex', name: 'codex', command: 'codex exec {message}' },
  { label: 'Gemini CLI', name: 'gemini', command: 'gemini -p {message}' },
];

const LONGEST_LINE = 160;
const UNDO_TIME = 7000; // ms

/**
 * Settings -> Tools: the folder's skills, custom commands, subagents, outside agents and the built-in tools, a tab
 * each. A row with a file opens it; outside agents (programs such as Claude Code) are added and removed here.
 */
@Component({
  imports: [FilesNote, FormField, Icon, LanguagePipe, PickButton, SectionHead, SettingRow, SettingsGroup, SettingsItem, SettingsTabs],
  selector: 'mx-tools-section',
  styleUrl: './tools-section.scss',
  templateUrl: './tools-section.html',
})
export class ToolsSection {
  private readonly language = inject(Language);
  private readonly layout = inject(Layout);
  private readonly panel = inject(Panel);
  private readonly toasts = inject(Toasts);
  protected readonly folderCli = inject(FolderCli);

  protected readonly lists = computed(() => {
    const data = this.folderCli.data();
    const entries: Record<string, CliEntry[]> = {
      skills: data?.skills ?? [],
      commands: data?.commands ?? [],
      agents: (data?.agents ?? []).filter((agent) => !agent.command),
      outside: (data?.agents ?? []).filter((agent) => !!agent.command),
      tools: data?.tools ?? [],
    };
    return LISTS.map((list) => ({ ...list, entries: entries[list.key] }));
  });
  protected readonly tabs = computed(() =>
    this.lists().map(({ key, headKey, entries }) => ({ key, label: splitCommand(this.language.text(headKey)).name, count: entries.length })),
  );
  /** The tab shown: the one asked for, else the first. */
  protected readonly shown = linkedSignal(() => this.layout.settingsTab() || LISTS[0].key);
  protected readonly list = computed(() => this.lists().find((list) => list.key === this.shown()) ?? this.lists()[0]);
  /** The ready-made ones that are not in the list yet. */
  protected readonly presets = computed(() => {
    const names = new Set(this.folderCli.data()?.agents.map((agent) => agent.name));
    return PRESETS.filter((preset) => !names.has(preset.name));
  });

  /** How long to wait for an outside agent, and how much of its answer to take. */
  protected readonly timeouts = computed(() =>
    numberOptions([60, 120, 300, 600, 1800, 3600], this.folderCli.data()?.agent_timeout, (n) =>
      n % 60 ? `${n} ${this.language.text('voice.sec')}` : `${n / 60} ${this.language.text('minutes')}`,
    ),
  );
  protected readonly lengths = computed(() =>
    numberOptions([2000, 8000, 20000, 50000, 200000], this.folderCli.data()?.agent_out, (n) => n.toLocaleString(this.language.code())),
  );

  /** The outside agent being added. */
  protected readonly newAgent = signal({ name: '', command: '' });
  protected readonly agentForm = form(this.newAgent);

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

  /** Gone at once; the toast can put it back. */
  protected async removeAgent(agent: CliEntry): Promise<void> {
    if (!(await this.folderCli.act({ do: 'agent-remove', name: agent.name }))) return;
    this.toasts.show(this.language.text('setRemoved') + ': ' + agent.name, UNDO_TIME, {
      label: this.language.text('takeBack'),
      run: () => void this.addAgent(agent.name, agent.command),
    });
  }

  protected async addAgent(name = this.newAgent().name.trim(), command = this.newAgent().command.trim()): Promise<void> {
    if (name && command && (await this.folderCli.act({ do: 'agent-add', name, command }))) {
      this.newAgent.set({ name: '', command: '' });
    }
  }

  /** The outside agents' limits: each is kept as it is picked. */
  protected async keepLimits(change: { timeout?: string; out?: string }): Promise<void> {
    const data = this.folderCli.data();
    const now = { timeout: String(data?.agent_timeout ?? ''), out: String(data?.agent_out ?? ''), ...change };
    if (await this.folderCli.act({ do: 'agent-limits', timeout: now.timeout.trim(), out: now.out.trim() })) this.toasts.show(this.language.text('saved'));
  }
}
