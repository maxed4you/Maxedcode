import { Component, OnDestroy, computed, inject, signal } from '@angular/core';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { EffortTrack } from '../../chat/composer/effort-track/effort-track';
import { fitEffort } from '../../chat/composer/fit-effort';
import { OpenChats } from '../../chat/session/open-chats';
import { Seats } from '../../chat/session/seats';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { NumberField } from '../../shared/number-field/number-field';
import { Toasts } from '../../shared/toast/toasts';
import { SectionHead } from '../section-head/section-head';
import { SettingRow } from '../setting-row/setting-row';
import { SettingsGroup } from '../settings-group/settings-group';

/** The sampling fields of the terminal's /sampling: empty is what the model's settings or the defaults give. */
const SAMPLING = [
  { key: 'temperature', hintKey: 'temperatureSub', step: 0.1, max: 2 },
  { key: 'top_p', hintKey: 'topPSub', step: 0.05, max: 1 },
  { key: 'top_k', hintKey: 'topKSub', step: 5, max: 1000 },
  { key: 'min_p', hintKey: 'minPSub', step: 0.01, max: 1 },
] as const;
const SLIDE_WAIT = 350; // ms: the level is kept once the slider has stopped

/** Settings -> Answers: the default effort level and the sampling of the model; each change goes to answers.json at once. */
@Component({
  imports: [EffortTrack, LanguagePipe, NumberField, SectionHead, SettingRow, SettingsGroup],
  selector: 'mx-answers-section',
  styleUrl: './answers-section.scss',
  templateUrl: './answers-section.html',
})
export class AnswersSection implements OnDestroy {
  private readonly agentSettings = inject(AgentSettings);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);
  private readonly seats = inject(Seats);
  private readonly openChats = inject(OpenChats);
  private timer: ReturnType<typeof setTimeout> | undefined;
  /** The level the slider stands at and that is not kept yet, or null. */
  private readonly sliding = signal<string | null>(null);

  protected readonly sampling = SAMPLING;
  protected readonly answer = this.agentSettings.answer;
  /** The values as saved in answers.json ('' = not set: the model's settings or the defaults decide). */
  protected readonly saved = computed<Record<string, string>>(() => {
    const values = this.answer()?.values ?? {};
    return Object.fromEntries(['effort', ...SAMPLING.map((field) => field.key)].map((key) => [key, String(values[key] ?? '')]));
  });

  protected readonly levels = this.agentSettings.efforts;
  /** The model has no "off". */
  protected readonly alwaysThinks = computed(() => !this.levels().includes('off'));
  /** A level was chosen here (not the usual one of the program). */
  protected readonly ownEffort = computed(() => this.sliding() ?? this.saved()['effort']);
  protected readonly effort = computed(() => fitEffort(this.ownEffort() || 'medium', this.levels()));

  /** Clouds that refuse sampling settings: Claude, and OpenAI's reasoning models. */
  protected readonly noSampling = computed(() => {
    const kind = this.answer()?.server.kind;
    const model = this.agentSettings.model();
    return kind === 'anthropic' || (kind === 'openai' && /^(o\d|gpt-([5-9]|\d\d))/i.test(model));
  });

  ngOnDestroy(): void {
    if (this.sliding() !== null) void this.saveEffort();
  }

  /** The value in use, shown in an empty field. */
  protected placeholder(key: string): string {
    return String(this.answer()?.effective[key] ?? this.language.text('auto'));
  }

  protected keepEffort(level: string): void {
    this.sliding.set(level);
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.saveEffort(), SLIDE_WAIT);
  }

  protected async keep(key: string, value: string): Promise<void> {
    if (await this.save(key, value)) this.toasts.show(this.language.text('saved'));
  }

  private async saveEffort(): Promise<void> {
    clearTimeout(this.timer);
    const level = this.sliding();
    if (level === null) return;
    if (await this.save('effort', level)) this.seats.followSettings(this.openChats.current());
    if (this.sliding() === level) this.sliding.set(null);
  }

  private async save(key: string, value: string): Promise<boolean> {
    const answer = await this.agentSettings.save({ [key]: value || null }).catch((error) => ({ error: String(error.message ?? error) }));
    if (answer.error) this.toasts.show(answer.error, 5000);
    return !answer.error;
  }
}
