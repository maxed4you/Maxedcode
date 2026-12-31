import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { CloudAccounts } from '../../cloud/cloud-accounts';
import { LanguagePipe } from '../../language/language-pipe';
import { Language } from '../../language/language';
import { PickButton } from '../../shared/pick-button/pick-button';
import { ToggleSwitch } from '../../shared/toggle-switch/toggle-switch';
import { CloudAccountCard } from '../cloud-account-card/cloud-account-card';
import { CloudAddForm } from '../cloud-add-form/cloud-add-form';
import { numberOptions } from '../number-options';
import { SectionHead } from '../section-head/section-head';
import { SettingRow } from '../setting-row/setting-row';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';

/**
 * Settings -> Cloud: the /cloud helper's accounts (keys of any providers; the first is asked first), its options,
 * and what each model is good for (the agent writes these after a web search; they can be edited).
 */
@Component({
  imports: [CloudAccountCard, CloudAddForm, LanguagePipe, PickButton, SectionHead, SettingRow, SettingsGroup, SettingsItem, ToggleSwitch],
  selector: 'mx-cloud-section',
  styleUrl: './cloud-section.scss',
  templateUrl: './cloud-section.html',
})
export class CloudSection implements OnInit {
  protected readonly cloud = inject(CloudAccounts);

  private readonly language = inject(Language);
  protected readonly lengths = computed(() =>
    numberOptions([2048, 4096, 8192, 16384, 32768, 65536], Number(this.cloud.data()?.max_tokens), (n) => n.toLocaleString(this.language.code())),
  );
  protected readonly adding = signal(false);
  protected readonly allNotes = signal(false);

  /** The models with a note: the default ones and those that have a note (a provider may list dozens). */
  protected readonly noteModels = computed(() => {
    const data = this.cloud.data();
    if (!data) return { shown: [] as string[], all: 0 };
    const all: string[] = [...new Set<string>(data.accounts.flatMap((account) => account.models))].sort();
    const kept = new Set(data.accounts.map((account) => account.model));
    const shown = this.allNotes() ? all : all.filter((model) => kept.has(model) || data.notes[model]);
    return { shown, all: all.length };
  });

  ngOnInit(): void {
    void this.cloud.load();
  }

  protected saveNote(model: string, note: string): void {
    void this.cloud.act({ do: 'note', model, note });
  }
}
