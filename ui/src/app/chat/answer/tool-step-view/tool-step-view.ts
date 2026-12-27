import { Component, computed, inject, input, signal } from '@angular/core';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { fileName } from '../../message/message-format';
import { Icon } from '../../../shared/icon/icon';
import { Ticker } from '../../../shared/ticker/ticker';
import { DiffView } from '../diff-view/diff-view';
import { secondsText, stepTimeText } from '../durations';
import { helperLineText } from '../helper-line-text';
import { HelperLogView } from '../helper-log-view/helper-log-view';
import { NotRunCard } from '../not-run-card/not-run-card';
import { argSummary, plainToolName, prettyArgs, resultDiff, toolIcon, toolTextKey } from '../step-info';
import { ToolStep } from '../tool-step';

const RESULT_LINES = 60; // a longer result shows its head and a "show all" button
const LONGEST_RESULT = 30_000;

/**
 * One tool step: its head (what it did, on what, how long, how it went) and, opened, its arguments or change and
 * its result. A helper's step also shows its latest line and its timeline.
 */
@Component({
  selector: 'mx-tool-step-view',
  imports: [DiffView, HelperLogView, Icon, LanguagePipe, NotRunCard],
  templateUrl: './tool-step-view.html',
  styleUrl: './tool-step-view.scss',
})
export class ToolStepView {
  private readonly language = inject(Language);
  private readonly ticker = inject(Ticker);

  readonly step = input.required<ToolStep>();

  protected readonly open = signal(false);
  protected readonly showAll = signal(false);

  protected readonly icon = computed(() => toolIcon(this.step().name));
  protected readonly title = computed(() => {
    const key = toolTextKey(this.step().name, !this.step().done());
    return key ? this.language.text(key) : plainToolName(this.step().name);
  });
  protected readonly target = computed(() =>
    this.step().edit ? fileName(this.step().path) : argSummary(this.step().name, this.step().args),
  );
  protected readonly todos = computed(() => {
    const todos = this.step().args['todos'];
    return this.step().name === 'todo_write' && Array.isArray(todos) ? (todos as { status?: string; content?: string }[]) : null;
  });
  protected readonly argsText = computed(() => prettyArgs(this.step().args));
  /** How long it took, or (running) how long it has been at it. */
  protected readonly time = computed(() => {
    const step = this.step();
    if (step.done()) return step.milliseconds() >= 50 ? stepTimeText(step.milliseconds(), this.language) : '';
    if (!step.startedAt || step.unfinished()) return '';
    const running = this.ticker.now() - step.startedAt;
    return running >= 1000 ? secondsText(running, this.language) : '';
  });
  protected readonly childLine = computed(() => helperLineText(this.step().childLine(), this.language));

  private readonly resultLines = computed(() => this.step().result().slice(0, LONGEST_RESULT).split('\n'));
  protected readonly shownResult = computed(() =>
    (this.showAll() ? this.resultLines() : this.resultLines().slice(0, RESULT_LINES)).join('\n'),
  );
  protected readonly resultDiff = computed(() => resultDiff(this.shownResult()));
  protected readonly moreLines = computed(() => (this.showAll() ? 0 : Math.max(0, this.resultLines().length - RESULT_LINES)));
  protected readonly allLines = computed(() => this.resultLines().length);
}
