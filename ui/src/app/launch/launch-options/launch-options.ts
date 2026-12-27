import { Component, computed, inject, input } from '@angular/core';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { PickButton } from '../../shared/pick-button/pick-button';
import { SettingRow } from '../../settings/setting-row/setting-row';
import { ChosenStart } from '../interfaces/chosen-start';
import { LaunchOption } from '../interfaces/launch-option';
import { LaunchServer } from '../interfaces/launch-server';
import { Launcher } from '../launcher';

/**
 * "More settings" of a program's start (GPU offload, the cache format, own flags ...), kept per program. Folded
 * until opened; says how many are changed.
 */
@Component({
  imports: [Icon, LanguagePipe, PickButton, SettingRow],
  selector: 'mx-launch-options',
  styleUrl: './launch-options.scss',
  templateUrl: './launch-options.html',
})
export class LaunchOptions {
  private readonly launcher = inject(Launcher);
  private readonly language = inject(Language);

  readonly server = input.required<LaunchServer>();
  readonly chosen = input.required<ChosenStart>();

  protected readonly open = computed(() => !!this.launcher.picks()[this.server().kind]?.more);
  protected readonly changed = computed(() => Object.values(this.chosen().opts).filter(Boolean).length);

  protected value(option: LaunchOption): string {
    const set = this.chosen().opts[option.key];
    return set !== undefined && set !== null ? String(set) : String(option.default ?? '');
  }

  protected choices(option: LaunchOption) {
    return (option.choices ?? []).map(([value, name]) => ({ value, label: this.language.text(name) }));
  }

  protected toggle(): void {
    this.launcher.choose(this.server().kind, { more: !this.open(), opts: this.chosen().opts });
  }

  protected set(key: string, value: string): void {
    this.launcher.choose(this.server().kind, { opts: { ...this.chosen().opts, [key]: value } });
  }

  protected reset(): void {
    this.launcher.choose(this.server().kind, { opts: {} });
  }
}
