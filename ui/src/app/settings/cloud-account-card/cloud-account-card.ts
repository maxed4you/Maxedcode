import { Component, computed, inject, input } from '@angular/core';
import { CloudAccounts } from '../../cloud/cloud-accounts';
import { CloudAccount } from '../../cloud/interfaces/cloud-account';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { PickButton } from '../../shared/pick-button/pick-button';
import { SettingRow } from '../setting-row/setting-row';

/** One cloud account: its provider and key state, its model, and its buttons (default, test, remove, refresh). */
@Component({
  imports: [LanguagePipe, PickButton, SettingRow],
  selector: 'mx-cloud-account-card',
  styleUrl: './cloud-account-card.scss',
  templateUrl: './cloud-account-card.html',
})
export class CloudAccountCard {
  private readonly language = inject(Language);
  protected readonly cloud = inject(CloudAccounts);

  readonly account = input.required<CloudAccount>();
  /** The first account: the one the helper asks first. */
  readonly isDefault = input(false);

  protected readonly modelOptions = computed(() => this.account().models.map((model) => ({ value: model, label: model })));

  protected remove(): void {
    if (confirm(this.language.text('cloudRemoveAsk') + ' ' + this.account().label + '?')) {
      void this.cloud.act({ do: 'remove', id: this.account().id });
    }
  }
}
