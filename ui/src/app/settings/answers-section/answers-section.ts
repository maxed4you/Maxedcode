import { Component, computed, inject, linkedSignal, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { fitEffort } from '../../chat/composer/fit-effort';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { PickButton } from '../../shared/pick-button/pick-button';
import { SectionHead } from '../section-head/section-head';
import { SettingRow } from '../setting-row/setting-row';

/** The sampling fields of the terminal's /sampling: empty is what the model's settings or the defaults give. */
const SAMPLING = [
  { key: 'temperature', hintKey: 'temperatureSub' },
  { key: 'top_p', hintKey: 'topPSub' },
  { key: 'top_k', hintKey: 'topKSub' },
  { key: 'min_p', hintKey: 'minPSub' },
] as const;

@Component({
  imports: [FormField, LanguagePipe, PickButton, SectionHead, SettingRow],
  selector: 'mx-answers-section',
  styleUrl: './answers-section.scss',
  templateUrl: './answers-section.html',
})
/** Settings -> Answers: the default effort level and the sampling of the model (Save writes settings.json). */
export class AnswersSection {
  private readonly agentSettings = inject(AgentSettings);
  private readonly language = inject(Language);

  protected readonly sampling = SAMPLING;
  protected readonly answer = this.agentSettings.answer;
  /** The values as saved in settings.json ('' = not set: the model's settings or the defaults decide). */
  private readonly saved = computed(() => {
    const values = this.answer()?.values ?? {};
    const text = (key: string) => (values[key] === null || values[key] === undefined ? '' : String(values[key]));
    return { effort: text('effort'), temperature: text('temperature'), top_p: text('top_p'), top_k: text('top_k'), min_p: text('min_p') };
  });
  /** The values as typed; they start as saved, and again after each save. */
  protected readonly values = linkedSignal(() => this.saved());
  protected readonly valuesForm = form(this.values);
  /** The keys changed and not saved yet. */
  protected readonly changed = computed(() => {
    const saved = this.saved() as Record<string, string>;
    return Object.entries(this.values()).filter(([key, value]) => value !== saved[key]);
  });
  protected readonly saving = signal(false);
  protected readonly status = signal('');

  protected readonly effortOptions = computed(() => {
    const levels = this.agentSettings.efforts();
    const name = (level: string) => this.language.text('effort.' + level);
    return [
      { value: '', label: `${this.language.text('byDefault')} (${name(fitEffort('medium', levels))})` },
      ...levels.map((level) => ({ value: level, label: name(level) })),
    ];
  });
  /** Clouds that refuse sampling settings: Claude, and OpenAI's reasoning models. */
  protected readonly noSampling = computed(() => {
    const kind = this.answer()?.server.kind;
    const model = this.agentSettings.model();
    return kind === 'anthropic' || (kind === 'openai' && /^(o\d|gpt-([5-9]|\d\d))/i.test(model));
  });

  /** The value in use, shown in an empty field. */
  protected placeholder(key: string): string {
    const used = this.answer()?.effective[key];
    return used === null || used === undefined ? '' : String(used);
  }

  protected async save(): Promise<void> {
    const body: Record<string, string | null> = {};
    for (const [key, value] of this.changed()) body[key] = value.trim() === '' ? null : value.trim();
    this.saving.set(true);
    const answer = await this.agentSettings.save(body).catch((error) => ({ error: String(error.message ?? error) }));
    this.saving.set(false);
    this.status.set(answer.error || this.language.text('saved'));
  }
}
