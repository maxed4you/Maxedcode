import { Component, computed, inject, linkedSignal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { LanguagePipe } from '../../language/language-pipe';
import { ToggleSwitch } from '../../shared/toggle-switch/toggle-switch';
import { SettingRow } from '../setting-row/setting-row';
import { SettingsGroup } from '../settings-group/settings-group';

/** Settings -> Tools -> Computer: may the agent use the windows of this computer, and which it never looks into. */
@Component({
  imports: [FormField, LanguagePipe, SettingRow, SettingsGroup, ToggleSwitch],
  selector: 'mx-desktop-control',
  styleUrl: './desktop-control.scss',
  templateUrl: './desktop-control.html',
})
export class DesktopControl {
  private readonly agentSettings = inject(AgentSettings);

  protected readonly on = computed(() => !!this.agentSettings.answer()?.values['computer_tool']);
  /** The programs with commas between them, as saved until changed (saved when left; empty: the usual ones again). */
  protected readonly fields = linkedSignal(() => ({ programs: String(this.agentSettings.answer()?.values['computer_private'] ?? '') }));
  protected readonly fieldsForm = form(this.fields);

  protected setOn(on: boolean): void {
    this.agentSettings.save({ computer_tool: on ? true : null }).catch(() => undefined);
  }

  protected savePrograms(): void {
    this.agentSettings.save({ computer_private: this.fields().programs }).catch(() => undefined);
  }
}
