import { Component, computed, inject, input } from '@angular/core';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { Ticker } from '../../../shared/ticker/ticker';
import { AnswerState } from '../../answer/answer-state';
import { secondsText } from '../../answer/durations';

/** How far a side question is: it waits for the turn's step to end, the model thinks, it writes, how long it took. */
@Component({
  selector: 'mx-side-status',
  imports: [LanguagePipe],
  templateUrl: './side-status.html',
  styleUrl: './side-status.scss',
})
export class SideStatus {
  private readonly language = inject(Language);
  private readonly ticker = inject(Ticker);

  readonly answer = input.required<AnswerState>();

  protected readonly running = computed(() => this.answer().phase() === 'running');
  /** The text of what it does now; none while it writes: the text itself shows it. */
  protected readonly doing = computed(() => {
    const answer = this.answer();
    if (answer.phase() === 'stopped') return 'stopped';
    if (!this.running()) return '';
    return answer.waiting() ? 'btwWaiting' : answer.text() ? '' : 'thinking';
  });
  protected readonly time = computed(() => {
    const answer = this.answer();
    const ms = this.running() ? this.ticker.now() - answer.startedAt : answer.milliseconds();
    return ms >= 1000 ? secondsText(ms, this.language) : '';
  });
}
