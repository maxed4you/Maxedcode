import { Component, inject, signal } from '@angular/core';
import { FolderCli } from '../../cli/folder-cli';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { ServerApi } from '../../server/server-api';
import { Icon } from '../../shared/icon/icon';
import { ToggleSwitch } from '../../shared/toggle-switch/toggle-switch';
import { OpenAgent } from '../interfaces/open-agent';
import { SettingRow } from '../setting-row/setting-row';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';

const STATES = { free: 'othersFree', busy: 'othersBusy', asks: 'othersAsks' };

/** Settings -> Tools -> Other agents: may the agent talk to them, and which are open on this computer now. */
@Component({
  imports: [Icon, LanguagePipe, SettingRow, SettingsGroup, SettingsItem, ToggleSwitch],
  selector: 'mx-other-agents',
  styleUrl: './other-agents.scss',
  templateUrl: './other-agents.html',
})
export class OtherAgents {
  private readonly language = inject(Language);
  private readonly server = inject(ServerApi);
  protected readonly folderCli = inject(FolderCli);

  /** null while it looks. */
  protected readonly open = signal<OpenAgent[] | null>(null);

  constructor() {
    void this.look();
  }

  protected async look(): Promise<void> {
    this.open.set(null);
    const answer = await this.server.get<{ agents?: OpenAgent[] }>('/api/peers').catch(() => null);
    this.open.set(answer?.agents ?? []);
  }

  protected line(agent: OpenAgent): string {
    const state = this.language.text(STATES[agent.state]);
    return [agent.program, state, agent.closed ? this.language.text('othersClosed') : ''].filter(Boolean).join(' · ');
  }
}
