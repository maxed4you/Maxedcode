import { Component, computed, inject, input } from '@angular/core';
import { CloudAccounts } from '../../cloud/cloud-accounts';
import { CloudAccount } from '../../cloud/interfaces/cloud-account';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { PickButton } from '../../shared/pick-button/pick-button';
import { SettingRow } from '../setting-row/setting-row';
import { ModalService } from '../../shared/modal/modal';

/** One cloud account: its provider and key state, its model, and its buttons (default, test, remove, refresh). */
@Component({
  imports: [LanguagePipe, PickButton, SettingRow],
  selector: 'mx-cloud-account-card',
  styleUrl: './cloud-account-card.scss',
  templateUrl: './cloud-account-card.html',
})
export class CloudAccountCard {
  private readonly language = inject(Language);
  private readonly modal = inject(ModalService);
  protected readonly cloud = inject(CloudAccounts);

  readonly account = input.required<CloudAccount>();
  /** The first account: the one the helper asks first. */
  readonly isDefault = input(false);

  protected readonly modelOptions = computed(() => {
    const health = this.account().health ?? {};
    return this.account().models.map((model) => ({ value: model, label: health[model] ? model + ' · ' + this.language.text('cloudSilent') : model }));
  });
  private readonly asked = computed(() => Object.values(this.account().health ?? {}));
  /** Of the models asked, how many answered. */
  protected readonly answering = computed(() => {
    const asked = this.asked();
    return asked.length
      ? this.language.text('cloudAnswering', { n: asked.filter((why) => !why).length, all: asked.length })
      : '';
  });
  /** The key is there, but nothing asked with it answered: why. */
  protected readonly failure = computed(() => (this.asked().length && this.asked().every((why) => why) ? this.asked()[0] : ''));
  protected readonly testing = computed(() => this.cloud.testing() === this.account().id);

  protected async remove(): Promise<void> {
    const ok = await this.modal.confirm({
      content: this.language.text('cloudRemoveAsk') + ' ' + this.account().label + '?',
      confirmLabel: this.language.text('remove'),
      danger: true,
    });
    if (ok) await this.cloud.act({ do: 'remove', id: this.account().id });
  }
}
