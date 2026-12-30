import { Component, computed, inject } from '@angular/core';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { ChoiceBar } from '../../shared/choice-bar/choice-bar';
import { PickOption } from '../../shared/pick-button/interfaces/pick-option';
import { PickButton } from '../../shared/pick-button/pick-button';
import { ToggleSwitch } from '../../shared/toggle-switch/toggle-switch';
import { WindowSettings } from '../../window-settings/window-settings';
import { readShortcuts } from '../read-shortcuts';
import { SectionHead } from '../section-head/section-head';
import { SettingRow } from '../setting-row/setting-row';
import { SettingsGroup } from '../settings-group/settings-group';

/** One choice setting of this section: its key in /api/app-config (kept in chat.json), its default, its choices (texts.csv keys). */
interface ChoiceSetting {
  key: string;
  textKey: string;
  fallback: string;
  choices: [value: string, textKey: string][];
}

const CHOICES: ChoiceSetting[] = [
  { key: 'details', textKey: 'details', fallback: 'full', choices: [['full', 'detailsFull'], ['terse', 'detailsTerse']] },
  { key: 'fold', textKey: 'fold', fallback: 'done', choices: [['done', 'foldDone'], ['never', 'foldNever']] },
  { key: 'replies', textKey: 'replies', fallback: 'all', choices: [['all', 'repliesAll'], ['final', 'repliesFinal']] },
];
const BUSY: [string, string][] = [['steer', 'busySteer'], ['queue', 'busyQueue'], ['interrupt', 'busyInterrupt']];

/** Settings -> Chat: how an answer is shown, what Enter does while the agent works, the keyboard shortcuts. */
@Component({
  selector: 'mx-chat-section',
  imports: [ChoiceBar, LanguagePipe, PickButton, SectionHead, SettingRow, SettingsGroup, ToggleSwitch],
  templateUrl: './chat-section.html',
  styleUrl: './chat-section.scss',
})
export class ChatSection {
  protected readonly settings = inject(WindowSettings);
  private readonly language = inject(Language);

  protected readonly rows = computed(() =>
    CHOICES.map((setting) => ({
      ...setting,
      options: setting.choices.map(([value, textKey]): PickOption => ({ value, label: this.language.text(textKey) })),
      value: this.settings.get<string>(setting.key, setting.fallback),
    })),
  );
  protected readonly busyOptions = computed(() => BUSY.map(([value, textKey]) => ({ value, label: this.language.text(textKey) })));
  protected readonly busy = computed(() => this.settings.get<string>('busySend', 'steer'));
  protected readonly shortcuts = computed(() => readShortcuts(this.language.text('shortcutsSub')));
  protected readonly trace = computed(() => this.settings.get('trace', true));
}
