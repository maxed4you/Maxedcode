import { Component, computed, inject, output, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { CloudAccounts } from '../../cloud/cloud-accounts';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { PasteButton } from '../../shared/paste-button/paste-button';
import { PickButton } from '../../shared/pick-button/pick-button';

/** "Your own address": a provider the helper does not know, reached at the address typed. */
const CUSTOM = '__custom__';

/**
 * Adds a cloud key: the provider (found from the key itself on "auto"), an address for one of your own, the key;
 * the model is picked on its card once the provider has listed them. The key goes into the system's protected storage, never into a settings file.
 */
@Component({
  imports: [FormField, LanguagePipe, PasteButton, PickButton],
  selector: 'mx-cloud-add-form',
  styleUrl: './cloud-add-form.scss',
  templateUrl: './cloud-add-form.html',
})
export class CloudAddForm {
  private readonly language = inject(Language);
  private readonly cloud = inject(CloudAccounts);

  readonly closed = output<void>();

  protected readonly custom = CUSTOM;
  protected readonly account = signal({ provider: '', endpoint: '', key: '' });
  protected readonly accountForm = form(this.account);
  protected readonly providerOptions = computed(() => [
    { value: '', label: this.language.text('cloudAuto') },
    ...Object.keys(this.cloud.data()?.providers ?? {}).map((name) => ({ value: name, label: name })),
    { value: CUSTOM, label: this.language.text('cloudCustom') },
  ]);

  /** Pasted from the clipboard into its field. */
  protected put(text: { key?: string; endpoint?: string }): void {
    this.account.update((account) => ({ ...account, ...text }));
  }

  protected async add(): Promise<void> {
    const { provider, endpoint, key } = this.account();
    const chosen = provider === CUSTOM ? endpoint.trim() : provider; // one of your own: the address is the provider
    if (!key.trim() || (provider === CUSTOM && !chosen)) return;
    if (await this.cloud.act({ do: 'add', provider: chosen, key: key.trim(), model: '' })) this.closed.emit();
  }
}
