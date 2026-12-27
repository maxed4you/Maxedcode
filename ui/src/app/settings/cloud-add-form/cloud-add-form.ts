import { Component, computed, inject, output, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { CloudAccounts } from '../../cloud/cloud-accounts';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { PickButton } from '../../shared/pick-button/pick-button';

/** "Your own address": a provider the helper does not know, reached at the address typed. */
const CUSTOM = '__custom__';

@Component({
  imports: [FormField, LanguagePipe, PickButton],
  selector: 'mx-cloud-add-form',
  styleUrl: './cloud-add-form.scss',
  templateUrl: './cloud-add-form.html',
})
/**
 * Adds a cloud key: the provider (found from the key itself on "auto"), an address for one of your own, the key,
 * the model. The key goes into the system's protected storage, never into a settings file.
 */
export class CloudAddForm {
  private readonly language = inject(Language);
  private readonly cloud = inject(CloudAccounts);

  readonly closed = output<void>();

  protected readonly account = signal({ provider: '', endpoint: '', key: '', model: '' });
  protected readonly accountForm = form(this.account);
  protected readonly providerOptions = computed(() => [
    { value: '', label: this.language.text('cloudAuto') },
    ...Object.keys(this.cloud.data()?.providers ?? {}).map((name) => ({ value: name, label: name })),
    { value: CUSTOM, label: this.language.text('cloudCustom') },
  ]);

  protected async add(): Promise<void> {
    const { provider, endpoint, key, model } = this.account();
    // auto with an address, or one of your own: the address is the provider
    const chosen = provider === CUSTOM || !provider ? endpoint.trim() : provider;
    if (!key.trim() || (provider === CUSTOM && !chosen)) return;
    if (await this.cloud.act({ do: 'add', provider: chosen, key: key.trim(), model: model.trim() })) this.closed.emit();
  }
}
