import { Component, computed, inject, input } from '@angular/core';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { contextLabel } from '../../agent-settings/model-names';
import { fileName } from '../../chat/message/message-format';
import { LanguagePipe } from '../../language/language-pipe';
import { SettingRow } from '../../settings/setting-row/setting-row';
import { SettingsGroup } from '../../settings/settings-group/settings-group';
import { ChoiceBar } from '../../shared/choice-bar/choice-bar';
import { ToggleSwitch } from '../../shared/toggle-switch/toggle-switch';
import { ChosenStart } from '../interfaces/chosen-start';
import { LaunchServer } from '../interfaces/launch-server';
import { LaunchOptions } from '../launch-options/launch-options';
import { Launcher } from '../launcher';

const USUAL_CONTEXTS = [16384, 32768, 65536];

/**
 * How the chosen model starts: its context, its switches (reasoning, its MTP head), and the program's own settings,
 * folded until opened.
 */
@Component({
  imports: [ChoiceBar, LanguagePipe, LaunchOptions, SettingRow, SettingsGroup, ToggleSwitch],
  selector: 'mx-start-settings',
  templateUrl: './start-settings.html',
})
export class StartSettings {
  private readonly launcher = inject(Launcher);
  private readonly agentSettings = inject(AgentSettings);

  readonly server = input.required<LaunchServer>();
  readonly chosen = input.required<ChosenStart>();

  protected readonly fileName = fileName;
  protected readonly contexts = computed(() =>
    (this.chosen().model?.ctxs ?? USUAL_CONTEXTS).map((ctx) => ({ value: String(ctx), label: contextLabel(ctx) })),
  );

  /** The MTP head on or off for the chosen model (models.json "use_mtp"). */
  protected setMtp(on: boolean): void {
    const model = this.chosen().model;
    if (model) void this.launcher.change({ do: 'mtp', kind: this.server().kind, model: model.id, on });
  }

  /** Reasoning on or off for the chosen model (models.json "think"); the effort levels to offer follow it. */
  protected async setThinking(on: boolean): Promise<void> {
    const model = this.chosen().model;
    if (!model) return;
    await this.launcher.change({ do: 'think', kind: this.server().kind, model: model.id, on });
    await this.agentSettings.loadEfforts();
  }

  protected pickContext(ctx: string): void {
    this.launcher.choose(this.server().kind, { ctx: Number(ctx) });
  }
}
