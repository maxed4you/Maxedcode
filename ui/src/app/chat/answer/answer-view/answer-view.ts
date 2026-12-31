import { DatePipe } from '@angular/common';
import { Component, computed, inject, input } from '@angular/core';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { copyText } from '../../../shared/clipboard';
import { Icon } from '../../../shared/icon/icon';
import { Ticker } from '../../../shared/ticker/ticker';
import { Toasts } from '../../../shared/toast/toasts';
import { WindowSettings } from '../../../window-settings/window-settings';
import { MarkdownView } from '../../markdown/markdown-view/markdown-view';
import { ChatSessions } from '../../session/chat-sessions';
import { OpenChats } from '../../session/open-chats';
import { Turns } from '../../session/turns';
import { AnswerState } from '../answer-state';
import { ApprovalCard } from '../approval-card/approval-card';
import { AskCard } from '../ask-card/ask-card';
import { ChangedFiles } from '../changed-files/changed-files';
import { secondsText } from '../durations';
import { WorkItem } from '../interfaces/work-item';
import { ReasoningItem } from '../reasoning-item/reasoning-item';
import { shortNumber } from '../short-number';
import { ToolStepView } from '../tool-step-view/tool-step-view';
import { TrustCard } from '../trust-card/trust-card';

/**
 * One answer: its work (reasoning, steps, replies between them; folded once done, as Settings -> Chat says), its
 * text, what it asks of the user, the files it changed, and a row to copy it, branch the chat from it, and see its
 * tokens and time.
 */
@Component({
  selector: 'mx-answer-view',
  imports: [ApprovalCard, AskCard, ChangedFiles, DatePipe, Icon, LanguagePipe, MarkdownView, ReasoningItem, ToolStepView, TrustCard],
  templateUrl: './answer-view.html',
  styleUrl: './answer-view.scss',
})
export class AnswerView {
  private readonly language = inject(Language);
  private readonly ticker = inject(Ticker);
  private readonly settings = inject(WindowSettings);
  private readonly toasts = inject(Toasts);
  private readonly openChats = inject(OpenChats);
  private readonly turns = inject(Turns);
  private readonly chatSessions = inject(ChatSessions);

  readonly answer = input.required<AnswerState>();
  /** A side answer (/btw): no head, no actions. */
  readonly side = input(false);

  protected readonly running = computed(() => this.answer().phase() === 'running');
  /** The reasoning is one line: as the setting says, and in a side answer once its text has begun (its card is small). */
  protected readonly terse = computed(
    () => this.settings.get<string>('details', 'full') === 'terse' || (this.side() && !!this.answer().text()),
  );
  /** Folded, the work list hides; replies between the steps stay when the setting says "all replies". */
  protected readonly shownWork = computed<WorkItem[]>(() => {
    const work = this.answer().work();
    if (this.answer().open() || this.running()) return work;
    return this.settings.get<string>('replies', 'all') === 'all' ? work.filter((item) => item.kind === 'reply') : [];
  });
  protected readonly showHead = computed(
    () => !this.side() && (this.running() || this.answer().work().length > 0 || this.answer().phase() === 'stopped'),
  );
  protected readonly time = computed(() => {
    const ms = this.running() ? this.ticker.now() - this.answer().startedAt : this.answer().milliseconds();
    return ms ? secondsText(ms, this.language) : '';
  });
  protected readonly tokens = computed(() => {
    const usage = this.answer().usage();
    return usage?.prompt_tokens ? shortNumber(usage.prompt_tokens + (usage.completion_tokens ?? 0)) : '';
  });
  protected readonly showActions = computed(
    () => !this.side() && !this.running() && (!!this.answer().text().trim() || !!this.answer().usage()),
  );

  protected noticeText(item: WorkItem): string {
    if (item.kind !== 'notice') return '';
    return item.textKey && this.language.has(item.textKey) ? this.language.text(item.textKey) : item.text;
  }

  protected async copyAnswer(): Promise<void> {
    if (await copyText(this.answer().textSoFar.trim())) this.toasts.show(this.language.text('copied'));
  }

  protected fork(): void {
    if (this.answer().turn !== null) void this.chatSessions.fork(this.answer().turn!);
  }

  /** An option of the agent's question goes as the next message (into the turn when one runs). */
  protected reply(option: string): void {
    const session = this.openChats.current();
    if (session.running()) this.turns.deliver(session, { text: option });
    else this.turns.run(session, option);
  }
}
