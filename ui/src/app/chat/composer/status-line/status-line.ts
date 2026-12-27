import { Component, computed, inject, input } from '@angular/core';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';
import { shortNumber } from '../../answer/short-number';
import { ChatSession } from '../../session/chat-session';

/** Filled this much (%) the ring turns amber, then red. */
const WARM = 60;
const HOT = 85;

/**
 * The line under the input: the chat's turns and steps with the model's speed, the last request's tokens with the
 * part read from the prompt cache, and a ring that fills as the context window does.
 */
@Component({
  selector: 'mx-status-line',
  imports: [Icon, LanguagePipe],
  templateUrl: './status-line.html',
  styleUrl: './status-line.scss',
})
export class StatusLine {
  private readonly language = inject(Language);
  private readonly agentSettings = inject(AgentSettings);

  readonly session = input.required<ChatSession>();

  protected readonly stats = computed(() => this.session().stats());

  /** Generated tokens per second over the whole turn; reading the prompt has its own speed, in the tooltip. */
  protected readonly speed = computed(() => {
    const timing = this.stats()?.timing;
    return timing?.gen_tokens && timing.gen_ms ? (timing.gen_tokens / (timing.gen_ms / 1000)).toFixed(1) : '';
  });
  protected readonly speedTitle = computed(() => {
    const timing = this.stats()?.timing;
    if (!timing?.gen_tokens || !timing.gen_ms) return '';
    const t = (key: string) => this.language.text(key);
    const seconds = (ms: number) => (ms / 1000).toFixed(1) + ' ' + t('sec');
    const lines = [`${t('genSpeed')}: ${timing.gen_tokens} ${t('tokens')} / ${seconds(timing.gen_ms)}`];
    if (timing.read_tokens && timing.read_ms) {
      const reading = Math.round(timing.read_tokens / (timing.read_ms / 1000));
      lines.push(`${t('readSpeed')}: ${reading} ${t('tokPerSec')} (${timing.read_tokens} ${t('tokens')} / ${seconds(timing.read_ms)})`);
    }
    if (timing.model_ms) lines.push(`${t('modelTime')} ${seconds(timing.model_ms)}`);
    return lines.join('\n');
  });

  /** The last request's tokens: the prompt and the answer. */
  protected readonly used = computed(() => {
    const usage = this.stats()?.usage;
    return usage?.prompt_tokens ? usage.prompt_tokens + (usage.completion_tokens ?? 0) : 0;
  });
  protected readonly usedText = computed(() => shortNumber(this.used()));
  protected readonly cacheHit = computed(() => {
    const usage = this.stats()?.usage;
    return usage?.cached_tokens && usage.prompt_tokens ? Math.round((100 * usage.cached_tokens) / usage.prompt_tokens) : 0;
  });

  protected readonly contextSize = this.agentSettings.contextSize;
  protected readonly filled = computed(() => {
    const size = this.contextSize();
    return size ? Math.min(100, Math.round((100 * this.used()) / size)) : 0;
  });
  protected readonly ringClass = computed(() => (this.filled() >= HOT ? 'hot' : this.filled() >= WARM ? 'warm' : ''));
  protected readonly contextTitle = computed(
    () =>
      `${this.used()} / ${this.contextSize()} ${this.language.text('tokens')}\n` +
      `${this.language.text('ctxFree')}: ${Math.max(0, this.contextSize() - this.used())}`,
  );
}
