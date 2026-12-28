import { Component, computed, inject, input } from '@angular/core';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { contextLabel } from '../../agent-settings/model-names';
import { sizeText } from '../../chat/message/size-text';
import { Dialogs } from '../../desktop/dialogs';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { fileName } from '../../chat/message/message-format';
import { copyText } from '../../shared/clipboard';
import { ToggleSwitch } from '../../shared/toggle-switch/toggle-switch';
import { ChosenStart } from '../interfaces/chosen-start';
import { LaunchModel } from '../interfaces/launch-model';
import { LaunchServer } from '../interfaces/launch-server';
import { Launcher } from '../launcher';

const USUAL_CONTEXTS = [16384, 32768, 65536];

/**
 * The models a program's own start can load, a row each with what helps to choose (size, quantization, the most
 * context it takes), and the context to start with. A program that reads model files can be given a folder of them.
 */
@Component({
  imports: [LanguagePipe, ToggleSwitch],
  selector: 'mx-model-list',
  styleUrl: './model-list.scss',
  templateUrl: './model-list.html',
})
export class ModelList {
  private readonly launcher = inject(Launcher);
  private readonly agentSettings = inject(AgentSettings);
  private readonly language = inject(Language);
  private readonly dialogs = inject(Dialogs);

  readonly server = input.required<LaunchServer>();
  readonly chosen = input.required<ChosenStart>();

  protected readonly contextLabel = contextLabel;
  protected readonly contexts = computed(() => this.chosen().model?.ctxs ?? USUAL_CONTEXTS);
  protected readonly readsFiles = computed(() => this.server().kind === 'llamacpp' || !!this.server().engine);
  protected readonly pullHint = computed(() => this.server().hint || 'ollama pull qwen3:8b');

  protected facts(model: LaunchModel): string {
    const t = (key: string) => this.language.text(key);
    return [
      model.where ?? '',
      model.params ?? '',
      model.quant ?? '',
      model.size ? sizeText(model.size, this.language) : '',
      model.max_ctx ? t('runUpTo') + ' ' + contextLabel(model.max_ctx) : '',
      !model.max_ctx && model.ctx ? t('runSetUp') + ' ' + contextLabel(model.ctx) : '',
    ]
      .filter(Boolean)
      .join(' · ');
  }

  protected pickModel(model: LaunchModel): void {
    this.launcher.choose(this.server().kind, { model: model.id, ctx: undefined });
  }

  protected readonly fileName = fileName;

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

  protected pickContext(ctx: number): void {
    this.launcher.choose(this.server().kind, { ctx });
  }

  protected copyHint(): void {
    void copyText(this.pullHint());
  }

  protected async addFolder(): Promise<void> {
    const folder = await this.dialogs.pickFolder('', this.language.text('ggufDir'));
    if (folder) void this.launcher.change({ do: 'gguf-dir', kind: this.server().kind, path: folder });
  }
}
