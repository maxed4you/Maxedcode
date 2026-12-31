import { Component, computed, inject, input } from '@angular/core';
import { contextLabel } from '../../agent-settings/model-names';
import { sizeText } from '../../chat/message/size-text';
import { Dialogs } from '../../desktop/dialogs';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { SettingsGroup } from '../../settings/settings-group/settings-group';
import { copyText } from '../../shared/clipboard';
import { Icon } from '../../shared/icon/icon';
import { ChosenStart } from '../interfaces/chosen-start';
import { LaunchModel } from '../interfaces/launch-model';
import { LaunchServer } from '../interfaces/launch-server';
import { Launcher } from '../launcher';

/**
 * The models a program's own start can load, a row each with what helps to choose (size, quantization, the most
 * context it takes). A program that reads model files can be given a folder of them.
 */
@Component({
  imports: [Icon, LanguagePipe, SettingsGroup],
  selector: 'mx-model-list',
  styleUrl: './model-list.scss',
  templateUrl: './model-list.html',
})
export class ModelList {
  private readonly launcher = inject(Launcher);
  private readonly language = inject(Language);
  private readonly dialogs = inject(Dialogs);

  readonly server = input.required<LaunchServer>();
  readonly chosen = input.required<ChosenStart>();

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

  protected copyHint(): void {
    void copyText(this.pullHint());
  }

  protected async addFolder(): Promise<void> {
    const folder = await this.dialogs.pickFolder('', this.language.text('ggufDir'));
    if (folder) void this.launcher.change({ do: 'gguf-dir', kind: this.server().kind, path: folder });
  }
}
